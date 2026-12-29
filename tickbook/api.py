"""Single process API with short, bounded SSE subscriptions."""

import asyncio
import json
import os
from time import monotonic
from typing import Annotated

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import ValidationError

from .book import Book, Cancel, Place, Rejected


def create_app(*, lifetime: float = 20, heartbeat: float = 2):
    app = FastAPI(title="Kite matching lab", docs_url=None, redoc_url=None, openapi_url=None)
    book = Book()
    changed = asyncio.Condition()

    @app.exception_handler(Rejected)
    async def rejected(request: Request, exc: Rejected):
        return JSONResponse({"error": exc.reason}, exc.code)

    @app.get("/book")
    async def snapshot():
        return book.snapshot() | {"pid": os.getpid()}

    @app.get("/trades")
    async def trades():
        return dict(epoch=book.epoch, trades=book.trades, sequence=book.sequence)

    @app.post("/orders")
    @app.post("/cancel")
    async def mutate(request: Request):
        if "origin" in request.headers:
            raise Rejected("non-browser clients only", 403)
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            raise Rejected("JSON only", 415)
        length = request.headers.get("content-length", "")
        if not length.isascii() or not length.isdigit() or len(length) > 4 or int(length) > 512:
            raise Rejected("expected bounded length", 413)
        body = bytearray()
        try:
            async with asyncio.timeout(3):
                async for chunk in request.stream():
                    if len(body) + len(chunk) > int(length):
                        raise Rejected("length exceeded", 413)
                    body.extend(chunk)
        except TimeoutError as exc:
            raise Rejected("body deadline", 408) from exc
        if len(body) != int(length):
            raise Rejected("length mismatch", 400)
        model = Place if request.url.path == "/orders" else Cancel
        try:
            cmd = model.model_validate_json(body)
        except ValidationError as exc:
            raise Rejected("invalid command", 422) from exc
        async with changed:
            before = book.sequence
            reply = book.execute(cmd)
            if before != book.sequence:
                changed.notify_all()
            return JSONResponse(reply, 409 if reply["outcome"] == "not_open" else 200)

    @app.get("/events")
    async def feed(epoch: str, after: Annotated[int, Query(ge=0)]):
        if epoch != book.epoch:
            raise Rejected("different session")
        book.since(after)

        async def stream():
            cursor = after
            deadline = monotonic() + lifetime
            yield ": connected\n\n"
            while (left := deadline - monotonic()) > 0:
                try:
                    async with changed:
                        if cursor == book.sequence:
                            try:
                                await asyncio.wait_for(changed.wait(), min(heartbeat, left))
                            except TimeoutError:
                                pass
                        events = book.since(cursor)
                except Rejected:
                    yield 'event: reset\ndata: {"refresh":true}\n\n'
                    return
                if not events:
                    yield ": heartbeat\n\n"
                for row in events:
                    cursor = row["sequence"]
                    yield f"id: {cursor}\nevent: {row['event']}\ndata: {json.dumps(row)}\n\n"

        return StreamingResponse(
            stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
        )

    return app
