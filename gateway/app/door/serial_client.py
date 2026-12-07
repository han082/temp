"""One background reader/writer for YoloUNO USB. Door commands are never replayed."""
import json
import queue
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID

from .firmware import FirmwareError, FirmwareTransfer, MAX_IMAGE_BYTES, send_firmware
from .protocol import Lines, allowed_door_action, board_event, board_event_gap, identity


class DoorUnavailable(RuntimeError):
    pass


class DoorBusy(RuntimeError):
    pass


class CommandConflict(ValueError):
    pass


@dataclass
class Request:
    command_id: str
    action: str
    session: str
    deadline: float
    method: str = "GATEWAY"
    actor: str = "unknow"
    pin: str | None = field(default=None, repr=False)
    pin_version_before: int | None = None
    done: threading.Event = field(default_factory=threading.Event)
    result: dict | None = None


def open_serial(port):
    import serial
    return serial.Serial(port, 115200, timeout=0.05, write_timeout=1)


def yolouno_ports():
    from serial.tools.list_ports import comports
    # Native USB Serial/JTAG on the ESP32-S3. The wire handshake checks the firmware.
    return [port.device for port in comports() if (port.vid, port.pid) == (0x303A, 0x1001)]


class SerialDoor:
    def __init__(self, port, store, *, serial_factory=open_serial, timeout=5):
        self.port, self.store, self.factory, self.timeout = port, store, serial_factory, timeout
        self._lock = threading.Lock()
        self._command_lock = threading.Lock()
        self._stop = threading.Event()
        self._queue = queue.Queue(maxsize=1)
        self._firmware_queue = queue.Queue(maxsize=1)
        self._firmware_busy = threading.Event()
        self._thread = None
        self._pending = None  # Only the I/O thread changes this.
        self._active_port = ""
        self._session, self._device = "", ""
        self._seq = 0
        self._heartbeat = self._status_at = 0.0
        self._snapshot = {}
        self._door_position = "UNKNOWN"
        self._firmware_version = None
        self._protocol = self._link = self._ever_online = False
        self._error = self._event_error = None

    def start(self):
        self._thread = threading.Thread(target=self._run, name="YoloUNO-Serial", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(7)

    def _ready(self):
        now = time.monotonic()
        return (self._link and self._protocol and bool(self._session) and
                self._heartbeat > 0 and now-self._heartbeat < 10 and
                self._status_at > 0 and now-self._status_at < 5)

    def status(self):
        with self._lock:
            ready = self._ready()
            if ready:
                self._ever_online = True
            data = dict(self._snapshot) if ready else {}
            return {**data, "mode": "serial", "device_id": self._device or None,
                    "firmware_version": self._firmware_version if ready else None,
                    "connection_state": "ONLINE" if ready else "OFFLINE" if self._ever_online else "WAITING",
                    "lock_state": data.get("lock_state", "UNKNOWN"),
                    "door_state": self._door_position if ready else "UNKNOWN",
                    "controller_state": data.get("door_state"), "physical_state_verified": False,
                    "serial_port": self._active_port or self.port, "last_error": self._error,
                    "event_sync_error": self._event_error,
                    "ota_active": self._firmware_busy.is_set() or data.get("ota_active") is True}

    def apply_firmware(self, image: bytes, *, expected_version=None):
        if not image or image[0] != 0xE9 or len(image) > MAX_IMAGE_BYTES:
            raise FirmwareError("OTA_INVALID_IMAGE")
        if not self._command_lock.acquire(blocking=False):
            raise DoorBusy("OTA_BUSY")
        self._firmware_busy.set()
        try:
            with self._lock:
                if not self._ready():
                    raise DoorUnavailable("YoloUNO has no live Serial session")
                limit = self._snapshot.get("ota_max_bytes")
                old_slot = self._snapshot.get("ota_slot")
                if type(limit) is not int or limit <= 0 or not old_slot:
                    raise FirmwareError("OTA_UNAVAILABLE")
                if len(image) > limit:
                    raise FirmwareError("OTA_SIZE")
                if self._snapshot.get("ota_active") is True:
                    raise DoorBusy("OTA_BUSY")
                transfer = FirmwareTransfer(image, self._device, self._session)
                self._firmware_queue.put_nowait(transfer)

            while not transfer.done.wait(.2):
                if self._stop.is_set():
                    raise FirmwareError("OTA_STOPPED")
            if transfer.error:
                raise FirmwareError(transfer.error)

            deadline = time.monotonic() + 40
            while not self._stop.is_set() and time.monotonic() < deadline:
                state = self.status()
                version = state.get("firmware_version")
                slot = state.get("ota_slot")
                if (state["connection_state"] == "ONLINE" and state["device_id"] == transfer.device_id
                        and slot and slot != old_slot and version):
                    if expected_version is not None and expected_version != version:
                        raise FirmwareError("OTA_VERSION_MISMATCH")
                    return {"result": "UPDATED", "firmware_version": version}
                self._stop.wait(.1)
            raise FirmwareError("OTA_REBOOT_UNCONFIRMED")
        finally:
            self._firmware_busy.clear()
            self._command_lock.release()

    @staticmethod
    def _result(req, outcome, code):
        result = {"command_id": req.command_id, "action": req.action, "mode": "serial",
                  "command_result": outcome, "code": code, "duplicate": False}
        if req.action == "SET_PIN":
            result["pin_version_before"] = req.pin_version_before
        return result

    def execute(self, command_id, action, duration_ms=3000, *, expires_at=None, method="GATEWAY", actor="unknow", pin=None):
        command_id = str(UUID(command_id))
        if action not in {"UNLOCK", "LOCK", "SET_PIN"} or (action == "SET_PIN") != (pin is not None):
            raise ValueError("Invalid action")
        # Preserve fingerprints already stored in SQLite. The board owns the door timer.
        fingerprint = json.dumps([action, duration_ms] if method == "GATEWAY" else [action, duration_ms, method, actor])
        # A PIN request has a server-generated ID. Never persist the PIN or its hash.

        try:
            previous = self.store.command(command_id, fingerprint)
        except ValueError as error:
            raise CommandConflict(str(error)) from error
        if previous:
            return {**previous, "duplicate": True}
        if not self._command_lock.acquire(blocking=False):
            raise DoorBusy("Another command is being processed")
        try:
            with self._lock:
                if not self._ready():
                    raise DoorUnavailable("YoloUNO has no live Serial session")
                session = self._session
                pin_version_before = self._snapshot.get("pin_version")
            budget = self.timeout
            if expires_at is not None:
                budget = min(budget, (expires_at-datetime.now(timezone.utc)).total_seconds())
            if budget <= 0:
                raise DoorUnavailable("Command has expired")
            req = Request(command_id, action, session, time.monotonic()+budget, method, actor, pin, pin_version_before)
            unknown = self._result(req, "UNKNOWN", "RESULT_UNKNOWN")
            if not self.store.claim_command(command_id, fingerprint, unknown):
                try:
                    return {**self.store.command(command_id, fingerprint), "duplicate": True}
                except ValueError as error:
                    raise CommandConflict(str(error)) from error
            try:
                self._queue.put_nowait(req)
            except queue.Full:
                result = self._result(req, "NOT_SENT", "BUSY")
                self.store.finish_command(command_id, result)
                return result
            req.done.wait(max(0, req.deadline-time.monotonic()))
            return req.result or unknown
        finally:
            self._command_lock.release()

    def _finish(self, req, outcome, code, **details):
        result = {**self._result(req, outcome, code), **details}
        req.pin = None
        try:
            self.store.finish_command(req.command_id, result)
        except sqlite3.Error:
            result = self._result(req, "UNKNOWN", "DATABASE_ERROR")
        req.result = result
        req.done.set()

    def _send(self, port, message):
        data = (json.dumps(message, ensure_ascii=False, separators=(",", ":"))+"\n").encode("utf-8")
        if len(data) > 512:
            raise ValueError("Serial request exceeds firmware frame limit")
        if port.write(data) != len(data):
            raise OSError("Incomplete Serial write")

    def _receive(self, port, message):
        typ = message.get("type")
        device, session = identity(message)
        if typ in {"hello", "heartbeat_ack", "status"}:
            if typ == "status" and (message.get("lock_state") not in {"LOCKED", "UNLOCKED", "UNKNOWN"} or type(message.get("closed_confirmed")) is not bool or type(message.get("sensor_error")) is not bool):
                return
            changed = False
            with self._lock:
                if session != self._session or device != self._device:
                    changed = bool(self._session)
                    if device != self._device:
                        self._protocol = False
                    self._session, self._device = session, device
                    self._snapshot, self._heartbeat, self._status_at = {}, 0.0, 0.0
                    self._door_position = "UNKNOWN"
                    self._firmware_version = None
                if typ in {"hello", "status"}:
                    version = message.get("firmware_version")
                    if isinstance(version, str) and 0 < len(version) <= 63:
                        self._firmware_version = version
                if typ == "hello":
                    self._protocol = message.get("protocol") == 1
                    self._error = None if self._protocol else "UNSUPPORTED_PROTOCOL"
                seq = message.get("last_command_seq")
                if type(seq) is int and 0 <= seq <= 2**32-1:
                    self._seq = max(self._seq, seq)
                if typ == "heartbeat_ack":
                    self._heartbeat = time.monotonic()
                if typ == "status":
                    self._snapshot, self._status_at = dict(message), time.monotonic()
                    position = message.get("door_position")
                    if position in ("OPEN", "CLOSED"):
                        self._door_position = position
                    elif "door_position" not in message and not message["sensor_error"]:
                        # Earlier firmware reports only the raw measurement and closure flag.
                        distance = message.get("distance_cm")
                        if message["closed_confirmed"]:
                            self._door_position = "CLOSED"
                        elif isinstance(distance, (float, int)) and distance >= 7:
                            self._door_position = "OPEN"
                if self._ready():
                    self._ever_online = True
                request_hello = changed and typ != "hello" and self._firmware_version is None
            if changed and self._pending:
                self._finish(self._pending, "UNKNOWN", "SESSION_CHANGED")
                self._pending = None
            if request_hello:
                self._send(port, {"type": "hello"})
            return
        with self._lock:
            if not self._link or not self._protocol or device != self._device or session != self._session:
                return
        if typ == "access_event":
            try:
                event = board_event(message)
                self.store.record_board_event(event)  # Commit BEFORE ACK, including duplicate lookup.
            except (sqlite3.Error, ValueError, UnicodeError, OverflowError):
                with self._lock:
                    self._event_error = "EVENT_NOT_SAVED"
                return
            self._send(port, {"type": "event_ack", "event_id": event["event_id"]})
            with self._lock:
                self._event_error = None
        elif typ == "event_gap":
            try:
                journal, first, last = board_event_gap(message)
            except ValueError:
                with self._lock:
                    self._event_error = "EVENT_GAP_INVALID"
                return
            try:
                self.store.record_board_gap(device, journal, first, last)
            except sqlite3.Error:
                with self._lock:
                    self._event_error = "EVENT_GAP_NOT_SAVED"
                return
            self._send(port, {"type": "event_gap_ack", "first_event_id": message["first_event_id"],
                              "last_event_id": message["last_event_id"]})
            with self._lock:
                self._event_error = None
        elif typ in {"command_result", "pin_result"} and self._pending:
            req = self._pending
            if message.get("id") != UUID(req.command_id).hex or req.session != session:
                return
            code, ok = message.get("code"), message.get("ok")
            if code == "PENDING":
                return
            if not isinstance(code, str) or len(code) > 64 or type(ok) is not bool:
                return
            if req.action == "SET_PIN":
                version = message.get("pin_version")
                before = req.pin_version_before
                version_valid = type(version) is int and 1 <= version <= 2**32-1
                if typ == "pin_result" and ok and code == "PIN_SAVED" and version_valid and (
                    type(before) is not int or version > before
                ):
                    self._finish(req, "EXECUTED", code, pin_version=version)
                elif not ok:
                    self._finish(req, "FAILED", code)
                else:
                    return
                self._pending = None
                return
            if typ != "command_result":
                return
            if ok and code not in {"EXECUTED", "ALREADY_IN_STATE", "EXECUTED_LOG_UNCERTAIN"}:
                return
            self._finish(req, "EXECUTED" if ok else "FAILED", code)
            self._pending = None

    def _dispatch(self, port):
        if self._pending:
            if time.monotonic() >= self._pending.deadline:
                self._finish(self._pending, "UNKNOWN", "RESULT_TIMEOUT")
                self._pending = None
            return
        try:
            req = self._queue.get_nowait()
        except queue.Empty:
            return
        with self._lock:
            ready = self._ready() and self._session == req.session
            action_allowed = req.method != "COREIOT" or allowed_door_action(self._snapshot) == req.action
            self._seq += 1
            seq = self._seq
        if not ready or time.monotonic() >= req.deadline or seq > 2**32-1:
            self._finish(req, "NOT_SENT", "SESSION_UNAVAILABLE_OR_EXPIRED")
            return
        if not action_allowed:
            self._finish(req, "NOT_SENT", "DOOR_STATE_CHANGED")
            return
        # From this point even a partial write has an unknown physical outcome.
        self._pending = req
        frame = {"session": req.session, "seq": seq, "id": UUID(req.command_id).hex}
        if req.action == "SET_PIN":
            frame.update(type="set_pin", pin=req.pin)
        else:
            frame.update(type="command", action="OPEN" if req.action == "UNLOCK" else "CLOSE",
                         method=req.method)
            if req.method == "FACEID":
                frame["actor"] = req.actor
        try:
            self._send(port, frame)
        finally:
            req.pin = None

    def _offline(self, error):
        with self._lock:
            self._link = self._protocol = False
            self._heartbeat = self._status_at = 0
            self._snapshot = {}
            self._firmware_version = None
            self._active_port = ""
            self._error = error
        if self._pending:
            self._finish(self._pending, "UNKNOWN", "SERIAL_DISCONNECTED")
            self._pending = None
        while True:
            try:
                req = self._queue.get_nowait()
            except queue.Empty:
                break
            self._finish(req, "NOT_SENT", "SERIAL_DISCONNECTED")
        try:
            transfer = self._firmware_queue.get_nowait()
        except queue.Empty:
            return
        transfer.error = "OTA_SERIAL_DISCONNECTED"
        transfer.done.set()

    def _dispatch_firmware(self, port, lines):
        if self._pending:
            return
        try:
            transfer = self._firmware_queue.get_nowait()
        except queue.Empty:
            return
        try:
            with self._lock:
                if not self._ready() or (self._device, self._session) != (transfer.device_id, transfer.session):
                    raise FirmwareError("OTA_SESSION_CHANGED")
            send_firmware(self, port, lines, transfer)
        except FirmwareError as error:
            transfer.error = str(error)
        except (OSError, ValueError):
            transfer.error = "OTA_SERIAL_DISCONNECTED"
            raise
        finally:
            transfer.done.set()

    def _run(self):
        while not self._stop.is_set():
            port = None
            error = "SERIAL_DISCONNECTED"
            try:
                port_name = self.port
                if not port_name:
                    candidates = yolouno_ports()
                    if len(candidates) != 1:
                        error = "SERIAL_PORT_AMBIGUOUS" if candidates else "SERIAL_PORT_NOT_FOUND"
                        continue
                    port_name = candidates[0]
                port = self.factory(port_name)
                with self._lock:
                    self._link, self._error = True, None
                    self._active_port = port_name
                lines = Lines()
                self._send(port, {"type": "hello"})
                heartbeat = 0.0
                while not self._stop.is_set():
                    now = time.monotonic()
                    if now-heartbeat >= 3:
                        if heartbeat and not self._protocol:
                            self._send(port, {"type": "hello"})
                        self._send(port, {"type": "heartbeat", "unix_time": int(time.time())})
                        heartbeat = now
                    for message in lines.feed(port.read(min(max(port.in_waiting, 1), 2048))):
                        try:
                            self._receive(port, message)
                        except (ValueError, TypeError, UnicodeError):
                            continue
                    self._dispatch(port)
                    self._dispatch_firmware(port, lines)
            except (OSError, ValueError):
                pass  # No raw frames/PINs or driver exception strings in logs.
            finally:
                self._offline(error)
                if port is not None:
                    try:
                        port.close()
                    except OSError:
                        pass
                self._stop.wait(1)
