"""Thin, failure-checked wrapper around the EasyEDA Pro CLI."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import subprocess
from typing import Any

DEFAULT_CLI = Path(r"D:\LC_EDA\lceda-pro\lceda-pro.exe")


class CLIError(RuntimeError):
    """A CLI process, response envelope, or extension result failed."""


def forward(path: str | Path) -> str:
    return Path(path).resolve().as_posix()


@dataclass
class CLIClient:
    executable: Path
    log_dir: Path
    timeout: float = 300.0
    _step: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        self.executable = Path(self.executable).resolve()
        self.log_dir = Path(self.log_dir).resolve()
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def run(self, arguments: list[str], label: str, *, text: bool = False) -> dict[str, Any] | str:
        self._step += 1
        stem = f"{self._step:02d}-{label}"
        try:
            completed = subprocess.run(
                [str(self.executable), *arguments],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise CLIError(f"{label}: cannot execute CLI: {exc}") from exc
        raw = completed.stdout.strip()
        if text:
            (self.log_dir / f"{stem}.txt").write_text(raw + "\n", encoding="utf-8")
            if completed.returncode != 0:
                raise CLIError(f"{label}: exit {completed.returncode}: {completed.stderr or raw}")
            return raw
        try:
            envelope = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise CLIError(
                f"{label}: CLI returned non-JSON (exit {completed.returncode}): {raw or completed.stderr}"
            ) from exc
        (self.log_dir / f"{stem}.json").write_text(
            json.dumps(envelope, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        if completed.returncode != 0 or not isinstance(envelope, dict) or envelope.get("ok") is not True:
            raise CLIError(f"{label}: CLI failed: {json.dumps(envelope, ensure_ascii=False)}")
        return envelope

    def value(self, arguments: list[str], label: str, *, text: bool = False) -> dict[str, Any] | str:
        result = self.run(arguments, label, text=text)
        if text:
            return result
        value = result.get("value")
        if not isinstance(value, dict):
            raise CLIError(f"{label}: response value must be an object: {result!r}")
        if value.get("stageError") or value.get("error") or value.get("ok") is False:
            raise CLIError(f"{label}: extension reported failure: {json.dumps(value, ensure_ascii=False)}")
        return value

    def invoke(self, session_id: str, script: Path, args: dict[str, Any], label: str) -> dict[str, Any]:
        return self.value(
            [
                "invoke", "--session", session_id, "--code-file", forward(script),
                "--args", json.dumps(args, ensure_ascii=False, separators=(",", ":")),
                "--timeout", str(int(self.timeout * 1000)),
            ],
            label,
        )

    def open(
        self, path: Path | None = None, label: str = "open", *, headless: bool = False
    ) -> str:
        arguments = ["open"]
        if path is not None:
            arguments += ["--path", forward(path)]
        # Be explicit: headless is opt-in because viewport PNG capture and
        # unattended behavior must be validated separately for each client.
        arguments += ["--headless", "true" if headless else "false"]
        return str(self.value(arguments, label)["sessionId"])

    def close_owned(self, session_id: str, label: str = "close") -> None:
        self.value(["session", "close", "--session", session_id, "--destroy", "true"], label)


def default_executable() -> Path:
    return Path(os.environ.get("LCEDA_CLI", DEFAULT_CLI))
