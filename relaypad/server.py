"""HTTP REST API server for relaypad (EreOn manifest + RFC 9457)."""

from __future__ import annotations

import hmac
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Optional, Tuple

from . import __version__
from .board import RelaypadStore, plan_relay_teams
from .errors import RelaypadError
from .evals import evaluate_four_gates
from .mcp_server import RelaypadMCPServer

CARD_RE = re.compile(r"^/v1/cards/([^/]+)$")
CARD_ACT_RE = re.compile(r"^/v1/cards/([^/]+)/(sections|transition|advance)$")


def build_manifest() -> Dict[str, Any]:
    return {
        "name": "relaypad",
        "service_urn": f"urn:x-sysruna:adapter:sysruna/relaypad@{__version__}",
        "version": __version__,
        "contracts_version": "0.2.2",
        "mcp_protocol_version": "2026-07-28",
        "status": "public",
        "layer": "collaboration",
        "repository": "https://github.com/Sysruna/relaypad",
        "license": "Apache-2.0",
        "summary": "Multi-agent relay QA and work board backend with cross-family team rotations and timeout handoffs.",
        "interfaces": ["http", "mcp"],
        "healthPath": "/health",
        "mcpEndpoint": "/mcp",
        "authModes": ["bearer", "ufq-id", "oauth2.1"],
        "mcpTools": ["relaypad_list_cards", "relaypad_create_card", "relaypad_plan_teams", "relaypad_add_section", "relaypad_handoff_status"],
    }


class _RelaypadServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr: Tuple[str, int], handler_cls, store: RelaypadStore, *, api_token: Optional[str] = None, ufq_verifier: Optional[Callable[[str, str], bool]] = None):
        self.store = store
        self.mcp = RelaypadMCPServer(store)
        self.api_token = api_token
        self.ufq_verifier = ufq_verifier
        super().__init__(addr, handler_cls)


