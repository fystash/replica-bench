"""Behavioural spec for the kanban board.

The board is client-rendered, so nothing here can lean on a page load: every
assertion after an interaction polls until the DOM settles.
"""

from __future__ import annotations

from playwright.sync_api import Page

from speclib import (
    Check,
    Checkpoint,
    SpecFailure,
    goto,
    require,
    sel,
    unique,
    wait_until,
)

COLUMNS = ["todo", "doing", "done"]


def column(page: Page, name: str):  # noqa: ANN201 - Locator
    return page.locator(sel(f"column-{name}")).first


def titles_in(page: Page, name: str) -> list[str]:
    return [
        t.strip()
        for t in column(page, name).locator(sel("card-title")).all_inner_texts()
    ]


def count_in(page: Page, name: str) -> str:
    return (column(page, name).locator(sel(f"count-{name}")).first.inner_text() or "").strip()


def card_in(page: Page, name: str, title: str):  # noqa: ANN201 - Locator
    return column(page, name).locator(sel("card")).filter(has_text=title).first


def add_card(page: Page, name: str, title: str, *, expect_success: bool = True) -> None:
    column(page, name).locator(sel(f"new-card-{name}")).first.fill(title)
    column(page, name).locator(sel(f"add-card-{name}")).first.click()
    if expect_success:
        wait_until(
            page,
            lambda: title in titles_in(page, name),
            f"{title!r} to appear in the {name} column",
        )


def press(page: Page, name: str, title: str, action: str) -> None:
    card_in(page, name, title).locator(sel(action)).first.click()


def open_board(page: Page, base_url: str) -> None:
    goto(page, base_url, "/")
    require(page, "column-todo", "the board renders")


# --------------------------------------------------------------------- reading


def board_shows_three_columns(page: Page, base_url: str) -> None:
    open_board(page, base_url)
    for name in COLUMNS:
        require(page, f"column-{name}")


def columns_start_empty(page: Page, base_url: str) -> None:
    open_board(page, base_url)
    for name in COLUMNS:
        if titles_in(page, name):
            raise SpecFailure(f"the {name} column is not empty on a new board")


def counts_start_at_zero(page: Page, base_url: str) -> None:
    open_board(page, base_url)
    for name in COLUMNS:
        if count_in(page, name) != "0":
            raise SpecFailure(f"the {name} count is {count_in(page, name)!r}, expected '0'")


# ---------------------------------------------------------------------- adding


def add_card_appears_in_todo(page: Page, base_url: str) -> None:
    title = unique("ship-it-")
    open_board(page, base_url)
    add_card(page, "todo", title)


def add_card_goes_to_the_column_asked_for(page: Page, base_url: str) -> None:
    title = unique("in-progress-")
    open_board(page, base_url)
    add_card(page, "doing", title)
    if title in titles_in(page, "todo"):
        raise SpecFailure(f"{title!r} was added to todo instead of doing")


def empty_title_is_rejected(page: Page, base_url: str) -> None:
    open_board(page, base_url)
    add_card(page, "todo", "", expect_success=False)
    wait_until(
        page,
        lambda: page.locator(sel("error-message")).first.count() > 0,
        "an error about the empty title",
    )
    if titles_in(page, "todo"):
        raise SpecFailure("an untitled card was created anyway")


def counts_track_added_cards(page: Page, base_url: str) -> None:
    open_board(page, base_url)
    add_card(page, "todo", unique("a-"))
    add_card(page, "todo", unique("b-"))
    wait_until(page, lambda: count_in(page, "todo") == "2", "the todo count to reach 2")


# ---------------------------------------------------------------------- moving


def move_right_moves_to_doing(page: Page, base_url: str) -> None:
    title = unique("mover-")
    open_board(page, base_url)
    add_card(page, "todo", title)
    press(page, "todo", title, "card-move-right")
    wait_until(page, lambda: title in titles_in(page, "doing"), f"{title!r} to reach doing")
    if title in titles_in(page, "todo"):
        raise SpecFailure(f"{title!r} is in two columns at once")


def move_right_twice_reaches_done(page: Page, base_url: str) -> None:
    title = unique("finisher-")
    open_board(page, base_url)
    add_card(page, "todo", title)
    press(page, "todo", title, "card-move-right")
    wait_until(page, lambda: title in titles_in(page, "doing"), f"{title!r} to reach doing")
    press(page, "doing", title, "card-move-right")
    wait_until(page, lambda: title in titles_in(page, "done"), f"{title!r} to reach done")


def move_left_moves_back(page: Page, base_url: str) -> None:
    title = unique("backtrack-")
    open_board(page, base_url)
    add_card(page, "doing", title)
    press(page, "doing", title, "card-move-left")
    wait_until(page, lambda: title in titles_in(page, "todo"), f"{title!r} to return to todo")


def move_left_is_disabled_in_the_first_column(page: Page, base_url: str) -> None:
    title = unique("leftmost-")
    open_board(page, base_url)
    add_card(page, "todo", title)
    button = card_in(page, "todo", title).locator(sel("card-move-left")).first
    if not button.is_disabled():
        raise SpecFailure("a card in the first column offers a move left")


