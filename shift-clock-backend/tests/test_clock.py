"""End-to-end tests: widget API -> backend -> (mock) Staffbase Groups API.

Run:  python3 -m unittest discover -s tests -v      (from clock-widget/)
"""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import server  # noqa: E402
from mock_staffbase import ADD, REMOVE, MockStaffbase  # noqa: E402

MARIA = "u1"


class Base(unittest.TestCase):
    delay = 0.0

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sb = MockStaffbase(users=(MARIA, "u2", "u3"), delay=self.delay).start()
        self.cfg = server.Config(
            mode="live", api_base=self.sb.api_base, token="test-token", group_id="g1",
            allowed_users={MARIA: "Demo User"}, default_user=MARIA,
            state_file=Path(self.tmp.name) / "state.json",
            verify_timeout=4.0, verify_interval=0.1, min_interval=0.0, pending_grace=2.0)
        self.clock = [1_700_000_000_000]
        self.httpd, self.app = server.make_server(self.cfg, now=lambda: self.clock[0])
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown(); self.httpd.server_close(); self.sb.stop(); self.tmp.cleanup()

    def call(self, method, path, body=None, headers=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")


class GroupJoinLeave(Base):
    def test_clock_in_joins_group_with_the_add_mime(self):
        s, out = self.call("POST", "/api/clock-in", {"user": MARIA})
        self.assertEqual(s, 200)
        self.assertTrue(out["onClock"] and out["verified"])
        self.assertIn(MARIA, self.sb.visible())
        self.assertEqual([p["content_type"] for p in self.sb.patch_log], [ADD])
        self.assertEqual(self.sb.patch_log[0]["userIds"], [MARIA])

    def test_clock_out_leaves_group_with_the_remove_mime(self):
        self.call("POST", "/api/clock-in", {"user": MARIA})
        self.clock[0] += 8 * 3600 * 1000
        s, out = self.call("POST", "/api/clock-out", {"user": MARIA})
        self.assertEqual(s, 200)
        self.assertFalse(out["onClock"])
        self.assertTrue(out["verified"])
        self.assertNotIn(MARIA, self.sb.visible())
        self.assertEqual([p["content_type"] for p in self.sb.patch_log], [ADD, REMOVE])

    def test_other_group_members_are_never_touched(self):
        self.sb.force("u2", True)
        self.call("POST", "/api/clock-in", {"user": MARIA})
        self.call("POST", "/api/clock-out", {"user": MARIA})
        self.assertEqual(self.sb.visible(), {"u2"})
        self.assertTrue(all(p["userIds"] == [MARIA] for p in self.sb.patch_log))

    def test_clock_in_twice_keeps_original_start(self):
        _, a = self.call("POST", "/api/clock-in", {"user": MARIA})
        self.clock[0] += 60_000
        _, b = self.call("POST", "/api/clock-in", {"user": MARIA})
        self.assertEqual(a["shift"]["clockedInAt"], b["shift"]["clockedInAt"])
        self.assertEqual(self.sb.visible(), {MARIA})

    def test_waits_through_async_propagation(self):
        self.sb.delay = 1.0                      # Staffbase shows the change ~1s late
        s, out = self.call("POST", "/api/clock-in", {"user": MARIA})
        self.assertTrue(out["verified"])
        self.assertGreaterEqual(out["steps"][1]["ms"], 700)

    def test_unverified_write_is_reported_not_hidden(self):
        self.sb.delay = 30                        # never shows up inside the verify window
        self.cfg.verify_timeout = 0.5
        s, out = self.call("POST", "/api/clock-in", {"user": MARIA})
        self.assertEqual(s, 200)
        self.assertFalse(out["verified"])
        self.assertTrue(out["onClock"])           # we trust our accepted write
        _, st = self.call("GET", f"/api/status?user={MARIA}")
        self.assertTrue(st["onClock"] and st.get("pending"))   # a stale read must not flip it back


class Failures(Base):
    def test_unknown_user_is_forbidden_and_never_reaches_staffbase(self):
        s, out = self.call("POST", "/api/clock-in", {"user": "u2"})
        self.assertEqual(s, 403)
        self.assertEqual(self.sb.patch_log, [])

    def test_staffbase_404_surfaces_and_shift_does_not_start(self):
        self.cfg.allowed_users["ghost"] = "Ghost"
        s, out = self.call("POST", "/api/clock-in", {"user": "ghost"})
        self.assertEqual(s, 502)
        self.assertIn("could not be found", out["error"]["message"])
        _, st = self.call("GET", "/api/status?user=ghost")
        self.assertIsNone(st["shift"])

    def test_transient_5xx_is_retried(self):
        self.sb.fail_next = [503]
        s, out = self.call("POST", "/api/clock-in", {"user": MARIA})
        self.assertEqual(s, 200)
        self.assertEqual(len(self.sb.patch_log), 2)

    def test_failed_clock_out_leaves_shift_open_and_user_in_group(self):
        self.call("POST", "/api/clock-in", {"user": MARIA})
        self.sb.fail_next = [500, 500, 500]
        s, out = self.call("POST", "/api/clock-out", {"user": MARIA})
        self.assertEqual(s, 502)
        _, st = self.call("GET", f"/api/status?user={MARIA}")
        self.assertTrue(st["onClock"])
        self.assertIsNotNone(st["shift"])
        self.assertEqual(self.sb.visible(), {MARIA})

    def test_conditional_group_gives_an_actionable_message(self):
        self.sb.group_type = "conditional"
        s, out = self.call("POST", "/api/clock-in", {"user": MARIA})
        self.assertEqual(s, 502)
        self.assertEqual(out["error"]["code"], "invalid_state")
        self.assertIn("manual", out["error"]["message"])


class ShiftTracking(Base):
    def test_worked_time_excludes_breaks(self):
        self.call("POST", "/api/clock-in", {"user": MARIA})
        self.clock[0] += 3 * 3600_000
        self.call("POST", "/api/break", {"user": MARIA, "action": "start"})
        self.clock[0] += 30 * 60_000
        s, mid = self.call("POST", "/api/break", {"user": MARIA, "action": "end"})
        self.assertEqual(mid["shift"]["breakMs"], 30 * 60_000)
        self.assertTrue(mid["onClock"])                    # a break never leaves the group
        self.assertEqual(self.sb.visible(), {MARIA})
        self.clock[0] += 5 * 3600_000
        _, out = self.call("POST", "/api/clock-out", {"user": MARIA})
        # 3h + 30m break + 5h = 8h30m on the wall clock, minus the 30m break = 8h worked
        self.assertEqual(out["ended"]["workedMs"], 8 * 3600_000)
        self.assertEqual(out["last"]["breakMs"], 30 * 60_000)

    def test_clocking_out_during_a_break_closes_the_break(self):
        self.call("POST", "/api/clock-in", {"user": MARIA})
        self.clock[0] += 4 * 3600_000
        self.call("POST", "/api/break", {"user": MARIA, "action": "start"})
        self.clock[0] += 20 * 60_000
        _, out = self.call("POST", "/api/clock-out", {"user": MARIA})
        self.assertEqual(out["ended"]["breakMs"], 20 * 60_000)
        self.assertEqual(out["ended"]["workedMs"], 4 * 3600_000)

    def test_break_requires_clock_in(self):
        s, out = self.call("POST", "/api/break", {"user": MARIA, "action": "start"})
        self.assertEqual(s, 409)

    def test_history_is_seeded_and_new_shifts_go_on_top(self):
        _, st = self.call("GET", f"/api/status?user={MARIA}")
        self.assertEqual(len(st["history"]), 3)
        self.call("POST", "/api/clock-in", {"user": MARIA})
        self.clock[0] += 3600_000
        _, out = self.call("POST", "/api/clock-out", {"user": MARIA})
        self.assertEqual(out["history"][0]["workedMs"], 3600_000)
        self.assertEqual(len(out["history"]), 4)


class SourceOfTruth(Base):
    def test_admin_removing_user_in_studio_closes_the_shift(self):
        self.call("POST", "/api/clock-in", {"user": MARIA})
        self.clock[0] += 2 * 3600_000 + 60_000_000
        self.sb.force(MARIA, False)
        self.clock[0] += 60_000_000                      # past the pending grace window
        _, st = self.call("GET", f"/api/status?user={MARIA}")
        self.assertFalse(st["onClock"])
        self.assertTrue(st["last"].get("external"))

    def test_admin_adding_user_in_studio_is_picked_up(self):
        self.sb.force(MARIA, True)
        _, st = self.call("GET", f"/api/status?user={MARIA}")
        self.assertTrue(st["onClock"])
        self.assertTrue(st["shift"]["adopted"])

    def test_status_degrades_gracefully_when_staffbase_is_down(self):
        self.call("POST", "/api/clock-in", {"user": MARIA})
        self.cfg.api_base = "http://127.0.0.1:9/api"
        self.app.client.api_base = self.cfg.api_base
        _, st = self.call("GET", f"/api/status?user={MARIA}")
        self.assertTrue(st["onClock"])
        self.assertIn("warning", st)

    def test_legacy_member_list_is_the_fallback(self):
        self.sb.search_enabled = False
        self.call("POST", "/api/clock-in", {"user": MARIA})
        _, st = self.call("GET", f"/api/status?user={MARIA}")
        self.assertTrue(st["onClock"])


class GroupRecreated(Base):
    """'On Clock' was deleted and recreated, which changed its id. The widget must survive that."""

    def test_stale_id_is_replaced_by_name_and_the_write_lands_in_the_new_group(self):
        self.cfg.group_id = "old-deleted-id"
        s, out = self.call("POST", "/api/clock-in", {"user": MARIA})
        self.assertEqual(s, 200)
        self.assertTrue(out["verified"])
        self.assertEqual(self.cfg.group_id, "g1")
        # the stale-id attempt is rejected by Staffbase (404) and changes nothing; the retry lands in the real group
        self.assertEqual([p["path"] for p in self.sb.patch_log],
                         ["/api/groups/old-deleted-id/members", "/api/groups/g1/members"])
        self.assertEqual(self.sb.visible(), {MARIA})

    def test_group_rebuilt_while_running(self):
        self.call("POST", "/api/clock-in", {"user": MARIA})
        self.sb.group_id = "g2"                         # deleted and recreated under a new id
        self.sb.force(MARIA, False)
        s, out = self.call("POST", "/api/clock-in", {"user": MARIA})
        self.assertEqual(s, 200)
        self.assertEqual(self.cfg.group_id, "g2")

    def test_only_a_name_configured(self):
        self.cfg.group_id = ""
        s, out = self.call("POST", "/api/clock-in", {"user": MARIA})
        self.assertEqual(s, 200)
        self.assertEqual(self.cfg.group_id, "g1")

    def test_two_groups_with_the_same_name_refuse_rather_than_guess(self):
        self.cfg.group_id = ""
        self.sb.extra_groups = [{"id": "dupe", "name": "On Clock", "type": "enumeration"}]
        s, out = self.call("POST", "/api/clock-in", {"user": MARIA})
        self.assertEqual(s, 502)
        self.assertEqual(out["error"]["code"], "group_ambiguous")
        self.assertEqual(self.sb.patch_log, [])

    def test_missing_group_says_so(self):
        self.cfg.group_id = ""
        self.cfg.group_name = "No Such Group"
        s, out = self.call("POST", "/api/clock-in", {"user": MARIA})
        self.assertEqual(out["error"]["code"], "group_missing")
        self.assertEqual(self.sb.patch_log, [])


class WidgetServing(Base):
    def test_backend_serves_the_single_file_widget(self):
        import urllib.request
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=5) as r:
            body = r.read().decode()
        self.assertEqual(r.status, 200)
        self.assertIn("<title>Shift Clock</title>", body)
        self.assertNotIn("Authorization", body)          # the page never carries credentials

    def test_missing_widget_file_gives_a_helpful_404_not_a_crash(self):
        from unittest import mock
        with mock.patch.object(server, "WIDGET_CANDIDATES", (Path("/nonexistent/a.html"), Path("/nonexistent/b.html"))):
            s, out = self.call("GET", "/")
        self.assertEqual(s, 404)
        self.assertEqual(out["error"]["code"], "no_widget")
        self.assertIn("?api=", out["error"]["message"])


