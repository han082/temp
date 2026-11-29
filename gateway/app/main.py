"""Application assembly; routes live in app.api."""
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.exceptions import RequestValidationError

from .api.routes import router
from .access import Access
from .auth import BrowserAuth, COOKIE, router as auth_router
from .coreiot.service import CoreIOT
from .face.service import FaceService
from .config import Settings
from .db.store import EventStore
from .door.serial_client import SerialDoor

WEB_PATH = Path(__file__).parent / "web"


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False, encoding="utf-8-sig")
        state = app.state
        state.settings = settings or Settings.from_env()
        state.store = EventStore(state.settings.db_path)
        state.door = SerialDoor(state.settings.serial_port, state.store)
        state.browser_auth = BrowserAuth(state.store)
        state.access = Access(state.door, state.store)
        state.face = FaceService(state.settings, state.access)
        state.cloud = CoreIOT(state.settings, state.access)
        try:
            state.door.start()
            state.cloud.start()
            yield
        finally:
            state.cloud.close()
            state.face.close()
            state.door.stop()

    app = FastAPI(title="Smart Door Gateway", version="0.1.0", lifespan=lifespan)
    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        if request.url.path in {"/api/settings/access-pin", "/api/auth/setup", "/api/auth/login"}:
            return JSONResponse({"detail":"PIN ph\u1ea3i g\u1ed3m 8 \u0111\u1ebfn 32 ch\u1eef s\u1ed1"}, status_code=422)
        return JSONResponse({"detail": [{k: e[k] for k in ("loc","msg","type") if k in e}
                                        for e in exc.errors()]}, status_code=422)

    app.include_router(router)
    app.include_router(auth_router)
    @app.get("/static/{asset}", include_in_schema=False)
    def static_asset(asset: str):
        if asset not in {"style.css", "app.js", "login.js"}:
            raise HTTPException(404)
        return FileResponse(WEB_PATH / asset, headers={"Cache-Control": "no-cache"})

    @app.get("/", include_in_schema=False)
    def index(request: Request):
        if not request.app.state.browser_auth.valid(request.cookies.get(COOKIE)):
            return RedirectResponse("/login", status_code=303, headers={"Cache-Control":"no-store"})
        return FileResponse(WEB_PATH / "index.html", headers={"Cache-Control":"no-store"})

    @app.get("/login", include_in_schema=False)
    def login(request: Request):
        if request.app.state.browser_auth.valid(request.cookies.get(COOKIE)):
            return RedirectResponse("/", status_code=303, headers={"Cache-Control":"no-store"})
        return FileResponse(WEB_PATH / "login.html", headers={"Cache-Control":"no-store"})

    return app


app = create_app()