class RelaypadHandler(BaseHTTPRequestHandler):
    server: _RelaypadServer

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send(self, status: int, obj: Dict[str, Any], content_type: str = "application/json; charset=utf-8") -> None:
        raw = json.dumps(obj, ensure_ascii=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> Dict[str, Any]:
        n = int(self.headers.get("Content-Length") or "0")
        if n <= 0:
            return {}
        if n > 262_144:
            raise RelaypadError("Payload too large", 413, "payload_too_large", "Payload Too Large")
        obj = json.loads(self.rfile.read(n).decode("utf-8"))
        if not isinstance(obj, dict):
            raise RelaypadError("JSON body must be an object", 400, "invalid_json", "Bad Request")
        return obj

    def _check_auth(self) -> None:
        ufq_id = (self.headers.get("X-UFQ-ID") or "").strip()
        ufq_sess = (self.headers.get("X-UFQ-Session") or "").strip()
        if ufq_id or ufq_sess:
            if self.server.ufq_verifier and self.server.ufq_verifier(ufq_sess, ufq_id):
                return
            raise RelaypadError("Invalid UFQ-ID session", 401, "unauthorized", "Unauthorized")
        if self.server.api_token:
            auth = (self.headers.get("Authorization") or "").strip()
            tok = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            if not hmac.compare_digest(tok, self.server.api_token):
                raise RelaypadError("Authentication required", 401, "unauthorized", "Unauthorized")

    def _dispatch(self, method: str) -> None:
        path = self.path.split("?", 1)[0].rstrip("/") or "/"
        store = self.server.store
        try:
            if method == "GET" and path in ("/health", "/healthz"):
                self._send(200, {"ok": True, "service": "relaypad", "version": __version__})
                return
            if method == "GET" and path in ("/ready", "/readyz"):
                self._send(200, {"ok": True, "ready": True, "service": "relaypad", "version": __version__})
                return
            if method == "GET" and path == "/.well-known/sysruna-service.json":
                self._send(200, build_manifest())
                return
            if method == "GET" and path == "/.well-known/oauth-protected-resource":
                proto = (self.headers.get("X-Forwarded-Proto") or "http").split(",", 1)[0].strip()
                host = (self.headers.get("Host") or "localhost").strip()
                self._send(200, {
                    "resource": f"{proto}://{host}",
                    "bearer_methods_supported": ["header"],
                    "scopes_supported": ["relaypad:read", "relaypad:write"],
                    "mcp_protocol_version": "2026-07-28",
                    "resource_documentation": "https://github.com/Sysruna/relaypad",
                })
                return
            if method == "POST" and path == "/mcp":
                b = self._read_json()
                if b.get("method") != "server/discover":
                    self._check_auth()
                resp = self.server.mcp.handle_message(b)
                self._send(200, resp or {"jsonrpc": "2.0", "result": None})
                return
            self._check_auth()

            if method == "POST" and path == "/v1/relay/plan":
                b = self._read_json()
                self._send(200, plan_relay_teams(list(b.get("roster") or []), team_size=int(b.get("teamSize") or 2), strict_cross_family=bool(b.get("strictCrossFamily", True)), exclude_families=b.get("excludeFamilies")))
                return
            if method == "GET" and path == "/v1/cards":
                self._send(200, {"cards": store.list_cards()})
                return
            if method == "POST" and path == "/v1/cards":
                b = self._read_json()
                card = store.create_card(title=str(b.get("title") or ""), kind=str(b.get("kind") or "qa"), version_tag=str(b.get("versionTag") or ""), commit_sha=str(b.get("commitSha") or ""), timeout_minutes=int(b.get("timeoutMinutes") or 10), teams=b.get("teams"), milestone_id=b.get("milestoneId"))
                self._send(201, {"card": card})
                return
            m_act = CARD_ACT_RE.match(path)
            if method == "POST" and m_act:
                cid, act = m_act.group(1), m_act.group(2)
                b = self._read_json()
                if act == "sections":
                    card = store.add_section(cid, author=str(b.get("author") or "agent"), family=str(b.get("family") or "unknown"), summary=str(b.get("summary") or ""), defects=b.get("defects"), receipt_id=b.get("receiptId"), advance_on_save=bool(b.get("advanceOnSave", True)))
                    self._send(200, {"card": card})
                    return
                if act == "transition":
                    card = store.transition(cid, str(b.get("status") or ""), expected_version=b.get("expectedVersion"))
                    self._send(200, {"card": card})
                    return
                self._send(200, store.advance_timeouts(cid))
                return
            m_card = CARD_RE.match(path)
            if method == "GET" and m_card:
                self._send(200, {"card": store.get_card(m_card.group(1))})
                return
            if method == "GET" and path == "/v1/projects":
                self._send(200, {"milestones": store.list_milestones()})
                return
            if method == "POST" and path == "/v1/projects":
                b = self._read_json()
                self._send(201, {"milestone": store.create_milestone(project=str(b.get("project") or ""), title=str(b.get("title") or ""), due_at=b.get("dueAt"))})
                return
            if method == "GET" and path == "/v1/docs":
                qs = self.path.split("?", 1)[1] if "?" in self.path else ""
                if qs.startswith("path="):
                    import urllib.parse
                    dpath = urllib.parse.unquote(qs.split("=", 1)[1].split("&", 1)[0])
                    self._send(200, {"doc": store.get_doc(dpath)})
                    return
                self._send(200, {"docs": store.list_docs()})
                return
            if method == "PUT" and path == "/v1/docs":
                b = self._read_json()
                self._send(200, {"doc": store.upsert_doc(path=str(b.get("path") or ""), title=str(b.get("title") or ""), content=str(b.get("content") or ""), link=b.get("link"), expected_version=b.get("expectedVersion"))})
                return
            if method == "POST" and path == "/v1/evals/score":
                b = self._read_json()
                self._send(200, evaluate_four_gates(b))
                return
            if method == "GET" and path == "/v1/handoffs":
                self._send(200, {"handoffs": store.list_handoffs()})
                return
            raise RelaypadError("Not found", 404, "not_found", "Not Found")
        except RelaypadError as exc:
            self._send(exc.status, exc.to_problem(path), content_type="application/problem+json; charset=utf-8")
        except Exception:
            err = RelaypadError("Internal server error", 500, "internal_error", "Internal Server Error")
            self._send(500, err.to_problem(path), content_type="application/problem+json; charset=utf-8")

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")


def create_server(store: RelaypadStore, host: str = "127.0.0.1", port: int = 8794, **kwargs: Any) -> _RelaypadServer:
    return _RelaypadServer((host, port), RelaypadHandler, store, **kwargs)
