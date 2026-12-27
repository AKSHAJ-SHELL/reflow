"""publik's bug button (task Z-05): what a report holds, `reflow bug`, the TUI form and the web pages' route.

Every report here goes to a server in this file. Reports go to people, so nothing may reach publikhq.com.
"""
import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

import reflow.cli as cli
import reflow.publik as publik
import reflow.publik_report as report

ROOT = Path(__file__).resolve().parents[1]
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
TEXT = "The plan step froze after I pressed Accept."


@pytest.fixture
def server(monkeypatch):
    """A stand-in for publik. `got` holds (headers, body); `answer` is what it says next."""
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            httpd.got.append((dict(self.headers), body))
            status, answer = httpd.answer
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(answer).encode())

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    httpd.got, httpd.answer = [], (200, {"ok": True, "statusPath": "/reports/test"})
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setattr(report, "REPORT_URL", f"http://127.0.0.1:{httpd.server_port}/api/report")
    monkeypatch.delenv("PUBLIK_API_KEY", raising=False)
    monkeypatch.setattr(publik, "read_credential", lambda: None)
    yield httpd
    httpd.shutdown()


# --- what publik's scan reads -------------------------------------------------

def test_the_source_has_what_publiks_scan_reads():
    js = (ROOT / "web" / "src" / "publik-report.js").read_text()
    py = (ROOT / "reflow" / "publik_report.py").read_text().split('"""', 2)[2]
    for text in (js, py):
        assert "/api/report" in text and "Report a Bug" in text
    assert 'APP_SLUG = "reflow"' in js
    assert "from reflow.publik import APP_SLUG" in py


def test_the_shipped_web_page_has_the_button():
    assets = ROOT / "reflow" / "learn" / "static" / "assets"
    assert any("Report a Bug" in p.read_text(encoding="utf-8") for p in assets.glob("*.js"))


# --- what goes in a report ----------------------------------------------------

@pytest.mark.parametrize("raw, gone", [
    ("could not read /Users/ana/secret board/spec.json", ["ana", "secret", "spec"]),
    ("no such file: ~/boards/x", ["boards"]),
    ("bad key pk_abc123 and Bearer abc.def", ["abc"]),
    ("MCP9808T-E/MS: not an exact part number", ["MCP9808"]),
    ("reflow can't find these parts: SuperSecretChip", ["SuperSecretChip"]),
    ("could not open my_board.kicad_sch", ["my_board"]),
    ("can't use 'my private request'", ["private"]),
])
def test_error_lines_lose_paths_keys_files_and_the_persons_own_words(raw, gone):
    text = report.clean(raw)
    assert not [g for g in gone if g in text], text


def test_also_sent_names_the_app_the_pages_and_the_last_errors_and_stays_short():
    text = report.details(pages=["request", "plan", "plan"], errors=["could not draft the plan"] * 3, size="80 x 24")
    first, *rest = text.splitlines()
    assert first.startswith(f"reflow {publik.APP_VERSION} on ") and first.endswith("80 x 24")
    assert rest == ["Pages: request > plan", "Messages: could not draft the plan"]
    assert len(report.details(pages=["p" * 500] * 9, errors=[f"{'word ' * 90}{c}" for c in "abcdef"])) <= 950


def test_a_report_has_publiks_fields_and_the_install_key(server, monkeypatch, tmp_path):
    monkeypatch.setattr(publik, "read_credential", lambda: {"key": "pk_test"})
    shot = tmp_path / "my secret name.png"
    shot.write_bytes(PNG)
    assert report.send(TEXT, email="a@b.co", screenshots=[shot], also="reflow on macOS") == (True, "")
    headers, body = server.got[0]
    assert headers["Authorization"] == "Bearer pk_test"
    for part in (b'name="appSlug"\r\n\r\nreflow\r\n', b'name="surface"\r\n\r\nin_app\r\n', b'name="platform"',
                 b'name="email"\r\n\r\na@b.co\r\n', b'filename="screenshot-1.png"', PNG,
                 f"{TEXT}\r\n\r\nreflow on macOS".encode()):
        assert part in body
    assert b"secret" not in body and b"pk_test" not in body


def test_no_key_still_sends(server):
    assert report.send(TEXT)[0]
    assert "Authorization" not in server.got[0][0]


@pytest.mark.parametrize("text, email, want", [("too short", "", "10"), ("x" * 4001, "", "4000"), (TEXT, "nope", "email")])
def test_a_bad_report_is_never_sent(server, text, email, want):
    ok, why = report.send(text, email=email)
    assert not ok and want in why and server.got == []


def test_screenshots_must_be_pictures_few_and_small(server, tmp_path):
    text, big, ok = tmp_path / "a.png", tmp_path / "b.png", tmp_path / "c.png"
    text.write_bytes(b"rules = 1")
    big.write_bytes(PNG + b"0" * 4_000_000)
    ok.write_bytes(PNG)
    for shots, why in (([text], "PNG"), ([big], "MB"), ([ok] * 4, "3"), ([tmp_path / "gone.png"], "open")):
        sent, said = report.send(TEXT, screenshots=shots)
        assert not sent and why in said
    assert server.got == []


def test_a_failure_shows_publiks_sentence_or_a_plain_one(server, monkeypatch):
    server.answer = (429, {"ok": False, "error": "Too many reports. Try again in an hour."})
    assert report.send(TEXT) == (False, "Too many reports. Try again in an hour.")
    server.answer = (400, {"ok": False, "error": "invalid_app"})
    assert "not sent" in report.send(TEXT)[1]
    monkeypatch.setattr(report, "REPORT_URL", "http://127.0.0.1:1/api/report")
    assert "not sent" in report.send(TEXT)[1]


