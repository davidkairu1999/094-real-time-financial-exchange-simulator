# Trace a four-unit sweep

1. Read README.md and run the demo. A bid promises a maximum tick price and an ask sets a minimum. The maker waited first. A taker crosses that limit.
2. In tickbook/book.py, follow priority, _place and execute. Predict the makers for offers of 5 at 104, 2 at 103 and 3 at 103 when a buy of 4 at 104 arrives. Compare your hand trace with the fills in the demo receipt.
3. In tickbook/api.py, trace the condition lock through mutation and SSE delivery. Explain why two notifications may arrive before a subscriber wakes. Which field tells it what to read?
4. Read tickbook/exercise.py and tests/test_api.py. Set a breakpoint at the epoch check and try a cancellation with a prior session ID. Then change just the quantity on a retry. Explain both conflicts before checking the tests.

## Debugging and interview practice

If a fill disappears, compare its maker and taker quantities against the two remainders. Inspect the first differing sequence before blaming transport. Reproduce a 409 by reconnecting ahead of the book and recover from a new snapshot.

* Why could reassigning an ID after a partial fill violate fairness?
* Which invariant breaks if cancellation observes a partially applied match?
* How does an unacknowledged response differ from a rejected command?
* Why would adding a second web worker produce incompatible snapshots?

**Reserved independent challenge:** Add immutable event-log replay and independently verified order-book reconstruction.

Documentation review, personal walkthrough and independent practice are pending. The bounded live feed deliberately omits durable replay.
