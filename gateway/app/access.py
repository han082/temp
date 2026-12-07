"""Access decisions and audit events shared by the UI, face worker, and cloud."""
from datetime import datetime, timezone
import sqlite3

from .door.serial_client import DoorBusy, DoorUnavailable


def utc_now():
    return datetime.now(timezone.utc)


class Access:
    def __init__(self, door, store):
        self.door, self.store = door, store

    def open(self, command_id, source, deadline, actor="unknow"):
        return self._command(command_id, "UNLOCK", source, deadline, actor)

    def lock(self, command_id, source, deadline):
        return self._command(command_id, "LOCK", source, deadline, "unknow")

    def _command(self, command_id, action, source, deadline, actor):
        result = {"command_id": command_id, "action": action, "mode": "serial"}
        if not utc_now() < deadline:
            result.update(command_result="NOT_SENT", code="EXPIRED")
        else:
            try:
                result = self.door.execute(command_id, action, expires_at=deadline,
                                           method=source, actor=actor)
            except (DoorUnavailable, DoorBusy):
                result.update(command_result="NOT_SENT", code="DEVICE_UNAVAILABLE")
            except sqlite3.Error:
                result.update(command_result="UNKNOWN", code="DATABASE_ERROR")
        try:
            self.store.record("COMMAND_RESULT", {**result, "method": source, "actor": actor})
        except sqlite3.Error:
            pass
        return result

