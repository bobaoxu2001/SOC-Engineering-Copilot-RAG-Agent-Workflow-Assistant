"""Exercise the published bytes, interactive demo and hosted Streamlit UI in Chrome."""
from pathlib import Path
import re
import sys
import time

from playwright.sync_api import Error, expect, sync_playwright


QUICK = Path("quick-demo/index.html").resolve()
PAGES = "https://bobaoxu2001.github.io/SOC-Engineering-Copilot-RAG-Agent-Workflow-Assistant/"
APP = "https://soc-ai-copilot.streamlit.app/"


def quick_demo(page, offline):
    page.set_viewport_size({"width": 375, "height": 812})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    response = page.goto(QUICK.as_uri() if offline else PAGES, wait_until="load")
    if not offline:
        assert response and response.status == 200 and response.body() == QUICK.read_bytes(), (
            "Pages has not served this exact build yet"
        )
    assert page.locator("a[href='" + APP + "']").count() > 0
    expect(page.locator("#review")).to_be_visible()
    field = page.locator("#q")
    field.fill("always_ff")
    expect(page.locator("#results summary strong").first).to_contain_text("always_ff")
    expect(page.locator("#results article a").first).to_be_visible()
    field.fill("nonexistingzz")
    expect(page.locator("#results details")).to_have_count(0)
    page.locator("#browse").click()
    expect(page.locator("#results details")).to_have_count(47)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors


def check_answers(frame):
    """A fresh shell can still be attached to a stale retrieval backend."""
    frame.get_by_role("tab", name="Ask Copilot").click(timeout=15000)
    expect(frame.locator("body")).to_contain_text("Mock LLM (deterministic fallback)")
    field = frame.get_by_role("textbox", name="Your question")
    ask = frame.get_by_role("button", name="Ask Copilot", exact=True)

    field.fill("Can you predict the weather in France?")
    ask.click()
    expect(frame.get_by_text("No sources cited.", exact=False).first).to_be_visible(timeout=30000)
    expect(frame.locator(".citation")).to_have_count(0)
    expect(frame.locator(".review-callout")).to_be_visible()

    field.fill("What is a two-flop synchronizer used for?")
    ask.click()
    expect(frame.locator(".citation").filter(has_text="clock_reset_cdc_notes.md").first).to_be_visible(
        timeout=30000
    )
    expect(frame.get_by_text("No sources cited.", exact=False)).to_have_count(0)
    frame.get_by_role("tab", name="Workflow Triage").click()
    log = frame.get_by_role("textbox", name="Log snippet")
    log.fill("Build failed: missing include file example.svh")
    frame.get_by_role("button", name="Run triage agent").click()
    draft = frame.get_by_role("textbox", name="Editable ticket draft")
    expect(draft).to_be_visible(timeout=15000)
    draft.fill("Confirm sample paths with the build owner.")
    draft.blur()
    frame.get_by_role("tab", name="Retrieval Inspector").click()
    frame.get_by_role("button", name="Search index").click()
    expect(frame.locator('[data-testid="stDataFrame"]').first).to_be_visible(timeout=15000)
    frame.get_by_role("tab", name="Workflow Triage").click()
    expect(draft).to_have_value("Confirm sample paths with the build owner.")
    log.fill("")
    log.blur()
    expect(draft).to_have_count(0, timeout=15000)
    frame.get_by_role("tab", name="Ask Copilot").click()
    expect(frame.locator(".citation").filter(has_text="clock_reset_cdc_notes.md").first).to_be_visible()
    print("Verified draft persistence, log invalidation and retained answer")
    print("Verified mock answers: abstention without citations and a grounded CDC answer")


def streamlit(page):
    page.goto(APP, wait_until="commit", timeout=40000)
    deadline = time.monotonic() + 130
    woke = False
    while time.monotonic() < deadline:
        # The host can replace its initial iframe during a cold start.
        for frame in page.frames:
            if not frame.url.startswith(APP):
                continue
            wake = frame.get_by_role("button", name=re.compile("wake.*up|get this app back up", re.I))
            if not woke and wake.first.is_visible():
                wake.first.click(timeout=5000)
                woke = True
            if frame.locator('[data-testid="stException"]').count():
                raise AssertionError("Streamlit rendered an exception")
            if not frame.get_by_text("Offline vectors", exact=False).first.is_visible():
                continue
            expect(frame.locator("body")).to_contain_text(re.compile(r"CHUNKS\s*47\s*SOURCES\s*6", re.I))
            frame.get_by_role("tab", name="Retrieval Inspector").click(timeout=15000)
            frame.get_by_role("button", name="Search index").click(timeout=15000)
            expect(frame.locator('[data-testid="stDataFrame"]').first).to_be_visible(timeout=30000)
            check_answers(frame)
            return
        page.wait_for_timeout(500)
    raise AssertionError("Full demo did not finish rendering")


def check(browser, test, offline=False):
    # A new guest session on each attempt also catches cache-dependent loads.
    for attempt in range(1, 3):
        context = browser.new_context(offline=offline, locale="en-US")
        try:
            page = context.new_page()
            start = time.monotonic()
            if test is quick_demo:
                test(page, offline)
            else:
                test(page)
            print(f"{test.__name__} passed in {time.monotonic()-start:.2f}s on attempt {attempt}")
            return
        except (AssertionError, Error) as error:
            if attempt == 2 or offline:
                raise
            print(f"{test.__name__} will retry after {type(error).__name__}", flush=True)
        finally:
            context.close()
        time.sleep(12)


if __name__ == "__main__":
    if sys.argv[1:] not in (["offline"], ["live"]):
        sys.exit("Specify offline or live")
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome")
        check(browser, quick_demo, offline=sys.argv[1] == "offline")
        if sys.argv[1] == "live":
            check(browser, streamlit)
        browser.close()
