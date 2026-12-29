# One writer, two sides, one clock

The CLI binds exactly one IPv4 loopback socket. Uvicorn dispatches one FastAPI application on one event loop. The matching function is synchronous. A condition lock covers checking the request key, assigning an order ID, every maker update, storing the reply and notifying subscribers. Readers take snapshots without yielding. A client timeout can obscure a successful write, so retry the same normalized command and key in the same epoch.

## Matching rule

An order lives in a dictionary indexed by its increasing integer ID while it has remaining quantity. A buy visits asks by ascending tick, then ascending ID. A sell visits bids by descending tick, then ascending ID. Stop at the first incompatible price or zero remaining quantity. Each fill costs the resting maker's ticks and consumes the smaller remainder. Partial makers keep their ID. Sorting on demand costs O(n log n) and keeps cancellation a direct dictionary lookup. The session accepts at most 512 distinct commands, including unsuccessful attempts to cancel closed orders. No key is evicted. Start a fresh session for a fresh book.

## HTTP contract

* GET /book returns epoch, last event sequence, bids, asks, trade count, PID and instrument KITE. GET /trades returns all fills for this session and the sequence observed.
* POST /orders accepts JSON with epoch from /book, key of 1–32 ASCII letters, digits, underscores or hyphens, side buy or sell, integer price 1–1000000 and quantity 1–10000. The reply gives ID, immediate fills, remainder and final sequence.
* POST /cancel takes epoch, key and order_id. Only open remainders cancel. A not_open result is cached with HTTP 409 to prevent a retry from cancelling an order that did not yet exist. Conflicting reuse and stale epochs also produce 409. Exhaustion produces 429. Invalid schemas, MIME types, sizes, lengths and body deadlines produce 422, 415, 413, 400 or 408. Browser-origin mutations return 403. Clients must provide Content-Length no larger than 512 bytes. Keys are shared between both operations.
* GET /events?epoch=E&after=N opens a bounded SSE subscription. Start from a snapshot, pass its sequence, then advance the cursor only on delivered data. IDs are event sequences. Types are accepted, trade, resting and cancelled. A trade gives both order IDs, quantity, maker price and both remainders. Reconnect with the last sequence after the 20-second stream closes. A cursor outside the last 128 events or ahead of the book gets 409. If the client falls behind during streaming, a reset event requests a fresh snapshot. Heartbeat comments are not events.

The stream holds a bounded notification window. A filled order does not become a resting order. There is no durable reconstruction or cross-session retry contract. A new random epoch protects recycled numeric IDs after restart. A local process can submit or cancel any synthetic order. Use only a trusted machine and a single worker. No authentication, risk checks, user accounts or fairness guarantee before lock acquisition.
