"""Shared vocabulary for behavioural specs.

Specs address the app through `data-testid` hooks only. Those hooks are part of
the published brief the agent gets, so a clone that behaves correctly is
gradeable no matter how it is built internally.
"""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass

from playwright.sync_api import Page


@dataclass(frozen=True)
class Check:
    id: str
    description: str
    fn: Callable[[Page, str], None]


@dataclass(frozen=True)
class Checkpoint:
    """A named UI state, screenshotted for the secondary visual metric."""

    id: str
    description: str
    fn: Callable[[Page, str], None]


class SpecFailure(AssertionError):
    pass


def unique(prefix: str) -> str:
    return f"{prefix}{secrets.token_hex(4)}"


def sel(testid: str) -> str:
    return f'[data-testid="{testid}"]'


def goto(page: Page, base_url: str, path: str = "/") -> None:
    page.goto(f"{base_url}{path}", wait_until="load")


def require(page: Page, testid: str, why: str = "") -> None:
    node = page.locator(sel(testid)).first
    try:
        node.wait_for(state="visible")
    except Exception as exc:  # noqa: BLE001
        suffix = f" ({why})" if why else ""
        raise SpecFailure(f"expected {testid} to be visible{suffix}") from exc


def require_absent(page: Page, testid: str, why: str = "") -> None:
    node = page.locator(sel(testid)).first
    if node.count() and node.is_visible():
        suffix = f" ({why})" if why else ""
        raise SpecFailure(f"expected {testid} not to be visible{suffix}")


def text_of(page: Page, testid: str) -> str:
    require(page, testid)
    return (page.locator(sel(testid)).first.inner_text() or "").strip()


def require_text(page: Page, testid: str, expected: str) -> None:
    actual = text_of(page, testid)
    if expected.strip().lower() not in actual.lower():
        raise SpecFailure(f"{testid} was {actual!r}, expected it to contain {expected!r}")


def texts_of(page: Page, testid: str) -> list[str]:
    return [t.strip() for t in page.locator(sel(testid)).all_inner_texts()]


def require_listed(page: Page, testid: str, expected: str) -> None:
    values = texts_of(page, testid)
    if not any(expected in v for v in values):
        raise SpecFailure(f"{expected!r} not found among {testid}: {values}")


def require_not_listed(page: Page, testid: str, unexpected: str) -> None:
    values = texts_of(page, testid)
    if any(unexpected in v for v in values):
        raise SpecFailure(f"{unexpected!r} should not appear among {testid}: {values}")


def fill(page: Page, testid: str, value: str) -> None:
    require(page, testid)
    page.locator(sel(testid)).first.fill(value)


def submit(page: Page, testid: str) -> None:
    require(page, testid)
    page.locator(sel(testid)).first.click()
    page.wait_for_load_state("load")


# ----------------------------------------------------------- scoped selectors
# For apps that render repeated rows, where an assertion is about one row rather
# than the page.


def row_with(page: Page, row_testid: str, text: str):  # noqa: ANN201 - Locator
    row = page.locator(sel(row_testid)).filter(has_text=text).first
    if not row.count():
        raise SpecFailure(f"no {row_testid} containing {text!r}")
    return row


def text_within(row, testid: str) -> str:  # noqa: ANN001 - Locator
    node = row.locator(sel(testid)).first
    if not node.count():
        raise SpecFailure(f"expected {testid} inside the row")
    return (node.inner_text() or "").strip()


def click_within(page: Page, row, testid: str) -> None:  # noqa: ANN001 - Locator
    node = row.locator(sel(testid)).first
    if not node.count():
        raise SpecFailure(f"expected {testid} inside the row")
    node.click()
    page.wait_for_load_state("load")


def count_of(page: Page, testid: str) -> int:
    return page.locator(sel(testid)).count()


def wait_until(page: Page, condition, description: str, timeout_ms: int = 5000) -> None:  # noqa: ANN001
    """Poll until a condition holds.

    Needed for apps that update the DOM without navigating: there is no load
    event to wait on, so an assertion made immediately after a click can race
    the render.
    """
    deadline = time.time() + timeout_ms / 1000
    last: Exception | None = None
    while time.time() < deadline:
        try:
            if condition():
                return
            last = None
        except Exception as exc:  # noqa: BLE001 - retry until the deadline
            last = exc
        page.wait_for_timeout(100)
    detail = f" (last error: {last})" if last else ""
    raise SpecFailure(f"timed out waiting for {description}{detail}")


# ------------------------------------------------------------------ user flows


def signup(page: Page, base_url: str, username: str, password: str) -> None:
    goto(page, base_url, "/signup")
    fill(page, "signup-username", username)
    fill(page, "signup-password", password)
    submit(page, "signup-submit")


def login(page: Page, base_url: str, username: str, password: str) -> None:
    goto(page, base_url, "/login")
    fill(page, "login-username", username)
    fill(page, "login-password", password)
    submit(page, "login-submit")


def logout(page: Page, base_url: str) -> None:
    goto(page, base_url, "/")
    submit(page, "logout-button")


def create_post(page: Page, base_url: str, title: str, body: str) -> None:
    goto(page, base_url, "/")
    fill(page, "composer-title", title)
    fill(page, "composer-body", body)
    submit(page, "composer-submit")


def open_post(page: Page, base_url: str, title: str) -> None:
    goto(page, base_url, "/")
    link = page.locator(sel("post-title"), has_text=title).first
    if not link.count():
        raise SpecFailure(f"no post titled {title!r} in the list")
    link.click()
    page.wait_for_load_state("load")
