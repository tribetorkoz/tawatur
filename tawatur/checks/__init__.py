"""Static and measured checks used by :class:`tawatur.verifier.BurhanVerifier`."""

from .a11y import A11yAnalysis, analyse_a11y
from .browser import (
    BrowserMeasurements,
    BrowserUnavailable,
    BrowserVerifier,
    DEFAULT_VIEWPORTS,
    RenderedTextPair,
    TapTarget,
    ViewportMeasurement,
    playwright_available,
)
from .contrast import (
    WCAG_AA_LARGE,
    WCAG_AA_NORMAL,
    WCAG_AAA_LARGE,
    WCAG_AAA_NORMAL,
    adjust_for_contrast,
    contrast_ratio,
    level_for,
    meets_wcag,
    parse_color,
)
from .css import Element, Rule, Stylesheet, extract_elements, parse_stylesheet
from .layout import MOBILE_VIEWPORT_PX, LayoutAnalysis, analyse_layout
from .slop import SLOP_CATASTROPHE_THRESHOLD, SlopAnalysis, analyse_slop
from .text_contrast import ContrastAnalysis, ContrastPair, analyse_contrast

__all__ = [
    "A11yAnalysis",
    "analyse_a11y",
    "BrowserMeasurements",
    "BrowserUnavailable",
    "BrowserVerifier",
    "DEFAULT_VIEWPORTS",
    "RenderedTextPair",
    "TapTarget",
    "ViewportMeasurement",
    "playwright_available",
    "WCAG_AA_LARGE",
    "WCAG_AA_NORMAL",
    "WCAG_AAA_LARGE",
    "WCAG_AAA_NORMAL",
    "adjust_for_contrast",
    "contrast_ratio",
    "level_for",
    "meets_wcag",
    "parse_color",
    "Element",
    "Rule",
    "Stylesheet",
    "extract_elements",
    "parse_stylesheet",
    "MOBILE_VIEWPORT_PX",
    "LayoutAnalysis",
    "analyse_layout",
    "SLOP_CATASTROPHE_THRESHOLD",
    "SlopAnalysis",
    "analyse_slop",
    "ContrastAnalysis",
    "ContrastPair",
    "analyse_contrast",
]
