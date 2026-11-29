import secrets
import sqlite3
from uuid import UUID, uuid4
from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.concurrency import run_in_threadpool
from .schemas import DoorCommand, Enrollment, PinUpdate, UserUpdate
from ..auth import COOKIE, browser_request
from ..door.firmware import FirmwareError, MAX_IMAGE_BYTES
from ..door.serial_client import CommandConflict, DoorBusy, DoorUnavailable

router = APIRouter()
security = HTTPBearer(auto_error=False)

def authenticate(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(security)) -> None:
    state = request.app.state
    configured_token = state.settings.api_token
    if credentials and configured_token and secrets.compare_digest(
        credentials.credentials.encode(), configured_token.encode()
    ):
        return
    if state.browser_auth.valid(request.cookies.get(COOKIE)):
        browser_request(request, write=request.method not in {"GET", "HEAD", "OPTIONS"})
        return
    raise HTTPException(401, "Hãy đăng nhập Gateway.", headers={"WWW-Authenticate": "Bearer"})


@router.get("/api/health")
def health():
    return {"status": "ok", "mode": "serial"}

@router.get("/api/status", dependencies=[Depends(authenticate)])
def status(request: Request):
    state = request.app.state
    return {"device": state.door.status(), "face": state.face.status(), "coreiot": state.cloud.status(),
            "stats":state.store.stats()}

def event_date_range(since: datetime | None, until: datetime | None):
    if any(d is not None and d.utcoffset() is None for d in (since, until)):
        raise HTTPException(422, "Event dates must include timezone")
    if since and until and since > until:
        raise HTTPException(422, "Invalid event date range")
    return since.isoformat() if since else None, until.isoformat() if until else None


@router.get("/api/events", dependencies=[Depends(authenticate)])
def events(request: Request, limit: int = Query(50, ge=1, le=200), since: datetime | None = None,
           until: datetime | None = None, outcome: str | None = None):
    start, end = event_date_range(since, until)
    return request.app.state.store.recent(limit, since=start, until=end, outcome=outcome)


@router.get("/api/events/page", dependencies=[Depends(authenticate)])
def events_page(request: Request, page: int = Query(1, ge=1),
                snapshot: int | None = Query(None, ge=0, le=2**63 - 1),
                since: datetime | None = None, until: datetime | None = None,
                outcome: str | None = None, action: Literal["LOCK", "UNLOCK"] | None = None,
                q: str | None = Query(None, max_length=200),
                label_type: list[str] = Query([], max_length=32)):
    start, end = event_date_range(since, until)
    return request.app.state.store.event_page(
        page, snapshot=snapshot, since=start, until=end, outcome=outcome,
        action=action, query=q.strip() if q else None, label_types=label_type,
    )


@router.post("/api/door/command", dependencies=[Depends(authenticate)])
def command(body: DoorCommand, request: Request):
    if body.expires_at.utcoffset() is None:
        raise HTTPException(422, "expires_at must include timezone")
    remaining = (body.expires_at - datetime.now(timezone.utc)).total_seconds()
    if not 0 < remaining <= 60:
        raise HTTPException(422, "Command must expire within the next 60 seconds")
    store, door = request.app.state.store, request.app.state.door
    store.record("COMMAND_REQUESTED", {
        "command_id": str(body.command_id), "action": body.action,
        "source": "local_api", "mode": "serial",
    })
    try:
        result = door.execute(str(body.command_id), body.action, body.duration_ms, expires_at=body.expires_at)
    except CommandConflict as exc:
        store.record("COMMAND_REJECTED", {"command_id": str(body.command_id), "reason": str(exc)})
        raise HTTPException(409, str(exc)) from exc
    except DoorBusy as exc:
        raise HTTPException(409, "Gateway is processing another command") from exc
    except DoorUnavailable as exc:
        raise HTTPException(503, "YoloUNO is offline or the command has expired") from exc
    except sqlite3.Error as exc:
        raise HTTPException(503, "Command could not be saved safely") from exc
    store.record("COMMAND_RESULT", result)
    return result


