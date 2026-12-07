"""Small validation helpers for firmware protocol 1. No Serial I/O here."""
import json
import math
import re


def allowed_door_action(status):
    if (status.get("ota_active") is True or status.get("sensor_error") is not False
            or status.get("closed_confirmed") is not True):
        return None
    return {"LOCKED": "UNLOCK", "UNLOCKED": "LOCK"}.get(status.get("lock_state"))


class Lines:
    def __init__(self):
        self.buffer = bytearray()
        self.discard = False

    def feed(self, chunk: bytes):
        for byte in chunk:
            if byte == 10:
                raw = bytes(self.buffer)
                self.buffer.clear()
                if self.discard:
                    self.discard = False
                    continue
                try:
                    value = json.loads(raw)
                    if isinstance(value, dict):
                        yield value
                except (ValueError, UnicodeDecodeError, RecursionError):
                    pass  # Boot/debug lines are not protocol messages.
            elif not self.discard:
                if len(self.buffer) < 8192:
                    self.buffer.append(byte)
                else:
                    self.buffer.clear()
                    self.discard = True


def identity(message):
    device, session = message.get("device_id"), message.get("session")
    if not isinstance(device, str) or not re.fullmatch(r"[0-9A-Fa-f]{12}", device):
        raise ValueError("Invalid device ID")
    if not isinstance(session, str) or not re.fullmatch(r"[0-9a-fA-F]{32}", session):
        raise ValueError("Invalid session")
    return device, session


def event_id_parts(device, event_id):
    if not isinstance(event_id, str):
        raise ValueError("Invalid event ID")
    match = re.fullmatch(re.escape(device) + r"-([0-9A-Fa-f]{16})-([1-9][0-9]{0,19})", event_id)
    if not match:
        raise ValueError("Invalid event ID")
    journal, digits = match.groups()
    sequence = int(digits)
    if sequence > 2**64 - 1:
        raise ValueError("Invalid event sequence")
    return journal, sequence


def board_event_gap(message):
    device, _ = identity(message)
    journal, first = event_id_parts(device, message.get("first_event_id"))
    last_journal, last = event_id_parts(device, message.get("last_event_id"))
    if journal != last_journal or first > last:
        raise ValueError("Invalid event gap")
    return journal, first, last


def board_event(message):
    device, _ = identity(message)
    event_id = message.get("event_id")
    event_id_parts(device, event_id)
    action = message.get("action", "OPEN")
    if action not in ("OPEN", "CLOSE"):
        raise ValueError("Invalid event action")
    method, outcome, actor = message.get("method"), message.get("outcome"), message.get("actor")
    methods = {"GATEWAY", "COREIOT", "FACEID", "PIN", "TEST_USB"}
    if action == "OPEN":
        methods.add("AUTO_OPEN")  # Pending events from older firmware can survive an update.
    else:
        methods.update({"AUTO_CLOSED", "AUTO_TIMEOUT"})
    if method not in methods or outcome not in {"EXECUTED", "FAILED", "UNKNOWN"}:
        raise ValueError("Invalid event metadata")
    if not isinstance(actor, str) or not actor or len(actor.encode("utf-8")) > 63:
        raise ValueError("Invalid actor")
    stamp, uptime = message.get("timestamp_ms"), message.get("uptime_ms")
    if stamp is not None and (type(stamp) not in {int, float} or not math.isfinite(stamp) or not 1577836800000 <= stamp < 4102444800000):
        raise ValueError("Invalid timestamp")
    if type(uptime) is not int or not 0 <= uptime <= 2**32-1:
        raise ValueError("Invalid uptime")
    return {"event_id": event_id, "device_id": device, "action": action, "method": method, "outcome": outcome,
            "actor": actor if method == "FACEID" else "unknow", "timestamp_ms": stamp, "uptime_ms": uptime}
