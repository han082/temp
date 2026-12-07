"""Local Gateway PIN verification and short-lived browser sessions."""
import logging
import sqlite3
from hashlib import scrypt
from ipaddress import ip_address
from math import ceil
from secrets import compare_digest, token_bytes, token_urlsafe
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response

from .api.schemas import PinUpdate

COOKIE = "smartdoor_gateway_session"
SESSION_AGE = 4 * 60 * 60
PIN_MAX_ATTEMPTS = 5
PIN_LOCKOUT_SECONDS = 30
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth")


def browser_request(request: Request, *, write=False):
    """The Gateway browser UI is served on loopback. Check the origin of edits."""
    try:
        peer = ip_address(request.client.host)
        host = urlsplit("//" + request.headers.get("host", ""))
    except (AttributeError, ValueError):
        raise HTTPException(403, "Truy cập Gateway từ máy đang chạy chương trình.") from None
    if not peer.is_loopback or host.hostname not in {"localhost", "127.0.0.1", "::1"} or host.username or host.path:
        raise HTTPException(403, "Truy cập Gateway từ máy đang chạy chương trình.")
    if write:
        origin = request.headers.get("origin")
        expected_origin = f"{request.url.scheme}://{request.headers['host']}"
        if request.headers.get("X-Gateway-Request") != "1" or (origin is not None and origin != expected_origin):
            raise HTTPException(403, "Yêu cầu phải đến từ trang Gateway.")


def derive(pin, salt):
    return scrypt(pin.encode("ascii"), salt=salt, n=2**15, r=8, p=1, dklen=32, maxmem=64*1024**2)


class BrowserAuth:
    def __init__(self, store):
        self.store = store
        self.lock = Lock()
        self.pin_sync_lock = Lock()
        self.sessions = {}
        self.attempts = 0
        self.retry_at = 0

    def valid(self, token):
        if not token:
            return False
        with self.lock:
            return self.sessions.get(token, 0) > monotonic()

    def _session(self):
        now = monotonic()
        self.sessions = {key: end for key, end in self.sessions.items() if end > now}
        if len(self.sessions) >= 32:
            self.sessions.pop(next(iter(self.sessions)))
        token = token_urlsafe(32)
        self.sessions[token] = now + SESSION_AGE
        return token

    def setup(self, pin):
        with self.lock:
            if self.store.gateway_pin() is not None:
                raise HTTPException(409, "Gateway đã có PIN. Hãy đăng nhập.")
            salt = token_bytes(16)
            if not self.store.set_gateway_pin(salt, derive(pin, salt), first_only=True):
                raise HTTPException(409, "Gateway đã có PIN. Hãy đăng nhập.")
            return self._session()

    def login(self, pin):
        with self.lock:
            now = monotonic()
            if self.retry_at > now:
                delay = ceil(self.retry_at - now)
                raise HTTPException(429, f"Thử lại sau {delay} giây.", headers={"Retry-After": str(delay)})
            stored = self.store.gateway_pin()
            if stored is None:
                raise HTTPException(409, "Hãy đặt PIN Gateway trước.")
            salt, verifier = stored
            if not compare_digest(derive(pin, salt), verifier):
                self.attempts += 1
                if self.attempts >= PIN_MAX_ATTEMPTS:
                    self.retry_at = monotonic() + PIN_LOCKOUT_SECONDS
                    self.attempts = 0
                    try:
                        self.store.record("PIN_LOCKOUT", {"decision": "LOCKED_OUT"})
                    except sqlite3.Error:
                        logger.warning("Could not save the Gateway PIN lockout event")
                raise HTTPException(401, "PIN không đúng.")
            self.attempts = 0
            self.retry_at = 0
            return self._session()

    def change_pin(self, pin):
        with self.lock:
            salt = token_bytes(16)
            self.store.set_gateway_pin(salt, derive(pin, salt))
            self.sessions.clear()
            self.attempts = 0
            self.retry_at = 0

    def sync_pin(self, door, pin):
        result = door.execute(str(uuid4()), "SET_PIN", pin=pin)
        if result["code"] == "PIN_SAVED" and result["command_result"] == "EXECUTED":
            try:
                self.change_pin(pin)
            except (sqlite3.Error, ValueError, OSError):
                result["gateway_pin_updated"] = False
            else:
                result["gateway_pin_updated"] = True
        try:
            self.store.record("PIN_SYNC_" + result["command_result"], result)
        except sqlite3.Error:
            pass
        return result

    def logout(self, token):
        with self.lock:
            self.sessions.pop(token, None)


def issue_session(request, response, token):
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", max_age=SESSION_AGE, path="/")
    response.headers["Cache-Control"] = "no-store"
    return {"ok": True}


@router.get("/status")
def auth_status(request: Request, response: Response):
    browser_request(request)
    response.headers["Cache-Control"] = "no-store"
    return {"setup_required": request.app.state.store.gateway_pin() is None,
            "authenticated": request.app.state.browser_auth.valid(request.cookies.get(COOKIE))}


@router.post("/setup")
def auth_setup(body: PinUpdate, request: Request, response: Response):
    browser_request(request, write=True)
    token = request.app.state.browser_auth.setup(body.pin)
    return issue_session(request, response, token)


@router.post("/login")
def auth_login(body: PinUpdate, request: Request, response: Response):
    browser_request(request, write=True)
    token = request.app.state.browser_auth.login(body.pin)
    return issue_session(request, response, token)


@router.post("/logout")
def auth_logout(request: Request, response: Response):
    browser_request(request, write=True)
    request.app.state.browser_auth.logout(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict",
                           secure=request.url.scheme == "https")
    response.headers["Cache-Control"] = "no-store"
    return {"ok": True}
