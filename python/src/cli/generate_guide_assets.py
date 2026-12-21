from __future__ import annotations

import math
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image, ImageDraw, ImageFont

CLI_DIR = Path(__file__).resolve().parent
SRC_DIR = CLI_DIR.parent
REPO_ROOT = CLI_DIR.parents[2]
DEFAULT_DOCS_DIR = REPO_ROOT / "docs"
DEFAULT_IMAGES_DIR = DEFAULT_DOCS_DIR / "images"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from cli.card_assets import (
    DEFAULT_ASSETS_DIR as SUIT_ASSETS_DIR,
    _hex_to_rgba,
    _load_bold_font,
    _load_regular_font,
    ensure_suit_pngs,
    suit_color,
)


def _rounded_box(
    draw: ImageDraw.ImageDraw,
    rect: Tuple[int, int, int, int],
    fill: str,
    outline: str | None = None,
    width: int = 2,
    radius: int = 12,
) -> None:
    draw.rounded_rectangle(
        rect,
        radius=radius,
        fill=_hex_to_rgba(fill),
        outline=_hex_to_rgba(outline) if outline else None,
        width=width if outline else 0,
    )


def _draw_badge(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    number: str,
    bg: str = "#f59e0b",
    fg: str = "#0f172a",
    radius: int = 17,
) -> None:
    draw.ellipse(
        (cx - radius, cy - radius, cx + radius, cy + radius),
        fill=_hex_to_rgba(bg),
        outline=_hex_to_rgba("#ffffff"),
        width=3,
    )
    font = _load_bold_font(int(radius * 1.15))
    bbox = draw.textbbox((0, 0), number, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    draw.text((cx - tw / 2, cy - th / 2 - bbox[1] * 0.45), number, fill=_hex_to_rgba(fg), font=font)


def _render_playing_card_pil(
    card: str,
    suit_images: Dict[str, Image.Image],
    width: int = 96,
    height: int = 136,
    four_color: bool = False,
    muted: bool = False,
) -> Image.Image:
    scale = 2
    w = width * scale
    h = height * scale
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    rank = card[0].upper()
    suit = card[1].lower()
    display_rank = "10" if rank == "T" else rank

    radius = max(8, int(min(w, h) * 0.13))
    bg = "#e2e8f0" if muted else "#ffffff"
    outline = "#94a3b8" if muted else "#cbd5e1"

    if not muted:
        draw.rounded_rectangle(
            (2, 5, w - 2, h - 1),
            radius=radius,
            fill=_hex_to_rgba("#0f172a", 40),
        )
    draw.rounded_rectangle(
        (2, 2, w - 3, h - 5),
        radius=radius,
        fill=_hex_to_rgba(bg, 240 if muted else 255),
        outline=_hex_to_rgba(outline),
        width=3,
    )

    color_hex = suit_color(suit, four_color=four_color)
    color_rgba = _hex_to_rgba(color_hex, 130 if muted else 255)
    font_size = int(h * (0.24 if rank == "T" else 0.27))
    font = _load_bold_font(font_size)
    pad = int(w * 0.12)
    draw.text((pad, int(h * 0.06)), display_rank, fill=color_rgba, font=font)

    suit_key_map = {
        "s": "spade",
        "h": "heart",
        "d": "diamond_4c" if four_color else "diamond",
        "c": "club_4c" if four_color else "club",
    }
    pip_base = suit_images[suit_key_map[suit]]
    small_size = int(min(w, h) * 0.22)
    small_pip = pip_base.resize((small_size, small_size), Image.Resampling.LANCZOS)
    large_size = int(min(w, h) * 0.50)
    large_pip = pip_base.resize((large_size, large_size), Image.Resampling.LANCZOS)

    if muted:
        for pip in (small_pip, large_pip):
            r, g, b, a = pip.split()
            a = a.point(lambda p: int(p * 0.45))
            pip.putalpha(a)

    img.alpha_composite(small_pip, dest=(w - small_size - pad, int(h * 0.08)))
    img.alpha_composite(large_pip, dest=((w - large_size) // 2, int(h * 0.37)))
    return img.resize((width, height), Image.Resampling.LANCZOS)


def _draw_arrow(
    draw: ImageDraw.ImageDraw,
    p1: Tuple[int, int],
    p2: Tuple[int, int],
    color: str = "#475569",
    width: int = 3,
    head_len: int = 12,
) -> None:
    rgba = _hex_to_rgba(color)
    draw.line([p1, p2], fill=rgba, width=width)
    angle = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    left = (
        p2[0] - head_len * math.cos(angle - math.pi / 6),
        p2[1] - head_len * math.sin(angle - math.pi / 6),
    )
    right = (
        p2[0] - head_len * math.cos(angle + math.pi / 6),
        p2[1] - head_len * math.sin(angle + math.pi / 6),
    )
    draw.polygon([p2, left, right], fill=rgba)


def _generate_app_layout_map(out_path: Path, suit_images: Dict[str, Image.Image]) -> None:
    w, h = 1200, 720
    img = Image.new("RGBA", (w, h), _hex_to_rgba("#e2e8f0"))
    draw = ImageDraw.Draw(img)

    f_title = _load_bold_font(22)
    f_head = _load_bold_font(15)
    f_body = _load_regular_font(13)
    f_small = _load_bold_font(12)

    # Outer app window frame
    _rounded_box(draw, (18, 18, w - 18, h - 18), fill="#f1f5f9", outline="#94a3b8", width=2, radius=14)

    # 1. Dark header bar
    _rounded_box(draw, (20, 20, w - 20, 86), fill="#0f172a", radius=12)
    spade = suit_images["spade"].resize((24, 24), Image.Resampling.LANCZOS)
    _rounded_box(draw, (38, 36, 72, 70), fill="#f8fafc", radius=6)
    img.alpha_composite(spade, dest=(43, 41))
    draw.text((84, 34), "River Subgame Solver", fill=_hex_to_rgba("#f8fafc"), font=f_title)
    draw.text((84, 60), "Menu: File  |  Walkthrough  |  Scenarios  |  View  |  Help", fill=_hex_to_rgba("#cbd5e1"), font=f_body)

    # Header buttons
    for bx, label, bg in ((770, "4-Color Deck", "#1e293b"), (898, "Walkthrough", "#f59e0b"), (1026, "Visual Guide", "#059669")):
        fg = "#0f172a" if bg == "#f59e0b" else "#f8fafc"
        _rounded_box(draw, (bx, 38, bx + 118, 68), fill=bg, radius=6)
        draw.text((bx + 12, 46), label, fill=_hex_to_rgba(fg), font=f_small)
    _draw_badge(draw, 745, 53, "1")

    # Quick start strip
    _rounded_box(draw, (32, 96, w - 32, 126), fill="#eff6ff", outline="#bfdbfe", width=1, radius=6)
    draw.text((46, 104), "Quick Start:  1. Pick 5 river cards  ->  2. Set pot & bet sizes  ->  3. Paint OOP/IP ranges  ->  4. Solve & inspect", fill=_hex_to_rgba("#1e3a8a"), font=f_small)

    # Left Sidebar
    sx1, sx2 = 32, 396

    # 2. River Board Felt
    _rounded_box(draw, (sx1, 138, sx2, 276), fill="#ffffff", outline="#cbd5e1", width=2, radius=10)
    draw.text((46, 148), "1. River Board & Pot Setup", fill=_hex_to_rgba("#0f172a"), font=f_head)
    _rounded_box(draw, (46, 174, 382, 260), fill="#14532d", outline="#166534", width=2, radius=8)
    for i, card in enumerate(("Ks", "Th", "7s", "4d", "2s")):
        c_img = _render_playing_card_pil(card, suit_images, width=54, height=74)
        img.alpha_composite(c_img, dest=(58 + i * 62, 180))
    _draw_badge(draw, 392, 174, "2")

    # 3. Pot & Stack
    _rounded_box(draw, (sx1, 286, sx2, 368), fill="#ffffff", outline="#cbd5e1", width=2, radius=10)
    draw.text((46, 296), "Starting Pot: 1,000    |    Stack: 9,500", fill=_hex_to_rgba("#0f172a"), font=f_head)
    _rounded_box(draw, (46, 322, 382, 354), fill="#f8fafc", outline="#cbd5e1", width=1, radius=6)
    draw.text((58, 331), "SPR: 9.5x   |   Max Pot: 20,000 chips", fill=_hex_to_rgba("#334155"), font=f_body)
    _draw_badge(draw, 392, 326, "3")

    # 4. Betting Tree & Advanced Bet Sizing
    _rounded_box(draw, (sx1, 378, sx2, 502), fill="#ffffff", outline="#cbd5e1", width=2, radius=10)
    draw.text((46, 388), "2. Betting Tree", fill=_hex_to_rgba("#0f172a"), font=f_head)
    _rounded_box(draw, (46, 412, 382, 438), fill="#f8fafc", outline="#cbd5e1", width=1, radius=6)
    draw.text((56, 418), "Bet sizes: 0.5, 1.0  +  All-in", fill=_hex_to_rgba("#334155"), font=f_body)
    _rounded_box(draw, (46, 446, 382, 488), fill="#fef3c7", outline="#f59e0b", width=1, radius=6)
    draw.text((56, 452), "Advanced Bet Sizing (6 fields):", fill=_hex_to_rgba("#92400e"), font=f_small)
    draw.text((56, 469), "OOP/IP 1st Bet, 1st Raise, Next Raise", fill=_hex_to_rgba("#92400e"), font=f_body)
    _draw_badge(draw, 392, 440, "4")

    # 5. Solver & Run Controls
    _rounded_box(draw, (sx1, 512, sx2, 668), fill="#ffffff", outline="#cbd5e1", width=2, radius=10)
    draw.text((46, 522), "3. Solver & Run Controls", fill=_hex_to_rgba("#0f172a"), font=f_head)
    for i, (nm, active) in enumerate((("CFR+", True), ("DCFR", False), ("LCFR", False))):
        bx = 46 + i * 112
        _rounded_box(draw, (bx, 548, bx + 104, 578), fill="#d1fae5" if active else "#f8fafc", outline="#059669" if active else "#cbd5e1", width=2 if active else 1, radius=6)
        draw.text((bx + 30, 556), nm, fill=_hex_to_rgba("#047857" if active else "#475569"), font=f_small)
    draw.text((46, 590), "Max Iters: 500    Target Exploit: 0.25%", fill=_hex_to_rgba("#334155"), font=f_body)
    _rounded_box(draw, (46, 618, 382, 654), fill="#059669", radius=8)
    draw.text((156, 628), "Solve Subgame", fill=_hex_to_rgba("#ffffff"), font=f_head)
    _draw_badge(draw, 392, 590, "5")

    # Right Studio Tabs
    rx1, rx2 = 414, w - 32
    _rounded_box(draw, (rx1, 138, 606, 174), fill="#ffffff", outline="#cbd5e1", width=2, radius=8)
    draw.text((434, 149), "1. Player Ranges", fill=_hex_to_rgba("#0f172a"), font=f_head)
    _rounded_box(draw, (614, 138, 826, 174), fill="#e2e8f0", outline="#cbd5e1", width=1, radius=8)
    draw.text((634, 149), "2. Solution Explorer", fill=_hex_to_rgba("#334155"), font=f_head)
    _rounded_box(draw, (834, 138, 996, 174), fill="#e2e8f0", outline="#cbd5e1", width=1, radius=8)
    draw.text((858, 149), "3. Solver Log", fill=_hex_to_rgba("#334155"), font=f_head)

    _rounded_box(draw, (rx1, 170, rx2, 668), fill="#ffffff", outline="#cbd5e1", width=2, radius=10)

    # Top bar inside Solution Explorer/Ranges mockup
    _rounded_box(draw, (430, 184, 1152, 224), fill="#f8fafc", outline="#e2e8f0", width=1, radius=6)
    draw.text((444, 196), "Range Summary / Decision Node Breadcrumbs & Next-Action Jump Pills (Check ->, Bet 500 ->)", fill=_hex_to_rgba("#334155"), font=f_body)
    _draw_badge(draw, 1140, 204, "7")

    # 6. 13x13 Matrix grid mockup
    gx, gy = 434, 240
    cell_w, cell_h = 34, 29
    for r in range(13):
        for c in range(13):
            x0 = gx + c * cell_w
            y0 = gy + r * cell_h
            # Show colored strategy preview on half, range matrix feel on other half
            if r == c:
                fill = "#10b981" if r < 6 else "#cbd5e1"
            elif c > r:
                fill = "#34d399" if (r + c) < 11 else "#f1f5f9"
            else:
                fill = "#ef4444" if (r < 4 and c < 2) else ("#22c55e" if (r < 8 and c < 4) else "#f8fafc")
            draw.rectangle((x0, y0, x0 + cell_w - 1, y0 + cell_h - 1), fill=_hex_to_rgba(fill), outline=_hex_to_rgba("#cbd5e1"))
    draw.text((gx, gy + 13 * cell_h + 10), "13x13 Matrix: Diagonal=Pairs (6)  |  Upper=Suited (4)  |  Lower=Offsuit (12)", fill=_hex_to_rgba("#64748b"), font=f_small)
    _draw_badge(draw, gx + 13 * cell_w - 8, gy + 14, "6")

    # 8. Visual Combo Inspector Panel
    ix1, ix2 = 898, 1152
    _rounded_box(draw, (ix1, 240, ix2, 650), fill="#f8fafc", outline="#cbd5e1", width=2, radius=8)
    draw.text((ix1 + 14, 254), "Combo Strategy Inspector", fill=_hex_to_rgba("#0f172a"), font=f_head)
    draw.text((ix1 + 14, 276), "Hover to preview, click to pin", fill=_hex_to_rgba("#64748b"), font=f_small)
    demo_combos = [
        (("As", "Ks"), 0.0, 0.20, 0.80, "Chk 20% | Bet 80%"),
        (("Ah", "Kh"), 0.0, 0.65, 0.35, "Chk 65% | Bet 35%"),
        (("Ad", "Kd"), 0.0, 0.70, 0.30, "Chk 70% | Bet 30%"),
        (("Ac", "Kc"), 0.0, 0.55, 0.45, "Chk 55% | Bet 45%"),
    ]
    for idx, ((c1, c2), pf, pc, pr, txt) in enumerate(demo_combos):
        ry = 308 + idx * 80
        _rounded_box(draw, (ix1 + 12, ry, ix2 - 12, ry + 68), fill="#ffffff", outline="#e2e8f0", width=1, radius=6)
        img.alpha_composite(_render_playing_card_pil(c1, suit_images, 32, 46), dest=(ix1 + 20, ry + 11))
        img.alpha_composite(_render_playing_card_pil(c2, suit_images, 32, 46), dest=(ix1 + 55, ry + 11))
        bx0, bx1, by0, by1 = ix1 + 98, ix2 - 24, ry + 18, ry + 32
        bw = bx1 - bx0
        draw.rectangle((bx0, by0, bx0 + int(bw * pf), by1), fill=_hex_to_rgba("#3b82f6"))
        draw.rectangle((bx0 + int(bw * pf), by0, bx0 + int(bw * (pf + pc)), by1), fill=_hex_to_rgba("#22c55e"))
        draw.rectangle((bx0 + int(bw * (pf + pc)), by0, bx1, by1), fill=_hex_to_rgba("#ef4444"))
        draw.text((bx0, ry + 38), txt, fill=_hex_to_rgba("#334155"), font=f_small)
    _draw_badge(draw, ix2 - 6, 250, "8")

    # Bottom status bar
    _rounded_box(draw, (20, 676, w - 20, 700), fill="#e2e8f0", radius=6)
    draw.text((34, 681), "Status: Solved (CFR+) in 1.2s  |  Exploitability: 0.24% pot (2.40 chips)", fill=_hex_to_rgba("#334155"), font=f_small)

    img.save(out_path, format="PNG")


def _generate_hand_matrix_guide(out_path: Path, suit_images: Dict[str, Image.Image]) -> None:
    w, h = 980, 560
    img = Image.new("RGBA", (w, h), _hex_to_rgba("#ffffff"))
    draw = ImageDraw.Draw(img)

    f_title = _load_bold_font(24)
    f_head = _load_bold_font(16)
    f_body = _load_regular_font(14)
    f_cell = _load_bold_font(11)

    draw.text((28, 20), "Anatomy of the 13x13 Hand Range Matrix", fill=_hex_to_rgba("#0f172a"), font=f_title)
    draw.text((28, 52), "1,326 total Hold'em combos  ->  1,081 valid river combos after removing the 5 board cards", fill=_hex_to_rgba("#475569"), font=f_body)

    ranks = list("AKQJT98765432")
    gx, gy = 48, 102
    cw, ch = 36, 32
    for i, rk in enumerate(ranks):
        draw.text((gx + i * cw + 12, gy - 20), rk, fill=_hex_to_rgba("#475569"), font=f_cell)
        draw.text((gx - 18, gy + i * ch + 9), rk, fill=_hex_to_rgba("#475569"), font=f_cell)

    for r in range(13):
        for c in range(13):
            x0, y0 = gx + c * cw, gy + r * ch
            if r == c:
                fill = "#fde68a"
                label = f"{ranks[r]}{ranks[c]}"
                fg = "#78350f"
            elif c > r:
                fill = "#bfdbfe"
                label = f"{ranks[r]}{ranks[c]}s"
                fg = "#1e3a8a"
            else:
                fill = "#e2e8f0"
                label = f"{ranks[c]}{ranks[r]}o"
                fg = "#334155"
            if r == 0 and c == 1:
                label = "AKs*"
                fill = "#10b981"
                fg = "#ffffff"
            if r == 1 and c == 1:
                fill = "#cbd5e1"
                fg = "#64748b"
            draw.rectangle((x0, y0, x0 + cw - 1, y0 + ch - 1), fill=_hex_to_rgba(fill), outline=_hex_to_rgba("#94a3b8"))
            draw.text((x0 + 4, y0 + 9), label, fill=_hex_to_rgba(fg), font=f_cell)

    # Right-side explanation cards
    ex_x = 550
    boxes = [
        ("#fef3c7", "#f59e0b", "#78350f", "Diagonal: Pocket Pairs (6 combos)", "e.g. AA, KK, QQ... 22. Six suit combinations each: C(4,2) = 6."),
        ("#dbeafe", "#3b82f6", "#1e3a8a", "Upper-Right: Suited Hands (4 combos)", "Suffix 's' means both cards share a suit (AKs = 4 combos)."),
        ("#f1f5f9", "#64748b", "#1e293b", "Lower-Left: Offsuit Hands (12 combos)", "Suffix 'o' means different suits (AKo = 4 x 3 = 12 combos)."),
        ("#d1fae5", "#10b981", "#065f46", "Star Marker (*): Suit Overrides", "Double-click any cell to set custom weights per exact suit combo."),
    ]
    for i, (bg, bd, fg, title, desc) in enumerate(boxes):
        by = 98 + i * 84
        _rounded_box(draw, (ex_x, by, w - 30, by + 72), fill=bg, outline=bd, width=2, radius=10)
        draw.text((ex_x + 14, by + 12), title, fill=_hex_to_rgba(fg), font=f_head)
        draw.text((ex_x + 14, by + 38), desc, fill=_hex_to_rgba("#334155"), font=f_body)

    # Board blocker visual example at bottom right
    _rounded_box(draw, (ex_x, 434, w - 30, 526), fill="#f8fafc", outline="#cbd5e1", width=2, radius=10)
    draw.text((ex_x + 14, 444), "Card Removal Example (Ks on Board):", fill=_hex_to_rgba("#0f172a"), font=f_head)
    img.alpha_composite(_render_playing_card_pil("Ks", suit_images, 38, 52, muted=True), dest=(ex_x + 18, 468))
    img.alpha_composite(_render_playing_card_pil("Kh", suit_images, 38, 52, muted=True), dest=(ex_x + 60, 468))
    f_blocked = _load_bold_font(13)
    draw.text((ex_x + 110, 474), "Blocked! (3 of 6 KK combos removed)", fill=_hex_to_rgba("#dc2626"), font=f_blocked)
    draw.text((ex_x + 110, 496), "Only KhKd, KhKc, KdKc remain possible.", fill=_hex_to_rgba("#475569"), font=f_body)

    img.save(out_path, format="PNG")


def _generate_betting_tree_flow(out_path: Path) -> None:
    w, h = 1120, 580
    img = Image.new("RGBA", (w, h), _hex_to_rgba("#ffffff"))
    draw = ImageDraw.Draw(img)

    f_title = _load_bold_font(24)
    f_head = _load_bold_font(15)
    f_body = _load_regular_font(13)
    f_small = _load_bold_font(12)

    draw.text((28, 18), "River Betting Tree & All 6 Advanced Bet Sizing Controls", fill=_hex_to_rgba("#0f172a"), font=f_title)
    draw.text((28, 50), "Each highlighted badge maps directly to the matching field under 'Advanced bet sizing' in the app.", fill=_hex_to_rgba("#475569"), font=f_body)

    # Root node
    _rounded_box(draw, (30, 195, 195, 275), fill="#0f172a", radius=10)
    draw.text((54, 212), "START OF RIVER", fill=_hex_to_rgba("#f8fafc"), font=f_head)
    draw.text((54, 236), "OOP (P0) acts first", fill=_hex_to_rgba("#cbd5e1"), font=f_body)

    # Branch 1: Check -> IP acts
    _draw_arrow(draw, (195, 215), (290, 150), "#16a34a", width=3)
    draw.text((208, 158), "Check", fill=_hex_to_rgba("#166534"), font=f_small)
    _rounded_box(draw, (295, 108, 495, 192), fill="#dcfce7", outline="#16a34a", width=2, radius=10)
    draw.text((314, 120), "IP (P1) vs Check", fill=_hex_to_rgba("#14532d"), font=f_head)
    draw.text((314, 144), "Uses: IP first bet (vs chk)", fill=_hex_to_rgba("#166534"), font=f_small)
    draw.text((314, 165), "Check back = Showdown", fill=_hex_to_rgba("#334155"), font=f_body)

    # IP Bet -> OOP Check-Raise
    _draw_arrow(draw, (495, 150), (595, 150), "#dc2626", width=3)
    draw.text((512, 128), "IP Bet", fill=_hex_to_rgba("#991b1b"), font=f_small)
    _rounded_box(draw, (600, 108, 805, 192), fill="#fee2e2", outline="#ef4444", width=2, radius=10)
    draw.text((618, 120), "OOP (P0) vs IP Bet", fill=_hex_to_rgba("#7f1d1d"), font=f_head)
    draw.text((618, 144), "Uses: OOP first raise", fill=_hex_to_rgba("#991b1b"), font=f_small)
    draw.text((618, 165), "(Check-Raise!)", fill=_hex_to_rgba("#334155"), font=f_body)

    # OOP XR -> IP Next Raise
    _draw_arrow(draw, (805, 150), (890, 150), "#b91c1c", width=3)
    draw.text((818, 128), "XR", fill=_hex_to_rgba("#7f1d1d"), font=f_small)
    _rounded_box(draw, (895, 108, 1090, 192), fill="#fef3c7", outline="#f59e0b", width=2, radius=10)
    draw.text((912, 120), "IP (P1) vs Raise", fill=_hex_to_rgba("#78350f"), font=f_head)
    draw.text((912, 144), "Uses: IP next raise", fill=_hex_to_rgba("#92400e"), font=f_small)
    draw.text((912, 165), "(3-bet+ re-raise)", fill=_hex_to_rgba("#334155"), font=f_body)

    # Branch 2: OOP First Bet (Lead / Donk)
    _draw_arrow(draw, (195, 255), (290, 320), "#dc2626", width=3)
    draw.text((200, 300), "Lead Bet", fill=_hex_to_rgba("#991b1b"), font=f_small)
    _rounded_box(draw, (295, 276, 495, 360), fill="#fee2e2", outline="#ef4444", width=2, radius=10)
    draw.text((314, 288), "OOP Leads First", fill=_hex_to_rgba("#7f1d1d"), font=f_head)
    draw.text((314, 312), "Uses: OOP first bet", fill=_hex_to_rgba("#991b1b"), font=f_small)
    draw.text((314, 333), "(Opening bet / donk)", fill=_hex_to_rgba("#334155"), font=f_body)

    # IP First Raise vs OOP Lead
    _draw_arrow(draw, (495, 318), (595, 318), "#dc2626", width=3)
    draw.text((506, 296), "Faces Bet", fill=_hex_to_rgba("#991b1b"), font=f_small)
    _rounded_box(draw, (600, 276, 805, 360), fill="#dbeafe", outline="#3b82f6", width=2, radius=10)
    draw.text((618, 288), "IP (P1) vs Lead", fill=_hex_to_rgba("#1e3a8a"), font=f_head)
    draw.text((618, 312), "Uses: IP first raise", fill=_hex_to_rgba("#1d4ed8"), font=f_small)
    draw.text((618, 333), "(Fold / Call / Raise)", fill=_hex_to_rgba("#334155"), font=f_body)

    # OOP Next Raise
    _draw_arrow(draw, (805, 318), (890, 318), "#b91c1c", width=3)
    draw.text((814, 296), "Raise", fill=_hex_to_rgba("#7f1d1d"), font=f_small)
    _rounded_box(draw, (895, 276, 1090, 360), fill="#fef3c7", outline="#f59e0b", width=2, radius=10)
    draw.text((912, 288), "OOP (P0) vs Raise", fill=_hex_to_rgba("#78350f"), font=f_head)
    draw.text((912, 312), "Uses: OOP next raise", fill=_hex_to_rgba("#92400e"), font=f_small)
    draw.text((912, 333), "(3-bet+ re-raise)", fill=_hex_to_rgba("#334155"), font=f_body)

    # Worked Raise Math Box at bottom
    _rounded_box(draw, (30, 404, 1090, 550), fill="#f8fafc", outline="#94a3b8", width=2, radius=12)
    draw.text((54, 420), "Worked Example: How Pot-Fraction RAISE Math Works (Pot = 1,000, Bet = 500, Raise Size = 1.0 = 100% pot)", fill=_hex_to_rgba("#0f172a"), font=f_head)

    steps = [
        ("1. Start", "Pot = 1,000", "#e2e8f0", "#0f172a"),
        ("2. Opponent Bets", "+500 -> Pot 1,500", "#fee2e2", "#991b1b"),
        ("3. Call First", "+500 -> Pot 2,000", "#dcfce7", "#166534"),
        ("4. Add 1.0x Raise", "+2,000 extra on top", "#dbeafe", "#1e3a8a"),
        ("5. Total Committed", "500 + 2,000 = 2,500", "#0f172a", "#f8fafc"),
    ]
    for idx, (st_title, st_val, sbg, sfg) in enumerate(steps):
        bx = 54 + idx * 204
        _rounded_box(draw, (bx, 458, bx + 186, 526), fill=sbg, outline="#cbd5e1", width=1, radius=8)
        draw.text((bx + 14, 470), st_title, fill=_hex_to_rgba(sfg), font=f_small)
        draw.text((bx + 14, 494), st_val, fill=_hex_to_rgba(sfg), font=f_body)
        if idx < len(steps) - 1:
            _draw_arrow(draw, (bx + 186, 492), (bx + 204, 492), "#475569", width=2, head_len=8)

    img.save(out_path, format="PNG")


def _generate_solution_cell_anatomy(out_path: Path, suit_images: Dict[str, Image.Image]) -> None:
    w, h = 980, 490
    img = Image.new("RGBA", (w, h), _hex_to_rgba("#ffffff"))
    draw = ImageDraw.Draw(img)

    f_title = _load_bold_font(24)
    f_head = _load_bold_font(16)
    f_body = _load_regular_font(14)
    f_cell = _load_bold_font(34)

    draw.text((28, 20), "Reading a Solution Cell & Why Suits Diverge (Blockers)", fill=_hex_to_rgba("#0f172a"), font=f_title)
    draw.text((28, 52), "Every cell in the Solution Explorer encodes both ACTION MIX (width) and REACH % (height).", fill=_hex_to_rgba("#475569"), font=f_body)

    # Zoomed-in cell on the left
    cx0, cy0, cx1, cy1 = 76, 128, 356, 338
    cw, ch = cx1 - cx0, cy1 - cy0
    draw.rectangle((cx0, cy0, cx1, cy1), fill=_hex_to_rgba("#334155"), outline=_hex_to_rgba("#facc15"), width=4)
    fill_h = int(ch * 0.68)
    fy0 = cy1 - fill_h
    # 20% Fold, 45% Check/Call, 35% Bet/Raise
    w_fold = int(cw * 0.20)
    w_call = int(cw * 0.45)
    draw.rectangle((cx0 + 2, fy0, cx0 + w_fold, cy1 - 2), fill=_hex_to_rgba("#3b82f6"))
    draw.rectangle((cx0 + w_fold, fy0, cx0 + w_fold + w_call, cy1 - 2), fill=_hex_to_rgba("#22c55e"))
    draw.rectangle((cx0 + w_fold + w_call, fy0, cx1 - 2, cy1 - 2), fill=_hex_to_rgba("#ef4444"))
    draw.text((cx0 + 106, cy0 + 82), "A5o", fill=_hex_to_rgba("#ffffff"), font=f_cell)

    # Callout arrows around the zoomed cell
    _draw_arrow(draw, (48, fy0 + fill_h // 2), (72, fy0 + fill_h // 2), "#0f172a", 2)
    draw.text((34, 360), "Blue = Fold (20%)    Green = Check/Call (45%)    Red = Bet/Raise (35%)", fill=_hex_to_rgba("#0f172a"), font=_load_bold_font(13))
    draw.text((34, 386), "Dark top area = combos that folded/bet on an earlier street (32% didn't reach).", fill=_hex_to_rgba("#475569"), font=f_body)
    draw.text((34, 412), "Yellow border = cell is PINNED by clicking so you can scroll its combos.", fill=_hex_to_rgba("#92400e"), font=f_body)

    # Right side: Blocker comparison on 3-spade river
    rx = 480
    _rounded_box(draw, (rx, 108, w - 28, 450), fill="#f8fafc", outline="#cbd5e1", width=2, radius=12)
    draw.text((rx + 18, 124), "Blocker Example: Board Ks Ts 7s 4d 2c (3 Spades)", fill=_hex_to_rgba("#0f172a"), font=f_head)
    draw.text((rx + 18, 150), "Same hand class (A5o), VERY different river strategy:", fill=_hex_to_rgba("#475569"), font=f_body)

    # Mini board
    for i, card in enumerate(("Ks", "Ts", "7s", "4d", "2c")):
        img.alpha_composite(_render_playing_card_pil(card, suit_images, 42, 58), dest=(rx + 18 + i * 48, 180))

    # Good bluff: As 5d
    _rounded_box(draw, (rx + 18, 256, w - 46, 338), fill="#ffffff", outline="#ef4444", width=2, radius=8)
    img.alpha_composite(_render_playing_card_pil("As", suit_images, 44, 62), dest=(rx + 30, 266))
    img.alpha_composite(_render_playing_card_pil("5d", suit_images, 44, 62), dest=(rx + 78, 266))
    draw.text((rx + 138, 266), "Holds the Ace of Spades (Nut Flush Blocker)", fill=_hex_to_rgba("#991b1b"), font=_load_bold_font(14))
    draw.rectangle((rx + 138, 294, rx + 432, 310), fill=_hex_to_rgba("#22c55e"))
    draw.rectangle((rx + 190, 294, rx + 432, 310), fill=_hex_to_rgba("#ef4444"))
    draw.text((rx + 138, 314), "Frequently BLUFFS (blocks opponent's nut flushes!)", fill=_hex_to_rgba("#334155"), font=_load_regular_font(13))

    # Poor bluff: Ah 5c
    _rounded_box(draw, (rx + 18, 352, w - 46, 434), fill="#ffffff", outline="#22c55e", width=2, radius=8)
    img.alpha_composite(_render_playing_card_pil("Ah", suit_images, 44, 62), dest=(rx + 30, 362))
    img.alpha_composite(_render_playing_card_pil("5c", suit_images, 44, 62), dest=(rx + 78, 362))
    draw.text((rx + 138, 362), "No Spade in Hand", fill=_hex_to_rgba("#166534"), font=_load_bold_font(14))
    draw.rectangle((rx + 138, 390, rx + 432, 406), fill=_hex_to_rgba("#22c55e"))
    draw.rectangle((rx + 402, 390, rx + 432, 406), fill=_hex_to_rgba("#ef4444"))
    f_regular = _load_regular_font(13)
    draw.text((rx + 138, 410), "Mostly CHECKS / GIVES UP (opponent has more flushes)", fill=_hex_to_rgba("#334155"), font=f_regular)

    img.save(out_path, format="PNG")


def _generate_algorithm_convergence(out_path: Path) -> None:
    w, h = 980, 470
    img = Image.new("RGBA", (w, h), _hex_to_rgba("#ffffff"))
    draw = ImageDraw.Draw(img)

    f_title = _load_bold_font(24)
    f_head = _load_bold_font(14)
    f_body = _load_regular_font(12)
    f_small = _load_bold_font(12)

    draw.text((28, 18), "Typical Convergence Speed by Solver Algorithm (Illustrative)", fill=_hex_to_rgba("#0f172a"), font=f_title)
    draw.text((28, 50), "Lower exploitability (% of pot) means closer to an unexploitable Nash Equilibrium.", fill=_hex_to_rgba("#475569"), font=f_body)

    px0, py0, px1, py1 = 88, 96, 750, 404
    pw, ph = px1 - px0, py1 - py0

    # Target bands
    # Study accuracy band: 0.25% - 0.50%
    def y_for_pct(pct: float) -> int:
        # Log-like visual scale from 0.05% (bottom) to 10% (top)
        clamped = max(0.05, min(10.0, pct))
        frac = (math.log10(clamped) - math.log10(0.05)) / (math.log10(10.0) - math.log10(0.05))
        return int(py1 - frac * ph)

    y_05 = y_for_pct(0.5)
    y_025 = y_for_pct(0.25)
    y_01 = y_for_pct(0.1)
    draw.rectangle((px0, y_05, px1, y_025), fill=_hex_to_rgba("#d1fae5", 130))
    draw.rectangle((px0, y_025, px1, py1), fill=_hex_to_rgba("#dcfce7", 190))

    # Grid lines
    for tick in (10.0, 5.0, 2.0, 1.0, 0.5, 0.25, 0.1):
        yt = y_for_pct(tick)
        draw.line([(px0, yt), (px1, yt)], fill=_hex_to_rgba("#cbd5e1"), width=1)
        draw.text((px0 - 52, yt - 7), f"{tick:g}%", fill=_hex_to_rgba("#475569"), font=f_body)

    for step in (0, 200, 400, 600, 800, 1000):
        xt = int(px0 + (step / 1000.0) * pw)
        draw.line([(xt, py0), (xt, py1)], fill=_hex_to_rgba("#e2e8f0"), width=1)
        draw.text((xt - 12, py1 + 10), str(step), fill=_hex_to_rgba("#475569"), font=f_body)

    draw.rectangle((px0, py0, px1, py1), outline=_hex_to_rgba("#64748b"), width=2)
    draw.text((px0 + 260, py1 + 32), "Solver Iterations (Time ->)", fill=_hex_to_rgba("#0f172a"), font=f_head)

    # Illustrative curves
    curves = [
        ("DCFR (Big trees)", "#059669", [(20, 6.2), (60, 2.6), (120, 1.1), (220, 0.55), (380, 0.26), (600, 0.14), (850, 0.08), (1000, 0.065)]),
        ("CFR+ (Best default)", "#10b981", [(20, 7.0), (60, 3.1), (120, 1.35), (220, 0.65), (380, 0.30), (600, 0.17), (850, 0.11), (1000, 0.09)]),
        ("Linear CFR", "#2563eb", [(20, 8.2), (60, 4.1), (120, 2.0), (220, 1.05), (380, 0.56), (600, 0.34), (850, 0.24), (1000, 0.19)]),
        ("CFR (Vanilla)", "#64748b", [(20, 9.2), (60, 6.2), (120, 4.1), (220, 2.7), (380, 1.9), (600, 1.45), (850, 1.15), (1000, 1.0)]),
        ("MCCFR (Sampling)", "#f59e0b", [(20, 9.5), (100, 7.8), (200, 6.1), (350, 4.9), (500, 4.3), (650, 3.5), (800, 3.1), (1000, 2.6)]),
    ]
    for _label, color, pts in curves:
        mapped = [(int(px0 + (x / 1000.0) * pw), y_for_pct(y)) for x, y in pts]
        draw.line(mapped, fill=_hex_to_rgba(color), width=4, joint="curve")

    # Zone labels inside right edge of chart
    draw.text((px1 - 165, y_05 - 18), "Rough (< 2.0%)", fill=_hex_to_rgba("#64748b"), font=f_small)
    draw.text((px1 - 185, y_025 - 18), "Study Target (0.25-0.5%)", fill=_hex_to_rgba("#047857"), font=f_small)
    draw.text((px1 - 175, y_01 + 4), "Near-Exact Nash (< 0.1%)", fill=_hex_to_rgba("#065f46"), font=f_small)

    # Legend sidebar on right
    lx = 774
    _rounded_box(draw, (lx, 96, w - 24, 404), fill="#f8fafc", outline="#cbd5e1", width=2, radius=10)
    draw.text((lx + 14, 112), "Algorithms", fill=_hex_to_rgba("#0f172a"), font=f_head)
    for i, (label, color, _) in enumerate(curves):
        ly = 148 + i * 44
        draw.line([(lx + 14, ly + 8), (lx + 42, ly + 8)], fill=_hex_to_rgba(color), width=5)
        draw.text((lx + 50, ly), label, fill=_hex_to_rgba("#1e293b"), font=f_small)

    img.save(out_path, format="PNG")


def generate_guide_assets(docs_dir: Path | None = None) -> Dict[str, Path]:
    target_docs = Path(docs_dir) if docs_dir is not None else DEFAULT_DOCS_DIR
    images_dir = target_docs / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    suit_paths = ensure_suit_pngs()
    suit_images: Dict[str, Image.Image] = {}
    outputs: Dict[str, Path] = {}

    for name, src_path in suit_paths.items():
        dst = images_dir / f"{name}.png"
        shutil.copy2(src_path, dst)
        suit_images[name] = Image.open(src_path).convert("RGBA")
        outputs[name] = dst

    # Sample playing card PNGs for visual examples in HTML
    sample_cards = ["As", "Ks", "Ts", "Th", "7s", "4d", "2s", "Ah", "Kd", "Qc", "Jc"]
    for card in sample_cards:
        dst = images_dir / f"card_{card}.png"
        _render_playing_card_pil(card, suit_images, width=96, height=136).save(dst, format="PNG")
        outputs[f"card_{card}"] = dst

    # 5 annotated instructional diagrams
    diagrams = {
        "app_layout_map": lambda p: _generate_app_layout_map(p, suit_images),
        "hand_matrix_guide": lambda p: _generate_hand_matrix_guide(p, suit_images),
        "betting_tree_flow": _generate_betting_tree_flow,
        "solution_cell_anatomy": lambda p: _generate_solution_cell_anatomy(p, suit_images),
        "algorithm_convergence": _generate_algorithm_convergence,
    }
    for name, builder in diagrams.items():
        dst = images_dir / f"{name}.png"
        builder(dst)
        outputs[name] = dst

    return outputs


if __name__ == "__main__":
    generated = generate_guide_assets()
    print(f"Generated {len(generated)} guide images under {DEFAULT_IMAGES_DIR}")
