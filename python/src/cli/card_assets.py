from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, Tuple

import tkinter as tk

try:
    from PIL import Image, ImageDraw, ImageFont, ImageTk

    PIL_AVAILABLE = True
except ImportError:
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]
    ImageFont = None  # type: ignore[assignment]
    ImageTk = None  # type: ignore[assignment]
    PIL_AVAILABLE = False

DEFAULT_ASSETS_DIR = Path(__file__).resolve().parent / "assets" / "suits"

SUIT_NAMES: Dict[str, str] = {
    "s": "spade",
    "h": "heart",
    "d": "diamond",
    "c": "club",
}

SUIT_COLORS_STANDARD: Dict[str, str] = {
    "s": "#1e293b",
    "h": "#dc2626",
    "d": "#dc2626",
    "c": "#1e293b",
}

SUIT_COLORS_FOUR_COLOR: Dict[str, str] = {
    "s": "#1e293b",
    "h": "#dc2626",
    "d": "#2563eb",
    "c": "#16a34a",
}

SUIT_LABELS: Dict[str, str] = {
    "s": "Spades",
    "h": "Hearts",
    "d": "Diamonds",
    "c": "Clubs",
}

SUIT_FILE_SPECS: Dict[str, Tuple[str, str]] = {
    "spade": ("s", SUIT_COLORS_STANDARD["s"]),
    "heart": ("h", SUIT_COLORS_STANDARD["h"]),
    "diamond": ("d", SUIT_COLORS_STANDARD["d"]),
    "club": ("c", SUIT_COLORS_STANDARD["c"]),
    "diamond_4c": ("d", SUIT_COLORS_FOUR_COLOR["d"]),
    "club_4c": ("c", SUIT_COLORS_FOUR_COLOR["c"]),
}


def suit_color(suit: str, four_color: bool = False) -> str:
    key = suit.lower()
    palette = SUIT_COLORS_FOUR_COLOR if four_color else SUIT_COLORS_STANDARD
    return palette.get(key, "#1e293b")


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    cleaned = hex_color.lstrip("#")
    r = int(cleaned[0:2], 16)
    g = int(cleaned[2:4], 16)
    b = int(cleaned[4:6], 16)
    return (r, g, b, alpha)