class Hardening(Base):
    def test_foreign_origin_is_rejected(self):
        s, _ = self.call("POST", "/api/clock-in", {"user": MARIA}, headers={"Origin": "https://evil.example"})
        self.assertEqual(s, 403)
        self.assertEqual(self.sb.patch_log, [])

    def test_same_origin_and_listed_origin_pass(self):
        s, _ = self.call("GET", "/api/config", headers={"Origin": f"http://127.0.0.1:{self.port}"})
        self.assertEqual(s, 200)
        self.cfg.allowed_origins.add("https://staffbase.example")
        s, _ = self.call("GET", "/api/config", headers={"Origin": "https://staffbase.example"})
        self.assertEqual(s, 200)

    def _raw(self, method, path, headers, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method, headers=headers,
                                     data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def test_cors_for_a_page_hosted_elsewhere(self):
        """The single-file widget on static hosting calls this backend cross-origin."""
        page = "https://pages.example"
        self.cfg.allowed_origins.add(page)
        s, h, _ = self._raw("OPTIONS", "/api/clock-in", {"Origin": page, "Access-Control-Request-Method": "POST",
                                                          "Access-Control-Request-Headers": "content-type"})
        self.assertEqual(s, 204)
        self.assertEqual(h["Access-Control-Allow-Origin"], page)
        self.assertIn("Content-Type", h["Access-Control-Allow-Headers"])
        self.assertIn("POST", h["Access-Control-Allow-Methods"])
        s, h, body = self._raw("POST", "/api/clock-in", {"Origin": page, "Content-Type": "application/json"}, {"user": MARIA})
        self.assertEqual(s, 200)
        self.assertEqual(h["Access-Control-Allow-Origin"], page)       # without this the browser discards the response
        s, h, _ = self._raw("GET", f"/api/status?user={MARIA}", {"Origin": page})
        self.assertEqual((s, h["Access-Control-Allow-Origin"]), (200, page))
        s, h, _ = self._raw("POST", "/api/clock-in", {"Origin": page, "Content-Type": "application/json"}, {"user": "someone-else"})
        self.assertEqual((s, h["Access-Control-Allow-Origin"]), (403, page))   # errors are readable by the page too

    def test_unlisted_origin_gets_no_cors_headers_and_no_preflight(self):
        s, h, _ = self._raw("OPTIONS", "/api/clock-in", {"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
        self.assertEqual(s, 403)
        self.assertNotIn("Access-Control-Allow-Origin", h)
        s, h, _ = self._raw("GET", "/api/config", {"Origin": "https://evil.example"})
        self.assertEqual(s, 403)
        self.assertEqual(self.sb.patch_log, [])

    def test_token_never_appears_in_responses(self):
        _, a = self.call("GET", "/api/config")
        _, b = self.call("POST", "/api/clock-in", {"user": MARIA})
        self.assertNotIn("test-token", json.dumps([a, b]))

    def test_bad_bodies(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/clock-in", method="POST", data=b"not json",
                                     headers={"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(cm.exception.code, 400)
        s, _ = self.call("POST", "/api/clock-in", [1, 2])
        self.assertEqual(s, 400)

    def test_live_mode_refuses_to_start_without_an_allowlist(self):
        cfg = server.Config(mode="live", api_base="https://x/api", token="t", group_id="g1")
        self.assertIn("ALLOWED_USERS is empty (live mode never accepts arbitrary user ids)", server.validate_live(cfg))


class SimMode(unittest.TestCase):
    def test_sim_round_trip_touches_nothing_external(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = server.Config(mode="sim", allowed_users={"demo": "Demo"}, default_user="demo",
                                state_file=Path(d) / "s.json", sim_latency=0.2, verify_interval=0.1, min_interval=0.0)
            app = server.ClockApp(cfg)
            a = app.clock_in("demo"); self.assertTrue(a["onClock"] and a["verified"])
            b = app.clock_out("demo"); self.assertFalse(b["onClock"]); self.assertTrue(b["verified"])


if __name__ == "__main__":
    unittest.main()
