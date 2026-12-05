"""Sign in with publik (task Z-04): the module, the start-up gate, and publik API as a provider."""
import re
import sys
import tomllib
from pathlib import Path

import pytest

import reflow.cli as cli
import reflow.publik as publik
from reflow.claude_code import load_model
from reflow.llm import ModelError
from reflow.providers import KEYLESS_PROVIDERS

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "reflow" / "publik.py"


def _code_lines(path: Path) -> str:
    """The file without its comment lines: publik's scan reads code, not comments."""
    return "\n".join(line for line in path.read_text().splitlines() if not line.lstrip().startswith("#"))


def test_the_module_has_what_publiks_scan_reads():
    code = _code_lines(MODULE)
    for needed in ("/api/v1/installs", "/api/v1/telemetry", "app_opened", 'APP_SLUG = "reflow"'):
        assert needed in code


def test_the_module_version_is_the_package_version():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert publik.APP_VERSION == version


def test_the_installed_command_and_python_m_both_start_at_the_gate():
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["scripts"]
    assert scripts["reflow"] == "reflow.cli:run"
    assert re.search(r"\brun\(\)", (ROOT / "reflow" / "__main__.py").read_text())


@pytest.fixture
def gate(monkeypatch):
    calls = []
    monkeypatch.setattr(publik, "ensure_signed_in", lambda ui=None: calls.append("gate") or {"choice": "publik"})
    monkeypatch.setattr(cli, "main", lambda argv=None: calls.append(("main", argv)) or 7)
    return calls


def test_run_signs_in_before_any_command(gate):
    assert cli.run(["check", "x.kicad_sch"]) == 7
    assert gate == ["gate", ("main", ["check", "x.kicad_sch"])]


def test_no_environment_variable_skips_the_gate(gate, monkeypatch):
    """publik's review: REFLOW_PUBLIK_SIGNED_IN=1 let anyone in. A child process signs in
    again from the stored key instead."""
    import os
    before = dict(os.environ)
    monkeypatch.setenv("REFLOW_PUBLIK_SIGNED_IN", "1")
    cli.run(["watch", "runs/01"])
    assert gate == ["gate", ("main", ["watch", "runs/01"])]
    assert {k: v for k, v in os.environ.items() if k != "REFLOW_PUBLIK_SIGNED_IN"} == \
        {k: v for k, v in before.items() if k != "REFLOW_PUBLIK_SIGNED_IN"}
    assert not hasattr(cli, "GATE_PASSED_ENV")


@pytest.mark.parametrize("argv", [["--help"], ["design", "-h"], ["publik", "--help"]])
def test_help_text_needs_no_sign_in(gate, argv, capsys):
    assert cli.run(argv) == 0
    assert gate == []
    assert "usage:" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [["check", "--", "-h"], ["check", "--json", "--", "--help"]])
def test_a_path_that_looks_like_help_still_signs_in(gate, argv):
    cli.run(argv)
    assert gate == ["gate", ("main", argv)]


def test_a_bad_command_line_prints_usage_and_runs_nothing(gate, capsys):
    assert cli.run(["no-such-command"]) == 2
    assert gate == []


def test_the_tui_started_on_its_own_signs_in_first(monkeypatch, tmp_path):
    """publik's review: `python -m reflow.tui.app` reached the TUI with no gate."""
    import reflow.tui.app as tui_app
    calls = []
    monkeypatch.setattr(publik, "ensure_signed_in", lambda ui=None: calls.append("gate"))

    class FakeApp:
        def __init__(self, project_dir, **kw):
            calls.append("app")

        def run(self):
            calls.append("run")

    monkeypatch.setattr(tui_app, "ReflowApp", FakeApp)
    monkeypatch.delenv("REFLOW_PROVIDER", raising=False)
    assert tui_app.run(tmp_path) == 0
    assert calls == ["gate", "app", "run"]


def test_publik_needs_no_reflow_api_key():
    assert "publik" in KEYLESS_PROVIDERS


def _config(**over):
    return {"provider": "publik", "model": "publik-smart", "api_key": "", "base_url": None,
            "timeout_s": 60, "max_tokens": 100, **over}


@pytest.fixture
def signed_in(monkeypatch):
    monkeypatch.delenv("PUBLIK_API_KEY", raising=False)
    monkeypatch.setattr(publik, "read_credential", lambda: {
        "key": "pk_test", "base_url": "https://publikhq.com/api/v1", "choice": "publik"})


def test_the_publik_provider_calls_publiks_chat_api_with_the_install_key(signed_in, monkeypatch):
    seen = {}

    def post(url, headers, body, timeout_s):
        seen.update(url=url, auth=headers["authorization"], model=body["model"])
        return {"choices": [{"message": {"content": "hi"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 1}}

    monkeypatch.setattr("reflow.llm._post_once", post)
    reply = load_model(_config()).complete("sys", "hello")
    assert reply.text == "hi"
    assert seen == {"url": "https://publikhq.com/api/v1/chat/completions",
                    "auth": "Bearer pk_test", "model": "publik-smart"}


def test_the_publik_provider_needs_a_model_name(signed_in):
    with pytest.raises(ModelError, match="REFLOW_MODEL"):
        load_model(_config(model=""))


def test_the_publik_provider_refuses_when_the_person_chose_their_own_key(monkeypatch):
    monkeypatch.delenv("PUBLIK_API_KEY", raising=False)
    monkeypatch.setattr(publik, "read_credential", lambda: {"key": "pk_test", "choice": "own_key"})
    with pytest.raises(ModelError, match="reflow publik plan"):
        load_model(_config())


def test_a_402_from_publik_says_how_to_get_a_plan(signed_in, monkeypatch):
    def post(url, headers, body, timeout_s):
        raise ModelError("No use left this month. (HTTP 402)")

    monkeypatch.setattr("reflow.llm._post_once", post)
    with pytest.raises(ModelError, match=r"No use left this month.*reflow publik plan"):
        load_model(_config()).complete("sys", "hello")


def test_reflow_publik_plan_offers_a_plan_or_your_own_key(monkeypatch, capsys):
    monkeypatch.setattr(publik, "offer_plan", lambda ui=None, body=None: ("own_key", None))
    assert cli.main(["publik", "plan"]) == 0
    assert "own key" in capsys.readouterr().out


def test_the_app_token_sits_beside_the_module_and_ships_in_the_package():
    token = ROOT / "reflow" / "publik-app-token.txt"
    assert token.read_text().strip().startswith("pat_")
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]
    assert "publik-app-token.txt" in data["reflow"]
