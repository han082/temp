"""CoreIOT transport for ThingsBoard-compatible device and gateway MQTT APIs."""
import json
import logging
import queue
import re
import sqlite3
import ssl
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler
from threading import Event, Thread
from time import monotonic
from uuid import UUID

from ..access import utc_now
from ..door.protocol import allowed_door_action
from ..door.serial_client import CommandConflict
from .firmware import CloudFirmware

DEVICE = "v1/devices/me/"
GATEWAY = "v1/gateway/"
OFFLINE = {"gateway_online": False, "device_online": False, "door_action": "DISABLED"}
DOOR_OFFLINE = {**OFFLINE, "door_state": "UNKNOWN", "lock_state": "UNKNOWN", "closed_confirmed": False}
logger = logging.getLogger("uvicorn.error.coreiot")
SOCKET_LOG_PREFIXES = ("failed to receive on socket: ", "timeout on socket: ")


def event_values(event):
    # Only allow-listed audit fields leave the laptop.
    stamp = datetime.fromisoformat(event["timestamp"] or event["received_at"])
    values = {"event_id": event["event_id"], "event_type": event["event_type"],
              "event_result": event.get("command_result") or event.get("decision") or "",
              "event_action": event.get("action") or "",
              "event_method": event.get("method") or "", "event_time_known": bool(event["timestamp"])}
    if event["timestamp"]:
        values["event_time_ms"] = int(stamp.timestamp()*1000)
    return {"ts": int(stamp.timestamp()*1000), "values":values}


