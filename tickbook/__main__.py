import argparse
import socket

import uvicorn

from .api import create_app


def main():
    parser = argparse.ArgumentParser(description="Serve the synthetic KITE book on IPv4 loopback.")
    parser.add_argument("--port", type=int, default=8094)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port outside 0..65535")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", args.port))
        listener.listen(32)
        config = uvicorn.Config(
            create_app(),
            log_level="error",
            access_log=False,
            limit_concurrency=48,
            timeout_keep_alive=3,
            timeout_graceful_shutdown=2,
            proxy_headers=False,
            ws="none",
        )
        print(listener.getsockname()[1], flush=True)
        uvicorn.Server(config).run(sockets=[listener])


if __name__ == "__main__":
    main()
