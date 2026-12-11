from __future__ import annotations

import json
from pathlib import Path
import struct
import zipfile

import pytest

from lc_filter.eda.acceptance import AcceptanceError, export_artifacts, inspect_gerber, inspect_png, run_drc


def png_bytes(width=20, height=10):
    return (
        b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR"
        + struct.pack(">II", width, height) + b"\x08\x02\x00\x00\x00" + b"\x00\x00\x00\x00"
        + b"\x00\x00\x00\x00IEND" + b"\x00\x00\x00\x00"
    )


def gerber_zip(path: Path, *, drill=True, suffix=".gtl"):
    with zipfile.ZipFile(path, "w") as archive:
        for layer in (suffix, ".gbl", ".gko"):
            archive.writestr(f"board{layer}", "G04 copper*\nM02*\n")
        if drill:
            archive.writestr("Drill_PTH_Through.drl", "M48\nM30\n")


def test_png_requires_signature_ihdr_dimensions_and_iend(tmp_path):
    png = tmp_path / "preview.png"
    png.write_bytes(png_bytes())
    assert inspect_png(png)["width"] == 20
    png.write_bytes(b"not a png")
    with pytest.raises(AcceptanceError, match="signature"):
        inspect_png(png)


def test_gerber_requires_nonempty_payloads_and_drill_for_vias(tmp_path):
    archive = tmp_path / "gerber.zip"
    gerber_zip(archive)
    assert len(inspect_gerber(archive, expect_drill=True)["payloads"]) == 4
    with pytest.raises(AcceptanceError, match="drill"):
        inspect_gerber(_make_zip(tmp_path / "no-drill.zip", drill=False), expect_drill=True)


def _make_zip(path, *, drill):
    gerber_zip(path, drill=drill)
    return path


def test_gerber_does_not_require_unused_layers_or_count_readme_as_drill(tmp_path):
    archive = tmp_path / "top-only.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("Gerber_TopLayer.GTL", "G04 top*\nM02*\n")
        output.writestr("Gerber_BoardOutlineLayer.GKO", "G04 outline*\nM02*\n")
        output.writestr("readme.txt", "not a drill file\n")
    metadata = inspect_gerber(archive, expect_drill=False, required_suffixes=(".gtl", ".gko"))
    assert metadata["drill_files"] == []
    with pytest.raises(AcceptanceError, match="missing"):
        inspect_gerber(archive, expect_drill=False, required_suffixes=(".gtl", ".gbl", ".gko"))


def test_gerber_rejects_bad_zip_and_unsafe_entries(tmp_path):
    archive = tmp_path / "bad.zip"
    archive.write_bytes(b"not zip")
    with pytest.raises(AcceptanceError, match="valid ZIP"):
        inspect_gerber(archive, expect_drill=False)
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("../escape.gtl", "G04 bad*")
    with pytest.raises(AcceptanceError, match="Unsafe"):
        inspect_gerber(archive, expect_drill=False)


class DRCClient:
    def __init__(self, result):
        self.result = result

    def invoke(self, session, script, args, label):
        assert script.name == "run_drc.js"
        return self.result


def test_drc_result_is_persisted_and_counts_checked(tmp_path):
    result = {"state": "failed", "failedItems": 0, "totalCount": 1,
              "violations": [{"rule": "clearance"}], "checkedAt": 123}
    output = run_drc(DRCClient(result), "session", tmp_path / "project")
    assert output["passed"] is False
    assert json.loads((tmp_path / "drc.json").read_text(encoding="utf-8"))["violations"][0]["rule"] == "clearance"


@pytest.mark.parametrize("result", [
    {"state": "incomplete", "failedItems": 1, "totalCount": 0, "violations": []},
    {"state": "passed", "failedItems": 0, "totalCount": 1, "violations": []},
    {"state": "failed", "failedItems": 0, "totalCount": 0, "violations": []},
])
def test_incomplete_or_inconsistent_drc_is_rejected(tmp_path, result):
    with pytest.raises(AcceptanceError):
        run_drc(DRCClient(result), "session", tmp_path / "project")


def test_export_refuses_same_name_overwrite_before_invoking(tmp_path):
    (tmp_path / "preview.png").write_bytes(png_bytes())
    with pytest.raises(AcceptanceError, match="Refusing to overwrite"):
        export_artifacts(DRCClient({}), "session", tmp_path, {"name": "board", "vias": []}, headless=True)
