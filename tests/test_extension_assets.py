"""Static contracts for the lowpass-only EasyEDA extension assets.

The stage 5 UI change removed a block of DOM ids and split the versions across
several files.  These checks fail when ``app.js`` starts referencing an id that
``index.html`` no longer defines, when a removed bandpass control creeps back,
or when the version strings drift apart.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTENSION = ROOT / "extension"

REMOVED_TOKENS = (
    "topology",
    "bandpassFields",
    "centerGHz",
    "fbwPercent",
    "minGapMm",
    "maxGapMm",
    "updateTopology",
    "parallel_coupled_bandpass",
)

ID_PATTERN = re.compile(r'\bid="([^"]+)"')
DOLLAR_PATTERN = re.compile(r"\$\('([^']+)'\)")
FIELDS_PATTERN = re.compile(r"const fields = \[(.*?)\];", re.S)


def _read(name: str) -> str:
    return (EXTENSION / name).read_text(encoding="utf-8")


def _html_ids(html: str) -> set[str]:
    return set(ID_PATTERN.findall(html))


def test_iframe_uses_only_defined_dom_ids() -> None:
    html = _read("iframe/index.html")
    app = _read("iframe/app.js")
    ids = _html_ids(html)

    assert len(ids) == len(ID_PATTERN.findall(html))
    fields = FIELDS_PATTERN.search(app)
    assert fields is not None
    field_ids = set(re.findall(r"'([^']+)'", fields.group(1)))
    used_ids = set(DOLLAR_PATTERN.findall(app))

    assert field_ids
    assert field_ids <= ids
    assert used_ids <= ids


def test_iframe_has_no_bandpass_controls_left() -> None:
    html = _read("iframe/index.html")
    app = _read("iframe/app.js")

    for token in REMOVED_TOKENS:
        assert token not in html, token
        assert token not in app, token


def test_extension_versions_and_description_agree() -> None:
    manifest = json.loads(_read("extension.json"))
    package = json.loads(_read("package.json"))
    lock = json.loads(_read("package-lock.json"))
    core = json.loads(_read("core/package.json"))
    source = _read("src/index.js")
    html = _read("iframe/index.html")

    version = manifest["version"]
    assert version == package["version"]
    assert version == lock["version"] == lock["packages"][""]["version"]
    assert version == core["version"]
    runtime = re.search(r"const EXTENSION_VERSION = '([^']+)';", source)
    assert runtime is not None and runtime.group(1) == version
    display = re.search(r'<span class="version">v([^<]+)</span>', html)
    assert display is not None and display.group(1) == version

    description = manifest["description"]
    assert "带通" not in description
    assert "平行耦合" not in description
    assert "bandpass" not in description.lower()
