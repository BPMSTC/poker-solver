from __future__ import annotations

import ctypes
import json
import os
import random
import re
import signal
import subprocess
import sys
import tempfile
import threading
import webbrowser
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple

import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from algorithms.vector_eval import profile_strategy
from cli.card_assets import CardAssetManager, SUIT_LABELS, suit_color
from cli.generate_guide_assets import DEFAULT_DOCS_DIR, generate_guide_assets
from cli.ux_helpers import (
    ALGORITHM_INFO,
    BET_SIZE_PRESETS,
    QUICK_GUIDE_SECTIONS,
    RANGE_PRESETS,
    SAMPLE_SCENARIOS,
    THEORY_PRIMER_SECTIONS,
    WALKTHROUGH_STEPS,
    Tooltip,
    describe_hand_class,
    describe_node_key,
    format_action_label,
    preview_bet_sizes,
    summarize_range,
)
from games.river_holdem import Action, RiverHoldemConfig, RiverHoldemGame, RiverState

RANKS = "23456789TJQKA"
SUITS = "shdc"
HAND_ORDER = [f"{r}{s}" for r in RANKS for s in SUITS]
HAND_INDEX = {card: idx for idx, card in enumerate(HAND_ORDER)}
HAND_COMBOS = [
    f"{HAND_ORDER[i]}{HAND_ORDER[j]}"
    for i in range(len(HAND_ORDER))
    for j in range(i + 1, len(HAND_ORDER))
]
RANK_GRID = list("AKQJT98765432")
RANK_INDEX = {rank: idx for idx, rank in enumerate(RANK_GRID)}


@dataclass
class RangeData:
    cells: Dict[str, float] = field(default_factory=dict)
    combos: Dict[str, float] = field(default_factory=dict)


@dataclass
class SubgameConfig:
    board: List[str]
    pot: int
    stack: int
    bet_sizes: List[float]
    oop_first_bets: List[float]
    ip_first_bets: List[float]
    oop_first_raises: List[float]
    ip_first_raises: List[float]
    oop_next_raises: List[float]
    ip_next_raises: List[float]
    include_all_in: bool
    max_raises: int
    p0_range: RangeData
    p1_range: RangeData


def enable_high_dpi() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def normalize_card(card: str) -> str:
    if len(card) != 2:
        raise ValueError(f"Invalid card: {card}")
    rank = card[0].upper()
    suit = card[1].lower()
    if rank not in RANKS or suit not in SUITS:
        raise ValueError(f"Invalid card: {card}")
    return f"{rank}{suit}"


def canonical_hand(hand: str) -> str:
    hand = hand.strip()
    if len(hand) != 4:
        raise ValueError(f"Invalid hand: {hand}")
    c1 = normalize_card(hand[:2])
    c2 = normalize_card(hand[2:])
    if c1 == c2:
        raise ValueError(f"Duplicate cards in hand: {hand}")
    if HAND_INDEX[c1] <= HAND_INDEX[c2]:
        return f"{c1}{c2}"
    return f"{c2}{c1}"


def normalize_class_label(label: str) -> str:
    label = label.strip()
    if not label:
        raise ValueError("Empty range label")
    if len(label) == 2:
        r1, r2 = label[0].upper(), label[1].upper()
        if r1 != r2 or r1 not in RANKS:
            raise ValueError(f"Invalid pair label: {label}")
        return f"{r1}{r2}"
    if len(label) == 3:
        r1, r2, suited = label[0].upper(), label[1].upper(), label[2].lower()
        if r1 not in RANKS or r2 not in RANKS or suited not in ("s", "o"):
            raise ValueError(f"Invalid hand class: {label}")
        if r1 == r2:
            raise ValueError(f"Invalid hand class (pair with suffix): {label}")
        if RANK_INDEX[r1] > RANK_INDEX[r2]:
            r1, r2 = r2, r1
        return f"{r1}{r2}{suited}"
    raise ValueError(f"Invalid range label: {label}")


def hand_class(hand: str) -> str:
    if len(hand) != 4:
        raise ValueError(f"Invalid hand: {hand}")
    r1, s1, r2, s2 = hand[0].upper(), hand[1].lower(), hand[2].upper(), hand[3].lower()
    if r1 == r2:
        return f"{r1}{r2}"
    high, low = (r1, r2) if RANK_INDEX[r1] <= RANK_INDEX[r2] else (r2, r1)
    suited = "s" if s1 == s2 else "o"
    return f"{high}{low}{suited}"


def combos_for_class(label: str) -> List[str]:
    label = normalize_class_label(label)
    suits = list(SUITS)
    combos = []
    if len(label) == 2:
        rank = label[0]
        for i in range(len(suits)):
            for j in range(i + 1, len(suits)):
                combo = canonical_hand(f"{rank}{suits[i]}{rank}{suits[j]}")
                combos.append(combo)
        return combos
    r1, r2, suited = label[0], label[1], label[2]
    if suited == "s":
        for suit in suits:
            combos.append(canonical_hand(f"{r1}{suit}{r2}{suit}"))
    else:
        for s1 in suits:
            for s2 in suits:
                if s1 == s2:
                    continue
                combos.append(canonical_hand(f"{r1}{s1}{r2}{s2}"))
    return combos


def parse_board(text: str) -> List[str]:
    cleaned = text.replace(",", " ").strip()
    if not cleaned:
        raise ValueError("Board is required")
    parts = cleaned.split()
    if len(parts) == 1 and len(parts[0]) % 2 == 0:
        raw = parts[0]
        parts = [raw[i : i + 2] for i in range(0, len(raw), 2)]
    if len(parts) != 5:
        raise ValueError("Board must contain 5 cards")
    cards = [normalize_card(card) for card in parts]
    if len(set(cards)) != 5:
        raise ValueError("Board has duplicate cards")
    return cards


def parse_bet_sizes(text: str) -> List[float]:
    cleaned = text.replace(" ", "")
    if not cleaned:
        return []
    sizes = []
    for token in cleaned.split(","):
        if not token:
            continue
        value = float(token)
        if value <= 0:
            raise ValueError("Bet sizes must be > 0")
        sizes.append(value)
    return sizes


def parse_range_text(text: str) -> RangeData:
    data = RangeData()
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        hand = ""
        weight = 1.0
        if ":" in line:
            hand_part, weight_part = line.split(":", 1)
            hand = hand_part.strip()
            weight = float(weight_part.strip())
        else:
            parts = line.replace(",", " ").split()
            if not parts:
                continue
            hand = parts[0]
            if len(parts) > 1:
                weight = float(parts[1])
        hand = hand.strip()
        if len(hand) == 4:
            canon = canonical_hand(hand)
            data.combos[canon] = data.combos.get(canon, 0.0) + weight
        else:
            label = normalize_class_label(hand)
            data.cells[label] = data.cells.get(label, 0.0) + weight
    return data


class RangeModel:
    def __init__(self) -> None:
        self.cells: Dict[str, float] = {}
        self.combos: Dict[str, float] = {}

    def set_cell(self, label: str, weight: float | None) -> None:
        if weight is None or weight <= 0:
            self.cells.pop(label, None)
            return
        self.cells[label] = weight

    def set_combo(self, combo: str, weight: float | None) -> None:
        if weight is None or weight <= 0:
            self.combos.pop(combo, None)
            return
        self.combos[combo] = weight

    def clear(self) -> None:
        self.cells.clear()
        self.combos.clear()

    def has_any_weight(self) -> bool:
        return bool(self.cells) or bool(self.combos)

    def has_override_for_cell(self, label: str) -> bool:
        for combo in combos_for_class(label):
            if combo in self.combos:
                return True
        return False

    def weight_for_hand(self, hand: str) -> float:
        combo_weight = self.combos.get(hand)
        if combo_weight is not None:
            return combo_weight
        label = hand_class(hand)
        return float(self.cells.get(label, 0.0))

    def to_data(self) -> RangeData:
        return RangeData(cells=dict(self.cells), combos=dict(self.combos))

    @classmethod
    def from_data(cls, data: RangeData) -> "RangeModel":
        model = cls()
        model.cells = dict(data.cells or {})
        model.combos = dict(data.combos or {})
        return model


def build_weighted_hands(board: List[str], model: RangeModel) -> Tuple[List[str], List[float]]:
    board_set = {normalize_card(card) for card in board}
    use_uniform = not model.has_any_weight()
    hands: List[str] = []
    weights: List[float] = []
    for hand in HAND_COMBOS:
        c1 = hand[:2]
        c2 = hand[2:]
        if c1 in board_set or c2 in board_set:
            continue
        weight = 1.0 if use_uniform else model.weight_for_hand(hand)
        if weight <= 0:
            continue
        hands.append(hand)
        weights.append(float(weight))
    if not hands:
        raise ValueError("Range has no valid hands after removing board blockers")
    return hands, weights


def serialize_subgame_config(config: SubgameConfig, models: Dict[int, RangeModel]) -> dict:
    data = asdict(config)
    hands0, weights0 = build_weighted_hands(config.board, models[0])
    hands1, weights1 = build_weighted_hands(config.board, models[1])
    data["players"] = [
        {"hands": hands0, "weights": weights0},
        {"hands": hands1, "weights": weights1},
    ]
    return data


