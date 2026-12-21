from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from PIL import Image

from cli.card_assets import SUIT_FILE_SPECS, ensure_suit_pngs
from cli.subgame_gui import (
    RangeModel,
    SubgameGUI,
    normalize_class_label,
    serialize_subgame_config,
)
from cli.ux_helpers import (
    RANGE_PRESETS,
    SAMPLE_SCENARIOS,
    THEORY_PRIMER_SECTIONS,
    WALKTHROUGH_STEPS,
    describe_node_key,
    format_action_label,
    preview_bet_sizes,
    summarize_range,
)
from games.river_holdem import RiverHoldemConfig, RiverHoldemGame


def test_suit_pngs_exist_and_are_valid_rgba() -> None:
    paths = ensure_suit_pngs()
    assert set(paths.keys()) == set(SUIT_FILE_SPECS.keys())
    for name, path in paths.items():
        assert path.exists(), f"Missing PNG asset: {name} -> {path}"
        with Image.open(path) as img:
            assert img.mode == "RGBA"
            assert img.size == (128, 128)
            alpha_min, alpha_max = img.getchannel("A").getextrema()
            assert alpha_min == 0, f"{name} should have transparent background"
            assert alpha_max > 200, f"{name} should have opaque suit shape"


def test_summarize_range_uniform_and_custom() -> None:
    board = ["Ks", "Th", "7s", "4d", "2s"]
    uniform = summarize_range(board, {}, {})
    assert uniform["is_uniform"] is True
    assert uniform["total_unblocked"] == 1081
    assert uniform["active_combos"] == 1081
    assert uniform["pct_of_unblocked"] == pytest.approx(100.0)
    assert "Uniform" in uniform["status_text"]

    # AA has 6 unblocked combos on Ks Th 7s 4d 2s
    custom = summarize_range(board, {"AA": 1.0}, {})
    assert custom["is_uniform"] is False
    assert custom["active_combos"] == 6
    assert custom["total_unblocked"] == 1081
    assert "Custom Range" in custom["status_text"]

    # KK has only 3 unblocked combos because Ks is on the board
    blocked_kk = summarize_range(board, {"KK": 1.0}, {})
    assert blocked_kk["active_combos"] == 3


def test_preview_bet_sizes() -> None:
    text = preview_bet_sizes(1000, 9500, [0.5, 1.0], include_all_in=True)
    assert "500 (50%)" in text
    assert "1,000 (100%)" in text
    assert "All-in 9,500" in text
    assert "SPR: 9.5x" in text

    no_allin = preview_bet_sizes(1000, 2000, [0.5], include_all_in=False)
    assert "500 (50%)" in no_allin
    assert "All-in" not in no_allin


def test_describe_node_key_paths() -> None:
    root = describe_node_key("root", 1000)
    assert root["actor"] == 0
    assert root["pot"] == 1000
    assert root["to_call"] == 0
    assert "OOP" in root["actor_label"]

    chk = describe_node_key("c", 1000)
    assert chk["actor"] == 1
    assert chk["pot"] == 1000
    assert chk["to_call"] == 0
    assert chk["breadcrumbs"] == ["OOP Check"]

    bet = describe_node_key("c/b500", 1000)
    assert bet["actor"] == 0
    assert bet["pot"] == 1500
    assert bet["to_call"] == 500
    assert bet["pot_odds_pct"] == pytest.approx(500 / 2000 * 100.0)
    assert bet["breadcrumbs"] == ["OOP Check", "IP Bet 500"]

    raise_node = describe_node_key("b500/r2000", 1000)
    assert raise_node["actor"] == 0
    assert raise_node["pot"] == 1000 + 500 + (500 + 2000)
    assert raise_node["to_call"] == 2000

    assert format_action_label("c", 0) == "Check"
    assert format_action_label("c", 500) == "Call 500"
    assert format_action_label("f", 500) == "Fold"
    assert format_action_label("b500", 0) == "Bet 500"
    assert format_action_label("r2000", 500) == "Raise +2,000"


def test_range_presets_are_valid_hand_classes() -> None:
    assert len(RANGE_PRESETS) >= 5
    for name, labels in RANGE_PRESETS.items():
        assert len(labels) > 0, f"Preset {name} is empty"
        for label in labels:
            assert normalize_class_label(label) == label


