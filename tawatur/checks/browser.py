"""Optional measurement backend.

The static core *proves by construction*.  This backend *measures*.  They
answer different questions and the verifier records which one answered.

Enable with ``pip install tawatur[browser]`` and
``playwright install chromium``.  When Playwright is absent, every public
method degrades to ``BrowserUnavailable`` and the verifier falls back to its
structural proof -- it never silently pretends it measured something.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

__all__ = [
    "BrowserUnavailable",
    "ViewportMeasurement",
    "RenderedTextPair",
    "TapTarget",
    "ViewportStyles",
    "collect_viewport_styles",
    "BrowserMeasurements",
    "BrowserVerifier",
    "DEFAULT_VIEWPORTS",
    "EXTERNAL_CSS_VIEWPORTS",
    "playwright_available",
]

DEFAULT_VIEWPORTS: tuple[tuple[int, int], ...] = ((375, 812), (768, 1024), (1440, 900))
#: Runtime CSS (Tailwind/CSS-in-JS) cannot be judged from static source, so
#: the browser is asked for the two widths that matter for the promotion gate.
EXTERNAL_CSS_VIEWPORTS: tuple[tuple[int, int], ...] = ((375, 812), (1280, 800))


class BrowserUnavailable(RuntimeError):
    """Playwright is not installed, or Chromium is not available."""


def playwright_available() -> bool:
    try:
        import playwright.sync_api  # noqa: F401
    except Exception:
        return False
    return True


def _sync_playwright_factory():
    """Resolve the Playwright entry point, with a seam for tests."""
    override = globals().get("sync_playwright")
    if override is not None:
        return override
    from playwright.sync_api import sync_playwright

    return sync_playwright


def _playwright_error_type() -> type[Exception]:
    try:
        from playwright.sync_api import Error as PlaywrightError
    except Exception:
        return Exception
    return PlaywrightError


@dataclass(frozen=True, slots=True)
class ViewportMeasurement:
    width: int
    height: int
    scroll_width: int
    client_width: int
    overflow_px: int
    overflowing_selectors: tuple[str, ...] = ()

    @property
    def has_horizontal_overflow(self) -> bool:
        return self.overflow_px > 1


@dataclass(frozen=True, slots=True)
class RenderedTextPair:
    selector: str
    text: str
    color: str
    background: str
    background_from: str
    font_family: str
    font_size_px: float
    font_weight: int

    @property
    def is_large_text(self) -> bool:
        """WCAG 'large': >=18.66px bold, or >=24px regular."""
        return self.font_size_px >= 24.0 or (self.font_size_px >= 18.66 and self.font_weight >= 700)


@dataclass(frozen=True, slots=True)
class TapTarget:
    selector: str
    width: float
    height: float

    @property
    def min_side(self) -> float:
        return min(self.width, self.height)


@dataclass(frozen=True, slots=True)
class ViewportStyles:
    """Computed styles at one width.

    Runtime CSS can differ per breakpoint.  Keeping the styles alongside the
    overflow measurement means "the page passed at 375px" cannot be quietly
    Generalised to 1280px.
    """

    width: int
    text_pairs: tuple[RenderedTextPair, ...]
    tap_targets: tuple[TapTarget, ...]
    background_images: tuple[str, ...] = ()


def collect_viewport_styles(
    data: Mapping[str, Any], width: int
) -> ViewportStyles:
    """Convert the JS measurement payload for one viewport into typed data."""

    def pair(raw: Mapping[str, Any]) -> RenderedTextPair:
        return RenderedTextPair(
            selector=str(raw["selector"]),
            text=str(raw["text"]),
            color=str(raw["color"]),
            background=str(raw["background"]),
            background_from=str(raw["background_from"]),
            font_family=str(raw["font_family"]),
            font_size_px=float(raw["font_size_px"]),
            font_weight=int(raw["font_weight"]),
        )

    return ViewportStyles(
        width=int(width),
        text_pairs=tuple(pair(p) for p in data.get("textPairs", ())),
        tap_targets=tuple(
            TapTarget(
                selector=str(t["selector"]),
                width=float(t["width"]),
                height=float(t["height"]),
            )
            for t in data.get("tapTargets", ())
        ),
        background_images=tuple(str(v) for v in data.get("backgroundImages", ())),
    )


@dataclass(frozen=True, slots=True)
class BrowserMeasurements:
    viewports: tuple[ViewportMeasurement, ...]
    text_pairs: tuple[RenderedTextPair, ...]
    tap_targets: tuple[TapTarget, ...]
    console_errors: tuple[str, ...] = ()
    page_errors: tuple[str, ...] = ()
    viewport_styles: tuple[ViewportStyles, ...] = ()

    @property
    def worst_overflow(self) -> ViewportMeasurement | None:
        if not self.viewports:
            return None
        return max(self.viewports, key=lambda v: v.overflow_px)


_MEASURE_JS = r"""
() => {
  const describe = (el) => {
    if (!el || !el.tagName) return '';
    let s = el.tagName.toLowerCase();
    if (el.id) { s += '#' + el.id; return s; }
    const cls = (typeof el.className === 'string') ? el.className.trim().split(/\s+/).filter(Boolean) : [];
    if (cls.length) s += '.' + cls.slice(0, 2).join('.');
    return s;
  };

  const parseRGB = (v) => {
    if (!v) return null;
    const m = v.match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    const p = m[1].split(',').map(x => parseFloat(x.trim()));
    if (p.length < 3) return null;
    return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 };
  };

  const toHex = (c) => {
    const h = (n) => Math.max(0, Math.min(255, Math.round(n))).toString(16).padStart(2, '0');
    return '#' + h(c.r) + h(c.g) + h(c.b);
  };

  const effectiveBackground = (el) => {
    let node = el;
    while (node && node.nodeType === 1) {
      const cs = getComputedStyle(node);
      const bg = parseRGB(cs.backgroundColor);
      if (bg && bg.a > 0.05) return { rgb: bg, from: describe(node) };
      node = node.parentElement;
    }
    return { rgb: { r: 255, g: 255, b: 255, a: 1 }, from: 'canvas' };
  };

  const isVisible = (el) => {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) return false;
    return el.getClientRects().length > 0;
  };

  const vw = window.innerWidth;
  const docW = document.documentElement.scrollWidth;
  const overflow = Math.max(0, docW - vw);

  const offenders = [];
  if (overflow > 1) {
    const all = document.querySelectorAll('*');
    for (const el of all) {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.right > vw + 1) {
        offenders.push(describe(el) + ' right=' + Math.round(r.right));
        if (offenders.length >= 8) break;
      }
    }
  }

  const textPairs = [];
  const seen = new Set();
  const nodes = document.querySelectorAll('body *');
  for (const el of nodes) {
    if (textPairs.length >= 240) break;
    if (!isVisible(el)) continue;
    const own = Array.from(el.childNodes)
      .filter(n => n.nodeType === 3)
      .map(n => n.textContent.trim())
      .join(' ')
      .trim();
    if (own.length < 2) continue;
    const cs = getComputedStyle(el);
    const fg = parseRGB(cs.color);
    if (!fg) continue;
    const bg = effectiveBackground(el);
    const key = describe(el) + '|' + toHex(fg) + '|' + toHex(bg.rgb);
    if (seen.has(key)) continue;
    seen.add(key);
    textPairs.push({
      selector: describe(el),
      text: own.slice(0, 60),
      color: toHex(fg),
      background: toHex(bg.rgb),
      background_from: bg.from,
      font_family: cs.fontFamily,
      font_size_px: parseFloat(cs.fontSize) || 16,
      font_weight: parseInt(cs.fontWeight, 10) || 400
    });
  }

  const tapTargets = [];
  const interactive = document.querySelectorAll('a, button, input, select, textarea, [role="button"], [role="link"], [role="tab"]');
  for (const el of interactive) {
    if (!isVisible(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    tapTargets.push({ selector: describe(el), width: Math.round(r.width * 10) / 10, height: Math.round(r.height * 10) / 10 });
    if (tapTargets.length >= 120) break;
  }

  // A gradient or image is not a backgroundColor.  Record it so a runtime
  // stylesheet cannot hide its palette from the contrast and slop checks.
  const backgroundImages = [];
  for (const el of document.querySelectorAll('body *')) {
    if (!isVisible(el)) continue;
    const image = getComputedStyle(el).backgroundImage;
    if (image && image !== 'none') {
      backgroundImages.push(describe(el) + ': ' + image.slice(0, 200));
      if (backgroundImages.length >= 40) break;
    }
  }

  return {
    viewport: { width: vw, height: window.innerHeight },
    scrollWidth: docW,
    clientWidth: document.documentElement.clientWidth,
    overflow: overflow,
    offenders: offenders,
    textPairs: textPairs,
    tapTargets: tapTargets,
    backgroundImages: backgroundImages
  };
}
"""


class BrowserVerifier:
    """Headless Chromium measurements, when the extra is installed."""

    def __init__(self, *, timeout_ms: int = 15_000, browser: str = "chromium") -> None:
        self.timeout_ms = timeout_ms
        self.browser = browser

    @classmethod
    def available(cls) -> bool:
        return playwright_available()

    def measure(
        self,
        html: str,
        *,
        viewports: Sequence[tuple[int, int]] = DEFAULT_VIEWPORTS,
    ) -> BrowserMeasurements:
        if not playwright_available():
            raise BrowserUnavailable(
                "playwright is not installed; install tawatur[browser] and run "
                "'playwright install chromium'"
            )

        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright

        viewport_results: list[ViewportMeasurement] = []
        viewport_styles: list[ViewportStyles] = []
        text_pairs: list[RenderedTextPair] = []
        tap_targets: list[TapTarget] = []
        console_errors: list[str] = []
        page_errors: list[str] = []

        try:
            with sync_playwright() as pw:
                launcher = getattr(pw, self.browser)
                browser = launcher.launch(args=["--no-sandbox"])
                try:
                    page = browser.new_page(viewport={"width": viewports[0][0], "height": viewports[0][1]})
                    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
                    page.on("pageerror", lambda err: page_errors.append(str(err)))

                    for width, height in viewports:
                        page.set_viewport_size({"width": width, "height": height})
                        page.set_content(html, wait_until="load", timeout=self.timeout_ms)
                        data = page.evaluate(_MEASURE_JS)
                        viewport_styles.append(collect_viewport_styles(data, width))

                        viewport_results.append(
                            ViewportMeasurement(
                                width=width,
                                height=height,
                                scroll_width=int(data["scrollWidth"]),
                                client_width=int(data["clientWidth"]),
                                overflow_px=int(data["overflow"]),
                                overflowing_selectors=tuple(data["offenders"]),
                            )
                        )

                        if not text_pairs:
                            text_pairs = [
                                RenderedTextPair(
                                    selector=str(p["selector"]),
                                    text=str(p["text"]),
                                    color=str(p["color"]),
                                    background=str(p["background"]),
                                    background_from=str(p["background_from"]),
                                    font_family=str(p["font_family"]),
                                    font_size_px=float(p["font_size_px"]),
                                    font_weight=int(p["font_weight"]),
                                )
                                for p in data["textPairs"]
                            ]
                            tap_targets = [
                                TapTarget(
                                    selector=str(t["selector"]),
                                    width=float(t["width"]),
                                    height=float(t["height"]),
                                )
                                for t in data["tapTargets"]
                            ]
                finally:
                    browser.close()
        except PlaywrightError as exc:  # pragma: no cover - environment dependent
            raise BrowserUnavailable(f"headless browser failed: {exc}") from exc

        return BrowserMeasurements(
            viewports=tuple(viewport_results),
            text_pairs=tuple(text_pairs),
            tap_targets=tuple(tap_targets),
            console_errors=tuple(console_errors),
            page_errors=tuple(page_errors),
            viewport_styles=tuple(viewport_styles),
        )

    def capture_screenshot(self, html_code: str, out_path: str | Path) -> str:
        """Write a full-page screenshot for an external visual judgement.

        This package never calls a VLM and never uploads the image.  When
        Playwright is absent it degrades exactly as :meth:`measure` does.
        """
        if not playwright_available():
            raise BrowserUnavailable(
                "playwright is not installed; install tawatur[browser] and run "
                "'playwright install chromium'"
            )

        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        sync_playwright = _sync_playwright_factory()
        error_type = _playwright_error_type()

        try:
            with sync_playwright() as pw:
                launcher = getattr(pw, self.browser)
                if not hasattr(launcher, "launch") and callable(launcher):
                    launcher = launcher()
                browser = launcher.launch(args=["--no-sandbox"])
                try:
                    page = browser.new_page()
                    page.set_content(
                        html_code, wait_until="load", timeout=self.timeout_ms
                    )
                    page.screenshot(
                        str(target), full_page=True, timeout=self.timeout_ms
                    )
                finally:
                    browser.close()
        except error_type as exc:
            raise BrowserUnavailable(f"headless browser failed: {exc}") from exc

        return str(target)