class CoreIOT:
    def __init__(self, settings, access):
        self.settings, self.access, self.store = settings, access, access.store
        self.client = self.thread = None
        self.stopped, self.connected = Event(), Event()
        self.requests = queue.Queue(maxsize=8)
        self.generation = 0
        self.connected_at = None
        self.connection_error = self.mqtt_reason = None
        self.snapshot_error = self.outbox_error = None
        self.pending_event = None
        self.socket_error_logged = False
        self.log = logging.LoggerAdapter(logger, {"coreiot_service": object()})
        self.log_handler = None
        self.child = settings.cloud_child
        self.firmware = CloudFirmware(self) if settings.cloud_host and not self.child else None

    def _start_log(self):
        if self.log_handler is not None:
            return
        try:
            handler = RotatingFileHandler(self.settings.db_path.parent / "coreiot.log",
                                          maxBytes=256 * 1024, backupCount=2, encoding="utf-8")
        except OSError as error:
            self.log.warning("Không mở được nhật ký MQTT CoreIOT (%s).", type(error).__name__)
            return
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s",
                                               datefmt="%Y-%m-%dT%H:%M:%S%z"))
        marker = self.log.extra["coreiot_service"]
        handler.addFilter(lambda record: getattr(record, "coreiot_service", None) is marker)
        logger.addHandler(handler)
        self.log_handler = handler

    def start(self):
        if not self.settings.cloud_host:
            return
        self._start_log()
        try:
            import paho.mqtt.client as mqtt
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, clean_session=True)
            self.client.max_queued_messages_set(32)
            self.client.username_pw_set(self.settings.cloud_token)
            if self.settings.cloud_mqtt_tls:
                self.client.tls_set_context(ssl.create_default_context(cafile=self.settings.cloud_ca))
            self.client.will_set(DEVICE+"telemetry", json.dumps(OFFLINE if self.child else DOOR_OFFLINE), qos=1)
            self.client.on_connect = self._connect
            self.client.on_connect_fail = self._connect_failed
            self.client.on_disconnect = self._disconnect
            self.client.on_message = self._message
            self.client.on_log = self._socket_log
            self.client.reconnect_delay_set(min_delay=1, max_delay=15)
            self.client.connect_async(self.settings.cloud_host, self.settings.cloud_port, keepalive=20)
            self.client.loop_start()
            self.thread = Thread(target=self._run, name="coreiot", daemon=True)
            self.thread.start()
            if self.firmware:
                self.firmware.thread.start()
        except (ImportError, OSError, ValueError) as error:
            self.connection_error = "MQTT_SETUP_ERROR"
            self.log.error("Không khởi tạo được MQTT CoreIOT (%s).", type(error).__name__)

    def close(self):
        self.stopped.set()
        try:
            if self.thread:
                self.thread.join(8)
            if self.firmware and self.firmware.thread.is_alive():
                self.firmware.thread.join(1)
            if self.client:
                if self.connected.is_set():
                    self._publish(DEVICE+"telemetry", OFFLINE if self.child else DOOR_OFFLINE)
                    if self.child:
                        self._telemetry(DOOR_OFFLINE)
                        self._publish(GATEWAY+"disconnect", {"device":self.child})
                self.client.disconnect()
                self.client.loop_stop()
        finally:
            if self.log_handler:
                self.log.info("Gateway đã dừng MQTT CoreIOT.")
                logger.removeHandler(self.log_handler)
                try:
                    self.log_handler.close()
                except OSError:
                    pass
                self.log_handler = None

    def status(self):
        return {"connected": self.connected.is_set(), "transport_configured": bool(self.settings.cloud_host),
                "rpc_enabled": self.settings.cloud_rpc,
                "error": self.connection_error or self.snapshot_error or self.outbox_error,
                "mqtt_reason": self.mqtt_reason,
                "transport": "gateway" if self.child else "device", "t15": "TENANT_AND_RUBRIC_UNVERIFIED"}

    def _connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            reason = str(reason_code)
            if self.connection_error != "BROKER_REJECTED" or self.mqtt_reason != reason:
                self.log.warning("Broker CoreIOT từ chối kết nối MQTT (%s).", reason)
            self.connection_error, self.mqtt_reason = "BROKER_REJECTED", reason
            return
        self.generation += 1
        if self.child:
            client.publish(GATEWAY+"connect", json.dumps({"device": self.child}), qos=1)
        if self.settings.cloud_rpc:
            client.subscribe(GATEWAY+"rpc" if self.child else DEVICE+"rpc/request/+", qos=1)
        if self.firmware:
            self.firmware.connect(client)
        self.connection_error = self.mqtt_reason = None
        self.socket_error_logged = False
        self.connected_at = monotonic()
        self.connected.set()
        self.log.info("Đã kết nối MQTT với CoreIOT.")

    def _connect_failed(self, client, userdata):
        if not self.stopped.is_set() and self.connection_error != "MQTT_CONNECT_FAILED":
            self.connection_error = "MQTT_CONNECT_FAILED"
            self.log.warning("Chưa kết nối được MQTT với CoreIOT, đang thử lại.")

    def _socket_log(self, client, userdata, level, message):
        # Only Paho's socket errors are useful here. Omit MQTT packet logging.
        if (message.startswith(SOCKET_LOG_PREFIXES) and not self.socket_error_logged
                and not self.stopped.is_set()):
            self.socket_error_logged = True
            self.log.warning("MQTT_SOCKET_ERROR (%s).", message)

    def _disconnect(self, client, userdata, flags, reason_code, properties):
        was_connected = self.connected.is_set()
        self.connected.clear()
        self.generation += 1
        if was_connected and not self.stopped.is_set():
            self.connection_error, self.mqtt_reason = "MQTT_DISCONNECTED", str(reason_code)
            self.log.warning("Mất kết nối MQTT với CoreIOT (MQTT_DISCONNECTED, %s, session_seconds=%.1f, "
                             "broker_disconnect_packet=%s), đang thử lại.", self.mqtt_reason,
                             monotonic() - self.connected_at,
                             flags.is_disconnect_packet_from_server)
        self.connected_at = None

    def _message(self, client, userdata, message):
        if self.firmware and self.firmware.receive(message):
            return
        if not self.settings.cloud_rpc or not self.connected.is_set() or message.retain or len(message.payload)>2048:
            return
        try:
            payload = json.loads(message.payload)
            if not isinstance(payload, dict):
                return
            if self.child:
                if message.topic != GATEWAY+"rpc" or payload.get("device") != self.child:
                    return
                request = payload.get("data")
                if not isinstance(request, dict):
                    return
                request_id = request.get("id")
            else:
                prefix = DEVICE+"rpc/request/"
                if not message.topic.startswith(prefix):
                    return
                request_id, request = message.topic[len(prefix):], payload
            if not re.fullmatch(r"[0-9]{1,18}", str(request_id)):
                return
            self.requests.put_nowait((self.generation, request_id, request))
        except (ValueError, RecursionError, queue.Full):
            return

    def rpc(self, request):
        method, params = request.get("method"), request.get("params")
        if method not in ("unlock", "lock") or not isinstance(params, dict):
            return {"code":"INVALID_RPC"}
        try:
            expiry = datetime.fromisoformat(params["expires_at"])
            now = utc_now()
            if expiry.tzinfo is None or not now < expiry <= now+timedelta(seconds=60):
                return {"code":"EXPIRED"}
            command_id = str(UUID(params["command_id"]))
            command = self.access.open if method == "unlock" else self.access.lock
            return command(command_id, "COREIOT", expiry)
        except CommandConflict:
            return {"code":"ID_CONFLICT"}
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            return {"code":"INVALID_PARAMS"}
        except sqlite3.Error:
            return {"code":"DATABASE_ERROR"}

    def _publish(self, topic, payload, *, qos=1):
        try:
            info = self.client.publish(topic, json.dumps(payload, allow_nan=False), qos=qos)
            if info.rc == 0:
                info.wait_for_publish(timeout=2)
                return info.is_published()
        except (RuntimeError, ValueError, OSError):
            pass
        return False

    def _telemetry_payload(self, payload):
        if self.child:
            items = payload if isinstance(payload, list) else [{"ts":int(utc_now().timestamp()*1000), "values":payload}]
            return GATEWAY+"telemetry", {self.child:items}
        return DEVICE+"telemetry", payload

    def _telemetry(self, payload, *, qos=1):
        return self._publish(*self._telemetry_payload(payload), qos=qos)

    def _publish_snapshot(self):
        status = self.access.door.status()
        device_online = status.get("connection_state") == "ONLINE"
        action = allowed_door_action(status) if self.settings.cloud_rpc and device_online else None
        values = {"gateway_online": True, "gateway_mode": "serial",
                  "device_online": device_online, "door_action": action or "DISABLED",
                  "door_state": status.get("door_state", "UNKNOWN"),
                  "lock_state": status.get("lock_state", "UNKNOWN"),
                  "door_held_open": status.get("held_open_alarm") is True,
                  "closed_confirmed": device_online and status.get("closed_confirmed") is True
                                      and status.get("sensor_error") is False}
        if device_online and type(status.get("sensor_error")) is bool:
            values["sensor_error"] = status["sensor_error"]
        values.update(self.store.stats())
        # Live readings are replaceable. QoS 0 avoids replaying old online and
        # control states when Paho reconnects. History and shutdown use QoS 1.
        gateway_sent = not self.child or self._publish(DEVICE+"telemetry", {
            "gateway_online": True, "device_online": device_online}, qos=0)
        device_sent = self._telemetry(values, qos=0)
        return gateway_sent and device_sent

    def _run(self):
        active_generation = None
        next_snapshot = next_history = 0
        while not self.stopped.wait(.2):
            if not self.connected.is_set():
                continue
            if self.generation != active_generation:
                active_generation = self.generation
                next_snapshot = next_history = 0
            if monotonic() >= next_snapshot:
                try:
                    snapshot_error = None if self._publish_snapshot() else "STATUS_TELEMETRY_RETRYING"
                except (sqlite3.Error, ValueError, KeyError, TypeError):
                    snapshot_error = "STATUS_READ_ERROR"
                if snapshot_error and snapshot_error != self.snapshot_error:
                    self.log.warning("Chưa gửi được trạng thái cửa lên CoreIOT (%s).", snapshot_error)
                self.snapshot_error = snapshot_error
                next_snapshot = monotonic() + (2 if snapshot_error else 5)
            try:
                try:
                    generation, request_id, request = self.requests.get_nowait()
                except queue.Empty:
                    pass
                else:
                    if generation == self.generation and self.connected.is_set():
                        result = self.rpc(request)
                        if generation == self.generation and self.connected.is_set():
                            if self.child:
                                self._publish(GATEWAY+"rpc", {"device":self.child, "id":request_id, "data":result})
                            else:
                                self._publish(DEVICE+"rpc/response/"+str(request_id), result)
                if monotonic() >= next_history and not self._drain_events(active_generation):
                    next_history = monotonic() + 2
            except (sqlite3.Error, ValueError, KeyError, TypeError):
                self.outbox_error = "OUTBOX_ERROR"
                next_history = monotonic() + 2

    def _drain_events(self, generation):
        if not self.connected.is_set() or self.generation != generation or self.stopped.is_set():
            return True
        if self.pending_event is not None:
            row_id, info, deadline = self.pending_event
            if not info.is_published():
                if monotonic() >= deadline:
                    self._outbox_retry()
                return True
            self.store.outbox_result(row_id, True)
            self.pending_event = None
            self.outbox_error = None

        # Take at most one new record per worker iteration so both the
        # RPC queue and the history make progress during sustained traffic.
        batch = self.store.outbox_batch()
        if not batch:
            self.outbox_error = None
            return True
        row_id, payload = batch[0]
        event = json.loads(payload)
        if event.get("mode") == "mock":
            self.store.outbox_result(row_id, True)
            return True
        telemetry = event_values(event)
        telemetry["ts"] = self.store.outbox_timestamp(row_id, telemetry["ts"])
        topic, data = self._telemetry_payload([telemetry])
        from paho.mqtt.client import MQTT_ERR_NO_CONN, MQTT_ERR_SUCCESS
        try:
            info = self.client.publish(topic, json.dumps(data, allow_nan=False), qos=1)
        except (RuntimeError, ValueError, OSError):
            info = None
        if info is None or info.rc not in (MQTT_ERR_SUCCESS, MQTT_ERR_NO_CONN):
            self.store.outbox_result(row_id, False)
            self._outbox_retry()
            return False
        # With Paho 2.1 QoS 1, NO_CONN still leaves the packet queued for
        # reconnect. Normalize the initial return code so ACK polling works.
        info.rc = MQTT_ERR_SUCCESS
        self.pending_event = (row_id, info, monotonic() + 2)
        return True

    def _outbox_retry(self):
        if self.outbox_error != "TELEMETRY_RETRYING":
            self.log.warning("CoreIOT chưa xác nhận sự kiện qua MQTT (TELEMETRY_RETRYING).")
        self.outbox_error = "TELEMETRY_RETRYING"