@router.get("/api/door/commands/{command_id}", dependencies=[Depends(authenticate)])
def command_result(command_id: UUID, request: Request):
    result = request.app.state.store.command(str(command_id))
    if result is None:
        raise HTTPException(404, "Command not found")
    return result

    
admin = APIRouter(dependencies=[Depends(authenticate)])


@admin.post("/api/settings/firmware")
async def apply_firmware(request: Request):
    state = request.app.state
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "Gửi file firmware .bin.")
    image = bytearray()
    async for chunk in request.stream():
        if len(chunk) > MAX_IMAGE_BYTES - len(image):
            raise HTTPException(413, "Firmware vượt giới hạn vùng cập nhật.")
        image.extend(chunk)
    try:
        return await run_in_threadpool(state.door.apply_firmware, bytes(image))
    except DoorBusy as error:
        raise HTTPException(409, "YoloUNO đang bận.") from error
    except DoorUnavailable as error:
        raise HTTPException(503, "YoloUNO chưa kết nối.") from error
    except FirmwareError as error:
        raise HTTPException(409, str(error)) from error


@admin.put("/api/settings/access-pin")
def update_pin(body: PinUpdate, request: Request):
    state = request.app.state
    auth = state.browser_auth
    if not auth.pin_sync_lock.acquire(blocking=False):
        raise HTTPException(409, "Gateway đang cập nhật PIN.")
    try:
        try:
            result = state.door.execute(str(uuid4()), "SET_PIN", pin=body.pin)
        except (DoorBusy, DoorUnavailable) as error:
            raise HTTPException(503, "YoloUNO chưa sẵn sàng. PIN chưa được gửi.") from error
        except sqlite3.Error as error:
            raise HTTPException(503, "Gateway không lưu được yêu cầu đổi PIN.") from error
        if result["code"] == "PIN_SAVED" and result["command_result"] == "EXECUTED":
            try:
                auth.change_pin(body.pin)
            except (sqlite3.Error, ValueError, OSError):
                result["gateway_pin_updated"] = False
            else:
                result["gateway_pin_updated"] = True
        try:
            state.store.record("PIN_SYNC_" + result["command_result"], result)
        except sqlite3.Error:
            pass
        return result
    finally:
        auth.pin_sync_lock.release()


@admin.get("/api/settings/access-pin")
def pin_status(request: Request):
    device = request.app.state.door.status()
    return {"pin_configured": device.get("pin_configured"), "pin_version": device.get("pin_version"),
            "connection_state": device.get("connection_state"),
            "last_update": request.app.state.store.last_pin_update()}


@admin.get("/api/users")
def users(request: Request):
    return request.app.state.store.users()


@admin.post("/api/users/enroll", status_code=201)
def enroll(body: Enrollment, request: Request):
    if len(body.name.encode()) > 63:
        raise HTTPException(422, "Name must fit within 63 UTF-8 bytes")
    try:
        return {"id": request.app.state.face.enroll(body.name)}
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@admin.patch("/api/users/{user_id}")
def update_user(user_id: UUID, body: UserUpdate, request: Request):
    if body.name and len(body.name.encode()) > 63:
        raise HTTPException(422, "Name must fit within 63 UTF-8 bytes")
    with request.app.state.face.condition:
        if not request.app.state.store.update_user(str(user_id), name=body.name, active=body.active):
            raise HTTPException(404, "User not found")
        request.app.state.face.matches.clear()
    return {"ok": True}


@admin.delete("/api/users/{user_id}")
def delete_user(user_id: UUID, request: Request):
    with request.app.state.face.condition:
        if not request.app.state.store.delete_user(str(user_id)):
            raise HTTPException(404, "User not found")
        request.app.state.face.matches.clear()
    return {"ok": True}


@admin.get("/api/face/frame")
def camera_frame(request: Request):
    frame = request.app.state.face.image()
    if frame is None:
        raise HTTPException(503, "Camera unavailable")
    image, quality, samples = frame
    return Response(image, media_type="image/jpeg", headers={
        "Cache-Control": "no-store",
        "X-Face-Quality": quality or "UNKNOWN",
        "X-Face-Samples": str(samples),
    })


@admin.post("/api/face/test")
def face_test(request: Request):
    try:
        return request.app.state.face.test()
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


router.include_router(admin)