def _cubic_bezier(
    p0: Tuple[float, float],
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    p3: Tuple[float, float],
    steps: int = 24,
) -> list[Tuple[float, float]]:
    pts: list[Tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def _draw_spade(draw, color: Tuple[int, int, int, int], size: int) -> None:
    s = size / 512.0

    def pt(x: float, y: float) -> Tuple[float, float]:
        return (x * s, y * s)

    # Classic crisp spade body using symmetric cubic bezier curves.
    right_curve = _cubic_bezier(pt(256, 38), pt(302, 118), pt(458, 198), pt(456, 304), 28)
    right_bottom = _cubic_bezier(pt(456, 304), pt(454, 398), pt(332, 412), pt(274, 344), 22)
    left_bottom = _cubic_bezier(pt(238, 344), pt(180, 412), pt(58, 398), pt(56, 304), 22)
    left_curve = _cubic_bezier(pt(56, 304), pt(54, 198), pt(210, 118), pt(256, 38), 28)

    body = right_curve + right_bottom + [pt(256, 330)] + left_bottom + left_curve
    draw.polygon(body, fill=color)

    # Flared stem with concave sides.
    stem_right = _cubic_bezier(pt(274, 332), pt(272, 408), pt(304, 444), pt(336, 468), 16)
    stem_left = _cubic_bezier(pt(176, 468), pt(208, 444), pt(240, 408), pt(238, 332), 16)
    stem = [pt(238, 326), pt(274, 326)] + stem_right + stem_left
    draw.polygon(stem, fill=color)


def _draw_heart(draw, color: Tuple[int, int, int, int], size: int) -> None:
    s = size / 512.0

    def pt(x: float, y: float) -> Tuple[float, float]:
        return (x * s, y * s)

    right_top = _cubic_bezier(pt(256, 134), pt(282, 42), pt(456, 48), pt(462, 186), 26)
    right_low = _cubic_bezier(pt(462, 186), pt(468, 300), pt(320, 394), pt(256, 466), 26)
    left_low = _cubic_bezier(pt(256, 466), pt(192, 394), pt(44, 300), pt(50, 186), 26)
    left_top = _cubic_bezier(pt(50, 186), pt(56, 48), pt(230, 42), pt(256, 134), 26)
    draw.polygon(right_top + right_low + left_low + left_top, fill=color)


def _draw_diamond(draw, color: Tuple[int, int, int, int], size: int) -> None:
    s = size / 512.0

    def pt(x: float, y: float) -> Tuple[float, float]:
        return (x * s, y * s)

    # Classic slightly pinched diamond silhouette.
    top_right = _cubic_bezier(pt(256, 36), pt(302, 128), pt(364, 200), pt(448, 256), 18)
    bot_right = _cubic_bezier(pt(448, 256), pt(364, 312), pt(302, 384), pt(256, 476), 18)
    bot_left = _cubic_bezier(pt(256, 476), pt(210, 384), pt(148, 312), pt(64, 256), 18)
    top_left = _cubic_bezier(pt(64, 256), pt(148, 200), pt(210, 128), pt(256, 36), 18)
    draw.polygon(top_right + bot_right + bot_left + top_left, fill=color)


def _draw_club(draw, color: Tuple[int, int, int, int], size: int) -> None:
    s = size / 512.0

    def circle(cx: float, cy: float, r: float) -> None:
        draw.ellipse(((cx - r) * s, (cy - r) * s, (cx + r) * s, (cy + r) * s), fill=color)

    def pt(x: float, y: float) -> Tuple[float, float]:
        return (x * s, y * s)

    # Three crisp trefoil lobes plus central join.
    circle(256, 152, 98)
    circle(152, 286, 98)
    circle(360, 286, 98)
    circle(256, 260, 74)

    # Flared stem.
    stem_right = _cubic_bezier(pt(276, 300), pt(274, 396), pt(306, 442), pt(338, 468), 16)
    stem_left = _cubic_bezier(pt(174, 468), pt(206, 442), pt(238, 396), pt(236, 300), 16)
    draw.polygon([pt(236, 288), pt(276, 288)] + stem_right + stem_left, fill=color)


def _render_suit_image(suit_code: str, hex_color: str, out_size: int = 128):
    hi_size = 512
    img = Image.new("RGBA", (hi_size, hi_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    rgba = _hex_to_rgba(hex_color, 255)
    if suit_code == "s":
        _draw_spade(draw, rgba, hi_size)
    elif suit_code == "h":
        _draw_heart(draw, rgba, hi_size)
    elif suit_code == "d":
        _draw_diamond(draw, rgba, hi_size)
    elif suit_code == "c":
        _draw_club(draw, rgba, hi_size)
    else:
        raise ValueError(f"Unsupported suit code: {suit_code}")
    return img.resize((out_size, out_size), Image.Resampling.LANCZOS)


def ensure_suit_pngs(assets_dir: Path | None = None, force: bool = False) -> Dict[str, Path]:
    target_dir = Path(assets_dir) if assets_dir is not None else DEFAULT_ASSETS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, Path] = {}
    for name, (suit_code, hex_color) in SUIT_FILE_SPECS.items():
        path = target_dir / f"{name}.png"
        paths[name] = path
        if (force or not path.exists()) and PIL_AVAILABLE:
            img = _render_suit_image(suit_code, hex_color, out_size=128)
            img.save(path, format="PNG")
    return paths


def _load_bold_font(size_px: int):
    candidates = [
        "segoeuib.ttf",
        "arialbd.ttf",
        "calibrib.ttf",
        "DejaVuSans-Bold.ttf",
        "segoeui.ttf",
        "arial.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size_px)
        except OSError:
            continue
    return ImageFont.load_default()


def _load_regular_font(size_px: int):
    candidates = [
        "segoeui.ttf",
        "arial.ttf",
        "DejaVuSans.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size_px)
        except OSError:
            continue
    return ImageFont.load_default()


class CardAssetManager:
    """Loads, renders, and caches suit icons and playing-card images for Tkinter."""

    def __init__(
        self,
        master: tk.Misc,
        assets_dir: Path | None = None,
        four_color: bool = False,
    ) -> None:
        self.master = master
        self.assets_dir = Path(assets_dir) if assets_dir is not None else DEFAULT_ASSETS_DIR
        self.four_color = four_color
        self.paths = ensure_suit_pngs(self.assets_dir)
        self._suit_pil: Dict[str, object] = {}
        self._suit_tk: Dict[Tuple[str, bool, int], tk.PhotoImage] = {}
        self._card_tk: Dict[Tuple[str, bool, int, int, bool, bool], tk.PhotoImage] = {}
        self._empty_tk: Dict[Tuple[int, int, str], tk.PhotoImage] = {}

        if PIL_AVAILABLE:
            for name, path in self.paths.items():
                if path.exists():
                    self._suit_pil[name] = Image.open(path).convert("RGBA")

    def set_four_color(self, enabled: bool) -> None:
        self.four_color = bool(enabled)

    def _suit_key(self, suit: str) -> str:
        s = suit.lower()
        if s == "s":
            return "spade"
        if s == "h":
            return "heart"
        if s == "d":
            return "diamond_4c" if self.four_color else "diamond"
        if s == "c":
            return "club_4c" if self.four_color else "club"
        raise ValueError(f"Unknown suit: {suit}")

    def suit_icon(self, suit: str, size_px: int = 18) -> tk.PhotoImage:
        s = suit.lower()
        size_px = max(8, int(round(size_px)))
        cache_key = (s, self.four_color, size_px)
        cached = self._suit_tk.get(cache_key)
        if cached is not None:
            return cached

        asset_name = self._suit_key(s)
        if PIL_AVAILABLE and asset_name in self._suit_pil:
            base = self._suit_pil[asset_name]
            resized = base.resize((size_px, size_px), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(resized, master=self.master)
        else:
            path = self.paths[asset_name]
            raw = tk.PhotoImage(file=str(path), master=self.master)
            factor = max(1, int(round(raw.width() / size_px)))
            photo = raw.subsample(factor, factor) if factor > 1 else raw

        self._suit_tk[cache_key] = photo
        return photo

    def card_image(
        self,
        card: str,
        width_px: int,
        height_px: int,
        selected: bool = False,
        muted: bool = False,
    ) -> tk.PhotoImage:
        rank = card[0].upper()
        suit = card[1].lower()
        norm = f"{rank}{suit}"
        width_px = max(18, int(round(width_px)))
        height_px = max(24, int(round(height_px)))
        cache_key = (norm, self.four_color, width_px, height_px, selected, muted)
        cached = self._card_tk.get(cache_key)
        if cached is not None:
            return cached

        if not PIL_AVAILABLE:
            photo = self.suit_icon(suit, max(12, min(width_px, height_px) - 8))
            self._card_tk[cache_key] = photo
            return photo

        # Supersample at 2x for crisp anti-aliased borders and typography.
        scale = 2
        w = width_px * scale
        h = height_px * scale
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        radius = max(6, int(round(min(w, h) * 0.14)))
        if muted:
            bg_fill = _hex_to_rgba("#e2e8f0", 235)
            border_color = _hex_to_rgba("#94a3b8", 220)
            border_w = max(2, int(round(scale * 1.1)))
        elif selected:
            bg_fill = _hex_to_rgba("#ecfdf5", 255)
            border_color = _hex_to_rgba("#10b981", 255)
            border_w = max(4, int(round(scale * 2.5)))
        else:
            bg_fill = _hex_to_rgba("#ffffff", 255)
            border_color = _hex_to_rgba("#cbd5e1", 255)
            border_w = max(2, int(round(scale * 1.2)))

        # Subtle bottom drop shadow for depth.
        shadow_offset = max(2, int(round(scale * 1.5)))
        if not muted:
            draw.rounded_rectangle(
                (1, shadow_offset, w - 2, h - 1),
                radius=radius,
                fill=_hex_to_rgba("#0f172a", 34),
            )

        card_rect = (1, 1, w - 2, h - shadow_offset - 1)
        draw.rounded_rectangle(
            card_rect,
            radius=radius,
            fill=bg_fill,
            outline=border_color,
            width=border_w,
        )

        fg_hex = suit_color(suit, four_color=self.four_color)
        fg_rgba = _hex_to_rgba(fg_hex, 130 if muted else 255)
        suit_name = self._suit_key(suit)
        suit_img = self._suit_pil.get(suit_name)

        compact = width_px <= 44
        if compact:
            # Ultra-crisp mini card layout: bold rank top-left, suit icon bottom-right/center.
            rank_size = max(16, int(round(h * 0.44)))
            font = _load_bold_font(rank_size)
            display_rank = "10" if rank == "T" else rank
            if rank == "T":
                font = _load_bold_font(max(14, int(round(h * 0.36))))
            draw.text(
                (w * 0.14, h * 0.06),
                display_rank,
                fill=fg_rgba,
                font=font,
            )
            if suit_img is not None:
                pip_size = max(12, int(round(min(w, h) * 0.42)))
                pip = suit_img.resize((pip_size, pip_size), Image.Resampling.LANCZOS)
                if muted:
                    r, g, b, a = pip.split()
                    a = a.point(lambda px: int(px * 0.5))
                    pip = Image.merge("RGBA", (r, g, b, a))
                px = int(round(w - pip_size - w * 0.10))
                py = int(round(h - pip_size - h * 0.14))
                img.alpha_composite(pip, dest=(px, py))
        else:
            # Full playing card layout: top-left rank + small suit pip + large center pip.
            rank_size = max(20, int(round(h * 0.27)))
            display_rank = "10" if rank == "T" else rank
            if rank == "T":
                rank_size = max(18, int(round(h * 0.23)))
            font = _load_bold_font(rank_size)
            pad_x = max(6, int(round(w * 0.12)))
            pad_y = max(4, int(round(h * 0.06)))
            draw.text((pad_x, pad_y), display_rank, fill=fg_rgba, font=font)

            if suit_img is not None:
                small_pip_size = max(12, int(round(min(w, h) * 0.22)))
                small_pip = suit_img.resize((small_pip_size, small_pip_size), Image.Resampling.LANCZOS)
                if muted:
                    r, g, b, a = small_pip.split()
                    a = a.point(lambda px: int(px * 0.5))
                    small_pip = Image.merge("RGBA", (r, g, b, a))
                img.alpha_composite(small_pip, dest=(w - small_pip_size - pad_x, pad_y + int(scale * 2)))

                large_pip_size = max(20, int(round(min(w, h) * 0.52)))
                large_pip = suit_img.resize((large_pip_size, large_pip_size), Image.Resampling.LANCZOS)
                if muted:
                    r, g, b, a = large_pip.split()
                    a = a.point(lambda px: int(px * 0.45))
                    large_pip = Image.merge("RGBA", (r, g, b, a))
                lx = int(round((w - large_pip_size) / 2))
                ly = int(round(h * 0.37))
                img.alpha_composite(large_pip, dest=(lx, ly))

        final_img = img.resize((width_px, height_px), Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(final_img, master=self.master)
        self._card_tk[cache_key] = photo
        return photo

    def empty_slot_image(self, width_px: int, height_px: int, label: str = "?") -> tk.PhotoImage:
        width_px = max(24, int(round(width_px)))
        height_px = max(32, int(round(height_px)))
        cache_key = (width_px, height_px, label)
        cached = self._empty_tk.get(cache_key)
        if cached is not None:
            return cached

        if not PIL_AVAILABLE:
            photo = tk.PhotoImage(width=width_px, height=height_px, master=self.master)
            self._empty_tk[cache_key] = photo
            return photo

        scale = 2
        w = width_px * scale
        h = height_px * scale
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        radius = max(6, int(round(min(w, h) * 0.14)))
        draw.rounded_rectangle(
            (2, 2, w - 3, h - 3),
            radius=radius,
            fill=_hex_to_rgba("#166534", 120),
            outline=_hex_to_rgba("#86efac", 180),
            width=max(2, scale),
        )
        font = _load_regular_font(max(18, int(round(h * 0.28))))
        bbox = draw.textbbox((0, 0), label, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw.text(
            ((w - tw) / 2, (h - th) / 2 - bbox[1] * 0.4),
            label,
            fill=_hex_to_rgba("#dcfce7", 210),
            font=font,
        )
        final_img = img.resize((width_px, height_px), Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(final_img, master=self.master)
        self._empty_tk[cache_key] = photo
        return photo


if __name__ == "__main__":
    generated = ensure_suit_pngs(force=True)
    for key, path in generated.items():
        print(f"Generated {key}: {path}")
