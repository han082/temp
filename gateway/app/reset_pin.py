"""Reset the local login and YoloUNO Wi-Fi PIN through USB."""
import os
import sqlite3
import sys
from getpass import getpass
from pathlib import Path
from time import monotonic, sleep

from dotenv import load_dotenv
from pydantic import ValidationError

from .api.schemas import PinUpdate
from .auth import BrowserAuth
from .config import Settings
from .db.store import EventStore
from .door.serial_client import DoorBusy, DoorUnavailable, SerialDoor


def report_error(message):
    print(message, file=sys.stderr)
    return 1


def reset_pin(door, auth, pin):
    door.start()
    try:
        deadline = monotonic() + 8
        while True:
            status = door.status()
            if status["connection_state"] == "ONLINE":
                break
            if monotonic() >= deadline:
                return report_error(
                    "Không kết nối được YoloUNO qua USB. Kiểm tra dây và cổng COM, "
                    "rồi đóng Gateway và Serial Monitor trước khi thử lại."
                )
            sleep(0.1)

        if status["ota_active"]:
            return report_error("YoloUNO đang cập nhật firmware. Hãy đợi cập nhật xong.")

        result = auth.sync_pin(door, pin)
    except (DoorBusy, DoorUnavailable):
        return report_error("YoloUNO chưa sẵn sàng. PIN chưa được gửi.")
    except sqlite3.Error:
        return report_error("Gateway không lưu được yêu cầu đặt lại PIN.")
    finally:
        door.stop()

    if result.get("gateway_pin_updated"):
        print("Đã đổi PIN đăng nhập Gateway và PIN Wi-Fi YoloUNO.")
        return 0
    if result.get("gateway_pin_updated") is False:
        return report_error("YoloUNO đã đổi PIN nhưng Gateway chưa lưu được. Hãy chạy lại với cùng PIN.")
    if result["command_result"] == "UNKNOWN":
        return report_error(
            "Chưa có xác nhận từ YoloUNO. PIN Gateway chưa đổi. "
            "Kiểm tra kết nối rồi chạy lại với cùng PIN."
        )
    return report_error("Đặt lại PIN chưa thành công. PIN Gateway chưa đổi.")


def main():
    if not sys.stdin.isatty():
        return report_error("Hãy chạy lệnh trong terminal để nhập PIN mới.")
    try:
        pin = PinUpdate(pin=getpass("PIN mới (8–32 chữ số): ")).pin
        if pin != getpass("Nhập lại PIN mới: "):
            return report_error("Hai PIN khác nhau. Hãy thử lại.")
    except ValidationError:
        return report_error("PIN phải gồm 8–32 chữ số.")
    except (EOFError, KeyboardInterrupt):
        return report_error("Đã hủy nhập PIN.")

    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False, encoding="utf-8-sig")
    try:
        store = EventStore(Path(os.getenv("SMART_DOOR_DB_PATH", Settings.db_path)))
    except (OSError, sqlite3.Error):
        return report_error("Không mở được dữ liệu Gateway. Hãy kiểm tra SMART_DOOR_DB_PATH.")
    door = SerialDoor(os.getenv("SMART_DOOR_SERIAL_PORT", "").strip(), store)
    return reset_pin(door, BrowserAuth(store), pin)


if __name__ == "__main__":
    raise SystemExit(main())
