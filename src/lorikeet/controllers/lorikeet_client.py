#!/usr/bin/env python3
"""Client for the Lorikeet service.

Protocol: newline-delimited JSON over a Unix domain socket. Each request is one
line, e.g. {"cmd": "speak", "text": "hi"}; each response is one line with
"ok": true plus the result, or "ok": false and "error".

Standard library only, so the hook, menu bar app and CLI can all use it.
Also usable from the shell:
    lorikeet_client.py <cmd> [JSON args]     e.g. settings_set '{"muted": true}'
    lorikeet_client.py say <text...>
    lorikeet_client.py status
"""

import json
import os
import socket
import sys
from pathlib import Path

SOCKET_PATH = os.environ.get("LORIKEET_SOCK") or str(
    Path.home() / ".lorikeet" / "lorikeet.sock"
)


class ServiceError(Exception):
    """The service answered, but with an error."""


def call(cmd, timeout=2.0, **args):
    """Send one command and return the response dict. Raises OSError if the
    service is not reachable and ServiceError if it rejected the request."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        s.connect(SOCKET_PATH)
        s.sendall(json.dumps({"cmd": cmd, **args}).encode() + b"\n")
        line = s.makefile("rb").readline()
    if not line:
        raise ServiceError("no response from service")
    resp = json.loads(line)
    if not resp.get("ok"):
        raise ServiceError(resp.get("error", "unknown error"))
    return resp


def _status():
    s = call("settings_get")
    q = call("queue")
    print("running")
    print({k: s[k] for k in ("voice", "speed", "mode", "muted")})
    print({k: q[k] for k in ("pending_chunks", "ready_audio", "max_ready")})


def main(argv):
    if not argv:
        print(__doc__.strip(), file=sys.stderr)
        return 1
    cmd, rest = argv[0], argv[1:]
    try:
        if cmd == "status":
            _status()
            return 0
        if cmd == "say":
            resp = call("speak", text=" ".join(rest), source="cli")
        else:
            args = json.loads(rest[0]) if rest else {}
            resp = call(cmd, **args)
    except json.JSONDecodeError as e:
        print(f"invalid JSON: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(
            f"service not reachable at {SOCKET_PATH} ({e.__class__.__name__}); "
            "the model may still be loading, see: lorikeet logs",
            file=sys.stderr,
        )
        return 2
    except ServiceError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    resp.pop("ok", None)
    print(json.dumps(resp))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
