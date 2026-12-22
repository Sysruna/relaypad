"""Minimal zero-dependency MCP stdio server for relaypad."""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Optional, TextIO

from . import __version__
from .board import RelaypadStore, plan_relay_teams
from .errors import RelaypadError

TOOLS: List[Dict[str, Any]] = [
    {"name": "relaypad_list_cards", "description": "List relay QA/analysis cards.", "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}, "inputSchema": {"type": "object", "properties": {"status": {"type": "string"}}, "additionalProperties": False}},
    {"name": "relaypad_create_card", "description": "Create a new relay QA card.", "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}, "inputSchema": {"type": "object", "properties": {"title": {"type": "string"}, "versionTag": {"type": "string"}, "commitSha": {"type": "string"}}, "required": ["title"], "additionalProperties": False}},
    {"name": "relaypad_plan_teams", "description": "Plan cross-family relay QA teams.", "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}, "inputSchema": {"type": "object", "properties": {"roster": {"type": "array"}, "teamSize": {"type": "integer"}, "excludeFamilies": {"type": "array"}}, "required": ["roster"], "additionalProperties": False}},
    {"name": "relaypad_add_section", "description": "Append an agent QA result section to a card.", "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}, "inputSchema": {"type": "object", "properties": {"cardId": {"type": "string"}, "author": {"type": "string"}, "family": {"type": "string"}, "summary": {"type": "string"}}, "required": ["cardId", "author", "family", "summary"], "additionalProperties": False}},
    {"name": "relaypad_handoff_status", "description": "Inspect handoff ledger entries.", "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}, "inputSchema": {"type": "object", "properties": {"cardId": {"type": "string"}}, "additionalProperties": False}},
]


class RelaypadMCPServer:
    def __init__(self, store: RelaypadStore):
        self.store = store

    def handle_message(self, msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        mid = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}
        if method == "notifications/initialized":
            return None
        if method == "server/discover":
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "protocolVersion": "2026-07-28",
                    "stateless": True,
                    "contractsVersion": "0.2.2",
                    "serverInfo": {
                        "name": "relaypad",
                        "version": __version__,
                        "serviceUrn": f"urn:x-sysruna:adapter:sysruna/relaypad@{__version__}",
                    },
                    "capabilities": {"tools": {"listChanged": False}, "statelessDiscovery": True},
                    "oauthProtectedResource": "/.well-known/oauth-protected-resource",
                    "tools": TOOLS,
                },
            }
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": "2026-07-28", "serverInfo": {"name": "relaypad", "version": __version__}, "capabilities": {"tools": {}}}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
        if method == "tools/call":
            name = str(params.get("name") or "")
            args = params.get("arguments") or {}
            try:
                if name == "relaypad_list_cards":
                    res = {"cards": self.store.list_cards(status=args.get("status"))}
                elif name == "relaypad_create_card":
                    res = {"card": self.store.create_card(title=str(args["title"]), version_tag=str(args.get("versionTag") or ""), commit_sha=str(args.get("commitSha") or ""))}
                elif name == "relaypad_plan_teams":
                    res = plan_relay_teams(list(args["roster"]), team_size=int(args.get("teamSize") or 2), exclude_families=args.get("excludeFamilies"))
                elif name == "relaypad_add_section":
                    res = {"card": self.store.add_section(str(args["cardId"]), author=str(args["author"]), family=str(args["family"]), summary=str(args["summary"]))}
                elif name == "relaypad_handoff_status":
                    res = {"handoffs": self.store.list_handoffs(card_id=args.get("cardId"))}
                else:
                    raise RelaypadError(f"Unknown tool: {name}", 404, "unknown_tool")
                return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": json.dumps(res)}], "isError": False}}
            except RelaypadError as exc:
                return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": json.dumps(exc.to_problem())}], "isError": True}}
        return None if mid is None else {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Method not found"}}

    def serve_stdio(self, stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout) -> None:
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            resp = self.handle_message(json.loads(line))
            if resp is not None:
                stdout.write(json.dumps(resp) + "\n")
                stdout.flush()
