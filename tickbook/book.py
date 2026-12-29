"""The book is synchronous. Its owner serializes each complete command."""

from collections import deque
from dataclasses import asdict, dataclass
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

MAX_COMMANDS = 512
INSTRUMENT = "KITE"
Identifier = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,32}$")]
Side = Literal["buy", "sell"]


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    epoch: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
    key: Identifier


class Place(Command):
    side: Side
    price: Annotated[int, Field(ge=1, le=1_000_000)]
    quantity: Annotated[int, Field(ge=1, le=10_000)]


class Cancel(Command):
    order_id: Annotated[int, Field(ge=1, le=MAX_COMMANDS)]


@dataclass
class Order:
    order_id: int
    side: Side
    price: int
    remaining: int

    def priority(self):
        return (-self.price if self.side == "buy" else self.price, self.order_id)


class Rejected(Exception):
    def __init__(self, reason: str, code: int = 409):
        self.reason = reason
        self.code = code
        super().__init__(reason)


class Book:
    def __init__(self):
        self.epoch = uuid4().hex
        self.active: dict[int, Order] = {}
        self.trades = []
        self.sequence = self.last_id = 0
        self.feed = deque(maxlen=128)
        self.replies: dict[str, tuple[Place | Cancel, dict]] = {}

    def snapshot(self):
        orders = sorted(self.active.values(), key=Order.priority)
        return dict(
            instrument=INSTRUMENT,
            epoch=self.epoch,
            sequence=self.sequence,
            bids=[asdict(o) for o in orders if o.side == "buy"],
            asks=[asdict(o) for o in orders if o.side == "sell"],
            trade_count=len(self.trades),
        )

    def _emit(self, event: str, **data):
        self.sequence += 1
        record = dict(sequence=self.sequence, epoch=self.epoch, event=event, **data)
        self.feed.append(record)
        return record

    def _place(self, command: Place):
        self.last_id += 1
        incoming = Order(self.last_id, command.side, command.price, command.quantity)
        self._emit("accepted", **asdict(incoming))
        fills = []
        opposite = sorted(
            (o for o in self.active.values() if o.side != incoming.side), key=Order.priority
        )
        for maker in opposite:
            crosses = (
                incoming.price >= maker.price
                if incoming.side == "buy"
                else incoming.price <= maker.price
            )
            if not crosses or not incoming.remaining:
                break
            quantity = min(incoming.remaining, maker.remaining)
            maker.remaining -= quantity
            incoming.remaining -= quantity
            trade = self._emit(
                "trade",
                maker=maker.order_id,
                taker=incoming.order_id,
                price=maker.price,
                quantity=quantity,
                maker_remaining=maker.remaining,
                taker_remaining=incoming.remaining,
            )
            fills.append(trade)
            self.trades.append(trade)
            if not maker.remaining:
                del self.active[maker.order_id]
        if incoming.remaining:
            self.active[incoming.order_id] = incoming
            self._emit("resting", **asdict(incoming))
        return dict(order_id=incoming.order_id, remaining=incoming.remaining, trades=fills)

    def execute(self, command: Place | Cancel):
        if command.epoch != self.epoch:
            raise Rejected("different session")
        if command.key in self.replies:
            original, reply = self.replies[command.key]
            if command != original:
                raise Rejected("key conflict")
            return reply
        if len(self.replies) >= MAX_COMMANDS:
            raise Rejected("session full", 429)
        if isinstance(command, Cancel):
            order = self.active.pop(command.order_id, None)
            # Bind even a failed cancellation so retry cannot cancel a later order.
            if order is None:
                reply = dict(outcome="not_open", order_id=command.order_id)
            else:
                self._emit("cancelled", **asdict(order))
                reply = dict(
                    order_id=order.order_id, cancelled=order.remaining, outcome="cancelled"
                )
        else:
            reply = self._place(command) | {"outcome": "accepted"}
        reply.update(sequence=self.sequence, epoch=self.epoch)
        self.replies[command.key] = (command, reply)
        return reply

    def since(self, cursor: int):
        if cursor > self.sequence or (self.feed and cursor < self.feed[0]["sequence"] - 1):
            raise Rejected("refresh snapshot")
        return [event for event in self.feed if event["sequence"] > cursor]
