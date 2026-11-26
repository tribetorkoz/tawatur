"""WCAG 2.1 contrast, computed exactly.

No library, no approximation, no "close enough".  The relative luminance
formula and the 0.05 offsets are the specification's own:

    L = 0.2126 R + 0.7152 G + 0.0722 B     (linearised channels)
    ratio = (L_light + 0.05) / (L_dark + 0.05)
"""

from __future__ import annotations

import re

__all__ = [
    "WCAG_AA_NORMAL",
    "WCAG_AA_LARGE",
    "WCAG_AAA_NORMAL",
    "WCAG_AAA_LARGE",
    "hex_to_rgb",
    "rgb_to_hex",
    "relative_luminance",
    "contrast_ratio",
    "meets_wcag",
    "level_for",
    "rgb_to_hsl",
    "hsl_to_hex",
    "adjust_for_contrast",
    "parse_color",
]

WCAG_AA_NORMAL = 4.5
WCAG_AA_LARGE = 3.0
WCAG_AAA_NORMAL = 7.0
WCAG_AAA_LARGE = 4.5

_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_RGB_RE = re.compile(r"rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)")
_HSL_RE = re.compile(r"hsla?\(\s*([\d.]+)(?:deg)?[\s,]+([\d.]+)%[\s,]+([\d.]+)%")

NAMED_COLORS: dict[str, str] = {
    "black": "#000000",
    "white": "#ffffff",
    "red": "#ff0000",
    "lime": "#00ff00",
    "blue": "#0000ff",
    "yellow": "#ffff00",
    "cyan": "#00ffff",
    "aqua": "#00ffff",
    "magenta": "#ff00ff",
    "fuchsia": "#ff00ff",
    "silver": "#c0c0c0",
    "gray": "#808080",
    "grey": "#808080",
    "maroon": "#800000",
    "olive": "#808000",
    "green": "#008000",
    "purple": "#800080",
    "teal": "#008080",
    "navy": "#000080",
    "transparent": "#ffffff",
    "currentcolor": "#000000",
    "inherit": "#000000",
}


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    match = _HEX_RE.match(value.strip())
    if not match:
        raise ValueError(f"not a hex colour: {value!r}")
    body = match.group(1)
    if len(body) == 3:
        body = "".join(ch * 2 for ch in body)
    return int(body[0:2], 16), int(body[2:4], 16), int(body[4:6], 16)


def rgb_to_hex(r: int, g: int, b: int) -> str:
    return "#{:02x}{:02x}{:02x}".format(
        max(0, min(255, int(round(r)))),
        max(0, min(255, int(round(g)))),
        max(0, min(255, int(round(b)))),
    )


def parse_color(value: str) -> tuple[int, int, int] | None:
    """Best-effort parse of any CSS colour into RGB.  ``None`` if unknown."""
    if not value:
        return None
    text = value.strip().lower()

    if text in NAMED_COLORS:
        return hex_to_rgb(NAMED_COLORS[text])

    if text.startswith("#"):
        try:
            return hex_to_rgb(text)
        except ValueError:
            return None

    m = _RGB_RE.match(text)
    if m:
        return tuple(int(float(x)) for x in m.groups())  # type: ignore[return-value]

    m = _HSL_RE.match(text)
    if m:
        h, s, l = (float(x) for x in m.groups())
        return hex_to_rgb(hsl_to_hex(h, s, l))

    return None


def _linearise(channel: int) -> float:
    c = channel / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = rgb
    return 0.2126 * _linearise(r) + 0.7152 * _linearise(g) + 0.0722 * _linearise(b)


def contrast_ratio(a: str | tuple[int, int, int], b: str | tuple[int, int, int]) -> float:
    """WCAG 2.1 contrast ratio, 1.0 to 21.0."""
    rgb_a = hex_to_rgb(a) if isinstance(a, str) else a
    rgb_b = hex_to_rgb(b) if isinstance(b, str) else b
    la = relative_luminance(rgb_a)
    lb = relative_luminance(rgb_b)
    lighter, darker = (la, lb) if la >= lb else (lb, la)
    return (lighter + 0.05) / (darker + 0.05)


