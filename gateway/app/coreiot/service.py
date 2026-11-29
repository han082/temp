"""CoreIOT transport for ThingsBoard-compatible device and gateway MQTT APIs."""
import json
import queue
import re
import sqlite3
import ssl
from datetime import datetime, timedelta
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
DOOR_OFFLINE = {**OFFLINE, "door_state": "UNKNOWN", "lock_state": "UNKNOWN"}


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
        self.error = None
        self.child = settings.cloud_child
        self.firmware = CloudFirmware(self) if settings.cloud_host and not self.child else None

    def start(self):
        if not self.settings.cloud_host:
            return
        try:
            import paho.mqtt.client as mqtt
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, clean_session=True)
            self.client.username_pw_set(self.settings.cloud_token)
            if self.settings.cloud_mqtt_tls:
                self.client.tls_set_context(ssl.create_default_context(cafile=self.settings.cloud_ca))
            self.client.will_set(DEVICE+"telemetry", json.dumps(OFFLINE if self.child else DOOR_OFFLINE), qos=1)
            self.client.on_connect = self._connect
            self.client.on_disconnect = self._disconnect
            self.client.on_message = self._message
            self.client.connect_async(self.settings.cloud_host, self.settings.cloud_port, keepalive=20)
            self.client.loop_start()
            self.thread = Thread(target=self._run, name="coreiot", daemon=True)
            self.thread.start()
            if self.firmware:
                self.firmware.thread.start()
        except (ImportError, OSError, ValueError):
            self.error = "MQTT_SETUP_ERROR"

    def close(self):
        self.stopped.set()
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

    def status(self):
        return {"connected": self.connected.is_set(), "transport_configured": bool(self.settings.cloud_host),
                "rpc_enabled": self.settings.cloud_rpc, "error": self.error,
                "transport": "gateway" if self.child else "device", "t15": "TENANT_AND_RUBRIC_UNVERIFIED"}

    def _connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            self.error = "BROKER_REJECTED"
            return
        self.generation += 1
        if self.child:
            client.publish(GATEWAY+"connect", json.dumps({"device": self.child}), qos=1)
        if self.settings.cloud_rpc:
            client.subscribe(GATEWAY+"rpc" if self.child else DEVICE+"rpc/request/+", qos=1)
        if self.firmware:
            self.firmware.connect(client)
        self.connected.set()
        self.error = None

    def _disconnect(self, client, userdata, flags, reason_code, properties):
        self.connected.clear()
        self.generation += 1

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

    def _publish(self, topic, payload):
        try:
            info = self.client.publish(topic, json.dumps(payload, allow_nan=False), qos=1)
            if info.rc == 0:
                info.wait_for_publish(timeout=2)
                return info.is_published()
        except (RuntimeError, ValueError, OSError):
            pass
        return False

    def _telemetry(self, payload):
        if self.child:
            items = payload if isinstance(payload, list) else [{"ts":int(utc_now().timestamp()*1000), "values":payload}]
            return self._publish(GATEWAY+"telemetry", {self.child:items})
        return self._publish(DEVICE+"telemetry", payload)

    def _run(self):
        last_snapshot = 0
        while not self.stopped.wait(.2):
            if not self.connected.is_set():
                continue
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
                if monotonic()-last_snapshot >= 5:
                    last_snapshot = monotonic()
                    status = self.access.door.status()
                    device_online = status.get("connection_state") == "ONLINE"
                    action = None
                    if self.settings.cloud_rpc and device_online:
                        action = allowed_door_action(status)
                    values = {"gateway_online":True, "gateway_mode":"serial",
                              "device_online": device_online, "door_action": action or "DISABLED",
                              "door_state":status.get("door_state","UNKNOWN"),
                              "lock_state":status.get("lock_state","UNKNOWN"),
                              "door_held_open":status.get("held_open_alarm") is True,
                              "sensor_error":status.get("sensor_error") is True,
                              **self.store.stats()}
                    if self.child:
                        self._publish(DEVICE+"telemetry", {"gateway_online":True, "device_online":values["device_online"]})
                    self._telemetry(values)
                self._drain_events()
            except (sqlite3.Error, ValueError, KeyError, TypeError):
                self.error = "OUTBOX_ERROR"
                self.stopped.wait(2)

    def _drain_events(self):
        for row_id, payload in self.store.outbox_batch():
            if not self.connected.is_set() or self.stopped.is_set():
                break
            event = json.loads(payload)
            if event.get("mode") == "mock":  # Keep old simulated events local.
                self.store.outbox_result(row_id, True)
                continue
            telemetry = event_values(event)
            telemetry["ts"] = self.store.outbox_timestamp(row_id, telemetry["ts"])
            sent = self._telemetry([telemetry])
            self.store.outbox_result(row_id, sent)
            if not sent:
                self.error = "TELEMETRY_RETRYING"
                self.stopped.wait(2)
                break
            self.error = None
            if not self.requests.empty():
                break
