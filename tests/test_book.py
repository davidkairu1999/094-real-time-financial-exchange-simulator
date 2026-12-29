import random
from time import monotonic

import pytest
from pydantic import ValidationError

from tickbook.book import MAX_COMMANDS, Book, Cancel, Place, Rejected


@pytest.fixture
def book():
    return Book()


def place(book, key, side="buy", price=50, quantity=2):
    return Place(epoch=book.epoch, key=str(key), side=side, price=price, quantity=quantity)


@pytest.mark.parametrize(
    "field,value",
    [
        ("quantity", True),
        ("quantity", 0),
        ("quantity", -1),
        ("quantity", "2"),
        ("quantity", 10001),
        ("price", 0),
        ("price", 1.5),
        ("price", 1000001),
        ("price", True),
        ("side", "short"),
        ("key", "a/b"),
        ("key", ""),
        ("key", "x" * 33),
        ("epoch", "old"),
        ("tenant", "extra"),
        ("instrument", "OTHER"),
    ],
)
def test_closed_schema(book, field, value):
    with pytest.raises(ValidationError):
        Place(**(place(book, 1).model_dump() | {field: value}))


@pytest.mark.parametrize(
    "side,prices,limit", [("sell", [101, 103, 103, 102], 102), ("buy", [103, 101, 101, 102], 102)]
)
def test_best_then_oldest_at_resting_price(book, side, prices, limit):
    for i, price in enumerate(prices):
        book.execute(place(book, i, "buy" if side == "sell" else "sell", price))
    result = book.execute(place(book, "sweep", side, limit, 5))
    assert [(t["maker"], t["quantity"], t["price"]) for t in result["trades"]] == [
        (2, 2, prices[1]),
        (3, 2, prices[2]),
        (4, 1, prices[3]),
    ]
    assert book.active[4].remaining == 1
    assert book.active[1].remaining == 2
    assert not result["remaining"]


def test_cancel_precedes_order_and_cannot_later_take_effect(book):
    cancel = Cancel(epoch=book.epoch, key="x", order_id=1)
    assert book.execute(cancel)["outcome"] == "not_open"
    book.execute(place(book, 1))
    assert book.execute(cancel)["outcome"] == "not_open" and 1 in book.active
    with pytest.raises(Rejected, match="conflict"):
        book.execute(place(book, "x"))
    assert book.execute(cancel.model_copy(update={"key": "new"}))["cancelled"] == 2
    assert not book.active


def test_partial_keeps_time_priority_and_retries_never_refill(book):
    for i in [1, 2]:
        book.execute(place(book, i))
    first = place(book, 3, "sell", 49, 1)
    receipt = book.execute(first)
    next_fill = book.execute(place(book, 4, "sell", 48, 2))
    assert [t["maker"] for t in next_fill["trades"]] == [1, 2]
    before = book.snapshot()
    assert book.execute(first) == receipt
    with pytest.raises(Rejected):
        book.execute(place(book, 3, "sell", 49, 2))
    assert book.snapshot() == before and book.active[2].remaining == 1


def test_bounded_session_cursor_gap_and_retries(book):
    for n in range(MAX_COMMANDS):
        book.execute(place(book, n))
    assert len(book.feed) == 128 and len(book.since(book.sequence - 128)) == 128
    for bad in (0, book.sequence + 1):
        with pytest.raises(Rejected, match="snapshot"):
            book.since(bad)
    with pytest.raises(Rejected, match="full"):
        book.execute(place(book, "new"))
    assert book.execute(place(book, 0))["order_id"] == 1


def test_bounded_workload_conserves_every_order(book):
    start = monotonic()
    rng = random.Random(94)
    submitted = {}
    for i in range(400):
        cmd = place(
            book, i, rng.choice(["buy", "sell"]), rng.randrange(1, 11), rng.randrange(1, 10)
        )
        row = book.execute(cmd)
        submitted[row["order_id"]] = cmd.quantity
        for fill in row["trades"]:
            for party in ["maker", "taker"]:
                submitted[fill[party]] -= fill["quantity"]
        snap = book.snapshot()
        if snap["bids"] and snap["asks"]:
            assert snap["bids"][0]["price"] < snap["asks"][0]["price"]
        assert {k: v for k, v in submitted.items() if v} == {
            k: o.remaining for k, o in book.active.items()
        }
    assert monotonic() - start < 10
