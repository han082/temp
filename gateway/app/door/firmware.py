"""Send one firmware image over the existing YoloUNO serial connection."""

import base64
from dataclasses import dataclass, field
from threading import Event
from time import monotonic, time
from uuid import uuid4

MAX_IMAGE_BYTES = 0x330000
CHUNK_BYTES = 264


class FirmwareError(RuntimeError):
    """A firmware update could not be completed or verified."""


@dataclass
class FirmwareTransfer:
    image: bytes
    device_id: str
    session: str
    done: Event = field(default_factory=Event)
    id: str = field(default_factory=lambda: uuid4().hex)
    error: str | None = None


def send_firmware(door, port, lines, transfer):
    """Run inside the serial I/O thread. Other board messages still get handled."""
    heartbeat = 0.0
    transfer_deadline = monotonic() + 420

    def exchange(step, next_offset=0, **fields):
        nonlocal heartbeat
        now = monotonic()
        if now >= transfer_deadline or door._stop.is_set():
            raise FirmwareError("OTA_TRANSFER_TIMEOUT")
        if now - heartbeat >= 2:
            door._send(port, {"type": "heartbeat", "unix_time": int(time())})
            heartbeat = now
        door._send(port, {"type": step, "session": transfer.session, "id": transfer.id, **fields})
        deadline = min(transfer_deadline, monotonic() + 5)
        while monotonic() < deadline and not door._stop.is_set():
            replies = lines.feed(port.read(min(max(port.in_waiting, 1), 2048)))
            accepted = False
            for reply in replies:
                if reply.get("type") != "ota_result":
                    try:
                        door._receive(port, reply)
                    except (ValueError, TypeError, UnicodeError):
                        continue
                    continue
                if (reply.get("device_id"), reply.get("session"), reply.get("id"), reply.get("step")) != (
                    transfer.device_id, transfer.session, transfer.id, step
                ):
                    continue
                if reply.get("ok") is not True:
                    code = reply.get("code")
                    raise FirmwareError(code if isinstance(code, str) and len(code) <= 40 else "OTA_REJECTED")
                if reply.get("offset") != next_offset:
                    raise FirmwareError("OTA_BAD_ACK")
                accepted = True
            if accepted:
                return
        raise FirmwareError("OTA_RESULT_TIMEOUT")

    try:
        exchange("ota_begin", size=len(transfer.image))
        for offset in range(0, len(transfer.image), CHUNK_BYTES):
            block = transfer.image[offset:offset + CHUNK_BYTES]
            exchange("ota_write", offset + len(block), offset=offset, data=base64.b64encode(block).decode("ascii"))
        exchange("ota_end")
    except (FirmwareError, OSError):
        try:
            door._send(port, {"type": "ota_abort", "session": transfer.session, "id": transfer.id})
        except OSError:
            pass
        raise
