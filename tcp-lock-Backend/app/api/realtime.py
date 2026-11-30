import asyncio
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, WebSocket
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.api.auth import COOKIE, current_admin
from app.core.database import engine

router = APIRouter()


class Changes:
    def __init__(self):
        self._revision = 0
        self._lock = Lock()

    def __call__(self):
        with self._lock:
            self._revision += 1

    def revision(self):
        with self._lock:
            return self._revision


def signed_in(token: str | None) -> bool:
    with Session(engine()) as db:
        try:
            current_admin(db, token)
        except HTTPException:
            return False
        return True


@router.websocket("/ws")
async def realtime(websocket: WebSocket):
    origin = urlsplit(websocket.headers.get("origin", ""))
    token = websocket.cookies.get(COOKIE)
    if (
        origin.scheme not in {"http", "https"}
        or origin.netloc != websocket.headers.get("host")
        or not await asyncio.to_thread(signed_in, token)
    ):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    last_revision, last_check = -1, monotonic()
    try:
        while True:
            current = websocket.app.state.changes.revision()
            now = monotonic()
            if current != last_revision or now - last_check >= 10:
                if not await asyncio.to_thread(signed_in, token):
                    await websocket.close(code=1008)
                    return
                event = "invalidate" if last_revision != current else "keepalive"
                await websocket.send_json({"type": event})
                last_revision, last_check = current, now
            try:
                if (await asyncio.wait_for(websocket.receive(), timeout=0.4))[
                    "type"
                ] == "websocket.disconnect":
                    return
            except TimeoutError:
                pass
    except (WebSocketDisconnect, RuntimeError):
        return
