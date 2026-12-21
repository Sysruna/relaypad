"""Core relaypad engine: relay QA cards, cross-family team pairing, timeout handoffs, milestones, docs tree."""

from __future__ import annotations

import json
import os
import secrets
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

from .errors import RelaypadError

VALID_STATUSES = ("requested", "in_progress", "done", "blocked")
VALID_TRANSITIONS: Dict[str, Set[str]] = {
    "requested": {"in_progress", "blocked", "done"},
    "in_progress": {"done", "blocked", "requested"},
    "blocked": {"requested", "in_progress", "done"},
    "done": {"requested"},  # allow explicit reopen
}
VALID_SEVERITIES = {"P0", "P1", "P2", "P3"}


def _utc_iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class AgentMember:
    agent_id: str
    family: str  # vendor/model family identifier for cross-family diversity checks


@dataclass
class RelayTeam:
    team_id: str
    members: List[AgentMember]
    started_at: Optional[float] = None
    responded: bool = False
    timed_out: bool = False
    quota_exhausted: bool = False


@dataclass
class QASection:
    section_id: str
    author: str
    family: str
    summary: str
    defects: List[Dict[str, str]]
    receipt_id: Optional[str]
    created_at: float


@dataclass
class WorkCard:
    card_id: str
    title: str
    kind: str  # qa | analysis | task
    version_tag: str
    commit_sha: str
    status: str = "requested"
    version: int = 1
    timeout_minutes: int = 10
    teams: List[RelayTeam] = field(default_factory=list)
    active_team_index: int = 0
    sections: List[QASection] = field(default_factory=list)
    milestone_id: Optional[str] = None
    created_at: float = 0.0
    updated_at: float = 0.0


@dataclass
class ProjectMilestone:
    milestone_id: str
    project: str
    title: str
    due_at: Optional[str]
    status: str = "open"  # open | completed | delayed
    card_ids: List[str] = field(default_factory=list)


@dataclass
class DocNode:
    path: str
    title: str
    content: str
    link: Optional[str]
    version: int = 1
    updated_at: float = 0.0
    history: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class HandoffEntry:
    handoff_id: str
    card_id: str
    from_team: Optional[str]
    to_team: Optional[str]
    reason: str  # initial | completed | timeout | quota_exhausted | manual
    timed_out: bool
    quota_exhausted: bool
    receipt_id: Optional[str]
    created_at: float
    responded_at: Optional[float] = None


