"""Real server and streaming client exercise, shared by pytest and installed demo."""

import json
import os
import platform
import selectors
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Barrier
from time import monotonic

import httpx


@contextmanager
def serve(cleanup, label):
    # Source checkout during CI pytest, isolated interpreter for the installed demo.
    flags = ["-I"] if sys.flags.isolated else []
    with subprocess.Popen(
        [sys.executable, *flags, "-m", "tickbook", "--port", "0"],
        stdout=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
        text=True,
    ) as process:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                if not selector.select(12):
                    raise TimeoutError("startup deadline")
                port = int(process.stdout.readline().strip())
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=5
            ) as client:
                book = client.get("/book").raise_for_status().json()
                assert book["pid"] == process.pid and book["sequence"] == 0
                yield client, book
        finally:
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
            cleanup[label] = process.poll() is not None


def exercise():
    start = monotonic()
    checks = {}
    cleanup = {}

    def require(name, condition):
        if not condition:
            raise RuntimeError(name)
        checks[name] = True

    with serve(cleanup, "first_server_reaped") as (client, initial):
        epoch = initial["epoch"]

        def submit(key, side, price, quantity):
            return (
                client.post(
                    "/orders",
                    json=dict(key=key, epoch=epoch, side=side, price=price, quantity=quantity),
                )
                .raise_for_status()
                .json()
            )

        with client.stream("GET", "/events", params=dict(after=0, epoch=epoch)) as response:
            response.raise_for_status()
            lines = response.iter_lines()
            require("live_subscription_before_mutations", next(lines) == ": connected")
            t0 = monotonic()
            a = submit("first", "sell", 104, 5)
            b = submit("second", "sell", 103, 2)
            c = submit("third", "sell", 103, 3)
            d = submit("bid", "buy", 102, 4)
            require("noncrossing", not d["trades"])
            fill = submit("sweep", "buy", 104, 4)
            require(
                "price_time_partial",
                [(t["maker"], t["price"], t["quantity"]) for t in fill["trades"]]
                == [(b["order_id"], 103, 2), (c["order_id"], 103, 2)],
            )
            require("retry_returns_original", fill == submit("sweep", "buy", 104, 4))
            cancel = dict(epoch=epoch, key="withdraw", order_id=c["order_id"])
            receipt = client.post("/cancel", json=cancel).raise_for_status().json()
            require(
                "cancel_remainder",
                receipt["cancelled"] == 1 and receipt == client.post("/cancel", json=cancel).json(),
            )
            events = []
            for line in lines:
                if line.startswith("data: "):
                    events.append(json.loads(line[6:]))
                    if len(events) == receipt["sequence"]:
                        break
            elapsed = monotonic() - t0
            require(
                "sse_sequences_and_trade_bodies",
                [v["sequence"] for v in events] == list(range(1, receipt["sequence"] + 1))
                and [v for v in events if v["event"] == "trade"] == fill["trades"]
                and events[-1]["event"] == "cancelled",
            )
        barrier = Barrier(6, timeout=5)

        def concurrent(i):
            barrier.wait()
            return submit("rush" + str(i), "buy", 104, 1)

        with ThreadPoolExecutor(max_workers=6) as pool:
            burst = list(pool.map(concurrent, range(6)))
        final = client.get("/book").raise_for_status().json()
        tape = client.get("/trades").raise_for_status().json()
        require(
            "concurrent_quantity_conserved",
            sum(x["remaining"] for x in burst) == 1
            and len({x["order_id"] for x in burst}) == 6
            and not final["asks"]
            and [o["remaining"] for o in final["bids"]] == [1, 4]
            and sum(t["quantity"] for t in tape["trades"] if t["maker"] == a["order_id"]) == 5,
        )
        with client.stream(
            "GET", "/events", params=dict(epoch=epoch, after=receipt["sequence"])
        ) as r:
            r.raise_for_status()
            first = next(
                json.loads(line[6:]) for line in r.iter_lines() if line.startswith("data: ")
            )
            require("cursor_continuation", first["sequence"] == receipt["sequence"] + 1)
        require(
            "conflicting_command_rejected",
            client.post("/cancel", json=cancel | {"key": "sweep"}).status_code == 409,
        )
    with serve(cleanup, "second_server_reaped") as (other, new):
        require(
            "restart_rejects_previous_session",
            new["epoch"] != epoch
            and other.post("/cancel", json=cancel).status_code == 409
            and other.get("/book").json()["sequence"] == 0,
        )
    require("children_exited", all(cleanup.values()))
    return dict(
        status="PASS",
        python=platform.python_version(),
        platform=platform.platform(),
        runtime_kind="Two sequential IPv4 loopback server processes and a live HTTP/SSE client",
        observed_seconds=round(monotonic() - start, 6),
        checks=checks,
        cleanup=cleanup,
        evidence=dict(
            client_pid=os.getpid(),
            server_pids=[initial["pid"], new["pid"]],
            streamed_events=len(events),
            subscription_workload_seconds=elapsed,
            fills=fill["trades"],
            concurrent_clients=len(burst),
            final_book=final,
            observed_trades=tape["trades"],
        ),
    )
