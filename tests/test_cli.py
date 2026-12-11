from __future__ import annotations

import json
import subprocess

import pytest

from lc_filter.eda.cli import CLIError, CLIClient


def client(tmp_path):
    return CLIClient(tmp_path / "cli.exe", tmp_path / "logs")


def completed(stdout: str, returncode: int = 0, stderr: str = ""):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


def test_cli_rejects_nonzero_exit(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: completed('{"ok":true,"value":{}}', 1))
    with pytest.raises(CLIError, match="CLI failed"):
        client(tmp_path).run(["doctor"], "doctor")


def test_cli_rejects_ok_false(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: completed('{"ok":false,"error":"offline"}'))
    with pytest.raises(CLIError, match="offline"):
        client(tmp_path).run(["doctor"], "doctor")


def test_cli_rejects_non_json(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: completed("hello"))
    with pytest.raises(CLIError, match="non-JSON"):
        client(tmp_path).run(["doctor"], "doctor")


def test_business_stage_error_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: completed(
        '{"ok":true,"value":{"stageError":"Fill failed"}}'))
    with pytest.raises(CLIError, match="Fill failed"):
        client(tmp_path).value(["invoke"], "render")


def test_business_ok_false_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: completed(
        '{"ok":true,"value":{"ok":false,"saved":false}}'))
    with pytest.raises(CLIError, match="failure"):
        client(tmp_path).value(["invoke"], "render")


def test_valid_response_is_logged(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: completed('{"ok":true,"value":{"connected":true}}'))
    value = client(tmp_path).value(["doctor"], "doctor")
    assert value == {"connected": True}
    logs = list((tmp_path / "logs").glob("*.json"))
    assert len(logs) == 1
    assert json.loads(logs[0].read_text())["ok"] is True


def test_timeout_becomes_cli_error(tmp_path, monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("cli", 1)
    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(CLIError, match="cannot execute"):
        client(tmp_path).run(["doctor"], "doctor")