def plan_relay_teams(
    roster: List[Dict[str, str]],
    *,
    team_size: int = 2,
    strict_cross_family: bool = True,
    exclude_families: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Pair agents from different families to maximize independent verification coverage."""
    excluded = {f.strip().lower() for f in (exclude_families or []) if f.strip()}
    pool: List[AgentMember] = []
    for raw in roster:
        fam = str(raw.get("family") or "").strip().lower()
        aid = str(raw.get("id") or raw.get("agentId") or "").strip()
        if not aid or not fam or fam in excluded:
            continue
        pool.append(AgentMember(agent_id=aid, family=fam))

    warnings: List[str] = []
    teams: List[List[Dict[str, str]]] = []
    remaining = list(pool)
    idx = 0

    while remaining:
        team: List[AgentMember] = []
        used_fams: Set[str] = set()
        # Pick distinct families first
        i = 0
        while i < len(remaining) and len(team) < team_size:
            cand = remaining[i]
            if cand.family not in used_fams:
                team.append(cand)
                used_fams.add(cand.family)
                remaining.pop(i)
            else:
                i += 1
        # If team still short and remaining agents share a family
        while remaining and len(team) < team_size:
            cand = remaining[0]
            if strict_cross_family and cand.family in used_fams:
                raise RelaypadError(
                    f"Cannot form cross-family team of size {team_size}: duplicate family '{cand.family}'",
                    status=422,
                    code="family_collision",
                    title="Cross-Family Pairing Error",
                )
            warnings.append(f"team_{idx + 1}: duplicate family '{cand.family}' included for '{cand.agent_id}'")
            team.append(remaining.pop(0))
        teams.append([{"id": m.agent_id, "family": m.family} for m in team])
        idx += 1

    return {"teams": teams, "warnings": warnings, "excludedFamilies": sorted(excluded)}


class RelaypadStore:
    """Thread-safe relay QA board, milestones, docs tree with optimistic locking, and handoff ledger."""

    def __init__(self, *, clock: Callable[[], float] = time.time, state_file: Optional[str | Path] = None):
        self.clock = clock
        self.state_file = Path(state_file) if state_file else None
        self._lock = threading.RLock()
        self._cards: Dict[str, WorkCard] = {}
        self._milestones: Dict[str, ProjectMilestone] = {}
        self._docs: Dict[str, DocNode] = {}
        self._handoffs: List[HandoffEntry] = []
        if self.state_file and self.state_file.exists():
            self._load_state()
        else:
            self._seed_default_docs()

    def _seed_default_docs(self) -> None:
        now = self.clock()
        defaults = [
            ("MEMORY.md", "Core Workspace Memory", "# MEMORY.md\n\n- Persistent architectural decisions and verified runtime invariants.\n"),
            ("USER.md", "Operator Preferences", "# USER.md\n\n- Preferred mode: Dual (Mobile Timeline + Expert PC Hub)\n- Security posture: Fail-closed, zero-echo secrets\n"),
            ("routines.md", "Scheduled 5-Minute Routines", "# routines.md\n\n- `*/5 * * * *` — 0-token HTTP 304 pulse check (`fromfive`)\n- `0 9 * * *` — Daily D-7/D-1 secret expiry audit (`safedok`)\n"),
        ]
        for path, title, body in defaults:
            if path not in self._docs:
                self._docs[path] = DocNode(path=path, title=title, content=body, link=None, version=1, updated_at=now)

    def _persist(self) -> None:
        if not self.state_file:
            return
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "cards": {k: asdict(v) for k, v in self._cards.items()},
            "milestones": {k: asdict(v) for k, v in self._milestones.items()},
            "docs": {k: asdict(v) for k, v in self._docs.items()},
            "handoffs": [asdict(h) for h in self._handoffs],
        }
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(str(tmp), str(self.state_file))

    def _load_state(self) -> None:
        try:
            raw = json.loads(self.state_file.read_text(encoding="utf-8"))  # type: ignore[union-attr]
            for cid, c in (raw.get("cards") or {}).items():
                teams = [
                    RelayTeam(
                        team_id=t["team_id"],
                        members=[AgentMember(**m) for m in t.get("members") or []],
                        started_at=t.get("started_at"),
                        responded=bool(t.get("responded")),
                        timed_out=bool(t.get("timed_out")),
                        quota_exhausted=bool(t.get("quota_exhausted")),
                    )
                    for t in (c.get("teams") or [])
                ]
                secs = [QASection(**s) for s in (c.get("sections") or [])]
                self._cards[cid] = WorkCard(
                    card_id=c["card_id"],
                    title=c["title"],
                    kind=c["kind"],
                    version_tag=c.get("version_tag", ""),
                    commit_sha=c.get("commit_sha", ""),
                    status=c.get("status", "requested"),
                    version=int(c.get("version", 1)),
                    timeout_minutes=int(c.get("timeout_minutes", 10)),
                    teams=teams,
                    active_team_index=int(c.get("active_team_index", 0)),
                    sections=secs,
                    milestone_id=c.get("milestone_id"),
                    created_at=float(c.get("created_at", 0.0)),
                    updated_at=float(c.get("updated_at", 0.0)),
                )
            for mid, m in (raw.get("milestones") or {}).items():
                self._milestones[mid] = ProjectMilestone(**m)
            for dp, d in (raw.get("docs") or {}).items():
                self._docs[dp] = DocNode(**d)
            for h in (raw.get("handoffs") or []):
                self._handoffs.append(HandoffEntry(**h))
            self._seed_default_docs()
        except Exception:
            self._seed_default_docs()

    def create_card(
        self,
        *,
        title: str,
        kind: str = "qa",
        version_tag: str = "",
        commit_sha: str = "",
        timeout_minutes: int = 10,
        teams: Optional[List[List[Dict[str, str]]]] = None,
        milestone_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        now = self.clock()
        cid = f"rp_{secrets.token_hex(6)}"
        relay_teams: List[RelayTeam] = []
        for idx, t_members in enumerate(teams or []):
            members = [AgentMember(agent_id=str(m["id"]), family=str(m["family"]).lower()) for m in t_members]
            relay_teams.append(RelayTeam(team_id=f"team-{idx + 1}", members=members, started_at=now if idx == 0 else None))
        card = WorkCard(
            card_id=cid,
            title=title,
            kind=kind,
            version_tag=version_tag,
            commit_sha=commit_sha,
            status="requested",
            version=1,
            timeout_minutes=max(1, int(timeout_minutes)),
            teams=relay_teams,
            active_team_index=0,
            milestone_id=milestone_id,
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            self._cards[cid] = card
            if milestone_id and milestone_id in self._milestones:
                self._milestones[milestone_id].card_ids.append(cid)
            if relay_teams:
                self._handoffs.append(
                    HandoffEntry(
                        handoff_id=f"ho_{secrets.token_hex(6)}",
                        card_id=cid,
                        from_team=None,
                        to_team=relay_teams[0].team_id,
                        reason="initial",
                        timed_out=False,
                        quota_exhausted=False,
                        receipt_id=None,
                        created_at=now,
                    )
                )
            self._persist()
            return self.get_card(cid)

    def get_card(self, card_id: str) -> Dict[str, Any]:
        with self._lock:
            c = self._cards.get(card_id)
            if not c:
                raise RelaypadError("Card not found", 404, "not_found", "Not Found")
            return {
                "cardId": c.card_id,
                "title": c.title,
                "kind": c.kind,
                "versionTag": c.version_tag,
                "commitSha": c.commit_sha,
                "status": c.status,
                "version": c.version,
                "timeoutMinutes": c.timeout_minutes,
                "activeTeamIndex": c.active_team_index,
                "milestoneId": c.milestone_id,
                "teams": [
                    {
                        "teamId": t.team_id,
                        "members": [{"id": m.agent_id, "family": m.family} for m in t.members],
                        "startedAt": _utc_iso(t.started_at) if t.started_at else None,
                        "responded": t.responded,
                        "timedOut": t.timed_out,
                        "quotaExhausted": t.quota_exhausted,
                    }
                    for t in c.teams
                ],
                "sections": [
                    {
                        "sectionId": s.section_id,
                        "author": s.author,
                        "family": s.family,
                        "summary": s.summary,
                        "defects": s.defects,
                        "receiptId": s.receipt_id,
                        "createdAt": _utc_iso(s.created_at),
                    }
                    for s in c.sections
                ],
                "createdAt": _utc_iso(c.created_at),
                "updatedAt": _utc_iso(c.updated_at),
            }

    def list_cards(self, *, status: Optional[str] = None, version_tag: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            out = []
            for c in self._cards.values():
                if status and c.status != status:
                    continue
                if version_tag and c.version_tag != version_tag:
                    continue
                out.append(self.get_card(c.card_id))
            return out

    def transition(self, card_id: str, new_status: str, *, expected_version: Optional[int] = None) -> Dict[str, Any]:
        if new_status not in VALID_STATUSES:
            raise RelaypadError(f"Invalid status: {new_status}", 400, "invalid_status")
        with self._lock:
            c = self._cards.get(card_id)
            if not c:
                raise RelaypadError("Card not found", 404, "not_found", "Not Found")
            if expected_version is not None and c.version != expected_version:
                raise RelaypadError(
                    f"Version conflict: expected {expected_version}, current {c.version}",
                    status=409,
                    code="version_conflict",
                    title="Conflict",
                )
            if new_status != c.status and new_status not in VALID_TRANSITIONS.get(c.status, set()):
                raise RelaypadError(
                    f"Illegal transition from '{c.status}' to '{new_status}'",
                    status=422,
                    code="invalid_transition",
                )
            c.status = new_status
            c.version += 1
            c.updated_at = self.clock()
            self._persist()
            return self.get_card(card_id)

    def add_section(
        self,
        card_id: str,
        *,
        author: str,
        family: str,
        summary: str,
        defects: Optional[List[Dict[str, str]]] = None,
        receipt_id: Optional[str] = None,
        advance_on_save: bool = True,
    ) -> Dict[str, Any]:
        norm_defects: List[Dict[str, str]] = []
        for d in defects or []:
            sev = str(d.get("severity") or "P3").upper()
            if sev not in VALID_SEVERITIES:
                raise RelaypadError(f"Invalid defect severity: {sev}", 400, "invalid_severity")
            norm_defects.append({"severity": sev, "title": str(d.get("title") or "")})

        now = self.clock()
        with self._lock:
            c = self._cards.get(card_id)
            if not c:
                raise RelaypadError("Card not found", 404, "not_found", "Not Found")
            sec = QASection(
                section_id=f"sec_{secrets.token_hex(5)}",
                author=author,
                family=family.lower(),
                summary=summary,
                defects=norm_defects,
                receipt_id=receipt_id,
                created_at=now,
            )
            c.sections.append(sec)
            if c.status == "requested":
                c.status = "in_progress"
            c.version += 1
            c.updated_at = now

            if c.teams and c.active_team_index < len(c.teams):
                cur = c.teams[c.active_team_index]
                cur.responded = True
                if advance_on_save and c.active_team_index + 1 < len(c.teams):
                    nxt = c.teams[c.active_team_index + 1]
                    nxt.started_at = now
                    c.active_team_index += 1
                    self._handoffs.append(
                        HandoffEntry(
                            handoff_id=f"ho_{secrets.token_hex(6)}",
                            card_id=card_id,
                            from_team=cur.team_id,
                            to_team=nxt.team_id,
                            reason="completed",
                            timed_out=False,
                            quota_exhausted=False,
                            receipt_id=receipt_id,
                            created_at=now,
                            responded_at=now,
                        )
                    )
            self._persist()
            return self.get_card(card_id)

    def advance_timeouts(self, card_id: str) -> Dict[str, Any]:
        """Automatically pass baton to next team if current team exceeded timeout_minutes without response."""
        now = self.clock()
        with self._lock:
            c = self._cards.get(card_id)
            if not c:
                raise RelaypadError("Card not found", 404, "not_found", "Not Found")
            if not c.teams or c.active_team_index >= len(c.teams):
                return {"advanced": False, "card": self.get_card(card_id)}
            cur = c.teams[c.active_team_index]
            if cur.responded or cur.started_at is None:
                return {"advanced": False, "card": self.get_card(card_id)}
            if (now - cur.started_at) < (c.timeout_minutes * 60):
                return {"advanced": False, "card": self.get_card(card_id)}

            cur.timed_out = True
            cur.quota_exhausted = True
            nxt_team_id: Optional[str] = None
            if c.active_team_index + 1 < len(c.teams):
                nxt = c.teams[c.active_team_index + 1]
                nxt.started_at = now
                nxt_team_id = nxt.team_id
                c.active_team_index += 1
            else:
                c.status = "blocked"
            c.version += 1
            c.updated_at = now
            self._handoffs.append(
                HandoffEntry(
                    handoff_id=f"ho_{secrets.token_hex(6)}",
                    card_id=card_id,
                    from_team=cur.team_id,
                    to_team=nxt_team_id,
                    reason="quota_exhausted",
                    timed_out=True,
                    quota_exhausted=True,
                    receipt_id=None,
                    created_at=now,
                )
            )
            self._persist()
            return {"advanced": True, "toTeam": nxt_team_id, "card": self.get_card(card_id)}

    def create_milestone(self, *, project: str, title: str, due_at: Optional[str] = None) -> Dict[str, Any]:
        mid = f"ms_{secrets.token_hex(5)}"
        ms = ProjectMilestone(milestone_id=mid, project=project, title=title, due_at=due_at)
        with self._lock:
            self._milestones[mid] = ms
            self._persist()
            return {"milestoneId": ms.milestone_id, "project": ms.project, "title": ms.title, "dueAt": ms.due_at, "status": ms.status, "cardIds": list(ms.card_ids)}

    def list_milestones(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [
                {"milestoneId": m.milestone_id, "project": m.project, "title": m.title, "dueAt": m.due_at, "status": m.status, "cardIds": list(m.card_ids)}
                for m in self._milestones.values()
            ]

    def upsert_doc(
        self,
        *,
        path: str,
        title: str,
        content: str,
        link: Optional[str] = None,
        expected_version: Optional[int] = None,
    ) -> Dict[str, Any]:
        clean = path.strip().lstrip("/")
        if not clean or ".." in clean.split("/"):
            raise RelaypadError("Invalid document path", 400, "invalid_path")
        now = self.clock()
        with self._lock:
            existing = self._docs.get(clean)
            if existing is not None:
                if expected_version is not None and existing.version != expected_version:
                    raise RelaypadError(
                        f"Document version conflict: expected {expected_version}, current {existing.version}",
                        status=409,
                        code="version_conflict",
                        title="Conflict",
                    )
                existing.history.append({"version": existing.version, "title": existing.title, "updatedAt": _utc_iso(existing.updated_at)})
                existing.title = title
                existing.content = content
                existing.link = link
                existing.version += 1
                existing.updated_at = now
                node = existing
            else:
                if expected_version is not None and expected_version != 0:
                    raise RelaypadError("Document does not exist for expected version", 409, "version_conflict", "Conflict")
                node = DocNode(path=clean, title=title, content=content, link=link, version=1, updated_at=now)
                self._docs[clean] = node
            self._persist()
            return {"path": node.path, "title": node.title, "content": node.content, "link": node.link, "version": node.version, "updatedAt": _utc_iso(node.updated_at), "history": list(node.history)}

    def get_doc(self, path: str) -> Dict[str, Any]:
        clean = path.strip().lstrip("/")
        with self._lock:
            node = self._docs.get(clean)
            if not node:
                raise RelaypadError("Document not found", 404, "not_found", "Not Found")
            return {"path": node.path, "title": node.title, "content": node.content, "link": node.link, "version": node.version, "updatedAt": _utc_iso(node.updated_at), "history": list(node.history)}

    def list_docs(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [
                {"path": d.path, "title": d.title, "link": d.link, "version": d.version, "updatedAt": _utc_iso(d.updated_at)}
                for d in sorted(self._docs.values(), key=lambda x: x.path)
            ]

    def list_handoffs(self, card_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            items = [h for h in self._handoffs if not card_id or h.card_id == card_id]
            return [
                {
                    "handoffId": h.handoff_id,
                    "cardId": h.card_id,
                    "fromTeam": h.from_team,
                    "toTeam": h.to_team,
                    "reason": h.reason,
                    "timedOut": h.timed_out,
                    "quotaExhausted": h.quota_exhausted,
                    "receiptId": h.receipt_id,
                    "createdAt": _utc_iso(h.created_at),
                    "respondedAt": _utc_iso(h.responded_at) if h.responded_at else None,
                }
                for h in items
            ]
