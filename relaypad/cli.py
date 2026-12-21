"""CLI entrypoint for relaypad."""

from __future__ import annotations

import argparse
import os

from .board import RelaypadStore
from .mcp_server import RelaypadMCPServer
from .server import create_server


def main() -> int:
    p = argparse.ArgumentParser(prog="relaypad", description="Multi-agent relay QA & work board backend.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("serve")
    sp.add_argument("--host", default=os.environ.get("RELAYPAD_HOST", "127.0.0.1"))
    sp.add_argument("--port", type=int, default=int(os.environ.get("RELAYPAD_PORT", "8794")))
    sub.add_parser("mcp")
    args = p.parse_args()

    store = RelaypadStore(state_file=os.environ.get("RELAYPAD_STATE_FILE") or None)
    if args.cmd == "mcp":
        RelaypadMCPServer(store).serve_stdio()
        return 0
    srv = create_server(store, host=args.host, port=args.port, api_token=os.environ.get("RELAYPAD_API_TOKEN") or None)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