def test_walkthrough_theory_and_scenarios_populated() -> None:
    assert len(THEORY_PRIMER_SECTIONS) >= 8
    for title, body in THEORY_PRIMER_SECTIONS:
        assert len(title) > 5 and len(body) > 40

    assert len(WALKTHROUGH_STEPS) == 8
    for step in WALKTHROUGH_STEPS:
        for key in ("id", "title", "target", "what_it_does", "theory_note", "try_tip"):
            assert step.get(key), f"Missing {key} in walkthrough step {step}"

    assert len(SAMPLE_SCENARIOS) >= 4
    for sc in SAMPLE_SCENARIOS:
        assert sc.get("name")
        assert sc.get("board")
        assert int(sc["pot"]) > 0
        assert int(sc["stack"]) > 0


def test_html_user_guide_exists_is_ascii_and_all_images_resolve() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    guide_path = repo_root / "docs" / "user_guide.html"
    assert guide_path.exists(), f"Missing HTML guide at {guide_path}"
    raw = guide_path.read_bytes()
    assert raw.isascii(), "docs/user_guide.html must be strictly ASCII"

    text = raw.decode("ascii")
    img_srcs = re.findall(r'<img[^>]+src="([^"]+)"', text)
    assert len(img_srcs) >= 10
    for src in img_srcs:
        resolved = (guide_path.parent / src).resolve()
        assert resolved.exists(), f"Broken image link in user_guide.html: {src} -> {resolved}"