def meets_wcag(ratio: float, *, level: str = "AA", large_text: bool = False) -> bool:
    thresholds = {
        ("AA", False): WCAG_AA_NORMAL,
        ("AA", True): WCAG_AA_LARGE,
        ("AAA", False): WCAG_AAA_NORMAL,
        ("AAA", True): WCAG_AAA_LARGE,
    }
    key = (level.upper(), bool(large_text))
    if key not in thresholds:
        raise ValueError(f"unknown level {level!r}")
    return ratio >= thresholds[key]


def level_for(ratio: float, *, large_text: bool = False) -> str:
    """The highest WCAG level this pair satisfies."""
    if meets_wcag(ratio, level="AAA", large_text=large_text):
        return "AAA"
    if meets_wcag(ratio, level="AA", large_text=large_text):
        return "AA"
    return "fail"


def rgb_to_hsl(r: int, g: int, b: int) -> tuple[float, float, float]:
    rf, gf, bf = r / 255.0, g / 255.0, b / 255.0
    mx, mn = max(rf, gf, bf), min(rf, gf, bf)
    delta = mx - mn
    lightness = (mx + mn) / 2.0
    if delta == 0:
        return 0.0, 0.0, lightness * 100.0
    saturation = delta / (1.0 - abs(2.0 * lightness - 1.0)) if lightness not in (0.0, 1.0) else 0.0
    if mx == rf:
        hue = ((gf - bf) / delta) % 6.0
    elif mx == gf:
        hue = (bf - rf) / delta + 2.0
    else:
        hue = (rf - gf) / delta + 4.0
    return hue * 60.0, saturation * 100.0, lightness * 100.0


def hsl_to_hex(h: float, s: float, l: float) -> str:
    h = h % 360.0
    s = max(0.0, min(100.0, s)) / 100.0
    l = max(0.0, min(100.0, l)) / 100.0

    c = (1.0 - abs(2.0 * l - 1.0)) * s
    x = c * (1.0 - abs((h / 60.0) % 2.0 - 1.0))
    m = l - c / 2.0

    if h < 60:
        r, g, b = c, x, 0.0
    elif h < 120:
        r, g, b = x, c, 0.0
    elif h < 180:
        r, g, b = 0.0, c, x
    elif h < 240:
        r, g, b = 0.0, x, c
    elif h < 300:
        r, g, b = x, 0.0, c
    else:
        r, g, b = c, 0.0, x

    return rgb_to_hex((r + m) * 255, (g + m) * 255, (b + m) * 255)


def adjust_for_contrast(
    foreground: str,
    background: str,
    target: float,
    *,
    max_steps: int = 100,
) -> tuple[str, float]:
    """Move ``foreground`` along lightness until it clears ``target``.

    Direction is chosen by which end is already further away, so a light ink
    on a light ground gets darker rather than oscillating.  Returns the new
    hex and the achieved ratio.  If the target is unreachable (target > 21),
    the extreme is returned.
    """
    if target > 21.0:
        raise ValueError("no colour pair exceeds 21:1")

    current = contrast_ratio(foreground, background)
    if current >= target:
        return foreground, current

    h, s, l = rgb_to_hsl(*hex_to_rgb(foreground))
    bg_l = rgb_to_hsl(*hex_to_rgb(background))[2]

    # Decide which way to travel.
    dark_ratio = contrast_ratio(hsl_to_hex(h, s, 0.0), background)
    light_ratio = contrast_ratio(hsl_to_hex(h, s, 100.0), background)
    go_dark = dark_ratio >= light_ratio

    best_hex, best_ratio = foreground, current
    for step in range(1, max_steps + 1):
        t = step / max_steps
        new_l = l * (1.0 - t) if go_dark else l + (100.0 - l) * t
        candidate = hsl_to_hex(h, s, new_l)
        ratio = contrast_ratio(candidate, background)
        if ratio > best_ratio:
            best_hex, best_ratio = candidate, ratio
        if ratio >= target:
            return candidate, ratio

    return best_hex, best_ratio
