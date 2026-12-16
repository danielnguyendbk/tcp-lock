import asyncio
from contextlib import asynccontextmanager
from os import environ

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.access import DEFAULT_DOOR
from app.api.access import router as access_router
from app.api.ai import router as ai_router
from app.api.auth import Db
from app.api.auth import router as auth_router
from app.api.device import router as device_router
from app.api.policy import router as policy_router
from app.api.realtime import Changes
from app.api.realtime import router as realtime_router
from app.mqtt.bridge import Bridge, Settings
from app.mqtt.worker import watch_bridge
from app.services.ai_manager import AIManager
from app.services.policy_worker import watch_policy


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop = asyncio.Event()
    tasks = []
    bridge = None
    if environ.get("TCP_LOCK_MQTT_ENABLED") == "1":
        bridge = Bridge(Settings.load(), app.state.changes, ai_manager=app.state.ai)
        bridge.start()
        tasks.append(asyncio.create_task(watch_bridge(bridge, stop)))
    app.state.bridge = bridge
    app.state.ai.startup(DEFAULT_DOOR)
    if bridge or environ.get("APP_ENV") != "test":
        tasks.append(asyncio.create_task(watch_policy(stop, app.state.changes)))
    try:
        yield
    finally:
        stop.set()
        app.state.ai.stop()
        if bridge:
            await asyncio.to_thread(bridge.stop)
        await asyncio.gather(*tasks)


def create_app() -> FastAPI:
    app = FastAPI(
        title="TCP Lock",
        version="0.4.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    app.state.changes = Changes()
    app.state.bridge = None
    app.state.ai = AIManager(app.state.changes)

    @app.middleware("http")
    async def api_headers(request: Request, call_next):
        if request.url.path.startswith("/api"):
            mutation = request.method in {"POST", "PUT", "PATCH", "DELETE"}
            if mutation and request.headers.get("X-TCP-Lock-Request") != "web":
                response = JSONResponse({"detail": "Yêu cầu thay đổi không hợp lệ."}, status_code=403)
            else:
                response = await call_next(request)
                if mutation and 200 <= response.status_code < 300:
                    app.state.changes()
            response.headers["Cache-Control"] = "no-store"
            return response
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _error: RequestValidationError):
        return JSONResponse({"detail": "Dữ liệu gửi lên không hợp lệ."}, status_code=422)

    @app.get("/api/health")
    def health(db: Db):
        db.execute(text("SELECT 1"))
        return {"status": "ok"}

    app.include_router(auth_router, prefix="/api")
    app.include_router(access_router, prefix="/api")
    app.include_router(policy_router, prefix="/api")
    app.include_router(device_router, prefix="/api")
    app.include_router(realtime_router, prefix="/api")
    app.include_router(ai_router, prefix="/api")
    return app


app = create_app()
