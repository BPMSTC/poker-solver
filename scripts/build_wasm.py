from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
CPP_SRC_DIR = REPO_ROOT / "cpp" / "src"
OUT_DIR = REPO_ROOT / "web" / "wasm"
EM_CACHE_ROOT = REPO_ROOT / ".emscripten_cache"

CPP_SOURCES = [
    "cards.cpp",
    "river_game.cpp",
    "vector_eval.cpp",
    "mccfr.cpp",
    "subgame_config.cpp",
    "trainer.cpp",
    "wasm_api.cpp",
]

EXPORTED_FUNCTIONS = [
    "_wasm_init_session",
    "_wasm_step_session",
    "_wasm_export_strategy",
    "_wasm_free_session",
]

EXPORTED_RUNTIME_METHODS = [
    "ccall",
    "UTF8ToString",
]


def _discover_dotnet_emscripten() -> Tuple[Path, Dict[str, str]] | None:
    """Locate Microsoft .NET bundled Emscripten SDK on Windows."""
    packs_root = Path(r"C:\Program Files\dotnet\packs")
    if not packs_root.exists():
        return None

    sdk_packs = sorted(packs_root.glob("Microsoft.NET.Runtime.Emscripten.*.Sdk.win-x64"))
    if not sdk_packs:
        return None
    sdk_pack = sdk_packs[-1]
    sdk_versions = sorted([p for p in sdk_pack.iterdir() if p.is_dir()])
    if not sdk_versions:
        return None
    sdk_tools = sdk_versions[-1] / "tools"
    empp = sdk_tools / "emscripten" / "em++.bat"
    if not empp.exists():
        return None

    node_exe = shutil.which("node")
    if not node_exe:
        node_packs = sorted(packs_root.glob("Microsoft.NET.Runtime.Emscripten.*.Node.win-x64"))
        if node_packs:
            node_vers = sorted([p for p in node_packs[-1].iterdir() if p.is_dir()])
            if node_vers:
                candidate = node_vers[-1] / "tools" / "bin" / "node.exe"
                if candidate.exists():
                    node_exe = str(candidate)

    python_exe = sys.executable
    py_packs = sorted(packs_root.glob("Microsoft.NET.Runtime.Emscripten.*.Python.win-x64"))
    if py_packs:
        py_vers = sorted([p for p in py_packs[-1].iterdir() if p.is_dir()])
        if py_vers:
            candidate = py_vers[-1] / "tools" / "python.exe"
            if candidate.exists():
                python_exe = str(candidate)

    EM_CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    cache_dir = EM_CACHE_ROOT / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    config_path = EM_CACHE_ROOT / "em_config"

    def posix(p: str | Path) -> str:
        return str(p).replace("\\", "/")

    config_text = "\n".join(
        [
            f"EMSCRIPTEN_ROOT = '{posix(sdk_tools / 'emscripten')}'",
            f"LLVM_ROOT = '{posix(sdk_tools / 'bin')}'",
            f"BINARYEN_ROOT = '{posix(sdk_tools)}'",
            f"NODE_JS = '{posix(node_exe or 'node')}'",
            f"PYTHON = '{posix(python_exe)}'",
            f"CACHE = '{posix(cache_dir)}'",
            "COMPILER_ENGINE = NODE_JS",
            "JS_ENGINES = [NODE_JS]",
            "",
        ]
    )
    config_path.write_text(config_text, encoding="ascii")

    env = dict(os.environ)
    env["EM_CONFIG"] = str(config_path)
    env["EM_CACHE"] = str(cache_dir)
    env["EMSDK_PYTHON"] = python_exe
    if node_exe:
        env["EMSDK_NODE"] = node_exe
    env["PATH"] = (
        f"{Path(python_exe).parent}{os.pathsep}"
        f"{sdk_tools / 'bin'}{os.pathsep}"
        f"{sdk_tools / 'emscripten'}{os.pathsep}"
        f"{env.get('PATH', '')}"
    )
    return empp, env


def find_empp() -> Tuple[Path, Dict[str, str]]:
    found = shutil.which("em++")
    if found:
        return Path(found), dict(os.environ)
    dotnet = _discover_dotnet_emscripten()
    if dotnet is not None:
        return dotnet
    raise RuntimeError(
        "Could not find 'em++'. Install Emscripten (emsdk) or add em++ to PATH."
    )


def build_wasm(out_dir: Path | None = None) -> Path:
    target_dir = Path(out_dir) if out_dir is not None else OUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    empp, env = find_empp()
    out_js = target_dir / "river_solver.js"

    sources = [str(CPP_SRC_DIR / name) for name in CPP_SOURCES]
    exported_fns = json.dumps(EXPORTED_FUNCTIONS, separators=(",", ":"))
    exported_rt = json.dumps(EXPORTED_RUNTIME_METHODS, separators=(",", ":"))

    cmd: List[str] = [
        str(empp),
        "-std=c++17",
        "-O3",
        "-DNDEBUG",
        "-fexceptions",
        "-I",
        str(CPP_SRC_DIR),
        *sources,
        "-o",
        str(out_js),
        "-s",
        "WASM=1",
        "-s",
        "ALLOW_MEMORY_GROWTH=1",
        "-s",
        "INITIAL_MEMORY=67108864",
        "-s",
        "MODULARIZE=1",
        "-s",
        "EXPORT_NAME=createRiverSolverModule",
        "-s",
        "ENVIRONMENT=web,worker,node",
        "-s",
        f"EXPORTED_FUNCTIONS={exported_fns}",
        "-s",
        f"EXPORTED_RUNTIME_METHODS={exported_rt}",
    ]

    print(f"Building WASM with: {empp}")
    subprocess.run(cmd, env=env, check=True)
    out_wasm = target_dir / "river_solver.wasm"
    if not out_js.exists() or not out_wasm.exists():
        raise RuntimeError(f"Expected WASM artifacts missing under {target_dir}")
    print(f"Built {out_js} ({out_js.stat().st_size:,} bytes)")
    print(f"Built {out_wasm} ({out_wasm.stat().st_size:,} bytes)")
    return out_js


if __name__ == "__main__":
    build_wasm()
