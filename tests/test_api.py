import asyncio

import httpx
import pytest

from tickbook.api import create_app
from tickbook.exercise import exercise


@pytest.fixture
def client():
    transport = httpx.ASGITransport(app=create_app(lifetime=0.04, heartbeat=0.01))
    with asyncio.Runner() as runner:
        http = httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1")

        class Local:
            def get(self, *args, **kwargs):
                return runner.run(http.get(*args, **kwargs))

            def post(self, *args, **kwargs):
                return runner.run(http.post(*args, **kwargs))

        try:
            yield Local()
        finally:
            runner.run(http.aclose())


def test_real_loopback_reconnect_race_and_restart():
    evidence = exercise()
    assert evidence["status"] == "PASS" and all(evidence["cleanup"].values())
    assert len(evidence["evidence"]["observed_trades"]) == 7


def test_epoch_conflicts_and_polling(client):
    epoch = client.get("/book").json()["epoch"]
    body = dict(epoch=epoch, key="pair", side="sell", price=8, quantity=2)
    assert client.post("/orders", json=body).status_code == 200
    assert client.get("/events", params={"epoch": epoch, "after": 3}).status_code == 409
    assert client.get("/events", params={"epoch": "bad", "after": 0}).status_code == 409
    assert client.get("/events", params={"epoch": epoch, "after": -1}).status_code == 422
    text = client.get("/events", params={"epoch": epoch, "after": 1}).text
    assert "id: 2" in text and "heartbeat" in text and "id: 1" not in text
    assert client.post("/cancel", json=dict(epoch=epoch, key="n", order_id=3)).status_code == 409
    assert client.get("/book").json()["sequence"] == 2


@pytest.mark.parametrize(
    "headers,content,status",
    [
        ({}, "{}", 415),
        ({"content-type": "application/json"}, "{", 422),
        ({"content-type": "application/json"}, "z" * 513, 413),
        ({"origin": "https://example.invalid"}, "{}", 403),
        ({"content-type": "application/json", "content-length": "1"}, "{}", 413),
        ({"content-type": "application/json", "content-length": "4"}, "{}", 400),
        ({"content-type": "application/json", "content-length": "bad"}, "{}", 413),
    ],
)
def test_invalid_body_does_not_mutate(client, headers, content, status):
    assert client.post("/orders", content=content, headers=headers).status_code == status
    assert client.get("/book").json()["sequence"] == 0


def test_competing_retries_get_one_receipt_and_ambiguous_key_cannot_mutate():
    async def run():
        transport = httpx.ASGITransport(app=create_app())
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as http:
            epoch = (await http.get("/book")).json()["epoch"]

            def send(price):
                return http.post(
                    "/orders",
                    json=dict(epoch=epoch, key="repeat", price=price, quantity=2, side="buy"),
                )

            responses = await asyncio.gather(*(send(value) for value in [3, 3, 3, 4, 4, 4]))
            assert sorted(r.status_code for r in responses) == [200] * 3 + [409] * 3
            assert len({r.content for r in responses if r.status_code == 200}) == 1
            snap = (await http.get("/book")).json()
            assert len(snap["bids"]) == 1 and snap["sequence"] == 2

    asyncio.run(run())


def test_cancel_and_trade_race_only_one_can_take_resting_quantity():
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app()), base_url="http://127.0.0.1"
        ) as http:
            epoch = (await http.get("/book")).json()["epoch"]
            order = dict(epoch=epoch, key="a", price=12, side="buy", quantity=1)
            await http.post("/orders", json=order)
            fill, cancel = await asyncio.gather(
                http.post("/orders", json=order | dict(key="b", side="sell")),
                http.post("/cancel", json=dict(epoch=epoch, key="c", order_id=1)),
            )
            assert len(fill.json()["trades"]) + cancel.json().get("cancelled", 0) == 1
            assert not (await http.get("/book")).json()["bids"]

    asyncio.run(run())
