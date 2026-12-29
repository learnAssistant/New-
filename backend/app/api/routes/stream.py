"""Authenticated local WebSocket delivering cumulative job snapshots."""

import asyncio
import json
from secrets import compare_digest

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.models.jobs import Job
from app.repositories.jobs import TERMINAL, job_view

router = APIRouter()


def snapshot(factory, id):
    with factory() as db:
        job = db.get(Job, id)
        return job_view(job) if job else None


@router.websocket("/stream")
async def stream(socket: WebSocket):
    config = socket.app.state.config
    if socket.headers.get("origin") not in {
        config.frontend_origin,
        f"http://127.0.0.1:{config.port}",
        f"http://localhost:{config.port}",
    }:
        await socket.close(code=1008)
        return
    # Limit authenticated + unauthenticated local sockets before accepting.
    if socket.app.state.stream_count >= 16:
        await socket.close(code=1013)
        return
    socket.app.state.stream_count += 1
    try:
        await socket.accept()
        raw = await asyncio.wait_for(socket.receive_text(), 5)
        if len(raw) > 4096:
            await socket.close(code=1009)
            return
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            await socket.close(code=1008)
            return
        token, id = payload.get("token"), payload.get("job_id")
        if (
            not isinstance(token, str)
            or not compare_digest(token.encode(), config.api_token.get_secret_value().encode())
            or type(id) is not int
            or id < 1
            or id > 9223372036854775807
        ):
            await socket.close(code=1008)
            return
        previous = None
        while True:
            current = await asyncio.to_thread(snapshot, socket.app.state.session_factory, id)
            if current is None:
                await socket.close(code=1008)
                return
            if current != previous:
                await socket.send_json(current)
                previous = current
            if current["state"] in TERMINAL:
                await socket.close(code=1000)
                return
            # Detect disconnect/extra frames promptly instead of keeping an idle subscription.
            try:
                await asyncio.wait_for(socket.receive_text(), 0.15)
                await socket.close(code=1008)
                return
            except TimeoutError:
                pass
    except (WebSocketDisconnect, RuntimeError, OSError):
        pass
    except (TimeoutError, ValueError, TypeError, KeyError, RecursionError):
        await socket.close(code=1008)
    finally:
        socket.app.state.stream_count -= 1
