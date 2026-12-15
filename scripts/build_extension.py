"""Package the EasyEDA Pro extension into a .eext archive.

The IFrame HTML is emitted with its CSS and JavaScript inlined. This matches the
client's resource-loading behavior and avoids path/CSP differences between EDA
versions.

Usage:
    cd extension
    npm install
    npm run build:iframe
    cd ..
    uv run python scripts/build_extension.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "extension"
OUTPUT_DIR = ROOT / "build" / "extension"
IFRAME_DIR = SOURCE / "iframe"


def _check_iframe_bundle_fresh() -> None:
    bundle = IFRAME_DIR / "bundle.js"
    if not bundle.is_file():
        raise FileNotFoundError(bundle)
    dependencies = [IFRAME_DIR / "app.js"]
    for directory in ("core", "eda"):
        dependencies.extend(
            path for path in (SOURCE / directory).rglob("*.js")
            if ".test." not in path.name
        )
    newest = max(dependencies, key=lambda path: path.stat().st_mtime_ns)
    if newest.stat().st_mtime_ns > bundle.stat().st_mtime_ns:
        raise ValueError(
            f"iframe/bundle.js is older than {newest.relative_to(SOURCE).as_posix()}; "
            "run `npm run build:iframe` before packaging"
        )


def _inline_iframe() -> bytes:
    _check_iframe_bundle_fresh()
    html = (SOURCE / "iframe" / "index.html").read_text(encoding="utf-8")
    css = (SOURCE / "iframe" / "styles.css").read_text(encoding="utf-8")
    js = (SOURCE / "iframe" / "bundle.js").read_text(encoding="utf-8")
    html = html.replace('<link rel="stylesheet" href="./styles.css" />', f"<style>\n{css}\n</style>")
    html = html.replace('<script src="./bundle.js"></script>', f"<script>\n{js}\n</script>")
    if "./styles.css" in html or "./bundle.js" in html:
        raise ValueError("IFrame asset placeholders were not replaced")
    return html.encode("utf-8")


def collect_files() -> list[tuple[str, bytes]]:
    config = json.loads((SOURCE / "extension.json").read_text(encoding="utf-8"))
    if not re.fullmatch(r"[a-z0-9]{32}", config.get("uuid", "")):
        raise ValueError("extension.json must contain a stable 32-character lowercase uuid")
    if not re.fullmatch(r"[a-z0-9-]{5,30}", config.get("name", "")):
        raise ValueError("extension.json name must be 5-30 lowercase letters, digits, or hyphens")

    files: list[tuple[str, bytes]] = [("extension.json", (SOURCE / "extension.json").read_bytes())]
    entry = SOURCE / "src" / "index.js"
    if not entry.is_file():
        raise FileNotFoundError(entry)
    files.append(("dist/index.js", entry.read_bytes()))

    for directory in ("core", "eda"):
        for path in sorted((SOURCE / directory).rglob("*")):
            if not path.is_file() or path.suffix not in {".js", ".mjs"}:
                continue
            if ".test." in path.name:
                continue
            files.append((path.relative_to(SOURCE).as_posix(), path.read_bytes()))

    files.append(("iframe/index.html", _inline_iframe()))
    required = {name for name, _ in files}
    for name in ("dist/index.js", "core/index.js", "eda/render.js", "iframe/index.html"):
        if name not in required:
            raise FileNotFoundError(f"required extension asset is missing: {name}")
    return files


def main() -> None:
    files = collect_files()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    config = json.loads((SOURCE / "extension.json").read_text(encoding="utf-8"))
    output = OUTPUT_DIR / f"{config['name']}_v{config['version']}.eext"
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in files:
            archive.writestr(name, data)
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    print(json.dumps({
        "ok": True,
        "extension": str(output.resolve()),
        "files": len(files),
        "bytes": output.stat().st_size,
        "sha256": digest,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
