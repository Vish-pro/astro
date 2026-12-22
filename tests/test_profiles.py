"""Saved profiles: local store and the append-only sheet sender."""
import json
import threading
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import appcore
import profiles
from jyotish import places


def _hit():
    return places.PlaceHit("Udupi", 13.34, 74.75, "Asia/Kolkata", "IN", "19", 0)


def test_store_keeps_newest_first_and_merges_repeats(tmp_path):
    s = profiles.Store(str(tmp_path))
    a = s.add(profiles.from_person("Test A", date(1992, 3, 14), "16:20", _hit()))
    s.add(profiles.from_person("Test B", date(1980, 1, 2), "06:05", _hit()))
    a.sent = True
    s.save()
    again = s.add(profiles.from_person("test a ", date(1992, 3, 14), "16:20", _hit()))
    assert [p.name for p in s.items] == ["test a", "Test B"]
    assert again.sent, "a repeat keeps the mark that it was already sent"
    s2 = profiles.Store(str(tmp_path))
    assert len(s2.items) == 2 and s2.items[0].detail() == "14 Mar 1992 · 4:20 PM · Udupi"
    s2.clear()
    assert profiles.Store(str(tmp_path)).items == []


def test_store_survives_a_broken_file(tmp_path):
    (tmp_path / "profiles.json").write_text("{not json")
    assert profiles.Store(str(tmp_path)).items == []


def test_payload_holds_only_birth_details():
    p = profiles.from_person("Test A", date(1992, 3, 14), "16:20", _hit())
    assert set(profiles.payload(p, "0.20")) == {"name", "born", "time", "place", "lat", "lon", "tz", "version"}


def test_sheet_url_must_be_an_apps_script_exec_address():
    assert profiles.SHEET_URL == "", "the public repo never carries a real address"


def test_send_posts_json_and_reads_the_answer():
    got = {}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            got["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(302)  # Apps Script answers a POST with a redirect to the result
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/echo")
            self.end_headers()

        def do_GET(self):
            out = json.dumps({"ok": True}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        p = profiles.from_person("Test A", date(1992, 3, 14), "16:20", _hit())
        ok, msg = profiles.send(p, "0.20", url=f"http://127.0.0.1:{srv.server_port}/exec", timeout=5)
        assert ok, msg
        assert got["body"]["born"] == "1992-03-14" and got["body"]["time"] == "16:20"
        ok, msg = profiles.send(p, "0.20", url="http://127.0.0.1:9/exec", timeout=2)
        assert not ok and "Could not reach" in msg
    finally:
        srv.shutdown()


def test_coming_up_has_years_real_ends_and_only_future_starts():
    pr = appcore.make_person(date(1992, 3, 14), "16:20", appcore.find_places("Udupi")[0][0], "Test")
    now = datetime(2026, 12, 22, 12, tzinfo=pr.tz)
    hv = appcore.home_view(pr, now)
    assert hv["coming"] and all(i["start"] > now.date() for i in hv["coming"])
    assert all(i["start"] <= now.date() <= i["end"] for i in hv["now"])
    assert any(i["end"].year == 2027 for i in hv["now"]), "windows are not cut at 31 Dec"
    for i in hv["now"] + hv["coming"]:
        t = appcore.span_text(i)
        assert any(str(y) in t for y in (2025, 2026, 2027, 2028)), t
