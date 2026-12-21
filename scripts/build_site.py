from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "python" / "src"
SCRIPTS_DIR = REPO_ROOT / "scripts"
WEB_DIR = REPO_ROOT / "web"
DOCS_DIR = REPO_ROOT / "docs"
DIST_DIR = REPO_ROOT / "dist"
SUITS_DIR = SRC_DIR / "cli" / "assets" / "suits"
WASM_DIR = WEB_DIR / "wasm"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from build_wasm import build_wasm
from cli.card_assets import ensure_suit_pngs
from cli.generate_guide_assets import generate_guide_assets


def build_site(rebuild_wasm: bool = False) -> Path:
    ensure_suit_pngs()
    generate_guide_assets(DOCS_DIR)

    wasm_js = WASM_DIR / "river_solver.js"
    wasm_bin = WASM_DIR / "river_solver.wasm"
    if rebuild_wasm or not wasm_js.exists() or not wasm_bin.exists():
        build_wasm(WASM_DIR)

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    # Copy web app shell files
    for fname in ("index.html", "styles.css", "app.js", "solver.worker.js"):
        src = WEB_DIR / fname
        if not src.exists():
            raise FileNotFoundError(f"Missing web source file: {src}")
        shutil.copy2(src, DIST_DIR / fname)

    # Copy WASM artifacts
    dist_wasm = DIST_DIR / "wasm"
    dist_wasm.mkdir(parents=True, exist_ok=True)
    shutil.copy2(wasm_js, dist_wasm / "river_solver.js")
    shutil.copy2(wasm_bin, dist_wasm / "river_solver.wasm")

    # Copy suit PNG assets
    dist_suits = DIST_DIR / "assets" / "suits"
    dist_suits.mkdir(parents=True, exist_ok=True)
    for png in SUITS_DIR.glob("*.png"):
        shutil.copy2(png, dist_suits / png.name)

    # Copy visual user guide and images
    dist_guide = DIST_DIR / "guide"
    dist_guide_images = dist_guide / "images"
    dist_guide_images.mkdir(parents=True, exist_ok=True)
    shutil.copy2(DOCS_DIR / "user_guide.html", dist_guide / "user_guide.html")
    for png in (DOCS_DIR / "images").glob("*.png"):
        shutil.copy2(png, dist_guide_images / png.name)

    # Disable Jekyll processing on GitHub Pages
    (DIST_DIR / ".nojekyll").write_text("", encoding="ascii")

    print(f"Static site assembled at {DIST_DIR}")
    return DIST_DIR


def main() -> None:
    parser = argparse.ArgumentParser(description="Build River Subgame Solver static WebAssembly site.")
    parser.add_argument("--rebuild-wasm", action="store_true", help="Force rebuilding C++ to WebAssembly.")
    args = parser.parse_args()
    build_site(rebuild_wasm=args.rebuild_wasm)


if __name__ == "__main__":
    main()
