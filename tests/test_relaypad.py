import json
import threading
import unittest
import urllib.error
import urllib.request

from relaypad.board import RelaypadStore, plan_relay_teams
from relaypad.errors import RelaypadError
from relaypad.server import create_server


class RelaypadTestSuite(unittest.TestCase):
    def test_cross_family_team_pairing_and_exclude(self) -> None:
        roster = [
            {"id": "a1", "family": "alpha"},
            {"id": "a2", "family": "alpha"},
            {"id": "b1", "family": "beta"},
            {"id": "c1", "family": "gamma"},
        ]
        plan = plan_relay_teams(roster, team_size=2, strict_cross_family=True)
        self.assertEqual(len(plan["teams"]), 2)
        for team in plan["teams"]:
            fams = {m["family"] for m in team}
            self.assertEqual(len(fams), 2)

        # Exclude family
        ex = plan_relay_teams(roster, team_size=2, exclude_families=["gamma"], strict_cross_family=False)
        flat = [m["id"] for t in ex["teams"] for m in t]
        self.assertNotIn("c1", flat)

        # Strict block on impossible collision
        with self.assertRaises(RelaypadError) as ctx:
            plan_relay_teams([{"id": "a1", "family": "alpha"}, {"id": "a2", "family": "alpha"}], team_size=2, strict_cross_family=True)
        self.assertEqual(ctx.exception.status, 422)

    def test_timeout_auto_handoff_10m_and_section_advance(self) -> None:
        t = [1000.0]
        s = RelaypadStore(clock=lambda: t[0])
        plan = plan_relay_teams([{"id": "a1", "family": "alpha"}, {"id": "b1", "family": "beta"}, {"id": "c1", "family": "gamma"}, {"id": "d1", "family": "delta"}], team_size=2)
        card = s.create_card(title="QA Round 1", version_tag="v1.0.0", commit_sha="abc1234", timeout_minutes=10, teams=plan["teams"])
        cid = card["cardId"]

        # Before 10m -> no advance
        t[0] += 599
        self.assertFalse(s.advance_timeouts(cid)["advanced"])

        # After 10m -> auto baton pass to team-2 (quota_exhausted)
        t[0] += 2
        adv = s.advance_timeouts(cid)
        self.assertTrue(adv["advanced"])
        self.assertEqual(adv["toTeam"], "team-2")
        hos = s.list_handoffs(cid)
        self.assertEqual(hos[-1]["reason"], "quota_exhausted")
        self.assertTrue(hos[-1]["timedOut"])

        # Team-2 saves section with P1 defect and kaged receipt
        updated = s.add_section(cid, author="c1", family="gamma", summary="Found issue", defects=[{"severity": "P1", "title": "Bypass"}], receipt_id="kgr_demo123")
        self.assertEqual(updated["status"], "in_progress")
        self.assertEqual(updated["sections"][0]["receiptId"], "kgr_demo123")

    def test_state_transition_and_optimistic_lock_409(self) -> None:
        s = RelaypadStore()
        card = s.create_card(title="Release Check")
        cid = card["cardId"]
        c2 = s.transition(cid, "in_progress", expected_version=1)
        self.assertEqual(c2["version"], 2)

        with self.assertRaises(RelaypadError) as ctx:
            s.transition(cid, "done", expected_version=1)
        self.assertEqual(ctx.exception.status, 409)

        d1 = s.upsert_doc(path="qa/plan.md", title="Plan", content="v1")
        self.assertEqual(d1["version"], 1)
        with self.assertRaises(RelaypadError) as dctx:
            s.upsert_doc(path="qa/plan.md", title="Plan", content="stale", expected_version=99)
        self.assertEqual(dctx.exception.status, 409)

    def test_http_manifest_and_rfc9457(self) -> None:
        s = RelaypadStore()
        srv = create_server(s, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/.well-known/sysruna-service.json", timeout=5) as resp:
                self.assertEqual(json.loads(resp.read().decode("utf-8"))["name"], "relaypad")
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/cards/missing", timeout=5)
            self.assertEqual(ctx.exception.code, 404)
            self.assertIn("application/problem+json", ctx.exception.headers.get("Content-Type", ""))
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