def test_cpp_solver_matches_python_advanced_bet_sizing() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    solver_bin = repo_root / "cpp" / "build" / "river_solver_optimized.exe"
    if not solver_bin.exists():
        pytest.skip("C++ solver binary not built")

    board = ["Ks", "Th", "7d", "4c", "2h"]
    hands_p0 = ["AsAc", "KdQc"]
    hands_p1 = ["AhAd", "QhQd"]
    weights = [1.0, 1.0]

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
    expected_root_actions = py_tokens(root)
    chk_action = py_game.legal_actions(root)[0]
    expected_after_chk = py_tokens(py_game.next_state(root, chk_action))
    lead_action = py_game.legal_actions(root)[1]
    expected_after_lead = py_tokens(py_game.next_state(root, lead_action))

    with tempfile.TemporaryDirectory() as tmp:
        cfg_path = Path(tmp) / "cfg.json"
        strat_path = Path(tmp) / "strat.json"
        cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
        res = subprocess.run(
            [
                str(solver_bin),
                "--config",
                str(cfg_path),
                "--algo",
                "cfr+",
                "--iters",
                "5",
                "--dump-strategy",
                str(strat_path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        assert "tree_nodes:" in res.stdout
        dumped = json.loads(strat_path.read_text(encoding="utf-8"))

    p0_prof = dumped["players"][0]["profile"]
    p1_prof = dumped["players"][1]["profile"]
    assert p0_prof["root"]["actions"] == expected_root_actions
    assert p1_prof["c"]["actions"] == expected_after_chk
    lead_tok = expected_root_actions[1]
    assert p1_prof[lead_tok]["actions"] == expected_after_lead


def test_python_files_are_strictly_ascii() -> None:
    python_root = Path(__file__).resolve().parents[1]
    py_files = list(python_root.rglob("*.py"))
    assert len(py_files) > 0
    for path in py_files:
        raw = path.read_bytes()
        assert raw.isascii(), f"Non-ASCII byte found in {path}"


def test_subgame_gui_lifecycle_and_serialization() -> None:
    import tkinter as tk

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    root.withdraw()
    try:
        gui = SubgameGUI(root)
        # Apply a preset range to player 0 and confirm matrix & summary update
        gui._apply_range_preset(0, "Top 15%")
        assert gui.range_models[0].has_any_weight()
        assert "Custom Range" in gui.range_summary_labels[0].cget("text")

        # Select AA and ensure combo preview populates widgets
        gui._apply_brush(0, 0, 0, drag=True)
        assert len(gui.range_preview_frames[0].winfo_children()) == 6

        # Toggle 4-color deck mode and verify board refreshes cleanly
        gui.four_color.set(True)
        gui._on_toggle_four_color()
        assert gui.card_assets.four_color is True

        # Reset back to uniform
        gui._reset_range(0)
        assert not gui.range_models[0].has_any_weight()
        assert "Uniform" in gui.range_summary_labels[0].cget("text")

        # Verify Walkthrough menu exists in menubar
        menu_labels = []
        end_idx = gui.menubar.index("end")
        if end_idx is not None:
            for i in range(end_idx + 1):
                if gui.menubar.type(i) == "cascade":
                    menu_labels.append(gui.menubar.entrycget(i, "label"))
        assert "Walkthrough" in menu_labels
        assert "Scenarios" in menu_labels

        # Apply a sample scenario and confirm advanced sizing fields populate
        flush_sc = SAMPLE_SCENARIOS[2]
        gui._apply_sample_scenario(flush_sc, auto_solve=False)
        assert gui.oop_first_bets.get() == "0.33,0.75"
        assert gui.ip_first_bets.get() == "0.33,0.75,1.25"

        # Start and close interactive walkthrough cleanly
        gui._start_walkthrough(start_index=4)
        assert gui.walkthrough_window is not None
        gui._close_walkthrough()
        assert gui.walkthrough_window is None

        # Verify serialized JSON schema remains compatible with C++ solver
        config = gui._collect_config()
        payload = serialize_subgame_config(config, gui.range_models)
        assert payload["board"] == ["Ks", "Ts", "7s", "4d", "2c"]
        assert payload["pot"] == 1200
        assert payload["stack"] == 4800
        assert payload["oop_first_bets"] == [0.33, 0.75]
        assert payload["ip_first_bets"] == [0.33, 0.75, 1.25]
        assert len(payload["players"]) == 2
        assert len(payload["players"][0]["hands"]) > 0

        # Reset to default full-range scenario and verify 1,081 uniform combos
        gui._apply_sample_scenario(SAMPLE_SCENARIOS[0], auto_solve=False)
        default_payload = serialize_subgame_config(gui._collect_config(), gui.range_models)
        assert default_payload["board"] == ["Ks", "Th", "7s", "4d", "2s"]
        assert default_payload["pot"] == 1000
        assert default_payload["stack"] == 9500
        assert len(default_payload["players"][0]["hands"]) == 1081
        assert len(default_payload["players"][0]["weights"]) == 1081
    finally:
        root.destroy()


def test_guide_and_walkthrough_scroll_to_bottom_without_clipping() -> None:
    import tkinter as tk
    from tkinter import ttk

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    root.withdraw()
    try:
        gui = SubgameGUI(root)

        # Open Theory & Guide dialog and verify both tabs use scrollable tk.Text widgets
        gui._open_guide_dialog(initial_tab=1)
        root.update_idletasks()
        guide_tops = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
        assert len(guide_tops) == 1
        guide_top = guide_tops[0]
        guide_top.update_idletasks()
        nb = [w for w in guide_top.winfo_children() if isinstance(w, ttk.Notebook)][0]
        assert len(nb.tabs()) == 2

        for tab_idx, expected_sections in ((0, ["1. How a River Subgame Works", "5. Exploring the Solved Strategy"]), (1, [THEORY_PRIMER_SECTIONS[0][0], THEORY_PRIMER_SECTIONS[-1][0]])):
            nb.select(tab_idx)
            guide_top.update_idletasks()
            tab_w = nb.nametowidget(nb.tabs()[tab_idx])
            txt = [w for w in tab_w.winfo_children() if isinstance(w, tk.Text)][0]
            assert txt.cget("wrap") == "word"
            content = txt.get("1.0", "end")
            for heading in expected_sections:
                assert heading in content
            txt.yview_moveto(1.0)
            guide_top.update_idletasks()
            assert txt.yview()[1] == pytest.approx(1.0)

        # Confirm Workflow Guide tab embedded all 4 suit PNG images inline
        tab0 = nb.nametowidget(nb.tabs()[0])
        txt0 = [w for w in tab0.winfo_children() if isinstance(w, tk.Text)][0]
        assert len(txt0._images) == 4  # type: ignore[attr-defined]
        guide_top.destroy()

        # Verify Walkthrough uses scrollable word-wrapped tk.Text and renders step 5 cleanly
        gui._start_walkthrough(start_index=4)
        root.update_idletasks()
        wt = gui.walkthrough_window
        assert wt is not None
        texts = []
        stack = list(wt.winfo_children())
        while stack:
            node = stack.pop()
            if isinstance(node, tk.Text):
                texts.append(node)
            stack.extend(node.winfo_children())
        assert len(texts) == 1
        wt_txt = texts[0]
        assert wt_txt.cget("wrap") == "word"
        wt_body = wt_txt.get("1.0", "end")
        assert WALKTHROUGH_STEPS[4]["theory_note"][:40] in wt_body
        assert WALKTHROUGH_STEPS[4]["try_tip"][:40] in wt_body
        wt_txt.yview_moveto(1.0)
        root.update_idletasks()
        assert wt_txt.yview()[1] == pytest.approx(1.0)
        gui._close_walkthrough()
    finally:
        root.destroy()
