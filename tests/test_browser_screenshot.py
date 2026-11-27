"""Optional screenshot hook for external visual judgement.

The package captures a screenshot but never sends it anywhere.  A VLM, if an
operator wants one, is a separate consumer of this file.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tawatur.checks import browser as browser_mod
from tawatur.checks.browser import BrowserUnavailable, BrowserVerifier


def test_capture_screenshot_degrades_without_playwright(monkeypatch, tmp_path):
    monkeypatch.setattr(browser_mod, "playwright_available", lambda: False)
    with pytest.raises(BrowserUnavailable):
        BrowserVerifier().capture_screenshot("<html></html>", tmp_path / "shot.png")


def test_capture_screenshot_returns_path_and_creates_parent(monkeypatch, tmp_path):
    class FakePage:
        def set_content(self, html, wait_until, timeout):
            assert html == "<html></html>"
            assert wait_until == "load"
            assert timeout == 1234

        def screenshot(self, path, full_page, timeout):
            assert full_page is True
            assert timeout == 1234
            Path(path).write_bytes(b"png")

    class FakeBrowser:
        def new_page(self):
            return FakePage()

        def close(self):
            pass

    class FakePlaywright:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def chromium(self):
            return type(
                "Launcher", (), {"launch": lambda self, **kw: FakeBrowser()}
            )()

    monkeypatch.setattr(browser_mod, "playwright_available", lambda: True)
    monkeypatch.setattr(
        browser_mod, "sync_playwright", lambda: FakePlaywright(), raising=False
    )

    out = tmp_path / "nested" / "shot.png"
    assert (
        BrowserVerifier(timeout_ms=1234).capture_screenshot("<html></html>", out)
        == str(out)
    )
    assert out.exists()
