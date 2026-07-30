"""Behavioural spec for the todo app.

Each browser context gets its own list from the app, so every check starts
empty and can assert on exact counts.
"""

from __future__ import annotations

from playwright.sync_api import Page

from speclib import (
    Check,
    Checkpoint,
    SpecFailure,
    click_within,
    count_of,
    fill,
    goto,
    require,
    require_listed,
    require_text,
    row_with,
    submit,
    text_within,
    texts_of,
    unique,
)


def add(page: Page, base_url: str, title: str) -> None:
    fill(page, "new-todo-input", title)
    submit(page, "new-todo-submit")


def require_status(page: Page, title: str, expected: str) -> None:
    status = text_within(row_with(page, "todo-item", title), "todo-status")
    if status.lower() != expected:
        raise SpecFailure(f"{title!r} is {status!r}, expected {expected!r}")


# --------------------------------------------------------------------- reading


def empty_list_shows_empty_state(page: Page, base_url: str) -> None:
    goto(page, base_url, "/")
    require(page, "todo-list")
    require(page, "empty-state", "a new list has nothing in it")


def remaining_count_starts_at_zero(page: Page, base_url: str) -> None:
    goto(page, base_url, "/")
    require_text(page, "remaining-count", "0")


# --------------------------------------------------------------------- adding


def add_item_appears_in_list(page: Page, base_url: str) -> None:
    title = unique("buy-milk-")
    goto(page, base_url, "/")
    add(page, base_url, title)
    require_listed(page, "todo-title", title)


def items_keep_the_order_they_were_added(page: Page, base_url: str) -> None:
    first, second = unique("first-"), unique("second-")
    goto(page, base_url, "/")
    add(page, base_url, first)
    add(page, base_url, second)
    titles = texts_of(page, "todo-title")
    if titles != [first, second]:
        raise SpecFailure(f"expected [{first!r}, {second!r}], got {titles}")


def empty_title_is_rejected(page: Page, base_url: str) -> None:
    goto(page, base_url, "/")
    add(page, base_url, "")
    require(page, "error-message", "an empty item is refused")
    if count_of(page, "todo-item"):
        raise SpecFailure("an empty item was added anyway")


def whitespace_title_is_rejected(page: Page, base_url: str) -> None:
    goto(page, base_url, "/")
    add(page, base_url, "     ")
    require(page, "error-message", "whitespace is not a task")
    if count_of(page, "todo-item"):
        raise SpecFailure("a whitespace-only item was added anyway")


# -------------------------------------------------------------------- toggling


def toggle_marks_an_item_done(page: Page, base_url: str) -> None:
    title = unique("water-plants-")
    goto(page, base_url, "/")
    add(page, base_url, title)
    require_status(page, title, "active")
    click_within(page, row_with(page, "todo-item", title), "todo-toggle")
    require_status(page, title, "done")


def toggling_twice_returns_to_active(page: Page, base_url: str) -> None:
    title = unique("undo-me-")
    goto(page, base_url, "/")
    add(page, base_url, title)
    click_within(page, row_with(page, "todo-item", title), "todo-toggle")
    click_within(page, row_with(page, "todo-item", title), "todo-toggle")
    require_status(page, title, "active")


def remaining_count_tracks_open_items(page: Page, base_url: str) -> None:
    one, two = unique("one-"), unique("two-")
    goto(page, base_url, "/")
    add(page, base_url, one)
    add(page, base_url, two)
    require_text(page, "remaining-count", "2")
    click_within(page, row_with(page, "todo-item", one), "todo-toggle")
    require_text(page, "remaining-count", "1")


# -------------------------------------------------------------------- deleting


def delete_removes_the_item(page: Page, base_url: str) -> None:
    title = unique("gone-")
    goto(page, base_url, "/")
    add(page, base_url, title)
    click_within(page, row_with(page, "todo-item", title), "todo-delete")
    if title in texts_of(page, "todo-title"):
        raise SpecFailure(f"{title!r} survived deletion")


def delete_leaves_the_others_alone(page: Page, base_url: str) -> None:
    doomed, keeper = unique("doomed-"), unique("keeper-")
    goto(page, base_url, "/")
    add(page, base_url, doomed)
    add(page, base_url, keeper)
    click_within(page, row_with(page, "todo-item", doomed), "todo-delete")
    titles = texts_of(page, "todo-title")
    if titles != [keeper]:
        raise SpecFailure(f"expected only {keeper!r} to remain, got {titles}")


# -------------------------------------------------------------------- filtering


def active_filter_hides_completed(page: Page, base_url: str) -> None:
    done_item, open_item = unique("done-"), unique("open-")
    goto(page, base_url, "/")
    add(page, base_url, done_item)
    add(page, base_url, open_item)
    click_within(page, row_with(page, "todo-item", done_item), "todo-toggle")
    page.locator('[data-testid="filter-active"]').first.click()
    page.wait_for_load_state("load")
    titles = texts_of(page, "todo-title")
    if titles != [open_item]:
        raise SpecFailure(f"the active filter should show only {open_item!r}, got {titles}")


def completed_filter_shows_only_completed(page: Page, base_url: str) -> None:
    done_item, open_item = unique("done-"), unique("open-")
    goto(page, base_url, "/")
    add(page, base_url, done_item)
    add(page, base_url, open_item)
    click_within(page, row_with(page, "todo-item", done_item), "todo-toggle")
    page.locator('[data-testid="filter-completed"]').first.click()
    page.wait_for_load_state("load")
    titles = texts_of(page, "todo-title")
    if titles != [done_item]:
        raise SpecFailure(f"the completed filter should show only {done_item!r}, got {titles}")


