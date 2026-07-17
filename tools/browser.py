"""Browser layer: one fetch function for the scraper graph, and LangChain
@tool wrappers so the applier ReAct agent can browse and act."""
from __future__ import annotations

from langchain_core.tools import tool

_pw = {"page": None, "ctx": None, "browser": None, "p": None}


def fetch_html(url: str, headless: bool = True, settle_ms: int = 1500,
               storage_state: str | None = None) -> str:
    """One-shot stealth fetch used by the scraper graph. Returns page text+HTML."""
    from playwright.sync_api import sync_playwright
    try:
        from playwright_stealth import stealth_sync
    except ImportError:
        stealth_sync = None
    with sync_playwright() as p:
        b = p.chromium.launch(headless=headless)
        ctx = b.new_context(storage_state=storage_state,
                            viewport={"width": 1366, "height": 768}, locale="en-IN")
        page = ctx.new_page()
        if stealth_sync:
            stealth_sync(page)
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(settle_ms)
        html = page.content()
        b.close()
    return html


# ---- persistent session tools for the applier agent -----------------------
def _page():
    if _pw["page"] is None:
        raise RuntimeError("call open_browser first")
    return _pw["page"]


@tool
def open_browser(url: str, storage_state_path: str = "") -> str:
    """Open a stealth browser at URL. Pass storage_state_path to reuse a saved
    logged-in session. Keeps the browser open for subsequent tool calls."""
    from playwright.sync_api import sync_playwright
    try:
        from playwright_stealth import stealth_sync
    except ImportError:
        stealth_sync = None
    close_browser.func()  # reset any previous session
    _pw["p"] = sync_playwright().start()
    _pw["browser"] = _pw["p"].chromium.launch(headless=True)
    _pw["ctx"] = _pw["browser"].new_context(
        storage_state=storage_state_path or None,
        viewport={"width": 1366, "height": 768})
    _pw["page"] = _pw["ctx"].new_page()
    if stealth_sync:
        stealth_sync(_pw["page"])
    _pw["page"].goto(url, wait_until="domcontentloaded", timeout=45000)
    return f"opened {url}; title={_pw['page'].title()}"


@tool
def read_page() -> str:
    """Read visible text of the current page (truncated)."""
    return _page().inner_text("body")[:8000]


@tool
def click(selector_or_text: str) -> str:
    """Click an element by CSS selector, or by visible text if prefixed 'text='."""
    _page().click(selector_or_text, timeout=10000)
    _page().wait_for_timeout(800)
    return f"clicked {selector_or_text}"


@tool
def type_text(selector: str, text: str) -> str:
    """Fill an input identified by CSS selector with text."""
    _page().fill(selector, text, timeout=10000)
    return f"filled {selector}"


@tool
def upload_file(selector: str, file_path: str) -> str:
    """Attach a file (e.g. resume PDF) to a file input."""
    _page().set_input_files(selector, file_path, timeout=10000)
    return f"uploaded {file_path}"


@tool
def save_session(path: str) -> str:
    """Persist cookies/localStorage so future runs stay logged in."""
    _pw["ctx"].storage_state(path=path)
    return f"session saved to {path}"


@tool
def close_browser() -> str:
    """Close the browser session."""
    for k in ("browser",):
        if _pw.get(k):
            try:
                _pw[k].close()
            except Exception:
                pass
    if _pw.get("p"):
        try:
            _pw["p"].stop()
        except Exception:
            pass
    _pw.update({"page": None, "ctx": None, "browser": None, "p": None})
    return "closed"


BROWSER_TOOLS = [open_browser, read_page, click, type_text, upload_file,
                 save_session, close_browser]
