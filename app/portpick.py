"""Pick the first free loopback port starting from a given number.

Used by start.bat so the tool never fails to bind because 8722 is taken.
Run:  python -m app.portpick 8722   -> prints a free port.
"""
from __future__ import annotations

import socket
import sys


def pick(start: int = 8722) -> int:
    port = start
    while port < 65535:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(("127.0.0.1", port))
            sock.close()
            return port
        except OSError:
            port += 1
    raise SystemExit("no free port found in range")


if __name__ == "__main__":
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 8722
    print(pick(start))
