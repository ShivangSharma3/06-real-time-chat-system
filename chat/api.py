import asyncio
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .events import Events
from .store import Store


def create_app(database_url=None, redis_url=None):
    events = Events(os.getenv("REDIS_URL") if redis_url is None else redis_url)

    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(database_url or os.getenv("DATABASE_URL", "sqlite:///chat.db"))
        task = asyncio.create_task(events.listen()) if events.redis else None
        try:
            yield
        finally:
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
                await events.redis.aclose()
            app.state.store.engine.dispose()

    app = FastAPI(title="Threadline Chat", lifespan=lifespan)
    app.mount("/ui", StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend",
                                html=True), name="ui")

    @app.get("/", include_in_schema=False)
    def home():
        return RedirectResponse("/ui/")

    @app.get("/health")
    def health():
        return {"status": "healthy", "connections": len(events.listeners)}

    @app.websocket("/ws")
    async def chat(ws: WebSocket):
        await ws.accept()
        store = app.state.store
        sid = uuid4().hex
        wake = asyncio.Event()
        name = None
        incoming = None
        try:
            login = await asyncio.wait_for(ws.receive_json(), 15)
            if not isinstance(login, dict) or login.get("type") not in ("register", "login"):
                raise ValueError("Sign in first.")
            name = await run_in_threadpool(store.connect, sid, login.get("name"),
                                           login.get("password"), login["type"] == "register")
            await ws.send_json({"type": "welcome", "name": name})
            events.listeners.add(wake)
            await events.notify()
            selected, size, previous = None, 50, None
            incoming = asyncio.create_task(ws.receive_json())
            while True:
                wake.clear()
                state = await run_in_threadpool(store.snapshot, name, selected, size)
                if state != previous:
                    await ws.send_json(state)
                    previous = state
                signal = asyncio.create_task(wake.wait())
                try:
                    await asyncio.wait([incoming, signal], timeout=2, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    signal.cancel()
                if not incoming.done():
                    continue
                event = incoming.result()
                incoming = asyncio.create_task(ws.receive_json())
                try:
                    if not isinstance(event, dict):
                        raise ValueError("Expected an object.")
                    kind = event.get("type")
                    if kind == "create":
                        selected = await run_in_threadpool(store.create, name, event.get("people"),
                                                           event.get("title", ""))
                        size = 50
                    elif kind == "open":
                        if event.get("room") not in [r["id"] for r in state["rooms"]]:
                            raise ValueError("Chat unavailable.")
                        selected, size = event["room"], 50
                    elif kind == "more":
                        size += 50
                    else:
                        await run_in_threadpool(store.action, sid, name, event)
                        if kind == "send":
                            await ws.send_json({"type": "ack", "nonce": event["nonce"]})
                    if kind not in ("open", "more", "ping"):
                        await events.notify()
                except ValueError as exc:
                    await ws.send_json({"type": "error", "message": str(exc)})
        except (ValueError, TimeoutError) as exc:
            await ws.send_json({"type": "error", "message": str(exc) or "Login timed out"})
            await ws.close(code=1008)
        except WebSocketDisconnect:
            pass
        finally:
            if incoming:
                incoming.cancel()
                with suppress(asyncio.CancelledError, WebSocketDisconnect, ValueError):
                    await incoming
            events.listeners.discard(wake)
            if name:
                await run_in_threadpool(store.disconnect, sid)
                await events.notify()

    return app
