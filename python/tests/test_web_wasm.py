from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "python" / "src"
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from games.river_holdem import RiverHoldemConfig, RiverHoldemGame


def test_web_scripts_and_workflow_are_strictly_ascii() -> None:
    targets = [
        REPO_ROOT / "web",
        REPO_ROOT / "scripts",
        REPO_ROOT / ".github" / "workflows",
    ]
    checked = 0
    for root in targets:
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix in (".py", ".js", ".css", ".html", ".yml", ".yaml"):
                checked += 1
                assert path.read_bytes().isascii(), f"Non-ASCII byte found in {path}"
    assert checked >= 7


def test_dist_bundle_contains_required_assets() -> None:
    wasm_bin = REPO_ROOT / "web" / "wasm" / "river_solver.wasm"
    if not wasm_bin.exists():
        pytest.skip("WASM module not built yet")

    from build_site import build_site

    dist_dir = build_site(rebuild_wasm=False)
    required = [
        "index.html",
        "styles.css",
        "app.js",
        "solver.worker.js",
        "wasm/river_solver.js",
        "wasm/river_solver.wasm",
        "assets/suits/spade.png",
        "assets/suits/heart.png",
        "assets/suits/diamond.png",
        "assets/suits/club.png",
        "assets/suits/diamond_4c.png",
        "assets/suits/club_4c.png",
        "guide/user_guide.html",
        "guide/images/app_layout_map.png",
        ".nojekyll",
    ]
    for rel in required:
        assert (dist_dir / rel).exists(), f"Missing dist asset: {rel}"


def test_wasm_solver_matches_python_and_converges() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not available")
    wasm_js = REPO_ROOT / "dist" / "wasm" / "river_solver.js"
    if not wasm_js.exists():
        wasm_js = REPO_ROOT / "web" / "wasm" / "river_solver.js"
    if not wasm_js.exists():
        pytest.skip("WASM module not built yet")

    board = ["Ks", "Th", "7d", "4c", "2h"]
    hands_p0 = ["AsAc", "KdQc", "AhJh"]
    hands_p1 = ["AhAd", "QhQd", "JsJc"]
    weights = [1.0, 1.0, 1.0]

    cfg = {
        "board": board,
        "pot": 1000,
        "stack": 3000,
        "bet_sizes": [0.5],
        "oop_first_bets": [0.33],
        "ip_first_bets": [0.75],
        "oop_first_raises": [1.0],
        "ip_first_raises": [1.5],
        "oop_next_raises": [0.5],
        "ip_next_raises": [0.5],
        "include_all_in": True,
        "max_raises": 2,
        "players": [
            {"hands": hands_p0, "weights": weights},
            {"hands": hands_p1, "weights": weights},
        ],
    }

    py_game = RiverHoldemGame(
        RiverHoldemConfig(
            board=board,
            pot=1000,
            stacks=(3000, 3000),
            bet_sizes=(0.5,),
            oop_first_bets=(0.33,),
            ip_first_bets=(0.75,),
            oop_first_raises=(1.0,),
            ip_first_raises=(1.5,),
            oop_next_raises=(0.5,),
            ip_next_raises=(0.5,),
            include_all_in=True,
            max_raises=2,
            ranges=(hands_p0, hands_p1),
            range_weights=(weights, weights),
        )
    )

    def py_tokens(state):
        return [
            a.label if a.label in ("c", "f") else f"{a.label}{a.amount}"
            for a in py_game.legal_actions(state)
        ]

    root = py_game.initial_state()
    expected_root = py_tokens(root)
    chk_action = py_game.legal_actions(root)[0]
    expected_chk = py_tokens(py_game.next_state(root, chk_action))
    lead_action = py_game.legal_actions(root)[1]
    expected_lead = py_tokens(py_game.next_state(root, lead_action))

    js_script = r"""
const fs = require('fs');
const path = require('path');
const createModule = require(process.argv[1]);
const wasmPath = path.join(path.dirname(process.argv[1]), 'river_solver.wasm');
const cfgJson = process.argv[2];
createModule({ wasmBinary: fs.readFileSync(wasmPath) }).then((mod) => {
  const call = (name, types, args) => JSON.parse(mod.UTF8ToString(mod.ccall(name, 'number', types, args)));
  const init = call('wasm_init_session', ['string', 'string', 'number'], [cfgJson, 'cfr+', 7]);
  const s1 = call('wasm_step_session', ['number', 'number'], [5, 1]);
  const s2 = call('wasm_step_session', ['number', 'number'], [95, 1]);
  const exp = call('wasm_export_strategy', [], []);
  mod.ccall('wasm_free_session', null, [], []);
  console.log(JSON.stringify({ init, s1, s2, exp }));
}).catch((err) => {
  console.error(err);
  process.exit(1);
});
"""

    res = subprocess.run(
        [node, "-e", js_script, str(wasm_js), json.dumps(cfg)],
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(res.stdout)
    assert payload["init"]["ok"] is True
    assert payload["s1"]["ok"] is True and payload["s1"]["evaluated"] is True
    assert payload["s2"]["ok"] is True and payload["s2"]["evaluated"] is True
    assert payload["s2"]["iters"] == 100
    assert payload["s2"]["exp_chips"] <= payload["s1"]["exp_chips"] + 1e-3

    exp = payload["exp"]
    assert exp["ok"] is True
    p0_prof = exp["players"][0]["profile"]
    p1_prof = exp["players"][1]["profile"]
    assert p0_prof["root"]["actions"] == expected_root
    assert p1_prof["c"]["actions"] == expected_chk
    lead_tok = expected_root[1]
    assert p1_prof[lead_tok]["actions"] == expected_lead

    # Verify probabilities sum to 1.0 across every exported hand row
    for player in (0, 1):
        for node_data in exp["players"][player]["profile"].values():
            for row in node_data["strategy"]:
                assert sum(row) == pytest.approx(1.0, abs=1e-4)

    # Verify node metadata and reach arrays exist
    assert len(exp["nodes"]) > 0
    assert exp["nodes"][0]["key"] == "root"
    assert len(exp["nodes"][0]["reach"]) == len(exp["players"][0]["hands"])