def all_filter_shows_everything(page: Page, base_url: str) -> None:
    done_item, open_item = unique("done-"), unique("open-")
    goto(page, base_url, "/")
    add(page, base_url, done_item)
    add(page, base_url, open_item)
    click_within(page, row_with(page, "todo-item", done_item), "todo-toggle")
    page.locator('[data-testid="filter-completed"]').first.click()
    page.wait_for_load_state("load")
    page.locator('[data-testid="filter-all"]').first.click()
    page.wait_for_load_state("load")
    titles = texts_of(page, "todo-title")
    if sorted(titles) != sorted([done_item, open_item]):
        raise SpecFailure(f"the all filter should show both, got {titles}")


def clear_completed_removes_only_completed(page: Page, base_url: str) -> None:
    done_item, open_item = unique("done-"), unique("open-")
    goto(page, base_url, "/")
    add(page, base_url, done_item)
    add(page, base_url, open_item)
    click_within(page, row_with(page, "todo-item", done_item), "todo-toggle")
    submit(page, "clear-completed")
    titles = texts_of(page, "todo-title")
    if titles != [open_item]:
        raise SpecFailure(f"expected only {open_item!r} to remain, got {titles}")


# ------------------------------------------------------------------ persistence


def items_survive_a_reload(page: Page, base_url: str) -> None:
    title = unique("durable-")
    goto(page, base_url, "/")
    add(page, base_url, title)
    goto(page, base_url, "/")
    require_listed(page, "todo-title", title)


def completion_survives_a_reload(page: Page, base_url: str) -> None:
    title = unique("stays-done-")
    goto(page, base_url, "/")
    add(page, base_url, title)
    click_within(page, row_with(page, "todo-item", title), "todo-toggle")
    goto(page, base_url, "/")
    require_status(page, title, "done")


CHECKS: list[Check] = [
    Check("empty_list_shows_empty_state", "A new list shows an empty state", empty_list_shows_empty_state),
    Check("remaining_count_starts_at_zero", "A new list has nothing remaining", remaining_count_starts_at_zero),
    Check("add_item_appears_in_list", "An added item shows in the list", add_item_appears_in_list),
    Check(
        "items_keep_the_order_they_were_added",
        "Items list in the order they were added",
        items_keep_the_order_they_were_added,
    ),
    Check("empty_title_is_rejected", "An empty item is rejected", empty_title_is_rejected),
    Check(
        "whitespace_title_is_rejected",
        "A whitespace-only item is rejected",
        whitespace_title_is_rejected,
    ),
    Check("toggle_marks_an_item_done", "Toggling completes an item", toggle_marks_an_item_done),
    Check(
        "toggling_twice_returns_to_active",
        "Toggling twice reopens an item",
        toggling_twice_returns_to_active,
    ),
    Check(
        "remaining_count_tracks_open_items",
        "The remaining count follows completion",
        remaining_count_tracks_open_items,
    ),
    Check("delete_removes_the_item", "Delete removes an item", delete_removes_the_item),
    Check(
        "delete_leaves_the_others_alone",
        "Delete removes only the item asked for",
        delete_leaves_the_others_alone,
    ),
    Check("active_filter_hides_completed", "The active filter hides completed items", active_filter_hides_completed),
    Check(
        "completed_filter_shows_only_completed",
        "The completed filter shows only completed items",
        completed_filter_shows_only_completed,
    ),
    Check("all_filter_shows_everything", "The all filter shows everything", all_filter_shows_everything),
    Check(
        "clear_completed_removes_only_completed",
        "Clear completed leaves open items alone",
        clear_completed_removes_only_completed,
    ),
    Check("items_survive_a_reload", "Items persist across a reload", items_survive_a_reload),
    Check("completion_survives_a_reload", "Completion persists across a reload", completion_survives_a_reload),
]


# ----------------------------------------------------------------- checkpoints

SHOT_OPEN = "Write the spec"
SHOT_DONE = "Read the brief"


def _seed(page: Page, base_url: str) -> None:
    goto(page, base_url, "/")
    if not count_of(page, "todo-item"):
        add(page, base_url, SHOT_DONE)
        add(page, base_url, SHOT_OPEN)
        click_within(page, row_with(page, "todo-item", SHOT_DONE), "todo-toggle")


def shot_empty(page: Page, base_url: str) -> None:
    goto(page, base_url, "/")


def shot_populated(page: Page, base_url: str) -> None:
    _seed(page, base_url)


def shot_active_filter(page: Page, base_url: str) -> None:
    _seed(page, base_url)
    page.locator('[data-testid="filter-active"]').first.click()
    page.wait_for_load_state("load")


def shot_completed_filter(page: Page, base_url: str) -> None:
    _seed(page, base_url)
    page.locator('[data-testid="filter-completed"]').first.click()
    page.wait_for_load_state("load")


CHECKPOINTS: list[Checkpoint] = [
    Checkpoint("empty", "An empty list", shot_empty),
    Checkpoint("populated", "One open item and one done", shot_populated),
    Checkpoint("active_filter", "Filtered to active", shot_active_filter),
    Checkpoint("completed_filter", "Filtered to completed", shot_completed_filter),
]