def move_right_is_disabled_in_the_last_column(page: Page, base_url: str) -> None:
    title = unique("rightmost-")
    open_board(page, base_url)
    add_card(page, "done", title)
    button = card_in(page, "done", title).locator(sel("card-move-right")).first
    if not button.is_disabled():
        raise SpecFailure("a card in the last column offers a move right")


def counts_follow_a_move(page: Page, base_url: str) -> None:
    title = unique("counted-")
    open_board(page, base_url)
    add_card(page, "todo", title)
    press(page, "todo", title, "card-move-right")
    wait_until(
        page,
        lambda: count_in(page, "todo") == "0" and count_in(page, "doing") == "1",
        "the counts to follow the card",
    )


# -------------------------------------------------------------------- deleting


def delete_removes_the_card(page: Page, base_url: str) -> None:
    title = unique("scrap-")
    open_board(page, base_url)
    add_card(page, "todo", title)
    press(page, "todo", title, "card-delete")
    wait_until(page, lambda: title not in titles_in(page, "todo"), f"{title!r} to disappear")


def delete_leaves_the_others_alone(page: Page, base_url: str) -> None:
    doomed, keeper = unique("doomed-"), unique("keeper-")
    open_board(page, base_url)
    add_card(page, "todo", doomed)
    add_card(page, "todo", keeper)
    press(page, "todo", doomed, "card-delete")
    wait_until(
        page,
        lambda: titles_in(page, "todo") == [keeper],
        f"only {keeper!r} to remain",
    )


# ------------------------------------------------------------------ persistence


def the_board_survives_a_reload(page: Page, base_url: str) -> None:
    title = unique("durable-")
    open_board(page, base_url)
    add_card(page, "todo", title)
    goto(page, base_url, "/")
    wait_until(page, lambda: title in titles_in(page, "todo"), f"{title!r} to survive a reload")


def a_move_survives_a_reload(page: Page, base_url: str) -> None:
    title = unique("stays-moved-")
    open_board(page, base_url)
    add_card(page, "todo", title)
    press(page, "todo", title, "card-move-right")
    wait_until(page, lambda: title in titles_in(page, "doing"), f"{title!r} to reach doing")
    goto(page, base_url, "/")
    wait_until(page, lambda: title in titles_in(page, "doing"), f"{title!r} to stay in doing")


CHECKS: list[Check] = [
    Check("board_shows_three_columns", "The board has three columns", board_shows_three_columns),
    Check("columns_start_empty", "A new board is empty", columns_start_empty),
    Check("counts_start_at_zero", "A new board counts zero everywhere", counts_start_at_zero),
    Check("add_card_appears_in_todo", "A new card appears on the board", add_card_appears_in_todo),
    Check(
        "add_card_goes_to_the_column_asked_for",
        "A card is added to the column it was asked for",
        add_card_goes_to_the_column_asked_for,
    ),
    Check("empty_title_is_rejected", "An untitled card is rejected", empty_title_is_rejected),
    Check("counts_track_added_cards", "Column counts follow the cards", counts_track_added_cards),
    Check("move_right_moves_to_doing", "Moving right advances a card", move_right_moves_to_doing),
    Check(
        "move_right_twice_reaches_done",
        "Two moves right reach the last column",
        move_right_twice_reaches_done,
    ),
    Check("move_left_moves_back", "Moving left retreats a card", move_left_moves_back),
    Check(
        "move_left_is_disabled_in_the_first_column",
        "The first column offers no move left",
        move_left_is_disabled_in_the_first_column,
    ),
    Check(
        "move_right_is_disabled_in_the_last_column",
        "The last column offers no move right",
        move_right_is_disabled_in_the_last_column,
    ),
    Check("counts_follow_a_move", "Counts update when a card moves", counts_follow_a_move),
    Check("delete_removes_the_card", "Delete removes a card", delete_removes_the_card),
    Check(
        "delete_leaves_the_others_alone",
        "Delete removes only the card asked for",
        delete_leaves_the_others_alone,
    ),
    Check("the_board_survives_a_reload", "The board persists across a reload", the_board_survives_a_reload),
    Check("a_move_survives_a_reload", "A move persists across a reload", a_move_survives_a_reload),
]


# ----------------------------------------------------------------- checkpoints

SHOT_CARDS = {"todo": "Write the brief", "doing": "Build the clone", "done": "Read the spec"}


def _seed(page: Page, base_url: str) -> None:
    open_board(page, base_url)
    for name, title in SHOT_CARDS.items():
        if title not in titles_in(page, name):
            add_card(page, name, title)


def shot_empty(page: Page, base_url: str) -> None:
    open_board(page, base_url)


def shot_populated(page: Page, base_url: str) -> None:
    _seed(page, base_url)


CHECKPOINTS: list[Checkpoint] = [
    Checkpoint("empty", "An empty board", shot_empty),
    Checkpoint("populated", "A card in every column", shot_populated),
]
