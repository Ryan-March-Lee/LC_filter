"""Stage-three acceptance: DRC evidence, exports, and artifact validation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
from typing import Any
import zipfile

from .cli import CLIClient, CLIError

TEMPLATES = Path(__file__).resolve().parent / "templates"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class AcceptanceError(CLIError):
    """A DRC or export acceptance check failed."""


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run_drc(
    client: CLIClient,
    session_id: str,
    project_dir: Path,
) -> dict[str, Any]:
    """Run a non-interactive detailed PCB DRC and retain the complete result."""
    result = client.invoke(session_id, TEMPLATES / "run_drc.js", {}, "drc")
    state = result.get("state")
    if state not in {"passed", "failed"}:
        raise AcceptanceError(f"DRC did not produce a complete result: {result}")
    if result.get("failedItems") != 0:
        raise AcceptanceError(f"DRC result is incomplete: {result}")
    if not isinstance(result.get("violations"), list):
        raise AcceptanceError("DRC result has no violation list")
    total = result.get("totalCount")
    if not isinstance(total, int) or isinstance(total, bool) or total != len(result["violations"]):
        raise AcceptanceError(f"DRC violation count is inconsistent: {result}")
    if state == "passed" and total != 0:
        raise AcceptanceError(f"DRC passed with violations: {result}")
    if state == "failed" and total == 0:
        raise AcceptanceError(f"DRC failed without violation details: {result}")
    result["passed"] = state == "passed"
    _write_json(project_dir.parent / "drc.json", result)
    return result


def inspect_png(path: Path) -> dict[str, Any]:
    """Check the PNG signature, IHDR dimensions, and trailing IEND marker."""
    if not path.is_file():
        raise AcceptanceError(f"PNG is missing: {path}")
    data = path.read_bytes()
    if len(data) < 33 or not data.startswith(PNG_SIGNATURE) or data[12:16] != b"IHDR":
        raise AcceptanceError(f"PNG signature/IHDR is invalid: {path}")
    width, height = struct.unpack(">II", data[16:24])
    if width == 0 or height == 0:
        raise AcceptanceError(f"PNG has zero dimensions: {path}")
    if data[-8:-4] != b"IEND":
        raise AcceptanceError(f"PNG has no IEND chunk: {path}")
    return _artifact_metadata(path, kind="png", width=width, height=height)


def inspect_gerber(
    path: Path, *, expect_drill: bool, required_suffixes: tuple[str, ...] = (".gko",)
) -> dict[str, Any]:
    """Require a valid ZIP with non-empty Gerber/drill payloads and safe names."""
    if not path.is_file():
        raise AcceptanceError(f"Gerber archive is missing: {path}")
    try:
        with zipfile.ZipFile(path) as archive:
            bad = archive.testzip()
            if bad is not None:
                raise AcceptanceError(f"Gerber ZIP has a corrupt entry: {bad}")
            entries = []
            payloads = []
            for info in archive.infolist():
                name = info.filename
                pure = Path(name)
                if info.is_dir():
                    continue
                if pure.is_absolute() or ".." in pure.parts or "\\" in name:
                    raise AcceptanceError(f"Unsafe Gerber ZIP entry: {name}")
                if info.file_size == 0:
                    raise AcceptanceError(f"Empty Gerber ZIP entry: {name}")
                if archive.read(info).strip():
                    payloads.append(name)
                entries.append({"name": name, "bytes": info.file_size})
            drills = [name for name in payloads if is_drill_file(name)]
            if not entries or not payloads:
                raise AcceptanceError("Gerber ZIP contains no non-empty payload")
            # Require the layers actually used by this layout, plus the outline,
            # so an unrelated ZIP cannot pass and unused layers are not demanded.
            names = {Path(name).name.lower() for name in payloads}
            missing = [suffix for suffix in required_suffixes
                       if not any(name.endswith(suffix) for name in names)]
            if missing and not any(name.endswith(".gbr") for name in names):
                raise AcceptanceError(f"Gerber ZIP is missing copper/outline layers: {missing}")
            if expect_drill and not drills:
                raise AcceptanceError("Gerber ZIP has no non-empty drill file for layout vias")
    except zipfile.BadZipFile as exc:
        raise AcceptanceError(f"Gerber output is not a valid ZIP: {path}") from exc
    return _artifact_metadata(
        path, kind="gerber_zip", entries=entries, payloads=payloads,
        drill_files=drills,
    )


def is_drill_file(name: str) -> bool:
    path = Path(name)
    return path.suffix.lower() in {".drl", ".txt", ".xln"} and "drill" in path.stem.lower()


def _artifact_metadata(path: Path, **extra: Any) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": path.resolve().as_posix(),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        **extra,
    }


def export_artifacts(
    client: CLIClient,
    session_id: str,
    output_dir: Path,
    plan: dict[str, Any],
    *,
    headless: bool,
) -> dict[str, Any]:
    """Export current-view PNG and Gerber without overwriting same-name files."""
    png_path = output_dir / "preview.png"
    gerber_path = output_dir / "gerber.zip"
    for path in (png_path, gerber_path):
        if path.exists():
            raise AcceptanceError(f"Refusing to overwrite existing export: {path}")
    result = client.invoke(
        session_id,
        TEMPLATES / "export_layout.js",
        {"pngPath": png_path.resolve().as_posix(), "gerberPath": gerber_path.resolve().as_posix(),
         "fileName": f"{plan['name']}-gerber", "headless": headless},
        "export",
    )
    png = inspect_png(png_path)
    layer_suffixes = {1: ".gtl", 2: ".gbl", 3: ".gto", 4: ".gbo"}
    required = {".gko"}
    required.update(layer_suffixes[item["layer"]] for item in plan["copper"])
    required.update(layer_suffixes[item["layer"]] for item in plan["texts"])
    gerber = inspect_gerber(
        gerber_path, expect_drill=bool(plan["vias"]),
        required_suffixes=tuple(sorted(required)),
    )
    for artifact, key in ((png, "pngBytes"), (gerber, "gerberBytes")):
        if result.get(key) != artifact["bytes"]:
            raise AcceptanceError(
                f"Export byte count mismatch for {artifact['path']}: "
                f"reported {result.get(key)}, found {artifact['bytes']}"
            )
    return {"png": png, "gerber": gerber, "headless": headless}