def default_solver_path() -> str:
    root = Path(__file__).resolve().parents[3]
    candidates = [
        root / "cpp" / "build" / "river_solver_optimized",
        root / "cpp" / "build" / "river_solver_optimized.exe",
        root / "cpp" / "river_solver_optimized",
        root / "cpp" / "river_solver_optimized.exe",
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return ""


class SubgameGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("River Subgame Solver")
        self.root.update_idletasks()
        dpi = float(self.root.winfo_fpixels("1i"))
        self.ui_scale = max(1.0, min(3.5, dpi / 96.0))

        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        width = min(self._px(1480), int(screen_w * 0.94))
        height = min(self._px(940), int(screen_h * 0.91))
        self.window_width = width
        self.window_height = height
        pos_x = max(0, (screen_w - width) // 2)
        pos_y = max(0, (screen_h - height) // 3)
        self.root.geometry(f"{width}x{height}+{pos_x}+{pos_y}")
        self.root.minsize(min(self._px(1060), screen_w - 40), min(self._px(680), screen_h - 60))

        self.four_color = tk.BooleanVar(value=False)
        self.card_assets = CardAssetManager(self.root, four_color=self.four_color.get())
        self.tooltips: List[Tooltip] = []

        # Core config state
        self.solver_path = tk.StringVar(value=default_solver_path())
        self.board = tk.StringVar(value="Ks Th 7s 4d 2s")
        self.pot = tk.StringVar(value="1000")
        self.stack = tk.StringVar(value="9500")
        self.bet_sizes = tk.StringVar(value="0.5,1.0")
        self.oop_first_bets = tk.StringVar(value="")
        self.ip_first_bets = tk.StringVar(value="")
        self.oop_first_raises = tk.StringVar(value="")
        self.ip_first_raises = tk.StringVar(value="")
        self.oop_next_raises = tk.StringVar(value="")
        self.ip_next_raises = tk.StringVar(value="")
        self.advanced_bets_open = tk.BooleanVar(value=False)
        self.solver_settings_open = tk.BooleanVar(value=False)
        self.include_all_in = tk.BooleanVar(value=True)
        self.algorithm = tk.StringVar(value="CFR+")
        self.algorithm_label_to_value = {
            "CFR+": "cfr+",
            "Discounted CFR": "dcfr",
            "Linear CFR": "lcfr",
            "CFR": "cfr",
            "Monte Carlo CFR": "mccfr",
        }
        self.algorithm_value_to_label = {
            value: label for label, value in self.algorithm_label_to_value.items()
        }
        self.algorithm_buttons: Dict[str, tk.Button] = {}
        self.iterations = tk.StringVar(value="500")
        self.target_expl = tk.StringVar(value="")
        self.status_text = tk.StringVar(value="Ready \u2014 configure board/ranges and click Solve Subgame.")
        self.board_status_text = tk.StringVar(value="5 valid river cards")
        self.pot_context_text = tk.StringVar(value="")
        self.bet_preview_text = tk.StringVar(value="")
        self.solver_badge_text = tk.StringVar(value="")

        # Range state
        self.range_models = {0: RangeModel(), 1: RangeModel()}
        self.range_cells: Dict[int, Dict[Tuple[int, int], tk.Label]] = {0: {}, 1: {}}
        self.range_selected: Dict[int, Tuple[int, int] | None] = {0: None, 1: None}
        self.range_vars: Dict[int, Dict[str, tk.StringVar]] = {}
        self.range_summary_labels: Dict[int, tk.Label] = {}
        self.range_preview_frames: Dict[int, tk.Frame] = {}
        self.cell_lookup: Dict[tk.Widget, Tuple[int, int, int]] = {}
        self.dragging = False
        self.drag_player: int | None = None
        self.last_drag_cell: Tuple[int, int, int] | None = None
        self.drag_motion_bind_id: str | None = None
        self.drag_release_bind_id: str | None = None

        # Solution state
        self.solution_profiles: List[Dict[str, Tuple[List[str], List[List[float]]]]] = [{}, {}]
        self.solution_hands: List[List[str]] = [[], []]
        self.solution_weights: List[List[float]] = [[], []]
        self.solution_game: RiverHoldemGame | None = None
        self.solution_states: Dict[str, RiverState] = {}
        self.solution_nodes: List[str] = []
        self.solution_node_labels: Dict[str, str] = {}
        self.solution_label_to_key: Dict[str, str] = {}
        self.solution_node_var = tk.StringVar(value="")
        self.solution_node_display_var = tk.StringVar(value="")
        self.solution_node_selector: ttk.Combobox | None = None
        self.solution_board_frame: tk.Frame | None = None
        self.solution_metrics_var = tk.StringVar(value="No solution loaded yet.")
        self.solution_actor_var = tk.StringVar(value="Player to act: \u2014")
        self.solution_situation_var = tk.StringVar(value="")
        self.solution_mix_var = tk.StringVar(value="")
        self.solution_nav_frame: tk.Frame | None = None
        self.solution_back_btn: ttk.Button | None = None
        self.solution_reach: Dict[int, Dict[str, List[float]]] = {0: {}, 1: {}}
        self.solution_base_weights: Dict[int, List[float]] = {0: [], 1: []}
        self.solution_class_map: Dict[int, Dict[str, List[int]]] = {0: {}, 1: {}}
        self.solution_cells: Dict[Tuple[int, int], tk.Canvas] = {}
        self.solution_pinned_cell: Tuple[int, int] | None = None
        self.solution_hovered_cell: Tuple[int, int] | None = None
        self.solution_current_player: int | None = None
        self.solution_current_actions: List[Action] = []
        self.solution_current_strategy: List[List[float]] = []
        self.solution_current_reach: List[float] = []
        self.solution_cell_width = self._px(44)
        self.solution_cell_height = self._px(33)
        self.solution_detail_header: tk.Label | None = None
        self.solution_detail_sub: tk.Label | None = None
        self.solution_detail_mix_canvas: tk.Canvas | None = None
        self.solution_detail_rows_frame: tk.Frame | None = None
        self.solution_detail_canvas: tk.Canvas | None = None

        # Board visual widgets
        self.board_felt_frame: tk.Frame | None = None
        self.board_card_labels: List[tk.Label] = []
        self.board_status_label: tk.Label | None = None
        self.solver_badge_label: tk.Label | None = None
        self.algo_desc_badge: tk.Label | None = None
        self.algo_desc_title: tk.Label | None = None
        self.algo_desc_body: tk.Label | None = None

        # Tabs & controls
        self.workspace_tabs: ttk.Notebook | None = None
        self.ranges_tab_widget: ttk.Frame | None = None
        self.solution_tab_widget: ttk.Frame | None = None
        self.log_tab_widget: ttk.Frame | None = None
        self.quick_start_strip: tk.Frame | None = None
        self.output: tk.Text | None = None
        self.solve_button: tk.Button | None = None
        self.solve_running = False
        self.solve_stop_event = threading.Event()
        self.solve_process: subprocess.Popen[str] | None = None

        # Walkthrough spotlight state
        self.walkthrough_targets: Dict[str, tk.Widget] = {}
        self.walkthrough_window: tk.Toplevel | None = None
        self.walkthrough_index: int = 0
        self._highlighted_widget: tk.Widget | None = None
        self._highlighted_prev: Tuple[str, int] | None = None
        self.sidebar_canvas: tk.Canvas | None = None
        self._scrollable_canvases: List[tk.Canvas] = []

        self._configure_theme()
        self._build_menubar()
        self._build_layout()
        self._bind_live_traces()
        self.root.bind_all("<MouseWheel>", self._on_global_mousewheel, add="+")
        self._refresh_board_visuals()
        self._refresh_pot_context()
        self._refresh_bet_preview()
        self._refresh_solver_badge()
        self._refresh_algo_description()
        self._refresh_range_summary(0)
        self._refresh_range_summary(1)

    def _on_global_mousewheel(self, event: tk.Event) -> None:
        if not getattr(event, "delta", 0):
            return
        try:
            widget = self.root.winfo_containing(event.x_root, event.y_root)
        except tk.TclError:
            return
        if widget is None:
            return
        # Let native tk.Text widgets (Theory & Guide, Walkthrough, Solver Log) scroll themselves.
        cur: tk.Misc | None = widget
        while cur is not None:
            if isinstance(cur, tk.Text):
                return
            if isinstance(cur, tk.Canvas) and cur in self._scrollable_canvases:
                try:
                    top_frac, bot_frac = cur.yview()
                    if top_frac <= 0.0 and bot_frac >= 1.0:
                        return
                    steps = int(-1 * (event.delta / 120))
                    if steps == 0:
                        steps = -1 if event.delta > 0 else 1
                    cur.yview_scroll(steps, "units")
                except tk.TclError:
                    pass
                return
            cur = cur.master

    def _px(self, value: float) -> int:
        return max(1, int(round(value * self.ui_scale)))

    def _tooltip(self, widget: tk.Widget, text: str) -> Tooltip:
        tip = Tooltip(widget, text, wraplength=self._px(320))
        self.tooltips.append(tip)
        return tip

    def _configure_theme(self) -> None:
        self.colors = {
            "bg": "#f1f5f9",
            "card": "#ffffff",
            "card_border": "#cbd5e1",
            "subtle_bg": "#f8fafc",
            "ink": "#0f172a",
            "ink_secondary": "#334155",
            "muted": "#64748b",
            "header": "#0f172a",
            "header_sub": "#cbd5e1",
            "felt": "#14532d",
            "felt_border": "#166534",
            "accent": "#059669",
            "accent_dark": "#047857",
            "accent_soft": "#d1fae5",
            "accent_border": "#6ee7b7",
            "danger": "#dc2626",
            "danger_dark": "#b91c1c",
            "info_bg": "#eff6ff",
            "info_border": "#bfdbfe",
            "info_ink": "#1e3a8a",
            "warn_bg": "#fef3c7",
            "warn_ink": "#92400e",
            "grid_pair": "#e2e8f0",
            "grid_suited": "#f1f5f9",
            "grid_offsuit": "#f8fafc",
            "grid_blocked": "#e2e8f0",
            "grid_border": "#cbd5e1",
            "solution_raise": "#ef4444",
            "solution_call": "#22c55e",
            "solution_fold": "#3b82f6",
            "solution_empty": "#334155",
            "solution_placeholder": "#e2e8f0",
            "solution_border": "#cbd5e1",
        }
        self.root.configure(bg=self.colors["bg"])
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        font_family = self._pick_font_family()
        mono_family = self._pick_mono_family()

        self.font_title = tkfont.Font(family=font_family, size=14, weight="bold")
        self.font_subhead = tkfont.Font(family=font_family, size=9)
        self.font_card_title = tkfont.Font(family=font_family, size=10, weight="bold")
        self.font_label = tkfont.Font(family=font_family, size=9, weight="bold")
        self.font_body = tkfont.Font(family=font_family, size=9)
        self.font_small = tkfont.Font(family=font_family, size=8)
        self.font_small_bold = tkfont.Font(family=font_family, size=8, weight="bold")
        self.font_cell = tkfont.Font(family=font_family, size=8, weight="bold")
        self.font_mono = tkfont.Font(family=mono_family, size=9)
        self.font_mono_small = tkfont.Font(family=mono_family, size=8)

        style.configure("App.TFrame", background=self.colors["bg"])
        style.configure("Card.TFrame", background=self.colors["card"])
        style.configure(
            "TEntry",
            font=self.font_body,
            fieldbackground=self.colors["card"],
            foreground=self.colors["ink"],
            padding=self._px(3),
        )
        style.configure(
            "TCombobox",
            font=self.font_body,
            padding=self._px(2),
        )
        style.configure(
            "Card.TCheckbutton",
            background=self.colors["card"],
            foreground=self.colors["ink"],
            font=self.font_body,
        )
        style.configure(
            "TButton",
            font=self.font_body,
            padding=(self._px(8), self._px(4)),
        )
        style.configure(
            "Small.TButton",
            font=self.font_small,
            padding=(self._px(6), self._px(3)),
        )
        style.configure("TNotebook", background=self.colors["bg"], borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            padding=(self._px(14), self._px(6)),
            font=self.font_label,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", self.colors["card"]), ("!selected", "#e2e8f0")],
            foreground=[("selected", self.colors["ink"]), ("!selected", self.colors["ink_secondary"])],
        )

    def _pick_font_family(self) -> str:
        candidates = ["Segoe UI", "SF Pro Text", "Helvetica Neue", "Arial"]
        available = set(tkfont.families(self.root))
        for name in candidates:
            if name in available:
                return name
        return "TkDefaultFont"

    def _pick_mono_family(self) -> str:
        candidates = ["Cascadia Mono", "Consolas", "SF Mono", "Menlo", "Courier New"]
        available = set(tkfont.families(self.root))
        for name in candidates:
            if name in available:
                return name
        return "TkFixedFont"

    def _bind_live_traces(self) -> None:
        self.board.trace_add("write", lambda *_: self._on_board_text_changed())
        self.pot.trace_add("write", lambda *_: (self._refresh_pot_context(), self._refresh_bet_preview()))
        self.stack.trace_add("write", lambda *_: (self._refresh_pot_context(), self._refresh_bet_preview()))
        self.bet_sizes.trace_add("write", lambda *_: self._refresh_bet_preview())
        self.include_all_in.trace_add("write", lambda *_: self._refresh_bet_preview())
        self.solver_path.trace_add("write", lambda *_: self._refresh_solver_badge())

    def _build_menubar(self) -> None:
        menubar = tk.Menu(self.root)

        # File menu
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Load Config (JSON)...", command=self._load_config)
        file_menu.add_command(label="Save Config (JSON)...", command=self._save_config)
        file_menu.add_separator()
        file_menu.add_command(label="Select Solver Binary...", command=self._browse_solver)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.root.destroy)
        menubar.add_cascade(label="File", menu=file_menu)

        # Dedicated Walkthrough menu
        walk_menu = tk.Menu(menubar, tearoff=0)
        walk_menu.add_command(
            label="Start Interactive App Walkthrough...",
            command=self._start_walkthrough,
        )
        walk_menu.add_command(
            label="Open Visual HTML Manual (Browser)...",
            command=self._open_html_guide,
        )
        walk_menu.add_command(
            label="Poker & GTO Theory Primer...",
            command=lambda: self._open_guide_dialog(initial_tab=1),
        )
        walk_menu.add_separator()
        walk_menu.add_command(
            label="Load & Solve Guided Demo Spot",
            command=self._run_guided_demo,
        )
        menubar.add_cascade(label="Walkthrough", menu=walk_menu)

        # Scenarios menu
        scen_menu = tk.Menu(menubar, tearoff=0)
        for scenario in SAMPLE_SCENARIOS:
            scen_name = str(scenario["name"])
            scen_menu.add_command(
                label=scen_name,
                command=lambda sc=scenario: self._apply_sample_scenario(sc),
            )
        menubar.add_cascade(label="Scenarios", menu=scen_menu)

        # View menu
        view_menu = tk.Menu(menubar, tearoff=0)
        view_menu.add_checkbutton(
            label="4-Color Deck",
            variable=self.four_color,
            command=self._on_toggle_four_color,
        )
        view_menu.add_command(
            label="Show Quick-Start Banner",
            command=self._show_quick_start_strip,
        )
        view_menu.add_separator()
        view_menu.add_command(
            label="Tab: 1. Player Ranges",
            command=lambda: self._select_workspace_tab(self.ranges_tab_widget),
        )
        view_menu.add_command(
            label="Tab: 2. Solution Explorer",
            command=lambda: self._select_workspace_tab(self.solution_tab_widget),
        )
        view_menu.add_command(
            label="Tab: 3. Solver Log",
            command=lambda: self._select_workspace_tab(self.log_tab_widget),
        )
        menubar.add_cascade(label="View", menu=view_menu)

        # Help menu
        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="Interactive App Walkthrough...", command=self._start_walkthrough)
        help_menu.add_command(label="Open Visual HTML Manual (Browser)...", command=self._open_html_guide)
        help_menu.add_command(
            label="In-App Guide & Poker Theory...",
            command=lambda: self._open_guide_dialog(initial_tab=0),
        )
        menubar.add_cascade(label="Help", menu=help_menu)

        self.root.configure(menu=menubar)
        self.menubar = menubar

    def _select_workspace_tab(self, tab: ttk.Frame | None) -> None:
        if self.workspace_tabs is not None and tab is not None:
            self.workspace_tabs.select(tab)

    def _show_quick_start_strip(self) -> None:
        if self.quick_start_strip is not None:
            self.quick_start_strip.grid()

    def _build_layout(self) -> None:
        self.root.rowconfigure(2, weight=1)
        self.root.columnconfigure(0, weight=1)

        self._build_header()
        self._build_quick_start_strip()

        body = tk.Frame(self.root, bg=self.colors["bg"])
        body.grid(row=2, column=0, sticky="nsew", padx=self._px(10), pady=(self._px(6), self._px(6)))
        body.columnconfigure(0, weight=0, minsize=self._px(390))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        left_container = self._build_scrollable_sidebar(body)
        left_container.grid(row=0, column=0, sticky="nsew", padx=(0, self._px(8)))

        right_container = tk.Frame(body, bg=self.colors["bg"])
        right_container.grid(row=0, column=1, sticky="nsew")
        right_container.columnconfigure(0, weight=1)
        right_container.rowconfigure(0, weight=1)
        self._build_workspace_tabs(right_container)

        self._build_status_bar()

    def _build_header(self) -> None:
        header = tk.Frame(self.root, bg=self.colors["header"])
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)

        title_block = tk.Frame(header, bg=self.colors["header"])
        title_block.grid(row=0, column=0, sticky="w", padx=self._px(14), pady=self._px(8))

        title_row = tk.Frame(title_block, bg=self.colors["header"])
        title_row.pack(anchor="w")
        spade_icon = self.card_assets.suit_icon("s", self._px(18))
        # Subtle white badge behind spade icon in dark header
        icon_bg = tk.Label(
            title_row,
            image=spade_icon,
            bg="#f8fafc",
            padx=self._px(3),
            pady=self._px(3),
        )
        icon_bg.pack(side="left", padx=(0, self._px(8)))
        tk.Label(
            title_row,
            text="River Subgame Solver",
            bg=self.colors["header"],
            fg="#f8fafc",
            font=self.font_title,
        ).pack(side="left")

        tk.Label(
            title_block,
            text="Configure river cards, betting tree, and player ranges to compute optimal GTO strategies.",
            bg=self.colors["header"],
            fg=self.colors["header_sub"],
            font=self.font_subhead,
        ).pack(anchor="w", pady=(self._px(2), 0))

        actions = tk.Frame(header, bg=self.colors["header"])
        actions.grid(row=0, column=1, sticky="e", padx=self._px(14), pady=self._px(8))

        four_color_cb = tk.Checkbutton(
            actions,
            text="4-Color Deck",
            variable=self.four_color,
            command=self._on_toggle_four_color,
            bg=self.colors["header"],
            fg="#e2e8f0",
            activebackground=self.colors["header"],
            activeforeground="#ffffff",
            selectcolor="#1e293b",
            font=self.font_label,
            cursor="hand2",
            bd=0,
            highlightthickness=0,
        )
        four_color_cb.pack(side="left", padx=(0, self._px(10)))
        self._tooltip(
            four_color_cb,
            "Toggle 4-color poker deck: Spades (black), Hearts (red), Diamonds (blue), Clubs (green).",
        )

        walk_btn = tk.Button(
            actions,
            text="Walkthrough",
            command=self._start_walkthrough,
            bg="#f59e0b",
            fg="#0f172a",
            activebackground="#d97706",
            activeforeground="#0f172a",
            relief="flat",
            font=self.font_label,
            padx=self._px(10),
            pady=self._px(5),
            cursor="hand2",
        )
        walk_btn.pack(side="left", padx=(0, self._px(6)))
        self._tooltip(walk_btn, "Launch the interactive 8-step guided tour of the app and theory.")

        html_btn = tk.Button(
            actions,
            text="Visual Guide (HTML)",
            command=self._open_html_guide,
            bg="#059669",
            fg="#ffffff",
            activebackground="#047857",
            activeforeground="#ffffff",
            relief="flat",
            font=self.font_label,
            padx=self._px(10),
            pady=self._px(5),
            cursor="hand2",
        )
        html_btn.pack(side="left", padx=(0, self._px(6)))
        self._tooltip(html_btn, "Open the illustrated HTML manual with diagrams & interactive calculators.")

        guide_btn = tk.Button(
            actions,
            text="? Theory & Guide",
            command=lambda: self._open_guide_dialog(initial_tab=1),
            bg="#1e293b",
            fg="#f8fafc",
            activebackground="#334155",
            activeforeground="#ffffff",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#475569",
            font=self.font_label,
            padx=self._px(10),
            pady=self._px(5),
            cursor="hand2",
        )
        guide_btn.pack(side="left")

    def _build_quick_start_strip(self) -> None:
        strip = tk.Frame(
            self.root,
            bg=self.colors["info_bg"],
            highlightbackground=self.colors["info_border"],
            highlightthickness=1,
        )
        strip.grid(row=1, column=0, sticky="ew", padx=self._px(10), pady=(self._px(6), 0))
        strip.columnconfigure(0, weight=1)

        steps_text = (
            "Quick Start:   "
            "1. Pick 5 river cards   \u2192   "
            "2. Set pot, stack & bet sizes   \u2192   "
            "3. Paint OOP/IP ranges (or keep full 100%)   \u2192   "
            "4. Click Solve Subgame & inspect strategy"
        )
        tk.Label(
            strip,
            text=steps_text,
            bg=self.colors["info_bg"],
            fg=self.colors["info_ink"],
            font=self.font_body,
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=self._px(10), pady=self._px(5))

        tk.Button(
            strip,
            text="Dismiss",
            command=strip.grid_remove,
            bg=self.colors["info_bg"],
            fg=self.colors["info_ink"],
            activebackground="#dbeafe",
            relief="flat",
            borderwidth=0,
            font=self.font_small_bold,
            cursor="hand2",
            padx=self._px(8),
        ).grid(row=0, column=1, sticky="e", padx=self._px(6))

        self.quick_start_strip = strip

    def _build_scrollable_sidebar(self, parent: tk.Widget) -> tk.Frame:
        outer = tk.Frame(parent, bg=self.colors["bg"], width=self._px(400))
        outer.rowconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)

        canvas = tk.Canvas(
            outer,
            bg=self.colors["bg"],
            highlightthickness=0,
            bd=0,
            width=self._px(382),
        )
        scrollbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=self.colors["bg"])
        inner.columnconfigure(0, weight=1)

        window_id = canvas.create_window((0, 0), window=inner, anchor="nw")

        def on_inner_configure(_event=None) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))

        def on_canvas_configure(event: tk.Event) -> None:
            canvas.itemconfigure(window_id, width=event.width)

        inner.bind("<Configure>", on_inner_configure)
        canvas.bind("<Configure>", on_canvas_configure)
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.sidebar_canvas = canvas
        self._scrollable_canvases.append(canvas)

        self._build_board_and_pot_card(inner)
        self._build_tree_card(inner)
        self._build_solver_card(inner)
        return outer

    def _card(
        self,
        parent: tk.Widget,
        title: str,
        subtitle: str = "",
        row: int = 0,
        pady: Tuple[int, int] | None = None,
    ) -> Tuple[tk.Frame, tk.Frame]:
        if pady is None:
            pady = (0, self._px(8))
        outer = tk.Frame(
            parent,
            bg=self.colors["card"],
            highlightbackground=self.colors["card_border"],
            highlightthickness=1,
            bd=0,
        )
        outer.grid(row=row, column=0, sticky="ew", pady=pady)
        outer.columnconfigure(0, weight=1)

        head = tk.Frame(outer, bg=self.colors["card"])
        head.grid(row=0, column=0, sticky="ew", padx=self._px(10), pady=(self._px(8), self._px(4)))
        tk.Label(
            head,
            text=title,
            bg=self.colors["card"],
            fg=self.colors["ink"],
            font=self.font_card_title,
        ).pack(anchor="w")
        if subtitle:
            tk.Label(
                head,
                text=subtitle,
                bg=self.colors["card"],
                fg=self.colors["muted"],
                font=self.font_small,
            ).pack(anchor="w")

        body = tk.Frame(outer, bg=self.colors["card"])
        body.grid(row=1, column=0, sticky="nsew", padx=self._px(10), pady=(0, self._px(10)))
        body.columnconfigure(0, weight=1)
        return outer, body

    def _build_board_and_pot_card(self, parent: tk.Frame) -> None:
        card, body = self._card(
            parent,
            "1. River Board & Pot Setup",
            "Click any card on the felt to open the visual 52-card picker.",
            row=0,
        )
        self.walkthrough_targets["board"] = card

        # Felt display with 5 playing-card images
        felt = tk.Frame(
            body,
            bg=self.colors["felt"],
            highlightbackground=self.colors["felt_border"],
            highlightthickness=2,
            padx=self._px(8),
            pady=self._px(8),
        )
        felt.grid(row=0, column=0, sticky="ew", pady=(0, self._px(6)))
        for idx in range(5):
            felt.columnconfigure(idx, weight=1)
        self.board_felt_frame = felt
        self.board_card_labels = []
        for idx in range(5):
            lbl = tk.Label(
                felt,
                bg=self.colors["felt"],
                cursor="hand2",
                bd=0,
            )
            lbl.grid(row=0, column=idx, padx=self._px(3))
            lbl.bind("<Button-1>", lambda _e: self._open_card_picker())
            self._tooltip(lbl, "Click to pick the 5 river community cards visually.")
            self.board_card_labels.append(lbl)

        # Visual controls row
        btn_row = tk.Frame(body, bg=self.colors["card"])
        btn_row.grid(row=1, column=0, sticky="ew", pady=(0, self._px(4)))
        btn_row.columnconfigure(0, weight=1)
        btn_row.columnconfigure(1, weight=1)
        pick_btn = ttk.Button(btn_row, text="Pick Cards...", command=self._open_card_picker)
        pick_btn.grid(row=0, column=0, sticky="ew", padx=(0, self._px(3)))
        rand_btn = ttk.Button(btn_row, text="Random Board", command=self._randomize_board)
        rand_btn.grid(row=0, column=1, sticky="ew", padx=(self._px(3), 0))

        # Synced keyboard text entry
        text_row = tk.Frame(body, bg=self.colors["card"])
        text_row.grid(row=2, column=0, sticky="ew", pady=(self._px(2), self._px(2)))
        text_row.columnconfigure(1, weight=1)
        tk.Label(
            text_row,
            text="Text:",
            bg=self.colors["card"],
            fg=self.colors["muted"],
            font=self.font_small,
        ).grid(row=0, column=0, sticky="w", padx=(0, self._px(4)))
        board_entry = ttk.Entry(text_row, textvariable=self.board)
        board_entry.grid(row=0, column=1, sticky="ew")
        self._tooltip(
            board_entry,
            "Type 5 cards separated by spaces (e.g., Ks Th 7s 4d 2s). Suits: s, h, d, c.",
        )

        self.board_status_label = tk.Label(
            body,
            textvariable=self.board_status_text,
            bg=self.colors["card"],
            fg=self.colors["accent_dark"],
            font=self.font_small,
            anchor="w",
        )
        self.board_status_label.grid(row=3, column=0, sticky="w", pady=(0, self._px(8)))

        # Pot & Effective Stack side-by-side
        ps_frame = tk.Frame(body, bg=self.colors["card"])
        ps_frame.grid(row=4, column=0, sticky="ew")
        ps_frame.columnconfigure(0, weight=1)
        ps_frame.columnconfigure(1, weight=1)
        self.walkthrough_targets["pot_stack"] = ps_frame

        pot_lbl = tk.Label(
            ps_frame,
            text="Starting Pot",
            bg=self.colors["card"],
            fg=self.colors["ink_secondary"],
            font=self.font_label,
        )
        pot_lbl.grid(row=0, column=0, sticky="w", padx=(0, self._px(4)))
        stack_lbl = tk.Label(
            ps_frame,
            text="Effective Stack",
            bg=self.colors["card"],
            fg=self.colors["ink_secondary"],
            font=self.font_label,
        )
        stack_lbl.grid(row=0, column=1, sticky="w", padx=(self._px(4), 0))

        pot_entry = ttk.Entry(ps_frame, textvariable=self.pot)
        pot_entry.grid(row=1, column=0, sticky="ew", padx=(0, self._px(4)), pady=(self._px(2), 0))
        stack_entry = ttk.Entry(ps_frame, textvariable=self.stack)
        stack_entry.grid(row=1, column=1, sticky="ew", padx=(self._px(4), 0), pady=(self._px(2), 0))
        self._tooltip(pot_entry, "Total chips already in the pot before river action starts.")
        self._tooltip(stack_entry, "Remaining chips each player has behind on the river.")

        pot_ctx = tk.Label(
            body,
            textvariable=self.pot_context_text,
            bg=self.colors["subtle_bg"],
            fg=self.colors["ink_secondary"],
            font=self.font_small,
            anchor="w",
            padx=self._px(6),
            pady=self._px(4),
            highlightbackground="#e2e8f0",
            highlightthickness=1,
        )
        pot_ctx.grid(row=5, column=0, sticky="ew", pady=(self._px(6), self._px(8)))

        # Collapsible Solver Binary Settings
        solver_toggle_row = tk.Frame(body, bg=self.colors["card"])
        solver_toggle_row.grid(row=6, column=0, sticky="ew")
        solver_toggle_row.columnconfigure(0, weight=1)

        self.solver_toggle_btn = tk.Button(
            solver_toggle_row,
            text="\u25b8 Solver binary settings",
            bg=self.colors["card"],
            fg=self.colors["muted"],
            activebackground=self.colors["card"],
            activeforeground=self.colors["ink"],
            relief="flat",
            borderwidth=0,
            font=self.font_small_bold,
            cursor="hand2",
            command=self._toggle_solver_settings,
        )
        self.solver_toggle_btn.grid(row=0, column=0, sticky="w")

        self.solver_badge_label = tk.Label(
            solver_toggle_row,
            textvariable=self.solver_badge_text,
            bg=self.colors["accent_soft"],
            fg=self.colors["accent_dark"],
            font=self.font_small_bold,
            padx=self._px(6),
            pady=self._px(2),
            cursor="hand2",
        )
        self.solver_badge_label.grid(row=0, column=1, sticky="e")
        self.solver_badge_label.bind("<Button-1>", lambda _e: self._toggle_solver_settings())

        self.solver_settings_frame = tk.Frame(body, bg=self.colors["subtle_bg"], padx=self._px(6), pady=self._px(6))
        self.solver_settings_frame.columnconfigure(0, weight=1)
        ttk.Entry(self.solver_settings_frame, textvariable=self.solver_path).grid(
            row=0, column=0, sticky="ew", padx=(0, self._px(4))
        )
        ttk.Button(
            self.solver_settings_frame,
            text="Browse...",
            style="Small.TButton",
            command=self._browse_solver,
        ).grid(row=0, column=1)

    def _build_tree_card(self, parent: tk.Frame) -> None:
        card, body = self._card(
            parent,
            "2. Betting Tree",
            "Pot-fraction bet sizes (0.5 = 50% pot, 1.0 = pot-sized bet).",
            row=1,
        )
        self.walkthrough_targets["bet_tree"] = card

        bet_entry = ttk.Entry(body, textvariable=self.bet_sizes)
        bet_entry.grid(row=0, column=0, sticky="ew", pady=(0, self._px(4)))
        self._tooltip(
            bet_entry,
            "Comma-separated pot fractions for river bets and raises (e.g., 0.33, 0.75, 1.0).",
        )

        preset_row = tk.Frame(body, bg=self.colors["card"])
        preset_row.grid(row=1, column=0, sticky="ew", pady=(0, self._px(6)))
        for idx, (label, val) in enumerate(BET_SIZE_PRESETS):
            preset_row.columnconfigure(idx, weight=1)
            btn = tk.Button(
                preset_row,
                text=label,
                command=lambda v=val: self.bet_sizes.set(v),
                bg=self.colors["subtle_bg"],
                fg=self.colors["ink_secondary"],
                activebackground=self.colors["accent_soft"],
                relief="flat",
                highlightthickness=1,
                highlightbackground=self.colors["card_border"],
                font=self.font_small,
                pady=self._px(3),
                cursor="hand2",
            )
            btn.grid(
                row=0,
                column=idx,
                sticky="ew",
                padx=(0 if idx == 0 else self._px(2), 0),
            )

        preview = tk.Label(
            body,
            textvariable=self.bet_preview_text,
            bg=self.colors["subtle_bg"],
            fg=self.colors["ink_secondary"],
            font=self.font_small,
            anchor="w",
            justify="left",
            wraplength=self._px(340),
            padx=self._px(6),
            pady=self._px(4),
            highlightbackground="#e2e8f0",
            highlightthickness=1,
        )
        preview.grid(row=2, column=0, sticky="ew", pady=(0, self._px(6)))

        allin_cb = ttk.Checkbutton(
            body,
            text="Include all-in shove option",
            variable=self.include_all_in,
            style="Card.TCheckbutton",
        )
        allin_cb.grid(row=3, column=0, sticky="w", pady=(0, self._px(4)))
        self._tooltip(
            allin_cb,
            "Always allow players to go all-in for their remaining effective stack.",
        )

        self.advanced_bets_button = tk.Button(
            body,
            text="\u25b8 Advanced bet sizing (by position & action)",
            bg=self.colors["card"],
            fg=self.colors["muted"],
            activebackground=self.colors["card"],
            activeforeground=self.colors["ink"],
            relief="flat",
            borderwidth=0,
            font=self.font_small_bold,
            cursor="hand2",
            anchor="w",
            command=self._toggle_advanced_bets,
        )
        self.advanced_bets_button.grid(row=4, column=0, sticky="w")

        self.advanced_bets_frame = tk.Frame(
            body,
            bg=self.colors["subtle_bg"],
            padx=self._px(6),
            pady=self._px(6),
            highlightbackground="#e2e8f0",
            highlightthickness=1,
        )
        self.advanced_bets_frame.columnconfigure(1, weight=1)
        self.walkthrough_targets["adv_bets"] = self.advanced_bets_frame
        adv_labels = [
            ("OOP first bet", self.oop_first_bets, "Sizes when OOP leads first on the river (donk bet)."),
            ("IP first bet (vs chk)", self.ip_first_bets, "Sizes when IP bets after OOP checks (probe bet)."),
            ("OOP first raise", self.oop_first_raises, "OOP check-raise sizes vs an IP bet."),
            ("IP first raise", self.ip_first_raises, "IP raise sizes vs an OOP lead bet."),
            ("OOP next raise", self.oop_next_raises, "OOP 3-bet+ re-raise sizes."),
            ("IP next raise", self.ip_next_raises, "IP 3-bet+ re-raise sizes."),
        ]
        for idx, (label, var, tip_text) in enumerate(adv_labels):
            lbl = tk.Label(
                self.advanced_bets_frame,
                text=label,
                bg=self.colors["subtle_bg"],
                fg=self.colors["ink_secondary"],
                font=self.font_small,
            )
            lbl.grid(row=idx, column=0, sticky="w", pady=self._px(2), padx=(0, self._px(6)))
            entry = ttk.Entry(self.advanced_bets_frame, textvariable=var, width=16)
            entry.grid(row=idx, column=1, sticky="ew", pady=self._px(2))
            self._tooltip(lbl, tip_text)
            self._tooltip(entry, tip_text)
        tk.Label(
            self.advanced_bets_frame,
            text=(
                "Blank fields inherit main Bet sizes. Raises are sized as a fraction of the "
                "pot AFTER calling, added on top of the call (e.g., vs 500 into 1,000, a 1.0 "
                "raise adds +2,000 = 2,500 total)."
            ),
            bg=self.colors["subtle_bg"],
            fg=self.colors["muted"],
            font=self.font_small,
            justify="left",
            wraplength=self._px(310),
            anchor="w",
        ).grid(row=len(adv_labels), column=0, columnspan=2, sticky="w", pady=(self._px(4), 0))

    def _build_solver_card(self, parent: tk.Frame) -> None:
        card, body = self._card(
            parent,
            "3. Solver & Run Controls",
            "CFR+ is recommended for fast, accurate river convergence.",
            row=2,
            pady=(0, self._px(4)),
        )
        self.walkthrough_targets["solver"] = card

        algo_frame = tk.Frame(body, bg=self.colors["card"])
        algo_frame.grid(row=0, column=0, sticky="ew", pady=(0, self._px(6)))
        for col in range(3):
            algo_frame.columnconfigure(col, weight=1)
        self.algorithm_buttons.clear()
        labels = list(self.algorithm_label_to_value.keys())
        for idx, label in enumerate(labels):
            btn = tk.Button(
                algo_frame,
                text=label,
                command=lambda lbl_name=label: self._set_algorithm_label(lbl_name),
                bg=self.colors["subtle_bg"],
                fg=self.colors["ink"],
                activebackground=self.colors["accent_soft"],
                activeforeground=self.colors["ink"],
                relief="flat",
                borderwidth=0,
                highlightthickness=1,
                highlightbackground=self.colors["card_border"],
                font=self.font_small_bold,
                padx=self._px(4),
                pady=self._px(5),
                cursor="hand2",
            )
            r = idx // 3
            c = idx % 3
            btn.grid(row=r, column=c, sticky="ew", padx=self._px(2), pady=self._px(2))
            self.algorithm_buttons[label] = btn

        # Algorithm live explanation box
        algo_box = tk.Frame(
            body,
            bg=self.colors["subtle_bg"],
            highlightbackground="#e2e8f0",
            highlightthickness=1,
            padx=self._px(8),
            pady=self._px(6),
        )
        algo_box.grid(row=1, column=0, sticky="ew", pady=(0, self._px(8)))
        algo_box.columnconfigure(0, weight=1)
        top_algo = tk.Frame(algo_box, bg=self.colors["subtle_bg"])
        top_algo.grid(row=0, column=0, sticky="ew")
        self.algo_desc_title = tk.Label(
            top_algo,
            text="",
            bg=self.colors["subtle_bg"],
            fg=self.colors["ink"],
            font=self.font_small_bold,
        )
        self.algo_desc_title.pack(side="left")
        self.algo_desc_badge = tk.Label(
            top_algo,
            text="",
            bg=self.colors["accent_soft"],
            fg=self.colors["accent_dark"],
            font=self.font_small_bold,
            padx=self._px(5),
            pady=self._px(1),
        )
        self.algo_desc_badge.pack(side="right")
        self.algo_desc_body = tk.Label(
            algo_box,
            text="",
            bg=self.colors["subtle_bg"],
            fg=self.colors["ink_secondary"],
            font=self.font_small,
            justify="left",
            wraplength=self._px(330),
            anchor="w",
        )
        self.algo_desc_body.grid(row=1, column=0, sticky="w", pady=(self._px(3), 0))

        self._set_algorithm_label(self.algorithm.get())

        # Iterations & Target Exploitability side-by-side
        run_params = tk.Frame(body, bg=self.colors["card"])
        run_params.grid(row=2, column=0, sticky="ew", pady=(0, self._px(10)))
        run_params.columnconfigure(0, weight=1)
        run_params.columnconfigure(1, weight=1)

        tk.Label(
            run_params,
            text="Max Iterations",
            bg=self.colors["card"],
            fg=self.colors["ink_secondary"],
            font=self.font_label,
        ).grid(row=0, column=0, sticky="w", padx=(0, self._px(4)))
        tk.Label(
            run_params,
            text="Target Exploit. (% pot)",
            bg=self.colors["card"],
            fg=self.colors["ink_secondary"],
            font=self.font_label,
        ).grid(row=0, column=1, sticky="w", padx=(self._px(4), 0))

        iters_entry = ttk.Entry(run_params, textvariable=self.iterations)
        iters_entry.grid(row=1, column=0, sticky="ew", padx=(0, self._px(4)), pady=(self._px(2), 0))
        target_entry = ttk.Entry(run_params, textvariable=self.target_expl)
        target_entry.grid(row=1, column=1, sticky="ew", padx=(self._px(4), 0), pady=(self._px(2), 0))
        self._tooltip(
            iters_entry,
            "Number of solver iterations (e.g., 500 is great for quick runs, 2000 for high precision). "
            "Leave blank to run until Target Exploitability is met.",
        )
        self._tooltip(
            target_entry,
            "Optional early-stop target in % of pot (e.g., 0.25 stops once exploitability <= 0.25% of pot). "
            "Lower = closer to exact Nash equilibrium.",
        )

        tk.Label(
            run_params,
            text="Leave Max Iters blank to stop only on Target %, or set both to cap runtime.",
            bg=self.colors["card"],
            fg=self.colors["muted"],
            font=self.font_small,
            justify="left",
            wraplength=self._px(330),
            anchor="w",
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(self._px(3), 0))

        # Primary Solve button
        self.solve_button = tk.Button(
            body,
            text="Solve Subgame",
            command=self._toggle_solve,
            bg=self.colors["accent"],
            fg="#ffffff",
            activebackground=self.colors["accent_dark"],
            activeforeground="#ffffff",
            relief="flat",
            font=self.font_card_title,
            pady=self._px(8),
            cursor="hand2",
        )
        self.solve_button.grid(row=3, column=0, sticky="ew", pady=(0, self._px(6)))

        io_row = tk.Frame(body, bg=self.colors["card"])
        io_row.grid(row=4, column=0, sticky="ew")
        io_row.columnconfigure(0, weight=1)
        io_row.columnconfigure(1, weight=1)
        ttk.Button(io_row, text="Load JSON", command=self._load_config).grid(
            row=0, column=0, sticky="ew", padx=(0, self._px(3))
        )
        ttk.Button(io_row, text="Save JSON", command=self._save_config).grid(
            row=0, column=1, sticky="ew", padx=(self._px(3), 0)
        )

    def _build_workspace_tabs(self, parent: tk.Frame) -> None:
        tabs = ttk.Notebook(parent)
        tabs.grid(row=0, column=0, sticky="nsew")
        self.workspace_tabs = tabs

        ranges_tab = ttk.Frame(tabs, style="Card.TFrame")
        solution_tab = ttk.Frame(tabs, style="Card.TFrame")
        log_tab = ttk.Frame(tabs, style="Card.TFrame")

        tabs.add(ranges_tab, text="  1. Player Ranges  ")
        tabs.add(solution_tab, text="  2. Solution Explorer  ")
        tabs.add(log_tab, text="  3. Solver Log  ")

        self.ranges_tab_widget = ranges_tab
        self.solution_tab_widget = solution_tab
        self.log_tab_widget = log_tab

        ranges_tab.columnconfigure(0, weight=1)
        ranges_tab.rowconfigure(0, weight=1)
        range_nb = ttk.Notebook(ranges_tab)
        range_nb.grid(row=0, column=0, sticky="nsew", padx=self._px(6), pady=self._px(6))
        for player in (0, 1):
            role = "OOP \u2014 Acts First" if player == 0 else "IP \u2014 Acts Last"
            ptab = ttk.Frame(range_nb, style="Card.TFrame")
            range_nb.add(ptab, text=f"  Player {player} ({role})  ")
            self._build_range_tab(ptab, player)

        solution_tab.columnconfigure(0, weight=1)
        solution_tab.rowconfigure(0, weight=1)
        self._build_solution_tab(solution_tab)

        log_tab.columnconfigure(0, weight=1)
        log_tab.rowconfigure(0, weight=1)
        self._build_log_tab(log_tab)

        self._refresh_matrix(0)
        self._refresh_matrix(1)

    def _build_range_tab(self, parent: ttk.Frame, player: int) -> None:
        parent.columnconfigure(0, weight=3)
        parent.columnconfigure(1, weight=2, minsize=self._px(260))
        parent.rowconfigure(2, weight=1)

        # Top summary banner
        summary_bar = tk.Frame(parent, bg=self.colors["subtle_bg"], highlightbackground="#e2e8f0", highlightthickness=1)
        summary_bar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=self._px(6), pady=(self._px(6), self._px(4)))
        summary_bar.columnconfigure(0, weight=1)

        summary_lbl = tk.Label(
            summary_bar,
            text="",
            bg=self.colors["subtle_bg"],
            fg=self.colors["ink"],
            font=self.font_label,
            anchor="w",
        )
        summary_lbl.grid(row=0, column=0, sticky="w", padx=self._px(8), pady=self._px(5))
        self.range_summary_labels[player] = summary_lbl

        tk.Label(
            summary_bar,
            text="Click to toggle  \u2022  Drag to paint  \u2022  Double-click for suit combos  \u2022  * = overrides",
            bg=self.colors["subtle_bg"],
            fg=self.colors["muted"],
            font=self.font_small,
        ).grid(row=0, column=1, sticky="e", padx=self._px(8))

        # Quick range presets row
        preset_bar = tk.Frame(parent, bg=self.colors["card"])
        preset_bar.grid(row=1, column=0, columnspan=2, sticky="ew", padx=self._px(6), pady=(0, self._px(4)))
        tk.Label(
            preset_bar,
            text="Presets:",
            bg=self.colors["card"],
            fg=self.colors["muted"],
            font=self.font_small_bold,
        ).pack(side="left", padx=(0, self._px(6)))

        ttk.Button(
            preset_bar,
            text="All Hands (Uniform)",
            style="Small.TButton",
            command=lambda p=player: self._reset_range(p),
        ).pack(side="left", padx=(0, self._px(4)))

        for preset_name in ("Top 15%", "Top 30%", "Top 50%", "Pocket Pairs", "Broadways"):
            ttk.Button(
                preset_bar,
                text=preset_name,
                style="Small.TButton",
                command=lambda p=player, pn=preset_name: self._apply_range_preset(p, pn),
            ).pack(side="left", padx=(0, self._px(4)))

        ttk.Button(
            preset_bar,
            text="Clear",
            style="Small.TButton",
            command=lambda p=player: self._reset_range(p),
        ).pack(side="right")

        # 13x13 matrix area
        grid_outer = tk.Frame(parent, bg=self.colors["card"])
        grid_outer.grid(row=2, column=0, sticky="nsew", padx=(self._px(6), self._px(4)), pady=(0, self._px(6)))
        grid_outer.rowconfigure(0, weight=1)
        grid_outer.columnconfigure(0, weight=1)

        grid_container = tk.Frame(
            grid_outer,
            bg=self.colors["card"],
            highlightbackground=self.colors["card_border"],
            highlightthickness=1,
        )
        grid_container.grid(row=0, column=0, sticky="nsew")
        grid_container.rowconfigure(0, weight=1)
        grid_container.columnconfigure(0, weight=1)

        grid_frame = tk.Frame(grid_container, bg=self.colors["card"], padx=self._px(4), pady=self._px(4))
        grid_frame.grid(row=0, column=0, sticky="nsew")
        grid_frame.bind("<ButtonRelease-1>", self._end_drag)

        for idx in range(1, 14):
            grid_frame.columnconfigure(idx, weight=1, uniform=f"rm_col_{player}")
            grid_frame.rowconfigure(idx, weight=1, uniform=f"rm_row_{player}")

        for idx, rank in enumerate(RANK_GRID):
            tk.Label(
                grid_frame,
                text=rank,
                bg=self.colors["card"],
                fg=self.colors["muted"],
                font=self.font_small_bold,
            ).grid(row=0, column=idx + 1, padx=1, pady=1)
            tk.Label(
                grid_frame,
                text=rank,
                bg=self.colors["card"],
                fg=self.colors["muted"],
                font=self.font_small_bold,
            ).grid(row=idx + 1, column=0, padx=1, pady=1)

        self.range_cells[player] = {}
        for row_idx in range(len(RANK_GRID)):
            for col_idx in range(len(RANK_GRID)):
                label = self._cell_label(row_idx, col_idx)
                btn = tk.Label(
                    grid_frame,
                    text=label,
                    width=4,
                    height=2,
                    font=self.font_cell,
                    relief="flat",
                    borderwidth=0,
                    highlightthickness=1,
                    highlightbackground=self.colors["grid_border"],
                    cursor="hand2",
                    takefocus=0,
                )
                btn.grid(row=row_idx + 1, column=col_idx + 1, sticky="nsew", padx=0, pady=0)
                btn.bind(
                    "<ButtonPress-1>",
                    lambda _e, r=row_idx, c=col_idx, p=player: self._start_drag(p, r, c),
                )
                btn.bind(
                    "<Double-Button-1>",
                    lambda _e, r=row_idx, c=col_idx, p=player: self._open_combo_editor(p, r, c),
                )
                btn.bind(
                    "<Button-3>",
                    lambda _e, r=row_idx, c=col_idx, p=player: self._clear_cell_weight(p, r, c),
                )
                btn.bind(
                    "<Control-Button-1>",
                    lambda _e, r=row_idx, c=col_idx, p=player: self._clear_cell_weight(p, r, c),
                )
                self.range_cells[player][(row_idx, col_idx)] = btn
                self.cell_lookup[btn] = (player, row_idx, col_idx)

        # Matrix legend below grid
        legend = tk.Frame(grid_outer, bg=self.colors["card"])
        legend.grid(row=1, column=0, sticky="ew", pady=(self._px(4), 0))
        for color, text in (
            (self.colors["grid_pair"], "Diagonal = Pairs (6)"),
            (self.colors["grid_suited"], "Upper = Suited (4)"),
            (self.colors["grid_offsuit"], "Lower = Offsuit (12)"),
            (self.colors["accent_soft"], "Active Weight"),
        ):
            swatch = tk.Frame(legend, bg=color, width=self._px(12), height=self._px(12), highlightbackground="#94a3b8", highlightthickness=1)
            swatch.pack(side="left", padx=(0, self._px(4)))
            tk.Label(legend, text=text, bg=self.colors["card"], fg=self.colors["muted"], font=self.font_small).pack(
                side="left", padx=(0, self._px(10))
            )

        # Right Selection & Visual Suit-Combo Panel
        detail_card = tk.Frame(
            parent,
            bg=self.colors["card"],
            highlightbackground=self.colors["card_border"],
            highlightthickness=1,
        )
        detail_card.grid(row=2, column=1, sticky="nsew", padx=(self._px(4), self._px(6)), pady=(0, self._px(6)))
        detail_card.columnconfigure(0, weight=1)
        detail_card.rowconfigure(7, weight=1)

        vars_for_player = {
            "label": tk.StringVar(value="Select any cell to inspect"),
            "weight": tk.StringVar(value=""),
            "overrides": tk.StringVar(value="Overrides: 0 combos"),
            "brush": tk.StringVar(value="1.0"),
        }
        self.range_vars[player] = vars_for_player

        tk.Label(
            detail_card,
            text="Selection & Brush",
            bg=self.colors["card"],
            fg=self.colors["ink"],
            font=self.font_card_title,
        ).grid(row=0, column=0, sticky="w", padx=self._px(10), pady=(self._px(8), self._px(2)))

        tk.Label(
            detail_card,
            textvariable=vars_for_player["label"],
            bg=self.colors["card"],
            fg=self.colors["accent_dark"],
            font=self.font_label,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", padx=self._px(10))

        w_row = tk.Frame(detail_card, bg=self.colors["card"])
        w_row.grid(row=2, column=0, sticky="ew", padx=self._px(10), pady=(self._px(6), self._px(4)))
        w_row.columnconfigure(1, weight=1)
        tk.Label(w_row, text="Weight:", bg=self.colors["card"], fg=self.colors["muted"], font=self.font_small_bold).grid(
            row=0, column=0, sticky="w", padx=(0, self._px(6))
        )
        weight_entry = ttk.Entry(w_row, textvariable=vars_for_player["weight"], width=10)
        weight_entry.grid(row=0, column=1, sticky="ew")
        weight_entry.bind("<Return>", lambda _e, p=player: self._apply_cell_weight(p))

        btn_row = tk.Frame(detail_card, bg=self.colors["card"])
        btn_row.grid(row=3, column=0, sticky="ew", padx=self._px(10), pady=(0, self._px(4)))
        btn_row.columnconfigure(0, weight=1)
        btn_row.columnconfigure(1, weight=1)
        btn_row.columnconfigure(2, weight=1)
        ttk.Button(btn_row, text="Apply", style="Small.TButton", command=lambda p=player: self._apply_cell_weight(p)).grid(
            row=0, column=0, sticky="ew", padx=(0, self._px(2))
        )
        ttk.Button(btn_row, text="Clear", style="Small.TButton", command=lambda p=player: self._clear_cell_weight(p)).grid(
            row=0, column=1, sticky="ew", padx=self._px(2)
        )
        ttk.Button(
            btn_row,
            text="Edit Combos",
            style="Small.TButton",
            command=lambda p=player: self._edit_selected_combos(p),
        ).grid(row=0, column=2, sticky="ew", padx=(self._px(2), 0))

        # Brush weight controls
        brush_frame = tk.Frame(detail_card, bg=self.colors["subtle_bg"], padx=self._px(8), pady=self._px(6), highlightbackground="#e2e8f0", highlightthickness=1)
        brush_frame.grid(row=4, column=0, sticky="ew", padx=self._px(10), pady=(self._px(4), self._px(6)))
        brush_frame.columnconfigure(1, weight=1)
        tk.Label(brush_frame, text="Brush weight:", bg=self.colors["subtle_bg"], fg=self.colors["ink_secondary"], font=self.font_small_bold).grid(
            row=0, column=0, sticky="w", padx=(0, self._px(6))
        )
        brush_entry = ttk.Entry(brush_frame, textvariable=vars_for_player["brush"], width=8)
        brush_entry.grid(row=0, column=1, sticky="ew")
        brush_entry.bind("<Return>", lambda _e, p=player: self._apply_brush_preview(p))

        swatches = tk.Frame(brush_frame, bg=self.colors["subtle_bg"])
        swatches.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(self._px(5), 0))
        swatch_specs = [
            (0.25, "#d1fae5", "#065f46"),
            (0.5, "#6ee7b7", "#064e3b"),
            (0.75, "#34d399", "#064e3b"),
            (1.0, "#10b981", "#ffffff"),
        ]
        for idx, (val, bg, fg) in enumerate(swatch_specs):
            swatches.columnconfigure(idx, weight=1)
            tk.Button(
                swatches,
                text=f"{int(val * 100)}%",
                bg=bg,
                fg=fg,
                activebackground=bg,
                activeforeground=fg,
                relief="flat",
                font=self.font_small_bold,
                pady=self._px(3),
                cursor="hand2",
                command=lambda v=val, p=player: self._set_brush_weight(p, v),
            ).grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else self._px(2), 0))

        # Suit-combo visual preview header
        combo_hdr = tk.Frame(detail_card, bg=self.colors["card"])
        combo_hdr.grid(row=5, column=0, sticky="ew", padx=self._px(10))
        tk.Label(
            combo_hdr,
            text="Suit Combos in Cell",
            bg=self.colors["card"],
            fg=self.colors["ink_secondary"],
            font=self.font_small_bold,
        ).pack(side="left")
        tk.Label(
            combo_hdr,
            textvariable=vars_for_player["overrides"],
            bg=self.colors["card"],
            fg=self.colors["muted"],
            font=self.font_small,
        ).pack(side="right")

        preview_container = tk.Frame(
            detail_card,
            bg=self.colors["subtle_bg"],
            highlightbackground="#e2e8f0",
            highlightthickness=1,
        )
        preview_container.grid(row=7, column=0, sticky="nsew", padx=self._px(10), pady=(self._px(4), self._px(10)))
        preview_container.columnconfigure(0, weight=1)
        preview_container.rowconfigure(0, weight=1)

        preview_canvas = tk.Canvas(preview_container, bg=self.colors["subtle_bg"], highlightthickness=0, bd=0)
        preview_scroll = ttk.Scrollbar(preview_container, orient="vertical", command=preview_canvas.yview)
        preview_inner = tk.Frame(preview_canvas, bg=self.colors["subtle_bg"], padx=self._px(6), pady=self._px(6))
        preview_inner.columnconfigure(0, weight=1)
        preview_inner.columnconfigure(1, weight=1)
        p_win = preview_canvas.create_window((0, 0), window=preview_inner, anchor="nw")
        preview_inner.bind("<Configure>", lambda _e, c=preview_canvas: c.configure(scrollregion=c.bbox("all")))
        preview_canvas.bind("<Configure>", lambda e, c=preview_canvas, wid=p_win: c.itemconfigure(wid, width=e.width))
        preview_canvas.configure(yscrollcommand=preview_scroll.set)
        preview_canvas.grid(row=0, column=0, sticky="nsew")
        preview_scroll.grid(row=0, column=1, sticky="ns")
        self._scrollable_canvases.append(preview_canvas)
        self.range_preview_frames[player] = preview_inner

        tk.Label(
            preview_inner,
            text="Select a hand class to see its visual card combinations and board blockers.",
            bg=self.colors["subtle_bg"],
            fg=self.colors["muted"],
            font=self.font_small,
            wraplength=self._px(220),
            justify="left",
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=self._px(4))

    def _build_solution_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=3)
        parent.columnconfigure(1, weight=2, minsize=self._px(300))
        parent.rowconfigure(2, weight=1)

        # Top Context Strip: Mini board cards + solve metrics
        ctx_strip = tk.Frame(
            parent,
            bg=self.colors["subtle_bg"],
            highlightbackground="#e2e8f0",
            highlightthickness=1,
            padx=self._px(8),
            pady=self._px(6),
        )
        ctx_strip.grid(row=0, column=0, columnspan=2, sticky="ew", padx=self._px(6), pady=(self._px(6), self._px(4)))
        ctx_strip.columnconfigure(1, weight=1)

        board_mini = tk.Frame(ctx_strip, bg=self.colors["felt"], padx=self._px(4), pady=self._px(3))
        board_mini.grid(row=0, column=0, sticky="w", padx=(0, self._px(10)))
        self.solution_board_frame = board_mini

        metrics_block = tk.Frame(ctx_strip, bg=self.colors["subtle_bg"])
        metrics_block.grid(row=0, column=1, sticky="ew")
        metrics_block.columnconfigure(0, weight=1)
        tk.Label(
            metrics_block,
            textvariable=self.solution_metrics_var,
            bg=self.colors["subtle_bg"],
            fg=self.colors["ink"],
            font=self.font_label,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        tk.Label(
            metrics_block,
            textvariable=self.solution_mix_var,
            bg=self.colors["subtle_bg"],
            fg=self.colors["ink_secondary"],
            font=self.font_small,
            anchor="w",
        ).grid(row=1, column=0, sticky="w")

        # Node selector & tree navigation pills
        nav_card = tk.Frame(parent, bg=self.colors["card"], padx=self._px(6), pady=self._px(4))
        nav_card.grid(row=1, column=0, columnspan=2, sticky="ew")
        nav_card.columnconfigure(2, weight=1)

        self.solution_back_btn = ttk.Button(
            nav_card,
            text="\u2190 Back",
            style="Small.TButton",
            command=self._solution_step_back,
            state="disabled",
        )
        self.solution_back_btn.grid(row=0, column=0, padx=(0, self._px(6)))

        tk.Label(
            nav_card,
            text="Decision Node:",
            bg=self.colors["card"],
            fg=self.colors["muted"],
            font=self.font_small_bold,
        ).grid(row=0, column=1, padx=(0, self._px(6)))

        selector = ttk.Combobox(
            nav_card,
            textvariable=self.solution_node_display_var,
            state="readonly",
            width=40,
        )
        selector.grid(row=0, column=2, sticky="ew")
        selector.bind("<<ComboboxSelected>>", self._on_solution_node_selected)
        self.solution_node_selector = selector

        tk.Label(
            nav_card,
            textvariable=self.solution_actor_var,
            bg=self.colors["accent_soft"],
            fg=self.colors["accent_dark"],
            font=self.font_small_bold,
            padx=self._px(8),
            pady=self._px(3),
        ).grid(row=0, column=3, padx=(self._px(8), 0))

        # Next action quick-jump pills + situation summary
        nav_row2 = tk.Frame(nav_card, bg=self.colors["card"])
        nav_row2.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(self._px(4), 0))
        nav_row2.columnconfigure(1, weight=1)

        tk.Label(
            nav_row2,
            textvariable=self.solution_situation_var,
            bg=self.colors["card"],
            fg=self.colors["ink_secondary"],
            font=self.font_small,
        ).grid(row=0, column=0, sticky="w", padx=(0, self._px(10)))

        pills_frame = tk.Frame(nav_row2, bg=self.colors["card"])
        pills_frame.grid(row=0, column=1, sticky="w")
        self.solution_nav_frame = pills_frame

        # 13x13 Strategy Matrix
        sol_left = tk.Frame(parent, bg=self.colors["card"])
        sol_left.grid(row=2, column=0, sticky="nsew", padx=(self._px(6), self._px(4)), pady=(0, self._px(6)))
        sol_left.rowconfigure(0, weight=1)
        sol_left.columnconfigure(0, weight=1)

        grid_container = tk.Frame(
            sol_left,
            bg=self.colors["card"],
            highlightbackground=self.colors["card_border"],
            highlightthickness=1,
        )
        grid_container.grid(row=0, column=0, sticky="nsew")
        grid_container.rowconfigure(0, weight=1)
        grid_container.columnconfigure(0, weight=1)

        grid_frame = tk.Frame(grid_container, bg=self.colors["card"], padx=self._px(4), pady=self._px(4))
        grid_frame.grid(row=0, column=0, sticky="nsew")

        for idx, rank in enumerate(RANK_GRID):
            tk.Label(
                grid_frame,
                text=rank,
                bg=self.colors["card"],
                fg=self.colors["muted"],
                font=self.font_small_bold,
            ).grid(row=0, column=idx + 1, padx=1, pady=1)
            tk.Label(
                grid_frame,
                text=rank,
                bg=self.colors["card"],
                fg=self.colors["muted"],
                font=self.font_small_bold,
            ).grid(row=idx + 1, column=0, padx=1, pady=1)

        self.solution_cells = {}
        for row_idx in range(len(RANK_GRID)):
            for col_idx in range(len(RANK_GRID)):
                canvas = tk.Canvas(
                    grid_frame,
                    width=self.solution_cell_width,
                    height=self.solution_cell_height,
                    bg=self.colors["solution_placeholder"],
                    highlightthickness=1,
                    highlightbackground=self.colors["solution_border"],
                    bd=0,
                    cursor="hand2",
                )
                canvas.grid(row=row_idx + 1, column=col_idx + 1, padx=0, pady=0)
                canvas.bind("<Enter>", lambda _e, r=row_idx, c=col_idx: self._solution_hover(r, c))
                canvas.bind("<Button-1>", lambda _e, r=row_idx, c=col_idx: self._solution_toggle_pin(r, c))
                self.solution_cells[(row_idx, col_idx)] = canvas
                self._draw_solution_cell(canvas, self._cell_label(row_idx, col_idx), 0.0, 0.0, 0.0, 0.0, has_solution=False)

        # Color legend strip below solution matrix
        leg = tk.Frame(sol_left, bg=self.colors["card"])
        leg.grid(row=1, column=0, sticky="ew", pady=(self._px(4), 0))
        for color, text in (
            (self.colors["solution_fold"], "Fold"),
            (self.colors["solution_call"], "Check / Call"),
            (self.colors["solution_raise"], "Bet / Raise"),
        ):
            swatch = tk.Frame(leg, bg=color, width=self._px(12), height=self._px(12))
            swatch.pack(side="left", padx=(0, self._px(4)))
            tk.Label(leg, text=text, bg=self.colors["card"], fg=self.colors["ink_secondary"], font=self.font_small).pack(
                side="left", padx=(0, self._px(10))
            )
        tk.Label(
            leg,
            text="Height = Reach %   \u2022   Hover to preview, click cell to pin",
            bg=self.colors["card"],
            fg=self.colors["muted"],
            font=self.font_small,
        ).pack(side="right")

        # Right Visual Combo Strategy Inspector
        detail_card = tk.Frame(
            parent,
            bg=self.colors["card"],
            highlightbackground=self.colors["card_border"],
            highlightthickness=1,
        )
        detail_card.grid(row=2, column=1, sticky="nsew", padx=(self._px(4), self._px(6)), pady=(0, self._px(6)))
        detail_card.columnconfigure(0, weight=1)
        detail_card.rowconfigure(3, weight=1)

        self.solution_detail_header = tk.Label(
            detail_card,
            text="Combo Strategy Inspector",
            bg=self.colors["card"],
            fg=self.colors["ink"],
            font=self.font_card_title,
            anchor="w",
        )
        self.solution_detail_header.grid(row=0, column=0, sticky="ew", padx=self._px(10), pady=(self._px(8), self._px(2)))

        self.solution_detail_sub = tk.Label(
            detail_card,
            text="Run a solve to inspect exact card-combo frequencies.",
            bg=self.colors["card"],
            fg=self.colors["muted"],
            font=self.font_small,
            anchor="w",
            justify="left",
            wraplength=self._px(300),
        )
        self.solution_detail_sub.grid(row=1, column=0, sticky="ew", padx=self._px(10))

        mix_canvas = tk.Canvas(
            detail_card,
            height=self._px(12),
            bg=self.colors["solution_placeholder"],
            highlightthickness=0,
            bd=0,
        )
        mix_canvas.grid(row=2, column=0, sticky="ew", padx=self._px(10), pady=(self._px(6), self._px(6)))
        self.solution_detail_mix_canvas = mix_canvas

        rows_container = tk.Frame(
            detail_card,
            bg=self.colors["subtle_bg"],
            highlightbackground="#e2e8f0",
            highlightthickness=1,
        )
        rows_container.grid(row=3, column=0, sticky="nsew", padx=self._px(10), pady=(0, self._px(10)))
        rows_container.rowconfigure(0, weight=1)
        rows_container.columnconfigure(0, weight=1)

        d_canvas = tk.Canvas(rows_container, bg=self.colors["subtle_bg"], highlightthickness=0, bd=0)
        d_scroll = ttk.Scrollbar(rows_container, orient="vertical", command=d_canvas.yview)
        d_inner = tk.Frame(d_canvas, bg=self.colors["subtle_bg"], padx=self._px(6), pady=self._px(6))
        d_inner.columnconfigure(0, weight=1)
        d_win = d_canvas.create_window((0, 0), window=d_inner, anchor="nw")
        d_inner.bind("<Configure>", lambda _e, c=d_canvas: c.configure(scrollregion=c.bbox("all")))
        d_canvas.bind("<Configure>", lambda e, c=d_canvas, wid=d_win: c.itemconfigure(wid, width=e.width))
        d_canvas.configure(yscrollcommand=d_scroll.set)
        d_canvas.grid(row=0, column=0, sticky="nsew")
        d_scroll.grid(row=0, column=1, sticky="ns")

        self.solution_detail_canvas = d_canvas
        self._scrollable_canvases.append(d_canvas)
        self.solution_detail_rows_frame = d_inner

    def _build_log_tab(self, parent: ttk.Frame) -> None:
        wrapper = tk.Frame(parent, bg=self.colors["card"], padx=self._px(10), pady=self._px(10))
        wrapper.grid(row=0, column=0, sticky="nsew")
        wrapper.rowconfigure(1, weight=1)
        wrapper.columnconfigure(0, weight=1)

        top = tk.Frame(wrapper, bg=self.colors["card"])
        top.grid(row=0, column=0, sticky="ew", pady=(0, self._px(6)))
        tk.Label(
            top,
            text="Solver Execution Log",
            bg=self.colors["card"],
            fg=self.colors["ink"],
            font=self.font_card_title,
        ).pack(side="left")
        ttk.Button(top, text="Clear Log", style="Small.TButton", command=self._clear_log).pack(side="right")

        text_frame = tk.Frame(wrapper, bg=self.colors["card"])
        text_frame.grid(row=1, column=0, sticky="nsew")
        text_frame.rowconfigure(0, weight=1)
        text_frame.columnconfigure(0, weight=1)

        self.output = tk.Text(
            text_frame,
            state="disabled",
            wrap="word",
            font=self.font_mono,
            bg="#0f172a",
            fg="#e2e8f0",
            insertbackground="#e2e8f0",
            relief="flat",
            padx=self._px(10),
            pady=self._px(10),
        )
        scroll = ttk.Scrollbar(text_frame, orient="vertical", command=self.output.yview)
        self.output.configure(yscrollcommand=scroll.set)
        self.output.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

    def _build_status_bar(self) -> None:
        bar = tk.Frame(
            self.root,
            bg="#e2e8f0",
            highlightbackground="#cbd5e1",
            highlightthickness=1,
        )
        bar.grid(row=3, column=0, sticky="ew")
        tk.Label(
            bar,
            textvariable=self.status_text,
            bg="#e2e8f0",
            fg=self.colors["ink_secondary"],
            font=self.font_small,
            anchor="w",
            padx=self._px(12),
            pady=self._px(4),
        ).pack(side="left", fill="x", expand=True)

    # ------------------------------------------------------------------
    # Dynamic context updates
    # ------------------------------------------------------------------
    def _on_board_text_changed(self) -> None:
        self._refresh_board_visuals()
        self._refresh_range_summary(0)
        self._refresh_range_summary(1)
        self._refresh_matrix(0)
        self._refresh_matrix(1)
        self._refresh_range_combo_preview(0)
        self._refresh_range_combo_preview(1)

    def _safe_board_cards(self) -> List[str]:
        try:
            return parse_board(self.board.get())
        except ValueError:
            return []

    def _refresh_board_visuals(self) -> None:
        cards = self._safe_board_cards()
        cw = self._px(58)
        ch = self._px(82)
        if cards and len(cards) == 5:
            for idx, lbl in enumerate(self.board_card_labels):
                photo = self.card_assets.card_image(cards[idx], cw, ch)
                lbl.configure(image=photo)
            self.board_status_text.set(f"Valid river board ({' '.join(cards)})")
            if self.board_status_label is not None:
                self.board_status_label.configure(fg=self.colors["accent_dark"])
        else:
            for idx, lbl in enumerate(self.board_card_labels):
                photo = self.card_assets.empty_slot_image(cw, ch, str(idx + 1))
                lbl.configure(image=photo)
            self.board_status_text.set("Need exactly 5 unique cards (e.g., Ks Th 7s 4d 2s)")
            if self.board_status_label is not None:
                self.board_status_label.configure(fg=self.colors["danger"])

        self._refresh_solution_board_mini(cards)

    def _refresh_solution_board_mini(self, cards: List[str] | None = None) -> None:
        frame = self.solution_board_frame
        if frame is None:
            return
        for child in frame.winfo_children():
            child.destroy()
        if cards is None:
            if self.solution_game is not None:
                # Reconstruct board from current game if available
                cards = list(self.solution_game.config.board)
            else:
                cards = self._safe_board_cards()
        cw = self._px(34)
        ch = self._px(46)
        if len(cards) == 5:
            for idx, card in enumerate(cards):
                photo = self.card_assets.card_image(card, cw, ch)
                tk.Label(frame, image=photo, bg=self.colors["felt"], bd=0).grid(
                    row=0, column=idx, padx=self._px(1)
                )
        else:
            for idx in range(5):
                photo = self.card_assets.empty_slot_image(cw, ch, "?")
                tk.Label(frame, image=photo, bg=self.colors["felt"], bd=0).grid(
                    row=0, column=idx, padx=self._px(1)
                )

    def _refresh_pot_context(self) -> None:
        try:
            pot = int(self.pot.get())
            stack = int(self.stack.get())
            if pot <= 0 or stack <= 0:
                raise ValueError
        except ValueError:
            self.pot_context_text.set("Enter positive integer pot & stack sizes.")
            return
        spr = stack / float(pot)
        max_pot = pot + 2 * stack
        self.pot_context_text.set(
            f"SPR: {spr:.1f}x   \u2022   Max Pot: {max_pot:,} chips"
        )

    def _refresh_bet_preview(self) -> None:
        try:
            pot = int(self.pot.get())
            stack = int(self.stack.get())
            sizes = parse_bet_sizes(self.bet_sizes.get())
        except ValueError:
            self.bet_preview_text.set("Enter valid positive numbers (e.g., 0.5, 1.0).")
            return
        self.bet_preview_text.set(
            preview_bet_sizes(pot, stack, sizes, bool(self.include_all_in.get()))
        )

    def _refresh_solver_badge(self) -> None:
        path = self.solver_path.get().strip()
        ready = bool(path and os.path.exists(path))
        if ready:
            self.solver_badge_text.set("\u25cf C++ Solver Ready")
            if self.solver_badge_label is not None:
                self.solver_badge_label.configure(
                    bg=self.colors["accent_soft"],
                    fg=self.colors["accent_dark"],
                )
        else:
            self.solver_badge_text.set("Solver Missing \u2014 Set Path")
            if self.solver_badge_label is not None:
                self.solver_badge_label.configure(
                    bg=self.colors["warn_bg"],
                    fg=self.colors["warn_ink"],
                )

    def _refresh_algo_description(self) -> None:
        label = self.algorithm.get()
        badge, short, detail = ALGORITHM_INFO.get(
            label, ("", "", "")
        )
        if self.algo_desc_title is not None:
            self.algo_desc_title.configure(text=label)
        if self.algo_desc_badge is not None:
            self.algo_desc_badge.configure(text=badge)
        if self.algo_desc_body is not None:
            self.algo_desc_body.configure(text=f"{short} {detail}")

    def _refresh_range_summary(self, player: int) -> None:
        lbl = self.range_summary_labels.get(player)
        if lbl is None:
            return
        board = self._safe_board_cards()
        model = self.range_models[player]
        summary = summarize_range(board, model.cells, model.combos)
        lbl.configure(text=summary["status_text"])

    def _on_toggle_four_color(self) -> None:
        self.card_assets.set_four_color(bool(self.four_color.get()))
        self._refresh_board_visuals()
        self._refresh_range_combo_preview(0)
        self._refresh_range_combo_preview(1)
        if self.solution_pinned_cell is not None:
            self._solution_hover(*self.solution_pinned_cell, force=True)
        elif self.solution_hovered_cell is not None:
            self._solution_hover(*self.solution_hovered_cell, force=True)

    # ------------------------------------------------------------------
    # Toggle panels & dialogs
    # ------------------------------------------------------------------
    def _toggle_solver_settings(self) -> None:
        is_open = self.solver_settings_open.get()
        self.solver_settings_open.set(not is_open)
        if not is_open:
            self.solver_settings_frame.grid(row=7, column=0, sticky="ew", pady=(self._px(4), 0))
            self.solver_toggle_btn.configure(text="\u25be Solver binary settings")
        else:
            self.solver_settings_frame.grid_forget()
            self.solver_toggle_btn.configure(text="\u25b8 Solver binary settings")

    def _toggle_advanced_bets(self) -> None:
        is_open = self.advanced_bets_open.get()
        self.advanced_bets_open.set(not is_open)
        if not is_open:
            self.advanced_bets_frame.grid(row=5, column=0, sticky="ew", pady=(self._px(4), 0))
            self.advanced_bets_button.configure(text="\u25be Advanced bet sizing (by position & action)")
        else:
            self.advanced_bets_frame.grid_forget()
            self.advanced_bets_button.configure(text="\u25b8 Advanced bet sizing (by position & action)")

    def _randomize_board(self) -> None:
        picks = random.sample(HAND_ORDER, 5)
        self.board.set(" ".join(picks))

    def _open_card_picker(self) -> None:
        top = tk.Toplevel(self.root)
        top.title("Select 5 River Community Cards")
        top.configure(bg=self.colors["bg"])
        top.transient(self.root)
        top.grab_set()

        selected: List[str] = list(self._safe_board_cards())

        header = tk.Frame(top, bg=self.colors["header"], padx=self._px(14), pady=self._px(10))
        header.pack(fill="x")
        tk.Label(
            header,
            text="Pick 5 River Board Cards",
            bg=self.colors["header"],
            fg="#f8fafc",
            font=self.font_card_title,
        ).pack(anchor="w")
        count_var = tk.StringVar()
        tk.Label(
            header,
            textvariable=count_var,
            bg=self.colors["header"],
            fg=self.colors["header_sub"],
            font=self.font_small,
        ).pack(anchor="w")

        # Preview felt
        felt = tk.Frame(top, bg=self.colors["felt"], padx=self._px(10), pady=self._px(8))
        felt.pack(fill="x", padx=self._px(12), pady=(self._px(10), self._px(6)))
        preview_labels: List[tk.Label] = []
        for idx in range(5):
            lbl = tk.Label(felt, bg=self.colors["felt"], bd=0)
            lbl.pack(side="left", padx=self._px(4))
            preview_labels.append(lbl)

        # 52-card grid (4 suit rows x 13 ranks)
        deck_frame = tk.Frame(
            top,
            bg=self.colors["card"],
            highlightbackground=self.colors["card_border"],
            highlightthickness=1,
            padx=self._px(8),
            pady=self._px(8),
        )
        deck_frame.pack(padx=self._px(12), pady=self._px(4))

        cw = self._px(40)
        ch = self._px(54)
        pcw = self._px(48)
        pch = self._px(66)
        card_buttons: Dict[str, tk.Label] = {}

        def refresh_picker() -> None:
            count_var.set(f"Selected {len(selected)} / 5 cards. Click cards below to toggle.")
            for idx in range(5):
                if idx < len(selected):
                    img = self.card_assets.card_image(selected[idx], pcw, pch)
                else:
                    img = self.card_assets.empty_slot_image(pcw, pch, str(idx + 1))
                preview_labels[idx].configure(image=img)
            sel_set = set(selected)
            for card_code, lbl_w in card_buttons.items():
                is_sel = card_code in sel_set
                img = self.card_assets.card_image(card_code, cw, ch, selected=is_sel)
                lbl_w.configure(image=img)

        def toggle_card(card_code: str) -> None:
            if card_code in selected:
                selected.remove(card_code)
            elif len(selected) < 5:
                selected.append(card_code)
            refresh_picker()

        for row_idx, suit in enumerate(SUITS):
            suit_icon = self.card_assets.suit_icon(suit, self._px(22))
            suit_hdr = tk.Frame(deck_frame, bg=self.colors["card"], padx=self._px(4))
            suit_hdr.grid(row=row_idx, column=0, sticky="w", padx=(0, self._px(6)), pady=self._px(2))
            tk.Label(suit_hdr, image=suit_icon, bg=self.colors["card"]).pack(side="left")
            tk.Label(
                suit_hdr,
                text=SUIT_LABELS[suit],
                bg=self.colors["card"],
                fg=suit_color(suit, four_color=self.four_color.get()),
                font=self.font_small_bold,
                width=9,
                anchor="w",
            ).pack(side="left", padx=(self._px(4), 0))

            for col_idx, rank in enumerate(RANK_GRID):
                card_code = f"{rank}{suit}"
                btn = tk.Label(deck_frame, bg=self.colors["card"], cursor="hand2", bd=0)
                btn.grid(row=row_idx, column=col_idx + 1, padx=self._px(1), pady=self._px(2))
                btn.bind("<Button-1>", lambda _e, cc=card_code: toggle_card(cc))
                card_buttons[card_code] = btn

        def pick_random() -> None:
            selected.clear()
            selected.extend(random.sample(HAND_ORDER, 5))
            refresh_picker()

        def clear_all() -> None:
            selected.clear()
            refresh_picker()

        def apply_board() -> None:
            if len(selected) != 5:
                messagebox.showerror("Need 5 cards", "Please select exactly 5 river cards.", parent=top)
                return
            self.board.set(" ".join(selected))
            top.destroy()

        footer = tk.Frame(top, bg=self.colors["bg"], padx=self._px(12), pady=self._px(10))
        footer.pack(fill="x")
        ttk.Button(footer, text="Random 5", command=pick_random).pack(side="left", padx=(0, self._px(6)))
        ttk.Button(footer, text="Clear", command=clear_all).pack(side="left")
        ttk.Button(footer, text="Cancel", command=top.destroy).pack(side="right", padx=(self._px(6), 0))
        apply_btn = tk.Button(
            footer,
            text="Apply Board",
            command=apply_board,
            bg=self.colors["accent"],
            fg="#ffffff",
            activebackground=self.colors["accent_dark"],
            relief="flat",
            font=self.font_label,
            padx=self._px(14),
            pady=self._px(5),
            cursor="hand2",
        )
        apply_btn.pack(side="right")

        refresh_picker()

    def _open_html_guide(self) -> None:
        guide_path = DEFAULT_DOCS_DIR / "user_guide.html"
        images_dir = DEFAULT_DOCS_DIR / "images"
        if not images_dir.exists() or not (images_dir / "app_layout_map.png").exists():
            try:
                generate_guide_assets(DEFAULT_DOCS_DIR)
            except Exception as exc:
                self._show_error("Guide assets error", f"Failed to generate guide images: {exc}")
                return
        if not guide_path.exists():
            self._show_error("Guide not found", f"Expected HTML manual at:\n{guide_path}")
            return
        webbrowser.open(guide_path.resolve().as_uri())
        self._set_status(f"Opened visual guide: {guide_path.name}")

    def _apply_sample_scenario(self, scenario: Dict[str, object], auto_solve: bool = False) -> None:
        self.board.set(str(scenario["board"]))
        self.pot.set(str(scenario["pot"]))
        self.stack.set(str(scenario["stack"]))
        self.bet_sizes.set(str(scenario["bet_sizes"]))
        self.oop_first_bets.set(str(scenario.get("oop_first_bets", "")))
        self.ip_first_bets.set(str(scenario.get("ip_first_bets", "")))
        self.oop_first_raises.set(str(scenario.get("oop_first_raises", "")))
        self.ip_first_raises.set(str(scenario.get("ip_first_raises", "")))
        self.oop_next_raises.set(str(scenario.get("oop_next_raises", "")))
        self.ip_next_raises.set(str(scenario.get("ip_next_raises", "")))
        self.include_all_in.set(bool(scenario.get("include_all_in", True)))
        self._set_algorithm_label(str(scenario.get("algo", "CFR+")))
        self.iterations.set(str(scenario.get("iterations", "500")))
        self.target_expl.set(str(scenario.get("target_expl", "")))

        has_adv = any(
            scenario.get(k)
            for k in (
                "oop_first_bets",
                "ip_first_bets",
                "oop_first_raises",
                "ip_first_raises",
                "oop_next_raises",
                "ip_next_raises",
            )
        )
        if has_adv and not self.advanced_bets_open.get():
            self._toggle_advanced_bets()

        for p_idx, preset_key in ((0, "p0_preset"), (1, "p1_preset")):
            preset_name = scenario.get(preset_key)
            if isinstance(preset_name, str) and preset_name in RANGE_PRESETS:
                self._apply_range_preset(p_idx, preset_name)
            else:
                self._reset_range(p_idx)

        name = str(scenario["name"])
        self._log(f"Loaded scenario: {name} -- {scenario.get('description', '')}")
        self._set_status(f"Loaded scenario: {name}")
        if auto_solve and not self.solve_running:
            self._toggle_solve()

    def _run_guided_demo(self) -> None:
        demo = SAMPLE_SCENARIOS[1] if len(SAMPLE_SCENARIOS) > 1 else SAMPLE_SCENARIOS[0]
        self._apply_sample_scenario(demo, auto_solve=True)

    # ------------------------------------------------------------------
    # Interactive 8-Step Walkthrough Tour Coach
    # ------------------------------------------------------------------
    def _clear_walkthrough_highlight(self) -> None:
        widget = self._highlighted_widget
        prev = self._highlighted_prev
        if widget is not None and prev is not None:
            try:
                widget.configure(highlightbackground=prev[0], highlightthickness=prev[1])
            except tk.TclError:
                pass
        self._highlighted_widget = None
        self._highlighted_prev = None

    def _apply_walkthrough_highlight(self, target_key: str) -> None:
        self._clear_walkthrough_highlight()
        if target_key == "adv_bets" and not self.advanced_bets_open.get():
            self._toggle_advanced_bets()
        if target_key == "ranges":
            self._select_workspace_tab(self.ranges_tab_widget)
        elif target_key == "solution":
            self._select_workspace_tab(self.solution_tab_widget)
        elif target_key == "log":
            self._select_workspace_tab(self.log_tab_widget)

        widget = self.walkthrough_targets.get(target_key)
        if widget is None:
            return
        try:
            prev_bg = str(widget.cget("highlightbackground"))
            prev_th = int(widget.cget("highlightthickness"))
            widget.configure(highlightbackground="#f59e0b", highlightthickness=3)
            self._highlighted_widget = widget
            self._highlighted_prev = (prev_bg, prev_th)
        except tk.TclError:
            pass

        # Gently scroll left sidebar to keep target visible
        if self.sidebar_canvas is not None and target_key in ("board", "pot_stack", "bet_tree", "adv_bets", "solver"):
            try:
                self.root.update_idletasks()
                if target_key in ("board", "pot_stack"):
                    self.sidebar_canvas.yview_moveto(0.0)
                elif target_key in ("bet_tree", "adv_bets"):
                    self.sidebar_canvas.yview_moveto(0.38)
                else:
                    self.sidebar_canvas.yview_moveto(1.0)
            except tk.TclError:
                pass

    def _close_walkthrough(self) -> None:
        self._clear_walkthrough_highlight()
        if self.walkthrough_window is not None:
            try:
                self.walkthrough_window.destroy()
            except tk.TclError:
                pass
            self.walkthrough_window = None

    def _start_walkthrough(self, start_index: int = 0) -> None:
        self._close_walkthrough()
        self.walkthrough_index = max(0, min(len(WALKTHROUGH_STEPS) - 1, start_index))

        top = tk.Toplevel(self.root)
        top.title("Interactive Walkthrough \u2014 River Subgame Solver")
        top.configure(bg=self.colors["bg"])
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        w = min(self._px(510), max(self._px(380), screen_w - self._px(40)))
        h = min(self._px(460), max(self._px(340), screen_h - self._px(100)))
        px = max(0, min(screen_w - w - self._px(16), self.root.winfo_rootx() + self.root.winfo_width() - w - self._px(24)))
        py = max(self._px(20), min(screen_h - h - self._px(70), self.root.winfo_rooty() + self._px(100)))
        top.geometry(f"{w}x{h}+{px}+{py}")
        top.minsize(min(self._px(380), screen_w - 40), min(self._px(320), screen_h - 80))
        top.transient(self.root)
        top.protocol("WM_DELETE_WINDOW", self._close_walkthrough)
        self.walkthrough_window = top

        # Pack fixed header & bottom action bars FIRST so they never clip when resized.
        hdr = tk.Frame(top, bg=self.colors["header"], padx=self._px(14), pady=self._px(10))
        hdr.pack(side="top", fill="x")
        title_var = tk.StringVar()
        tk.Label(
            hdr,
            textvariable=title_var,
            bg=self.colors["header"],
            fg="#f8fafc",
            font=self.font_card_title,
            anchor="w",
        ).pack(anchor="w")
        progress_var = tk.StringVar()
        tk.Label(
            hdr,
            textvariable=progress_var,
            bg=self.colors["header"],
            fg="#fbbf24",
            font=self.font_small_bold,
            anchor="w",
        ).pack(anchor="w")

        footer = tk.Frame(top, bg=self.colors["bg"], padx=self._px(12), pady=self._px(10))
        footer.pack(side="bottom", fill="x")
        prev_btn = ttk.Button(footer, text="\u2190 Previous")
        prev_btn.pack(side="left")
        ttk.Button(footer, text="Close Tour", command=self._close_walkthrough).pack(side="right", padx=(self._px(6), 0))
        next_btn = tk.Button(
            footer,
            text="Next \u2192",
            bg=self.colors["accent"],
            fg="#ffffff",
            activebackground=self.colors["accent_dark"],
            relief="flat",
            font=self.font_label,
            padx=self._px(14),
            pady=self._px(4),
            cursor="hand2",
        )
        next_btn.pack(side="right")

        extras = tk.Frame(top, bg=self.colors["bg"], padx=self._px(12))
        extras.pack(side="bottom", fill="x", pady=(0, self._px(4)))
        ttk.Button(extras, text="Open Full HTML Visual Guide", style="Small.TButton", command=self._open_html_guide).pack(
            side="left", padx=(0, self._px(6))
        )
        ttk.Button(extras, text="Load & Solve Demo Spot", style="Small.TButton", command=self._run_guided_demo).pack(
            side="left"
        )

        # Scrollable read-only Text area for step content so nothing ever clips horizontally or vertically.
        content = tk.Frame(top, bg=self.colors["bg"], padx=self._px(12), pady=self._px(8))
        content.pack(side="top", fill="both", expand=True)
        content.rowconfigure(0, weight=1)
        content.columnconfigure(0, weight=1)

        body_text = tk.Text(
            content,
            width=20,
            height=6,
            wrap="word",
            bg=self.colors["card"],
            fg=self.colors["ink_secondary"],
            font=self.font_body,
            padx=self._px(12),
            pady=self._px(10),
            relief="flat",
            highlightthickness=1,
            highlightbackground=self.colors["card_border"],
            cursor="arrow",
            borderwidth=0,
        )
        body_scroll = ttk.Scrollbar(content, orient="vertical", command=body_text.yview)
        body_text.configure(yscrollcommand=body_scroll.set)
        body_text.grid(row=0, column=0, sticky="nsew")
        body_scroll.grid(row=0, column=1, sticky="ns")

        body_text.tag_configure(
            "wt_hdr_what",
            font=self.font_label,
            foreground=self.colors["ink"],
            spacing1=self._px(2),
            spacing3=self._px(2),
        )
        body_text.tag_configure(
            "wt_hdr_theory",
            font=self.font_label,
            foreground=self.colors["info_ink"],
            spacing1=self._px(10),
            spacing3=self._px(2),
        )
        body_text.tag_configure(
            "wt_hdr_tip",
            font=self.font_label,
            foreground=self.colors["accent_dark"],
            spacing1=self._px(10),
            spacing3=self._px(2),
        )
        body_text.tag_configure(
            "wt_body",
            font=self.font_body,
            foreground=self.colors["ink_secondary"],
            spacing2=self._px(2),
            spacing3=self._px(4),
            rmargin=self._px(10),
        )
        body_text.configure(state="disabled")

        def render_step() -> None:
            step = WALKTHROUGH_STEPS[self.walkthrough_index]
            title_var.set(step["title"])
            filled = self.walkthrough_index + 1
            total = len(WALKTHROUGH_STEPS)
            progress_var.set(f"Progress: {filled} / {total} steps completed")

            body_text.configure(state="normal")
            body_text.delete("1.0", tk.END)
            body_text.insert("end", "What This Section Does\n", ("wt_hdr_what",))
            body_text.insert("end", step["what_it_does"] + "\n", ("wt_body",))
            body_text.insert("end", "Poker & Solver Theory\n", ("wt_hdr_theory",))
            body_text.insert("end", step["theory_note"] + "\n", ("wt_body",))
            body_text.insert("end", "Try It Yourself\n", ("wt_hdr_tip",))
            body_text.insert("end", step["try_tip"] + "\n\n", ("wt_body",))
            body_text.yview_moveto(0.0)
            body_text.configure(state="disabled")

            prev_btn.configure(state="normal" if self.walkthrough_index > 0 else "disabled")
            next_btn.configure(text="Finish Tour" if filled == total else "Next \u2192")
            self._apply_walkthrough_highlight(step["target"])

        def go_prev() -> None:
            if self.walkthrough_index > 0:
                self.walkthrough_index -= 1
                render_step()

        def go_next() -> None:
            if self.walkthrough_index < len(WALKTHROUGH_STEPS) - 1:
                self.walkthrough_index += 1
                render_step()
            else:
                self._close_walkthrough()

        prev_btn.configure(command=go_prev)
        next_btn.configure(command=go_next)
        render_step()

    def _open_guide_dialog(self, initial_tab: int = 0) -> None:
        top = tk.Toplevel(self.root)
        top.title("River Subgame Solver \u2014 Workflow Guide & GTO Theory")
        top.configure(bg=self.colors["bg"])
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        w = min(self._px(800), max(self._px(520), int(screen_w * 0.86)))
        h = min(self._px(640), max(self._px(420), int(screen_h * 0.80)))
        px = max(0, (screen_w - w) // 2)
        py = max(self._px(24), min(screen_h - h - self._px(70), (screen_h - h) // 4))
        top.geometry(f"{w}x{h}+{px}+{py}")
        top.minsize(min(self._px(520), screen_w - 40), min(self._px(380), screen_h - 80))
        top.transient(self.root)

        # Pack fixed header and footer FIRST so the notebook never crowds them off-screen.
        header = tk.Frame(top, bg=self.colors["header"], padx=self._px(16), pady=self._px(12))
        header.pack(side="top", fill="x")
        header.columnconfigure(0, weight=1)
        title_box = tk.Frame(header, bg=self.colors["header"])
        title_box.grid(row=0, column=0, sticky="w")
        tk.Label(
            title_box,
            text="Workflow Guide & Poker Theory Primer",
            bg=self.colors["header"],
            fg="#f8fafc",
            font=self.font_title,
        ).pack(anchor="w")
        tk.Label(
            title_box,
            text="Plain-English explanations of ranges, blockers, raise math, exploitability, and CFR.",
            bg=self.colors["header"],
            fg=self.colors["header_sub"],
            font=self.font_small,
        ).pack(anchor="w")
        tk.Button(
            header,
            text="Open Visual HTML Manual",
            command=self._open_html_guide,
            bg=self.colors["accent"],
            fg="#ffffff",
            activebackground=self.colors["accent_dark"],
            relief="flat",
            font=self.font_small_bold,
            padx=self._px(10),
            pady=self._px(5),
            cursor="hand2",
        ).grid(row=0, column=1, sticky="e")

        footer = tk.Frame(top, bg=self.colors["bg"], padx=self._px(12), pady=self._px(8))
        footer.pack(side="bottom", fill="x")
        ttk.Button(
            footer,
            text="Start Interactive Walkthrough",
            command=lambda: (top.destroy(), self._start_walkthrough()),
        ).pack(side="left")
        ttk.Button(footer, text="Close", command=top.destroy).pack(side="right")

        nb = ttk.Notebook(top)
        nb.pack(side="top", fill="both", expand=True, padx=self._px(12), pady=(self._px(10), self._px(4)))

        def build_scroll_tab(tab_title: str, sections: List[Tuple[str, str]], include_suits: bool = False) -> ttk.Frame:
            tab = ttk.Frame(nb, style="App.TFrame")
            nb.add(tab, text=f"  {tab_title}  ")
            tab.rowconfigure(0, weight=1)
            tab.columnconfigure(0, weight=1)

            text_widget = tk.Text(
                tab,
                width=20,
                height=6,
                wrap="word",
                bg=self.colors["card"],
                fg=self.colors["ink_secondary"],
                font=self.font_body,
                padx=self._px(18),
                pady=self._px(14),
                relief="flat",
                borderwidth=0,
                highlightthickness=1,
                highlightbackground=self.colors["card_border"],
                cursor="arrow",
            )
            scroll = ttk.Scrollbar(tab, orient="vertical", command=text_widget.yview)
            text_widget.configure(yscrollcommand=scroll.set)
            text_widget.grid(row=0, column=0, sticky="nsew")
            scroll.grid(row=0, column=1, sticky="ns")

            text_widget.tag_configure(
                "guide_suit_hdr",
                font=self.font_card_title,
                foreground=self.colors["ink"],
                background=self.colors["subtle_bg"],
                spacing1=self._px(4),
                spacing3=self._px(6),
                rmargin=self._px(10),
            )
            text_widget.tag_configure(
                "sec_title",
                font=self.font_card_title,
                foreground=self.colors["accent_dark"],
                background=self.colors["subtle_bg"],
                spacing1=self._px(10),
                spacing3=self._px(5),
                rmargin=self._px(10),
            )
            text_widget.tag_configure(
                "sec_body",
                font=self.font_body,
                foreground=self.colors["ink_secondary"],
                spacing2=self._px(3),
                spacing3=self._px(6),
                lmargin1=self._px(6),
                lmargin2=self._px(14),
                rmargin=self._px(10),
            )
            text_widget.tag_configure(
                "sec_spacer",
                font=self.font_small,
                spacing1=self._px(2),
                spacing3=self._px(4),
            )

            # Retain PhotoImage references on the widget so Tkinter never garbage-collects them.
            embedded_images: List[tk.PhotoImage] = []
            if include_suits:
                text_widget.insert("end", "Card Suits (Toggle 4-Color Deck in Header)\n", ("guide_suit_hdr",))
                for s_code in SUITS:
                    icon = self.card_assets.suit_icon(s_code, self._px(18))
                    embedded_images.append(icon)
                    text_widget.image_create("end", image=icon, padx=self._px(2))
                    tag_name = f"guide_suit_lbl_{s_code}"
                    text_widget.tag_configure(
                        tag_name,
                        font=self.font_label,
                        foreground=suit_color(s_code, four_color=self.four_color.get()),
                    )
                    text_widget.insert("end", f" {SUIT_LABELS[s_code]} ({s_code})    ", (tag_name,))
                text_widget.insert("end", "\n\n", ("sec_spacer",))
            text_widget._images = embedded_images  # type: ignore[attr-defined]

            for idx, (sec_title, sec_body) in enumerate(sections):
                if idx > 0:
                    text_widget.insert("end", "\n", ("sec_spacer",))
                text_widget.insert("end", sec_title + "\n", ("sec_title",))
                text_widget.insert("end", sec_body + "\n", ("sec_body",))

            # Trailing breathing room so the final line always clears the bottom border cleanly.
            text_widget.insert("end", "\n\n", ("sec_body",))
            text_widget.configure(state="disabled")
            return tab

        build_scroll_tab("App Workflow Guide", QUICK_GUIDE_SECTIONS, include_suits=True)
        build_scroll_tab("Poker & GTO Theory Primer", THEORY_PRIMER_SECTIONS, include_suits=False)
        if 0 <= initial_tab <= 1:
            nb.select(initial_tab)

    # ------------------------------------------------------------------
    # Algorithm buttons
    # ------------------------------------------------------------------
    def _set_algorithm_label(self, label: str) -> None:
        if label not in self.algorithm_label_to_value:
            label = "CFR+"
        self.algorithm.set(label)
        self._refresh_algorithm_buttons()
        self._refresh_algo_description()

    def _refresh_algorithm_buttons(self) -> None:
        active = self.algorithm.get()
        for label, btn in self.algorithm_buttons.items():
            is_active = label == active
            bg = self.colors["accent_soft"] if is_active else self.colors["subtle_bg"]
            fg = self.colors["accent_dark"] if is_active else self.colors["ink_secondary"]
            border = self.colors["accent"] if is_active else self.colors["card_border"]
            btn.configure(
                bg=bg,
                fg=fg,
                activebackground=self.colors["accent_soft"],
                activeforeground=self.colors["accent_dark"],
                highlightbackground=border,
            )

    # ------------------------------------------------------------------
    # Range Matrix logic & visual combo preview
    # ------------------------------------------------------------------
    def _cell_label(self, row_idx: int, col_idx: int) -> str:
        if row_idx == col_idx:
            rank = RANK_GRID[row_idx]
            return f"{rank}{rank}"
        if row_idx < col_idx:
            return f"{RANK_GRID[row_idx]}{RANK_GRID[col_idx]}s"
        return f"{RANK_GRID[col_idx]}{RANK_GRID[row_idx]}o"

    def _cell_base_color(self, row_idx: int, col_idx: int) -> str:
        if row_idx == col_idx:
            return self.colors["grid_pair"]
        if row_idx < col_idx:
            return self.colors["grid_suited"]
        return self.colors["grid_offsuit"]

    def _cell_effective_weight(self, model: RangeModel, label: str) -> float:
        if label in model.cells:
            return float(model.cells[label])
        overrides = [model.combos[combo] for combo in combos_for_class(label) if combo in model.combos]
        if overrides:
            return float(sum(overrides)) / len(overrides)
        return 0.0

    def _clear_overrides(self, model: RangeModel, label: str) -> None:
        for combo in combos_for_class(label):
            model.set_combo(combo, None)

    def _max_weight(self, model: RangeModel) -> float:
        values = list(model.cells.values()) + list(model.combos.values())
        return max(values) if values else 1.0

    def _blend_color(self, base: str, accent: str, t: float) -> str:
        base = base.lstrip("#")
        accent = accent.lstrip("#")
        br, bg, bb = (int(base[i : i + 2], 16) for i in range(0, 6, 2))
        ar, ag, ab = (int(accent[i : i + 2], 16) for i in range(0, 6, 2))
        rr = int(br + (ar - br) * t)
        rg = int(bg + (ag - bg) * t)
        rb = int(bb + (ab - bb) * t)
        return f"#{rr:02x}{rg:02x}{rb:02x}"

    def _weight_colors(self, weight: float, max_weight: float, base_hex: str) -> Tuple[str, str]:
        if weight <= 0 or max_weight <= 0:
            return base_hex, self.colors["ink_secondary"]
        t = min(weight / max_weight, 1.0)
        t = 0.28 + 0.62 * (t**0.65)
        bg = self._blend_color(base_hex, "#10b981", t)
        fg = "#ffffff" if t > 0.72 else self.colors["ink"]
        return bg, fg

    def _refresh_matrix(self, player: int) -> None:
        model = self.range_models[player]
        max_weight = self._max_weight(model)
        selected = self.range_selected[player]
        board_set = set(self._safe_board_cards())

        for (row_idx, col_idx), btn in self.range_cells[player].items():
            label = self._cell_label(row_idx, col_idx)
            base_hex = self._cell_base_color(row_idx, col_idx)
            combos = combos_for_class(label)
            all_blocked = bool(board_set) and all(
                c[:2] in board_set or c[2:] in board_set for c in combos
            )
            weight = self._cell_effective_weight(model, label)
            if all_blocked:
                bg = self.colors["grid_blocked"]
                fg = "#94a3b8"
            else:
                bg, fg = self._weight_colors(weight, max_weight, base_hex)
            text = f"{label}*" if model.has_override_for_cell(label) else label
            if selected == (row_idx, col_idx):
                border = self.colors["ink"]
                thickness = 2
            elif weight > 0 and not all_blocked:
                border = self.colors["accent_dark"]
                thickness = 1
            else:
                border = self.colors["grid_border"]
                thickness = 1
            btn.configure(
                text=text,
                bg=bg,
                fg=fg,
                highlightbackground=border,
                highlightcolor=border,
                highlightthickness=thickness,
            )

    def _update_selection_detail(self, player: int) -> None:
        vars_for_player = self.range_vars.get(player)
        if not vars_for_player:
            return
        selection = self.range_selected[player]
        model = self.range_models[player]
        if selection is None:
            vars_for_player["label"].set("Select any cell to inspect")
            vars_for_player["weight"].set("")
            vars_for_player["overrides"].set("Overrides: 0 combos")
            self._refresh_range_combo_preview(player)
            return
        label = self._cell_label(*selection)
        vars_for_player["label"].set(describe_hand_class(label))
        weight = model.cells.get(label)
        vars_for_player["weight"].set("" if weight is None else f"{weight:g}")
        overrides = sum(1 for combo in combos_for_class(label) if combo in model.combos)
        vars_for_player["overrides"].set(f"Overrides: {overrides} combos")
        self._refresh_range_combo_preview(player)

    def _refresh_range_combo_preview(self, player: int) -> None:
        frame = self.range_preview_frames.get(player)
        if frame is None:
            return
        for child in frame.winfo_children():
            child.destroy()

        selection = self.range_selected[player]
        if selection is None:
            tk.Label(
                frame,
                text="Select a hand class in the 13x13 grid to view its visual suit combinations.",
                bg=self.colors["subtle_bg"],
                fg=self.colors["muted"],
                font=self.font_small,
                wraplength=self._px(220),
                justify="left",
            ).grid(row=0, column=0, columnspan=2, sticky="w", pady=self._px(4))
            return

        label = self._cell_label(*selection)
        model = self.range_models[player]
        board_set = set(self._safe_board_cards())
        cw = self._px(26)
        ch = self._px(36)
        combos = combos_for_class(label)
        for idx, combo in enumerate(combos):
            c1, c2 = combo[:2], combo[2:]
            blocked = c1 in board_set or c2 in board_set
            r = idx // 2
            c = idx % 2
            item = tk.Frame(
                frame,
                bg=self.colors["card"],
                highlightbackground="#e2e8f0",
                highlightthickness=1,
                padx=self._px(4),
                pady=self._px(3),
            )
            item.grid(row=r, column=c, sticky="ew", padx=self._px(2), pady=self._px(2))
            img1 = self.card_assets.card_image(c1, cw, ch, muted=blocked)
            img2 = self.card_assets.card_image(c2, cw, ch, muted=blocked)
            tk.Label(item, image=img1, bg=self.colors["card"], bd=0).pack(side="left")
            tk.Label(item, image=img2, bg=self.colors["card"], bd=0).pack(side="left", padx=(self._px(1), self._px(4)))

            if blocked:
                w_txt = "Blocked"
                w_fg = self.colors["muted"]
            elif combo in model.combos:
                w_txt = f"{model.combos[combo]:g}*"
                w_fg = self.colors["accent_dark"]
            elif label in model.cells:
                w_txt = f"{model.cells[label]:g}"
                w_fg = self.colors["ink"]
            else:
                w_txt = "0"
                w_fg = self.colors["muted"]

            tk.Label(item, text=w_txt, bg=self.colors["card"], fg=w_fg, font=self.font_small_bold).pack(
                side="right"
            )

    def _apply_range_preset(self, player: int, preset_name: str) -> None:
        classes = RANGE_PRESETS.get(preset_name, [])
        model = self.range_models[player]
        model.clear()
        for label in classes:
            model.set_cell(label, 1.0)
        self._update_selection_detail(player)
        self._refresh_matrix(player)
        self._refresh_range_summary(player)

    def _reset_range(self, player: int) -> None:
        self.range_models[player].clear()
        self.range_selected[player] = None
        self._update_selection_detail(player)
        self._refresh_matrix(player)
        self._refresh_range_summary(player)

    def _apply_cell_weight(self, player: int) -> None:
        selection = self.range_selected[player]
        if selection is None:
            messagebox.showerror("No selection", "Select a hand class in the matrix first.")
            return
        label = self._cell_label(*selection)
        raw = self.range_vars[player]["weight"].get().strip()
        if not raw:
            self.range_models[player].set_cell(label, None)
            self._clear_overrides(self.range_models[player], label)
        else:
            try:
                weight = float(raw)
            except ValueError:
                messagebox.showerror("Invalid weight", "Weight must be a number.")
                return
            if weight <= 0:
                self.range_models[player].set_cell(label, None)
                self._clear_overrides(self.range_models[player], label)
            else:
                self.range_models[player].set_cell(label, weight)
        self._update_selection_detail(player)
        self._refresh_matrix(player)
        self._refresh_range_summary(player)

    def _set_brush_weight(self, player: int, value: float) -> None:
        self.range_vars[player]["brush"].set(f"{value:g}")

    def _apply_brush_preview(self, player: int) -> None:
        raw = self.range_vars[player]["brush"].get().strip()
        if not raw:
            self.range_vars[player]["brush"].set("1.0")
            return
        try:
            weight = float(raw)
        except ValueError:
            messagebox.showerror("Invalid weight", "Brush weight must be a number.")
            self.range_vars[player]["brush"].set("1.0")
            return
        if weight <= 0:
            messagebox.showerror("Invalid weight", "Brush weight must be > 0.")
            self.range_vars[player]["brush"].set("1.0")

    def _get_brush_weight(self, player: int) -> float:
        raw = self.range_vars[player]["brush"].get().strip()
        if not raw:
            return 1.0
        try:
            weight = float(raw)
        except ValueError:
            return 1.0
        return weight if weight > 0 else 1.0

    def _start_drag(self, player: int, row_idx: int, col_idx: int) -> None:
        self.dragging = True
        self.drag_player = player
        self.last_drag_cell = (player, row_idx, col_idx)
        self._bind_drag_events()
        self._apply_brush(player, row_idx, col_idx, drag=False)

    def _end_drag(self, _event: tk.Event | None = None) -> None:
        self.dragging = False
        self.drag_player = None
        self.last_drag_cell = None
        self._unbind_drag_events()

    def _bind_drag_events(self) -> None:
        if self.drag_motion_bind_id is None:
            self.drag_motion_bind_id = self.root.bind("<B1-Motion>", self._global_drag, add=True)
        if self.drag_release_bind_id is None:
            self.drag_release_bind_id = self.root.bind("<ButtonRelease-1>", self._end_drag, add=True)

    def _unbind_drag_events(self) -> None:
        if self.drag_motion_bind_id is not None:
            self.root.unbind("<B1-Motion>", self.drag_motion_bind_id)
            self.drag_motion_bind_id = None
        if self.drag_release_bind_id is not None:
            self.root.unbind("<ButtonRelease-1>", self.drag_release_bind_id)
            self.drag_release_bind_id = None

    def _global_drag(self, event: tk.Event) -> None:
        if not self.dragging:
            return
        widget = self.root.winfo_containing(event.x_root, event.y_root)
        if widget is None:
            return
        info = self.cell_lookup.get(widget)
        if info is None:
            return
        player, row_idx, col_idx = info
        if self.drag_player != player:
            return
        if self.last_drag_cell == (player, row_idx, col_idx):
            return
        self.last_drag_cell = (player, row_idx, col_idx)
        self._apply_brush(player, row_idx, col_idx, drag=True)

    def _apply_brush(self, player: int, row_idx: int, col_idx: int, drag: bool = False) -> None:
        self.range_selected[player] = (row_idx, col_idx)
        label = self._cell_label(row_idx, col_idx)
        model = self.range_models[player]
        weight = self._get_brush_weight(player)
        effective = self._cell_effective_weight(model, label)
        if not drag and effective > 0:
            model.set_cell(label, None)
            self._clear_overrides(model, label)
            self.range_vars[player]["weight"].set("")
        else:
            model.set_cell(label, weight)
            self.range_vars[player]["weight"].set(f"{weight:g}")
        self._update_selection_detail(player)
        self._refresh_matrix(player)
        self._refresh_range_summary(player)

    def _clear_cell_weight(self, player: int, row_idx: int | None = None, col_idx: int | None = None) -> None:
        if row_idx is None or col_idx is None:
            selection = self.range_selected[player]
            if selection is None:
                messagebox.showerror("No selection", "Select a hand class in the matrix first.")
                return
            row_idx, col_idx = selection
        self.range_selected[player] = (row_idx, col_idx)
        label = self._cell_label(row_idx, col_idx)
        self.range_models[player].set_cell(label, None)
        self._clear_overrides(self.range_models[player], label)
        self._update_selection_detail(player)
        self._refresh_matrix(player)
        self._refresh_range_summary(player)

    def _edit_selected_combos(self, player: int) -> None:
        selection = self.range_selected[player]
        if selection is None:
            messagebox.showerror("No selection", "Select a hand class in the matrix first.")
            return
        self._open_combo_editor(player, selection[0], selection[1])

    def _open_combo_editor(self, player: int, row_idx: int, col_idx: int) -> None:
        self.range_selected[player] = (row_idx, col_idx)
        label = self._cell_label(row_idx, col_idx)
        model = self.range_models[player]
        board_set = set(self._safe_board_cards())
        self._update_selection_detail(player)

        top = tk.Toplevel(self.root)
        top.title(f"Suit Combo Overrides \u2014 Player {player} {label}")
        top.configure(bg=self.colors["bg"])
        top.transient(self.root)

        hdr = tk.Frame(top, bg=self.colors["header"], padx=self._px(14), pady=self._px(10))
        hdr.pack(fill="x")
        tk.Label(
            hdr,
            text=f"Player {player} \u2022 {describe_hand_class(label)}",
            bg=self.colors["header"],
            fg="#f8fafc",
            font=self.font_card_title,
        ).pack(anchor="w")
        tk.Label(
            hdr,
            text="Leave blank to inherit class weight. Dimmed cards are blocked by the river board.",
            bg=self.colors["header"],
            fg=self.colors["header_sub"],
            font=self.font_small,
        ).pack(anchor="w")

        combos = combos_for_class(label)
        columns = 2 if len(combos) <= 6 else 3
        entries: Dict[str, tk.StringVar] = {}
        grid = tk.Frame(top, bg=self.colors["bg"], padx=self._px(12), pady=self._px(10))
        grid.pack()

        cw = self._px(30)
        ch = self._px(42)
        for idx, combo in enumerate(combos):
            c1, c2 = combo[:2], combo[2:]
            blocked = c1 in board_set or c2 in board_set
            var = tk.StringVar()
            existing = model.combos.get(combo)
            if existing is not None:
                var.set(f"{existing:g}")
            entries[combo] = var

            r = idx // columns
            c = idx % columns
            card_row = tk.Frame(
                grid,
                bg=self.colors["card"],
                highlightbackground=self.colors["card_border"],
                highlightthickness=1,
                padx=self._px(6),
                pady=self._px(4),
            )
            card_row.grid(row=r, column=c, padx=self._px(4), pady=self._px(4), sticky="ew")
            img1 = self.card_assets.card_image(c1, cw, ch, muted=blocked)
            img2 = self.card_assets.card_image(c2, cw, ch, muted=blocked)
            tk.Label(card_row, image=img1, bg=self.colors["card"], bd=0).pack(side="left")
            tk.Label(card_row, image=img2, bg=self.colors["card"], bd=0).pack(side="left", padx=(self._px(2), self._px(8)))
            if blocked:
                tk.Label(card_row, text="Blocked", bg=self.colors["card"], fg=self.colors["muted"], font=self.font_small).pack(side="left")
            else:
                ttk.Entry(card_row, textvariable=var, width=7).pack(side="left")

        def apply_changes() -> None:
            try:
                for combo, var in entries.items():
                    text = var.get().strip()
                    if not text:
                        model.set_combo(combo, None)
                        continue
                    weight = float(text)
                    if weight <= 0:
                        model.set_combo(combo, None)
                    else:
                        model.set_combo(combo, weight)
            except ValueError:
                messagebox.showerror("Invalid weight", "Weights must be numbers.", parent=top)
                return
            self._update_selection_detail(player)
            self._refresh_matrix(player)
            self._refresh_range_summary(player)

        def clear_overrides() -> None:
            for combo in combos:
                model.set_combo(combo, None)
                entries[combo].set("")
            self._update_selection_detail(player)
            self._refresh_matrix(player)
            self._refresh_range_summary(player)

        def fill_from_cell() -> None:
            cell_weight = model.cells.get(label)
            value = f"{cell_weight:g}" if cell_weight is not None else "1.0"
            for combo in combos:
                entries[combo].set(value)

        btns = tk.Frame(top, bg=self.colors["bg"], padx=self._px(12), pady=self._px(10))
        btns.pack(fill="x")
        ttk.Button(btns, text="Apply", command=apply_changes).pack(side="left", padx=(0, self._px(6)))
        ttk.Button(btns, text="Clear Overrides", command=clear_overrides).pack(side="left", padx=(0, self._px(6)))
        ttk.Button(btns, text="Fill From Cell", command=fill_from_cell).pack(side="left")
        ttk.Button(btns, text="Close", command=top.destroy).pack(side="right")

    # ------------------------------------------------------------------
    # Config I/O & logging
    # ------------------------------------------------------------------
    def _browse_solver(self) -> None:
        path = filedialog.askopenfilename(title="Select solver binary")
        if path:
            self.solver_path.set(path)

    def _log(self, text: str) -> None:
        def append() -> None:
            if self.output is None:
                return
            self.output.configure(state="normal")
            self.output.insert("end", text + "\n")
            self.output.see("end")
            self.output.configure(state="disabled")

        self.root.after(0, append)

    def _clear_log(self) -> None:
        if self.output is None:
            return
        self.output.configure(state="normal")
        self.output.delete("1.0", tk.END)
        self.output.configure(state="disabled")

    def _set_status(self, text: str) -> None:
        self.root.after(0, lambda t=text: self.status_text.set(t))

    def _collect_config(self) -> SubgameConfig:
        board = parse_board(self.board.get())
        pot = int(self.pot.get())
        if pot <= 0:
            raise ValueError("Pot must be > 0")
        stack = int(self.stack.get())
        if stack <= 0:
            raise ValueError("Stack must be > 0")
        bet_sizes = parse_bet_sizes(self.bet_sizes.get())
        if not bet_sizes:
            raise ValueError("Bet sizes are required")
        oop_first_bets = parse_bet_sizes(self.oop_first_bets.get()) if self.oop_first_bets.get().strip() else []
        ip_first_bets = parse_bet_sizes(self.ip_first_bets.get()) if self.ip_first_bets.get().strip() else []
        oop_first_raises = parse_bet_sizes(self.oop_first_raises.get()) if self.oop_first_raises.get().strip() else []
        ip_first_raises = parse_bet_sizes(self.ip_first_raises.get()) if self.ip_first_raises.get().strip() else []
        oop_next_raises = parse_bet_sizes(self.oop_next_raises.get()) if self.oop_next_raises.get().strip() else []
        ip_next_raises = parse_bet_sizes(self.ip_next_raises.get()) if self.ip_next_raises.get().strip() else []
        include_all_in = bool(self.include_all_in.get())
        max_raises = 1000
        return SubgameConfig(
            board=board,
            pot=pot,
            stack=stack,
            bet_sizes=bet_sizes,
            oop_first_bets=oop_first_bets,
            ip_first_bets=ip_first_bets,
            oop_first_raises=oop_first_raises,
            ip_first_raises=ip_first_raises,
            oop_next_raises=oop_next_raises,
            ip_next_raises=ip_next_raises,
            include_all_in=include_all_in,
            max_raises=max_raises,
            p0_range=self.range_models[0].to_data(),
            p1_range=self.range_models[1].to_data(),
        )

    def _save_config(self) -> None:
        try:
            config = self._collect_config()
        except ValueError as exc:
            messagebox.showerror("Invalid config", str(exc))
            return
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")])
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            json.dump(serialize_subgame_config(config, self.range_models), f, indent=2)
        self._log(f"Saved config to {path}")
        self._set_status(f"Saved config to {Path(path).name}")

    def _load_config(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not path:
            return
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.board.set(" ".join(data.get("board", [])))
        self.pot.set(str(data.get("pot", "")))
        self.stack.set(str(data.get("stack", "")))
        self.bet_sizes.set(",".join(str(x) for x in data.get("bet_sizes", [])))
        self.oop_first_bets.set(",".join(str(x) for x in data.get("oop_first_bets", [])))
        self.ip_first_bets.set(",".join(str(x) for x in data.get("ip_first_bets", [])))
        self.oop_first_raises.set(",".join(str(x) for x in data.get("oop_first_raises", [])))
        self.ip_first_raises.set(",".join(str(x) for x in data.get("ip_first_raises", [])))
        self.oop_next_raises.set(",".join(str(x) for x in data.get("oop_next_raises", [])))
        self.ip_next_raises.set(",".join(str(x) for x in data.get("ip_next_raises", [])))
        self.include_all_in.set(bool(data.get("include_all_in", True)))
        algo_value = data.get("algorithm")
        if isinstance(algo_value, str):
            label = self.algorithm_value_to_label.get(algo_value, "CFR+")
            self._set_algorithm_label(label)
        p0_data = self._range_data_from_config(data, "p0_range", "p0_range_text")
        p1_data = self._range_data_from_config(data, "p1_range", "p1_range_text")
        self.range_models[0] = RangeModel.from_data(p0_data)
        self.range_models[1] = RangeModel.from_data(p1_data)
        self.range_selected[0] = None
        self.range_selected[1] = None
        self._update_selection_detail(0)
        self._update_selection_detail(1)
        self._refresh_matrix(0)
        self._refresh_matrix(1)
        self._refresh_range_summary(0)
        self._refresh_range_summary(1)
        self._log(f"Loaded config from {path}")
        self._set_status(f"Loaded config from {Path(path).name}")

    def _range_data_from_config(self, data: dict, key: str, legacy_key: str) -> RangeData:
        raw = data.get(key)
        if isinstance(raw, RangeData):
            return raw
        if isinstance(raw, dict):
            cells = {str(label): float(weight) for label, weight in raw.get("cells", {}).items()}
            combos = {str(label): float(weight) for label, weight in raw.get("combos", {}).items()}
            return RangeData(cells=cells, combos=combos)
        legacy_text = data.get(legacy_key, "")
        if isinstance(legacy_text, str) and legacy_text.strip():
            return parse_range_text(legacy_text)
        return RangeData()

    # ------------------------------------------------------------------
    # Solver execution
    # ------------------------------------------------------------------
    def _toggle_solve(self) -> None:
        if self.solve_running:
            self._request_stop()
            return
        self.solve_stop_event.clear()
        self.solve_running = True
        self._update_solve_button()
        self._set_status(f"Solving with {self.algorithm.get()}...")
        thread = threading.Thread(target=self._solve_thread, daemon=True)
        thread.start()

    def _update_solve_button(self) -> None:
        def update() -> None:
            if self.solve_button is None:
                return
            if self.solve_running:
                self.solve_button.configure(
                    text="Stop Solve",
                    bg=self.colors["danger"],
                    activebackground=self.colors["danger_dark"],
                )
            else:
                self.solve_button.configure(
                    text="Solve Subgame",
                    bg=self.colors["accent"],
                    activebackground=self.colors["accent_dark"],
                )

        self.root.after(0, update)

    def _request_stop(self) -> None:
        self.solve_stop_event.set()
        proc = self.solve_process
        if proc is None or proc.poll() is not None:
            return
        try:
            proc.send_signal(signal.SIGINT)
        except Exception:
            proc.terminate()

    def _solve_thread(self) -> None:
        temp_path: Path | None = None
        strategy_path: Path | None = None
        try:
            try:
                config = self._collect_config()
            except ValueError as exc:
                self._show_error("Invalid config", str(exc))
                self._set_status(f"Invalid config: {exc}")
                return
            solver = self.solver_path.get().strip()
            if not solver or not os.path.exists(solver):
                self._show_error("Solver not found", "Build cpp or set solver binary path under Solver binary settings.")
                self._set_status("Solver binary not found.")
                return

            try:
                payload = serialize_subgame_config(config, self.range_models)
            except ValueError as exc:
                self._show_error("Invalid range", str(exc))
                self._set_status(f"Invalid range: {exc}")
                return
            with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as temp:
                temp_path = Path(temp.name)
                json.dump(payload, temp, indent=2)
            with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as temp_json:
                strategy_path = Path(temp_json.name)

            try:
                checkpoints = self._build_checkpoints()
            except ValueError as exc:
                self._show_error("Invalid solver settings", str(exc))
                self._set_status(f"Invalid solver settings: {exc}")
                return
            algo_label = self.algorithm.get()
            algo_value = self.algorithm_label_to_value.get(algo_label, "cfr+")
            cmd = [
                solver,
                "--config",
                str(temp_path),
                "--algo",
                algo_value,
            ]
            if strategy_path is not None:
                cmd.extend(["--dump-strategy", str(strategy_path)])
            if checkpoints:
                cmd.extend(["--checkpoints", ",".join(str(x) for x in checkpoints)])
            target_pct = self._parse_target_pct()
            if target_pct is not None:
                target_exp = config.pot * (target_pct / 100.0)
                cmd.extend(["--target-exp", f"{target_exp:.6f}"])
            self._log(f"--- Running {algo_label} on {' '.join(config.board)} (pot={config.pot}, stack={config.stack}) ---")
            cwd = Path(__file__).resolve().parents[3]
            self.solve_process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=cwd,
            )
            stdout, stderr = self.solve_process.communicate()
            returncode = self.solve_process.returncode
            self.solve_process = None
            if self.solve_stop_event.is_set():
                if stdout:
                    self._log(stdout.strip())
                self._log("Solve stopped by user.")
                self._set_status("Solve stopped.")
                return
            if returncode != 0:
                if stdout:
                    self._log(stdout.strip())
                self._show_error("Solver error", stderr.strip() or "Solver exited with error.")
                self._set_status("Solver exited with error. Check Solver Log tab.")
                return
            if stdout:
                self._log(stdout.strip())
            summary_line = self._format_solve_metrics(algo_label, stdout or "", config.pot)
            self._set_status(summary_line)
            if strategy_path is not None and strategy_path.exists():
                try:
                    with open(strategy_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    bundle = self._prepare_solution_bundle(data, config, summary_line)
                    if bundle is not None:
                        self.root.after(0, lambda b=bundle: self._apply_solution_bundle(b))
                except Exception as exc:
                    self._log(f"Failed to load strategy: {exc}")
            self._report_target(stdout or "", checkpoints, config.pot)
        finally:
            self.solve_process = None
            self.solve_running = False
            self._update_solve_button()
            if temp_path is not None and temp_path.exists():
                temp_path.unlink()
            if strategy_path is not None and strategy_path.exists():
                strategy_path.unlink()

    def _format_solve_metrics(self, algo_label: str, output: str, pot: int) -> str:
        values = self._parse_values(output)
        elapsed_match = re.search(r"Elapsed \(sec\):\s*([\d.\s]+)", output)
        elapsed_str = ""
        if elapsed_match:
            parts = elapsed_match.group(1).strip().split()
            if parts:
                elapsed_str = f" in {parts[-1]}s"
        if values:
            last_chips = values[-1]
            pct = (last_chips / float(pot)) * 100.0 if pot > 0 else 0.0
            return f"Solved ({algo_label}){elapsed_str}  \u2022  Exploitability: {pct:.3f}% pot ({last_chips:.2f} chips)"
        return f"Solved ({algo_label}){elapsed_str}"

    def _build_checkpoints(self) -> List[int]:
        iters = self._parse_iterations()
        target_pct = self._parse_target_pct()
        if iters is None and target_pct is None:
            raise ValueError("Set iterations or target exploitability.")
        if target_pct is None:
            return [iters]
        if iters is None:
            return []
        if iters <= 5:
            return [iters]
        checkpoints = [5]
        value = 10
        while value < iters:
            checkpoints.append(value)
            value *= 2
        if checkpoints[-1] != iters:
            checkpoints.append(iters)
        return checkpoints

    def _report_target(self, output: str, checkpoints: List[int], pot: int) -> None:
        target_pct = self._parse_target_pct()
        if target_pct is None:
            return
        threshold = pot * (target_pct / 100.0)
        values = self._parse_values(output)
        if not values:
            return
        steps = checkpoints if checkpoints else self._pow2_steps(len(values))
        for step, exp in zip(steps, values):
            if exp <= threshold:
                self._log(f"Target met at iter={step} (exp={exp:.6f}, threshold={threshold:.6f})")
                return
        last = values[-1]
        self._log(f"Target not met (last exp={last:.6f}, threshold={threshold:.6f})")

    def _pow2_steps(self, count: int) -> List[int]:
        steps = []
        if count <= 0:
            return steps
        steps.append(5)
        value = 10
        while len(steps) < count:
            steps.append(value)
            value *= 2
        return steps

    def _parse_iterations(self) -> int | None:
        raw = self.iterations.get().strip()
        if not raw:
            return None
        try:
            iters = int(raw)
        except ValueError as exc:
            raise ValueError("Iterations must be an integer.") from exc
        if iters <= 0:
            raise ValueError("Iterations must be > 0")
        return iters

    def _parse_target_pct(self) -> float | None:
        raw = self.target_expl.get().strip()
        if not raw:
            return None
        try:
            target_pct = float(raw)
        except ValueError as exc:
            raise ValueError("Target exploitability must be a number.") from exc
        if target_pct <= 0:
            raise ValueError("Target exploitability must be > 0")
        return target_pct

    def _parse_values(self, output: str) -> List[float]:
        label = f"{self.algorithm.get()}:"
        for line in output.splitlines():
            stripped = line.strip()
            if stripped.startswith(label):
                values_part = stripped[len(label) :].strip()
                if "Exploitability (chips):" in values_part:
                    values_part = values_part.split("Exploitability (chips):", 1)[1].strip()
                    if "Exploitability (% of pot):" in values_part:
                        values_part = values_part.split("Exploitability (% of pot):", 1)[0].strip()
                    if "|" in values_part:
                        values_part = values_part.split("|", 1)[0].strip()
                elif "exp_chips=" in values_part:
                    values_part = values_part.split("exp_chips=", 1)[1].strip()
                    if "exp_pot=" in values_part:
                        values_part = values_part.split("exp_pot=", 1)[0].strip()
                elif "exp=" in values_part:
                    values_part = values_part.split("exp=", 1)[1].strip()
                if "(time_sec=" in values_part:
                    values_part = values_part.split("(time_sec=")[0].strip()
                if not values_part:
                    return []
                return [float(value) for value in values_part.split()]
        return []

    # ------------------------------------------------------------------
    # Solution Explorer
    # ------------------------------------------------------------------
    def _action_tokens(self, actions: List[Action]) -> List[str]:
        tokens = []
        for action in actions:
            if action.label in ("c", "f"):
                tokens.append(action.label)
            else:
                tokens.append(f"{action.label}{action.amount}")
        return tokens

    def _compute_solution_reach(
        self,
        game: RiverHoldemGame,
        profiles: List[Dict[str, Tuple[List[str], List[List[float]]]]],
    ) -> Dict[int, Dict[str, List[float]]]:
        num0 = len(game.hands[0])
        num1 = len(game.hands[1])
        reach_by_key: Dict[int, Dict[str, List[float]]] = {0: {}, 1: {}}

        def traverse(state: RiverState, reach0: List[float], reach1: List[float]) -> None:
            key = game.infoset_key(state, 0)
            if key not in reach_by_key[0]:
                reach_by_key[0][key] = reach0
                reach_by_key[1][key] = reach1
            if game.is_terminal(state):
                return
            player = game.current_player(state)
            actions = game.legal_actions(state)
            if player == 0:
                strat0 = profile_strategy(game, profiles[0], state, 0, num0)
                for a_idx, action in enumerate(actions):
                    next_reach0 = [reach0[h] * strat0[h][a_idx] for h in range(num0)]
                    traverse(game.next_state(state, action), next_reach0, reach1)
                return
            strat1 = profile_strategy(game, profiles[1], state, 1, num1)
            for a_idx, action in enumerate(actions):
                next_reach1 = [reach1[h] * strat1[h][a_idx] for h in range(num1)]
                traverse(game.next_state(state, action), reach0, next_reach1)

        traverse(game.initial_state(), list(game.hand_weights[0]), list(game.hand_weights[1]))
        return reach_by_key

    def _build_solution_nodes(self, game: RiverHoldemGame) -> Tuple[Dict[str, RiverState], List[str]]:
        states: Dict[str, RiverState] = {}
        nodes_all: List[Tuple[int, str]] = []
        seen: set[str] = set()

        def traverse(state: RiverState, depth: int) -> None:
            key = game.infoset_key(state, 0)
            if key not in states:
                states[key] = state
            if game.is_terminal(state):
                return
            if key not in seen:
                nodes_all.append((depth, key))
                seen.add(key)
            for action in game.legal_actions(state):
                traverse(game.next_state(state, action), depth + 1)

        traverse(game.initial_state(), 0)
        nodes_all.sort(key=lambda item: (item[0], item[1]))
        ordered_nodes = [key for _, key in nodes_all]
        return states, ordered_nodes

    def _build_solution_class_map(self, hands: List[str]) -> Dict[str, List[int]]:
        class_map: Dict[str, List[int]] = {}
        for idx, hand in enumerate(hands):
            label = hand_class(hand)
            class_map.setdefault(label, []).append(idx)
        return class_map

    def _prepare_solution_bundle(
        self,
        data: dict,
        config: SubgameConfig,
        summary_line: str = "",
    ) -> dict | None:
        players = data.get("players")
        if not isinstance(players, list) or len(players) < 2:
            self._log("Strategy dump missing player data.")
            return None
        profiles: List[Dict[str, Tuple[List[str], List[List[float]]]]] = []
        hands: List[List[str]] = []
        weights: List[List[float]] = []
        for p_idx in (0, 1):
            entry = players[p_idx] if p_idx < len(players) else {}
            raw_hands = entry.get("hands", [])
            raw_weights = entry.get("weights", [])
            raw_profile = entry.get("profile", {})
            if not isinstance(raw_hands, list) or not isinstance(raw_weights, list):
                self._log("Strategy dump missing hands or weights.")
                return None
            hand_list = [canonical_hand(str(hand)) for hand in raw_hands]
            weight_list = [float(w) for w in raw_weights]
            profile_map: Dict[str, Tuple[List[str], List[List[float]]]] = {}
            if isinstance(raw_profile, dict):
                for key, value in raw_profile.items():
                    if not isinstance(value, dict):
                        continue
                    actions = [str(token) for token in value.get("actions", [])]
                    matrix = [[float(v) for v in row] for row in value.get("strategy", [])]
                    profile_map[str(key)] = (actions, matrix)
            profiles.append(profile_map)
            hands.append(hand_list)
            weights.append(weight_list)

        game_config = RiverHoldemConfig(
            board=config.board,
            pot=config.pot,
            stacks=(config.stack, config.stack),
            bet_sizes=config.bet_sizes,
            oop_first_bets=config.oop_first_bets or None,
            ip_first_bets=config.ip_first_bets or None,
            oop_first_raises=config.oop_first_raises or None,
            ip_first_raises=config.ip_first_raises or None,
            oop_next_raises=config.oop_next_raises or None,
            ip_next_raises=config.ip_next_raises or None,
            include_all_in=config.include_all_in,
            max_raises=config.max_raises,
            ranges=(hands[0], hands[1]),
            range_weights=(weights[0], weights[1]),
        )
        game = RiverHoldemGame(game_config)
        states, nodes = self._build_solution_nodes(game)
        reach = self._compute_solution_reach(game, profiles)
        class_map = {
            0: self._build_solution_class_map(hands[0]),
            1: self._build_solution_class_map(hands[1]),
        }
        return {
            "game": game,
            "profiles": profiles,
            "hands": hands,
            "weights": weights,
            "states": states,
            "nodes": nodes,
            "reach": reach,
            "class_map": class_map,
            "summary_line": summary_line,
        }

    def _apply_solution_bundle(self, bundle: dict) -> None:
        self.solution_game = bundle["game"]
        self.solution_profiles = bundle["profiles"]
        self.solution_hands = bundle["hands"]
        self.solution_weights = bundle["weights"]
        self.solution_states = bundle["states"]
        self.solution_nodes = bundle["nodes"]
        self.solution_reach = bundle["reach"]
        self.solution_class_map = bundle["class_map"]
        self.solution_pinned_cell = None
        self.solution_hovered_cell = None
        self.solution_base_weights = {
            0: list(self.solution_game.hand_weights[0]),
            1: list(self.solution_game.hand_weights[1]),
        }
        self.solution_metrics_var.set(bundle.get("summary_line") or "Solution loaded.")
        self._refresh_solution_board_mini(list(self.solution_game.config.board))

        # Build human-readable dropdown labels
        self.solution_node_labels.clear()
        self.solution_label_to_key.clear()
        display_values: List[str] = []
        base_pot = self.solution_game.base_pot
        for key in self.solution_nodes:
            info = describe_node_key(key, base_pot)
            label = info["display_label"]
            if label in self.solution_label_to_key:
                label = f"{label} [{key}]"
            self.solution_node_labels[key] = label
            self.solution_label_to_key[label] = key
            display_values.append(label)

        if self.solution_node_selector is not None:
            self.solution_node_selector.configure(values=display_values)
        if self.solution_nodes:
            self._select_solution_node(self.solution_nodes[0])
        if self.workspace_tabs is not None and self.solution_tab_widget is not None:
            self.workspace_tabs.select(self.solution_tab_widget)

    def _on_solution_node_selected(self, _event: tk.Event | None = None) -> None:
        label = self.solution_node_display_var.get()
        key = self.solution_label_to_key.get(label)
        if key:
            self._select_solution_node(key)

    def _select_solution_node(self, key: str) -> None:
        self.solution_node_var.set(key)
        self.solution_node_display_var.set(self.solution_node_labels.get(key, key))
        self.solution_pinned_cell = None
        self._update_solution_grid()

    def _solution_step_back(self) -> None:
        key = self.solution_node_var.get()
        if not key or key == "root":
            return
        if "/" in key:
            parent_key = key.rsplit("/", 1)[0]
        else:
            parent_key = "root"
        if parent_key in self.solution_states:
            self._select_solution_node(parent_key)

    def _hand_reach_scale(self, player: int) -> float | None:
        base_weights = self.solution_base_weights.get(player, [])
        if not base_weights:
            return None
        max_weight = max(base_weights)
        return max_weight if max_weight > 0.0 else None

    def _draw_solution_cell(
        self,
        canvas: tk.Canvas,
        label: str,
        reach_ratio: float,
        fold_prob: float,
        call_prob: float,
        raise_prob: float,
        has_solution: bool = True,
        highlighted: bool = False,
    ) -> None:
        canvas.delete("all")
        w = self.solution_cell_width
        h = self.solution_cell_height
        if not has_solution:
            canvas.configure(highlightbackground=self.colors["solution_border"], highlightthickness=1)
            canvas.create_rectangle(0, 0, w, h, fill=self.colors["solution_placeholder"], width=0)
            canvas.create_text(w / 2, h / 2, text=label, fill="#94a3b8", font=self.font_cell)
            return

        border_color = "#facc15" if highlighted else self.colors["solution_border"]
        canvas.configure(highlightbackground=border_color, highlightthickness=2 if highlighted else 1)
        canvas.create_rectangle(0, 0, w, h, fill=self.colors["solution_empty"], width=0)
        reach_ratio = max(0.0, min(1.0, reach_ratio))
        colored_h = int(round(h * reach_ratio))
        if colored_h > 0:
            y0 = h - colored_h
            segments = [
                (fold_prob, self.colors["solution_fold"]),
                (call_prob, self.colors["solution_call"]),
                (raise_prob, self.colors["solution_raise"]),
            ]
            x = 0.0
            for idx, (prob, color) in enumerate(segments):
                if prob <= 0:
                    continue
                if idx == len(segments) - 1:
                    x1 = w
                else:
                    x1 = min(w, int(round(x + w * prob)))
                if x1 > x:
                    canvas.create_rectangle(x, y0, x1, h, fill=color, width=0)
                x = x1
        canvas.create_text(w / 2, h / 2, text=label, fill="#f8fafc", font=self.font_cell)

    def _update_solution_grid(self) -> None:
        game = self.solution_game
        if game is None:
            return
        key = self.solution_node_var.get()
        state = self.solution_states.get(key)
        if state is None or state.player is None:
            return

        info = describe_node_key(key, game.base_pot)
        player = state.player
        self.solution_current_player = player
        self.solution_actor_var.set(info["actor_label"])

        if info["to_call"] > 0:
            self.solution_situation_var.set(
                f"Pot: {info['pot']:,}   \u2022   To Call: {info['to_call']:,}   \u2022   Pot Odds: {info['pot_odds_pct']:.1f}%"
            )
        else:
            self.solution_situation_var.set(f"Pot: {info['pot']:,}   \u2022   Checked to {info['actor_short']}")

        if self.solution_back_btn is not None:
            self.solution_back_btn.configure(state="normal" if key != "root" else "disabled")

        # Build next-action quick-jump buttons
        actions = game.legal_actions(state)
        tokens = self._action_tokens(actions)
        if self.solution_nav_frame is not None:
            for child in self.solution_nav_frame.winfo_children():
                child.destroy()
            for tok in tokens:
                child_key = tok if key == "root" else f"{key}/{tok}"
                if child_key not in self.solution_states:
                    continue
                child_state = self.solution_states[child_key]
                if child_state.player is None:
                    continue
                lbl_text = format_action_label(tok, info["to_call"])
                if tok.startswith(("b", "r")):
                    bg = "#fee2e2"
                    fg = "#991b1b"
                elif tok == "f":
                    bg = "#dbeafe"
                    fg = "#1e40af"
                else:
                    bg = "#dcfce7"
                    fg = "#166534"
                btn = tk.Button(
                    self.solution_nav_frame,
                    text=f"{lbl_text} \u2192",
                    command=lambda ck=child_key: self._select_solution_node(ck),
                    bg=bg,
                    fg=fg,
                    activebackground=bg,
                    relief="flat",
                    highlightthickness=1,
                    highlightbackground=self.colors["card_border"],
                    font=self.font_small_bold,
                    padx=self._px(6),
                    pady=self._px(2),
                    cursor="hand2",
                )
                btn.pack(side="left", padx=(0, self._px(4)))

        num_hands = len(game.hands[player])
        matrix = profile_strategy(game, self.solution_profiles[player], state, player, num_hands)
        reach_vec = self.solution_reach[player].get(key, [0.0 for _ in range(num_hands)])
        base_weights = self.solution_base_weights.get(player, [0.0 for _ in range(num_hands)])
        self.solution_current_actions = actions
        self.solution_current_strategy = matrix
        self.solution_current_reach = reach_vec

        total_reach_all = 0.0
        agg_fold = 0.0
        agg_call = 0.0
        agg_raise = 0.0

        action_categories: List[Tuple[float, float, float]] = []
        for h_idx, row in enumerate(matrix):
            call_prob = 0.0
            fold_prob = 0.0
            raise_prob = 0.0
            for a_idx, action in enumerate(actions):
                if action.label == "f":
                    fold_prob += row[a_idx]
                elif action.label == "c":
                    call_prob += row[a_idx]
                else:
                    raise_prob += row[a_idx]
            action_categories.append((fold_prob, call_prob, raise_prob))
            hr = reach_vec[h_idx]
            total_reach_all += hr
            agg_fold += hr * fold_prob
            agg_call += hr * call_prob
            agg_raise += hr * raise_prob

        if total_reach_all > 0:
            self.solution_mix_var.set(
                f"Overall Range Mix:  Fold {agg_fold / total_reach_all * 100:.1f}%   \u2022   "
                f"Check/Call {agg_call / total_reach_all * 100:.1f}%   \u2022   "
                f"Bet/Raise {agg_raise / total_reach_all * 100:.1f}%"
            )
        else:
            self.solution_mix_var.set("Overall Range Mix: No reaching combos at this node.")

        hand_reach_scale = self._hand_reach_scale(player)
        for row_idx in range(len(RANK_GRID)):
            for col_idx in range(len(RANK_GRID)):
                label = self._cell_label(row_idx, col_idx)
                indices = self.solution_class_map.get(player, {}).get(label, [])
                canvas = self.solution_cells.get((row_idx, col_idx))
                if canvas is None:
                    continue
                is_pinned = self.solution_pinned_cell == (row_idx, col_idx)
                if not indices:
                    self._draw_solution_cell(canvas, label, 0.0, 0.0, 0.0, 0.0, has_solution=True, highlighted=is_pinned)
                    continue
                class_weight = sum(base_weights[idx] for idx in indices)
                class_reach = sum(reach_vec[idx] for idx in indices)
                if class_weight <= 0.0 or class_reach <= 0.0:
                    self._draw_solution_cell(canvas, label, 0.0, 0.0, 0.0, 0.0, has_solution=True, highlighted=is_pinned)
                    continue
                if hand_reach_scale is None:
                    reach_ratio = class_reach / class_weight
                else:
                    reach_ratio = (class_reach / len(indices)) / hand_reach_scale
                fold_sum = sum(reach_vec[idx] * action_categories[idx][0] for idx in indices)
                call_sum = sum(reach_vec[idx] * action_categories[idx][1] for idx in indices)
                raise_sum = sum(reach_vec[idx] * action_categories[idx][2] for idx in indices)
                self._draw_solution_cell(
                    canvas,
                    label,
                    reach_ratio,
                    fold_sum / class_reach,
                    call_sum / class_reach,
                    raise_sum / class_reach,
                    has_solution=True,
                    highlighted=is_pinned,
                )

        if self.solution_detail_header is not None:
            self.solution_detail_header.configure(text="Combo Strategy Inspector")
        if self.solution_detail_sub is not None:
            self.solution_detail_sub.configure(
                text="Hover any cell to preview its visual card combinations; click to pin."
            )

    def _solution_toggle_pin(self, row: int, col: int) -> None:
        if self.solution_game is None:
            return
        if self.solution_pinned_cell == (row, col):
            self.solution_pinned_cell = None
        else:
            self.solution_pinned_cell = (row, col)
        self._update_solution_grid()
        if self.solution_pinned_cell is not None:
            self._solution_hover(row, col, force=True)

    def _solution_hover(self, row: int, col: int, force: bool = False) -> None:
        if self.solution_game is None:
            return
        self.solution_hovered_cell = (row, col)
        if self.solution_pinned_cell is not None and not force:
            return
        player = self.solution_current_player
        key = self.solution_node_var.get()
        if player is None or not key:
            return
        state = self.solution_states.get(key)
        if state is None or state.player is None:
            return

        label = self._cell_label(row, col)
        indices = self.solution_class_map.get(player, {}).get(label, [])
        rows_frame = self.solution_detail_rows_frame
        if rows_frame is None:
            return
        for child in rows_frame.winfo_children():
            child.destroy()

        pin_suffix = "  [Pinned]" if self.solution_pinned_cell == (row, col) else ""
        if self.solution_detail_header is not None:
            self.solution_detail_header.configure(text=f"{describe_hand_class(label)}{pin_suffix}")

        if not indices:
            if self.solution_detail_sub is not None:
                self.solution_detail_sub.configure(text="No hands of this class exist in this player's range.")
            self._draw_mix_bar(self.solution_detail_mix_canvas, 0.0, 0.0, 0.0)
            return

        actions = self.solution_current_actions
        matrix = self.solution_current_strategy
        reach_vec = self.solution_current_reach
        if not actions or not matrix or not reach_vec:
            return

        tokens = self._action_tokens(actions)
        to_call = max(state.contrib) - state.contrib[player]
        base_weights = self.solution_base_weights.get(player, [])
        class_weight = sum(base_weights[idx] for idx in indices)
        class_reach = sum(reach_vec[idx] for idx in indices)
        hand_reach_scale = self._hand_reach_scale(player)
        if hand_reach_scale is None:
            reach_ratio = class_reach / class_weight if class_weight > 0.0 else 0.0
        else:
            reach_ratio = (class_reach / len(indices)) / hand_reach_scale

        fold_sum = 0.0
        call_sum = 0.0
        raise_sum = 0.0
        for idx in indices:
            row_probs = matrix[idx]
            for a_idx, action in enumerate(actions):
                if action.label == "f":
                    fold_sum += reach_vec[idx] * row_probs[a_idx]
                elif action.label == "c":
                    call_sum += reach_vec[idx] * row_probs[a_idx]
                else:
                    raise_sum += reach_vec[idx] * row_probs[a_idx]

        denom = class_reach if class_reach > 0.0 else 1.0
        f_pct = (fold_sum / denom) * 100.0
        c_pct = (call_sum / denom) * 100.0
        r_pct = (raise_sum / denom) * 100.0
        if self.solution_detail_sub is not None:
            self.solution_detail_sub.configure(
                text=(
                    f"Reach: {reach_ratio * 100:.1f}%   \u2022   "
                    f"Fold {f_pct:.1f}%   \u2022   "
                    f"Check/Call {c_pct:.1f}%   \u2022   "
                    f"Bet/Raise {r_pct:.1f}%"
                )
            )
        self._draw_mix_bar(self.solution_detail_mix_canvas, f_pct / 100.0, c_pct / 100.0, r_pct / 100.0)

        cw = self._px(26)
        ch = self._px(36)
        for r_idx, idx in enumerate(indices):
            if idx >= len(matrix):
                continue
            hand = self.solution_hands[player][idx]
            c1, c2 = hand[:2], hand[2:]
            base_w = base_weights[idx] if idx < len(base_weights) else 0.0
            if hand_reach_scale is None:
                reach_cond = reach_vec[idx] / base_w if base_w > 0.0 else 0.0
            else:
                reach_cond = reach_vec[idx] / hand_reach_scale

            row_probs = matrix[idx]
            cf = sum(row_probs[a_idx] for a_idx, a in enumerate(actions) if a.label == "f")
            cc = sum(row_probs[a_idx] for a_idx, a in enumerate(actions) if a.label == "c")
            cr = sum(row_probs[a_idx] for a_idx, a in enumerate(actions) if a.label not in ("f", "c"))

            card_row = tk.Frame(
                rows_frame,
                bg=self.colors["card"],
                highlightbackground="#e2e8f0",
                highlightthickness=1,
                padx=self._px(6),
                pady=self._px(4),
            )
            card_row.grid(row=r_idx, column=0, sticky="ew", pady=(0, self._px(3)))
            card_row.columnconfigure(2, weight=1)

            img1 = self.card_assets.card_image(c1, cw, ch)
            img2 = self.card_assets.card_image(c2, cw, ch)
            cards_box = tk.Frame(card_row, bg=self.colors["card"])
            cards_box.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, self._px(6)))
            tk.Label(cards_box, image=img1, bg=self.colors["card"], bd=0).pack(side="left")
            tk.Label(cards_box, image=img2, bg=self.colors["card"], bd=0).pack(side="left", padx=(self._px(1), 0))

            tk.Label(
                card_row,
                text=f"{reach_cond * 100:.0f}%",
                bg=self.colors["card"],
                fg=self.colors["muted"],
                font=self.font_small_bold,
                width=5,
                anchor="e",
            ).grid(row=0, column=1, rowspan=2, padx=(0, self._px(6)))

            # Stacked horizontal bar for this combo
            bar = tk.Canvas(card_row, height=self._px(8), bg=self.colors["solution_placeholder"], highlightthickness=0, bd=0)
            bar.grid(row=0, column=2, sticky="ew", pady=(self._px(2), self._px(2)))
            bar.bind("<Configure>", lambda _e, b=bar, ff=cf, cc_=cc, rr=cr: self._draw_mix_bar(b, ff, cc_, rr))
            self._draw_mix_bar(bar, cf, cc, cr)

            # Action percentages text
            parts = []
            for a_idx, tok in enumerate(tokens):
                pct_val = row_probs[a_idx] * 100.0
                if pct_val >= 0.5:
                    parts.append(f"{format_action_label(tok, to_call)} {pct_val:.0f}%")
            action_text = "  \u2022  ".join(parts) if parts else "0%"
            tk.Label(
                card_row,
                text=action_text,
                bg=self.colors["card"],
                fg=self.colors["ink_secondary"],
                font=self.font_mono_small,
                anchor="w",
                justify="left",
                wraplength=self._px(220),
            ).grid(row=1, column=2, sticky="w")

    def _draw_mix_bar(
        self,
        canvas: tk.Canvas | None,
        fold_frac: float,
        call_frac: float,
        raise_frac: float,
    ) -> None:
        if canvas is None:
            return
        canvas.delete("all")
        w = max(canvas.winfo_width(), self._px(120))
        h = max(canvas.winfo_height(), self._px(8))
        total = fold_frac + call_frac + raise_frac
        if total <= 0.0:
            canvas.create_rectangle(0, 0, w, h, fill=self.colors["solution_placeholder"], width=0)
            return
        x = 0.0
        for idx, (frac, color) in enumerate(
            (
                (fold_frac / total, self.colors["solution_fold"]),
                (call_frac / total, self.colors["solution_call"]),
                (raise_frac / total, self.colors["solution_raise"]),
            )
        ):
            if frac <= 0:
                continue
            x1 = w if idx == 2 else min(w, int(round(x + w * frac)))
            if x1 > x:
                canvas.create_rectangle(x, 0, x1, h, fill=color, width=0)
            x = x1

    def _show_error(self, title: str, message: str) -> None:
        self.root.after(0, lambda: messagebox.showerror(title, message))


def main() -> None:
    enable_high_dpi()
    root = tk.Tk()
    SubgameGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
