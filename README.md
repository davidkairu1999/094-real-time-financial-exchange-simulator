# Tickbook · Project 094

An order for four KITE units can fill against two earlier offers. Tickbook lets you see who traded first, which price applied and what remains in the queue. It matches one fictional instrument in memory using integer ticks and quantities. There are no accounts, balances, brokers, live prices, payments or real assets.

## Run locally

Use Python 3.12 on macOS or Linux in a fresh checkout.

```sh
mkdir -p .scratch/build-temp evidence
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements-dev.txt
.venv/bin/python -m pip install --no-build-isolation --no-deps -e .
.venv/bin/python -I scripts/demo.py
.venv/bin/tickbook --port 8094
```

The demo starts and stops its own servers. The final command starts a separate interactive session on IPv4 loopback. From another terminal in the same checkout, capture its current epoch and listen for 20 seconds.

```sh
url=http://127.0.0.1:8094
epoch=$(curl -fsS "$url/book" | .venv/bin/python -c 'import json,sys;print(json.load(sys.stdin)["epoch"])')
curl -NsS "$url/events?epoch=$epoch&after=0" &
feed=$!
curl -fsS "$url/orders" --json "{\"epoch\":\"$epoch\",\"side\":\"sell\",\"price\":104,\"quantity\":5,\"key\":\"offer\"}"
curl -fsS "$url/orders" --json "{\"epoch\":\"$epoch\",\"side\":\"buy\",\"price\":106,\"quantity\":3,\"key\":\"take\"}"
curl -fsS "$url/book"
curl -fsS "$url/trades"
curl -fsS "$url/cancel" --json "{\"epoch\":\"$epoch\",\"order_id\":1,\"key\":\"withdraw\"}"
wait "$feed"
```

Expect a trade at 104 and two units left before cancellation. Use curl 7.82 or newer. Stop the foreground server with Ctrl+C. Its book disappears on shutdown. Rerunning the demo uses fresh ephemeral ports. To remove only the generated demo receipt, run `rm -f evidence/runtime.json` in this checkout. Keep it until you have inspected the measurements.

[Protocol and design](docs/architecture.md) · [Verification](docs/verification.md) · [Study guide](docs/learning-guide.md) · [Report](docs/project-report.md)