# --- reflow bug ---------------------------------------------------------------

def _answers(monkeypatch, *lines):
    left = list(lines)

    def fake_input(prompt=""):
        if not left:
            raise EOFError
        return left.pop(0)

    monkeypatch.setattr("builtins.input", fake_input)


@pytest.fixture
def gate(monkeypatch):
    calls = []
    monkeypatch.setattr(publik, "ensure_signed_in", lambda ui=None: calls.append("gate"))
    return calls


def test_reflow_bug_sends_without_sign_in_and_shows_what_goes_with_it(server, gate, monkeypatch, capsys):
    _answers(monkeypatch, TEXT, "", "", "", "y")
    assert cli.run(["bug"]) == 0
    assert gate == [] and TEXT.encode() in server.got[0][1]
    out = capsys.readouterr().out
    assert "Report a Bug" in out and "Also sent:" in out and "Report sent" in out


def test_only_bug_skips_the_sign_in(gate, monkeypatch):
    monkeypatch.setattr(cli, "main", lambda argv=None: 0)
    cli.run(["check", "bug"])
    assert gate == ["gate"]


@pytest.mark.parametrize("lines", [(TEXT, "", "", "", "n"), (TEXT, "", "", ""), ()])
def test_reflow_bug_sends_nothing_without_a_yes(server, gate, monkeypatch, lines):
    _answers(monkeypatch, *lines)
    cli.run(["bug"])
    assert server.got == []


def test_reflow_bug_keeps_the_text_when_sending_fails(server, gate, monkeypatch, capsys):
    server.answer = (500, {"ok": False})
    _answers(monkeypatch, TEXT, "", "", "", "y", "n")
    assert cli.run(["bug"]) == 1
    out = capsys.readouterr().out
    assert "not sent" in out and out.count(TEXT) == 1    # printed back, to copy


# --- the TUI ------------------------------------------------------------------

def _app(tmp_path):
    pytest.importorskip("textual")
    from reflow.tui.app import ReflowApp
    return ReflowApp(tmp_path, chat=object(), planner=object())


@pytest.mark.parametrize("size", [(80, 24), (140, 40)])
def test_the_tui_has_the_button_at_the_top_right(tmp_path, size):
    app = _app(tmp_path)

    async def go():
        async with app.run_test(size=size) as pilot:
            await pilot.pause()
            place = app.query_one("#bug").region
            assert str(app.query_one("#bug").label) == "Report a Bug"
            assert size[0] - 4 <= place.right <= size[0] and place.y <= 2 and place.width >= 12

    asyncio.run(go())


def test_the_whole_form_fits_a_small_terminal(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "_key", lambda: "pk_test")      # the longest "Also sent"
    app = _app(tmp_path)

    async def go():
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press("f2")
            await pilot.pause()
            app.screen._refresh(f"{report.FAILED} Your text stays here.")
            await pilot.pause()
            assert app.screen.query_one("#report-send").region.bottom <= 23

    asyncio.run(go())


def test_the_tui_form_sends_and_keeps_the_text_until_then(server, tmp_path):
    app = _app(tmp_path)

    async def go():
        from textual.widgets import Button, TextArea
        async with app.run_test(size=(100, 40)) as pilot:
            await pilot.press("f2")
            await pilot.pause()
            assert app.screen.query_one("#report-send", Button).disabled
            app.screen.query_one("#report-text", TextArea).text = TEXT
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()
            await pilot.click("#bug")
            await pilot.pause()
            assert app.screen.query_one("#report-text", TextArea).text == TEXT
            server.answer = (500, {"ok": False})
            app.screen.query_one("#report-send", Button).press()
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert "not sent" in str(app.screen.query_one("#report-status").render())
            assert app.screen.query_one("#report-text", TextArea).text == TEXT
            server.answer = (200, {"ok": True})
            app.screen.query_one("#report-send", Button).press()
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert "Report sent" in str(app.screen.query_one("#report-status").render())
            assert app.report_draft["text"] == ""

    asyncio.run(go())
    assert len(server.got) == 2 and b"Pages: request" in server.got[1][1]


# --- the web pages ------------------------------------------------------------

@pytest.fixture(params=["build", "learn"])
def client(request, tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    if request.param == "build":
        from reflow.learn.build import create_build_app
        app = create_build_app(tmp_path)
    else:
        from fastapi import FastAPI
        app = FastAPI()
        report.add_report_route(app)
        assert "add_report_route(app)" in (ROOT / "reflow" / "learn" / "server.py").read_text()
    return TestClient(app, base_url="http://127.0.0.1:8765")


def test_the_page_sends_through_its_own_server_with_the_key(server, client, monkeypatch):
    monkeypatch.setattr(publik, "read_credential", lambda: {"key": "pk_test"})
    info = client.get("/publik-report")
    assert info.json()["version"] == publik.APP_VERSION and info.json()["signed_in"] is True
    assert "pk_test" not in info.text
    got = client.post("/publik-report", data={"appSlug": "reflow", "description": TEXT},
                      headers={"Sec-Fetch-Site": "same-origin"})
    assert got.json()["ok"] is True
    assert server.got[0][0]["Authorization"] == "Bearer pk_test" and TEXT.replace(" ", "+").encode() in server.got[0][1]


@pytest.mark.parametrize("headers", [{"Sec-Fetch-Site": "cross-site"}, {"Host": "evil.example"}])
def test_other_web_pages_cannot_use_it(server, client, headers):
    assert client.post("/publik-report", data={"description": TEXT}, headers=headers).status_code == 403
    assert server.got == []


def test_a_report_that_is_too_big_is_refused(server, client):
    got = client.post("/publik-report", content=b"0" * 5_000_001)
    assert got.status_code == 413 and server.got == []
