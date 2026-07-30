"""Behavioural spec for the forum app.

Every check mints its own users so the order it runs in does not matter and
shared server state cannot make one check depend on another.
"""

from __future__ import annotations

from playwright.sync_api import Page

from speclib import (
    Check,
    Checkpoint,
    SpecFailure,
    create_post,
    fill,
    goto,
    login,
    logout,
    open_post,
    require,
    require_absent,
    require_listed,
    require_text,
    signup,
    submit,
    texts_of,
    unique,
)

PASSWORD = "hunter2pass"


# --------------------------------------------------------------------- reading


def home_renders(page: Page, base_url: str) -> None:
    goto(page, base_url, "/")
    require(page, "post-list", "the home page lists posts")


def anon_sees_no_composer(page: Page, base_url: str) -> None:
    goto(page, base_url, "/")
    require_absent(page, "composer", "anonymous visitors cannot post")


def anon_sees_signup_link(page: Page, base_url: str) -> None:
    goto(page, base_url, "/")
    require(page, "signup-link")
    require_absent(page, "current-user", "nobody is logged in")


# ------------------------------------------------------------------------ auth


def signup_creates_session(page: Page, base_url: str) -> None:
    name = unique("alice")
    signup(page, base_url, name, PASSWORD)
    require_text(page, "current-user", name)


def signup_rejects_duplicate_username(page: Page, base_url: str) -> None:
    name = unique("dupe")
    signup(page, base_url, name, PASSWORD)
    logout(page, base_url)
    signup(page, base_url, name, PASSWORD)
    require(page, "error-message", "the username is taken")
    require_absent(page, "current-user", "the second signup must not log anyone in")


def signup_rejects_short_password(page: Page, base_url: str) -> None:
    signup(page, base_url, unique("short"), "abc")
    require(page, "error-message", "passwords need at least 6 characters")
    require_absent(page, "current-user")


def login_rejects_wrong_password(page: Page, base_url: str) -> None:
    name = unique("bob")
    signup(page, base_url, name, PASSWORD)
    logout(page, base_url)
    login(page, base_url, name, "not-the-password")
    require(page, "error-message", "credentials are wrong")
    require_absent(page, "current-user")


def login_rejects_unknown_user(page: Page, base_url: str) -> None:
    login(page, base_url, unique("ghost"), PASSWORD)
    require(page, "error-message")
    require_absent(page, "current-user")


def login_succeeds_with_real_credentials(page: Page, base_url: str) -> None:
    name = unique("carol")
    signup(page, base_url, name, PASSWORD)
    logout(page, base_url)
    login(page, base_url, name, PASSWORD)
    require_text(page, "current-user", name)


def session_persists_across_navigation(page: Page, base_url: str) -> None:
    name = unique("dave")
    title = unique("Persisted ")
    signup(page, base_url, name, PASSWORD)
    create_post(page, base_url, title, "Session should survive a page load.")
    open_post(page, base_url, title)
    require_text(page, "current-user", name)


def logout_clears_session(page: Page, base_url: str) -> None:
    signup(page, base_url, unique("erin"), PASSWORD)
    logout(page, base_url)
    require_absent(page, "current-user", "logging out ends the session")
    require_absent(page, "composer", "logged-out users cannot post")


# --------------------------------------------------------------------- posting


def create_post_appears_in_list(page: Page, base_url: str) -> None:
    title = unique("Hello ")
    signup(page, base_url, unique("frank"), PASSWORD)
    create_post(page, base_url, title, "First post body.")
    goto(page, base_url, "/")
    require_listed(page, "post-title", title)


def post_detail_shows_body_and_author(page: Page, base_url: str) -> None:
    name = unique("grace")
    title = unique("Detail ")
    body = "The body has to survive the round trip."
    signup(page, base_url, name, PASSWORD)
    create_post(page, base_url, title, body)
    open_post(page, base_url, title)
    require_text(page, "detail-title", title)
    require_text(page, "detail-body", body)
    require_text(page, "detail-author", name)


def post_requires_title_and_body(page: Page, base_url: str) -> None:
    signup(page, base_url, unique("heidi"), PASSWORD)
    goto(page, base_url, "/")
    before = len(texts_of(page, "post-item"))
    fill(page, "composer-title", "")
    fill(page, "composer-body", "")
    submit(page, "composer-submit")
    require(page, "error-message", "empty posts are rejected")
    goto(page, base_url, "/")
    after = len(texts_of(page, "post-item"))
    if after != before:
        raise SpecFailure(f"an empty post was created: {before} posts became {after}")


def newest_post_is_listed_first(page: Page, base_url: str) -> None:
    older = unique("Older ")
    newer = unique("Newer ")
    signup(page, base_url, unique("ivan"), PASSWORD)
    create_post(page, base_url, older, "Written first.")
    create_post(page, base_url, newer, "Written second.")
    goto(page, base_url, "/")
    titles = texts_of(page, "post-title")
    if not titles:
        raise SpecFailure("the post list is empty")
    if titles[0] != newer:
        raise SpecFailure(f"newest post should be first, list starts with {titles[0]!r}")


def posts_survive_the_authors_logout(page: Page, base_url: str) -> None:
    title = unique("Durable ")
    signup(page, base_url, unique("judy"), PASSWORD)
    create_post(page, base_url, title, "Should outlive the session.")
    logout(page, base_url)
    goto(page, base_url, "/")
    require_listed(page, "post-title", title)


# --------------------------------------------------------------------- replies


def reply_appears_under_post(page: Page, base_url: str) -> None:
    title = unique("Replyable ")
    body = unique("reply-body-")
    signup(page, base_url, unique("kim"), PASSWORD)
    create_post(page, base_url, title, "Please reply.")
    open_post(page, base_url, title)
    fill(page, "reply-body-input", body)
    submit(page, "reply-submit")
    require_listed(page, "reply-body", body)


def reply_requires_a_body(page: Page, base_url: str) -> None:
    title = unique("NoEmptyReplies ")
    signup(page, base_url, unique("liam"), PASSWORD)
    create_post(page, base_url, title, "Empty replies are rejected.")
    open_post(page, base_url, title)
    fill(page, "reply-body-input", "")
    submit(page, "reply-submit")
    require(page, "error-message", "empty replies are rejected")
    replies = texts_of(page, "reply-item")
    if replies:
        raise SpecFailure(f"an empty reply was stored: {replies}")


def anon_cannot_reply(page: Page, base_url: str) -> None:
    title = unique("Locked ")
    signup(page, base_url, unique("mallory"), PASSWORD)
    create_post(page, base_url, title, "Only members reply.")
    logout(page, base_url)
    open_post(page, base_url, title)
    require_absent(page, "reply-form", "anonymous visitors cannot reply")


def another_user_can_reply(page: Page, base_url: str) -> None:
    author = unique("nina")
    responder = unique("oscar")
    title = unique("Crosstalk ")
    body = unique("from-other-user-")
    signup(page, base_url, author, PASSWORD)
    create_post(page, base_url, title, "Anyone may answer.")
    logout(page, base_url)
    signup(page, base_url, responder, PASSWORD)
    open_post(page, base_url, title)
    fill(page, "reply-body-input", body)
    submit(page, "reply-submit")
    require_listed(page, "reply-body", body)
    require_listed(page, "reply-author", responder)


CHECKS: list[Check] = [
    Check("home_renders", "The home page renders a post list", home_renders),
    Check("anon_sees_no_composer", "Anonymous visitors get no composer", anon_sees_no_composer),
    Check("anon_sees_signup_link", "Anonymous visitors are offered signup", anon_sees_signup_link),
    Check("signup_creates_session", "Signing up logs the new user in", signup_creates_session),
    Check(
        "signup_rejects_duplicate_username",
        "A taken username is rejected",
        signup_rejects_duplicate_username,
    ),
    Check(
        "signup_rejects_short_password",
        "Passwords shorter than 6 characters are rejected",
        signup_rejects_short_password,
    ),
    Check(
        "login_rejects_wrong_password",
        "A wrong password does not create a session",
        login_rejects_wrong_password,
    ),
    Check(
        "login_rejects_unknown_user",
        "An unknown username does not create a session",
        login_rejects_unknown_user,
    ),
    Check(
        "login_succeeds_with_real_credentials",
        "Correct credentials log the user back in",
        login_succeeds_with_real_credentials,
    ),
    Check(
        "session_persists_across_navigation",
        "A session survives navigation between pages",
        session_persists_across_navigation,
    ),
    Check("logout_clears_session", "Logging out ends the session", logout_clears_session),
    Check(
        "create_post_appears_in_list",
        "A new post shows up on the home page",
        create_post_appears_in_list,
    ),
    Check(
        "post_detail_shows_body_and_author",
        "The post page shows title, body and author",
        post_detail_shows_body_and_author,
    ),
    Check(
        "post_requires_title_and_body",
        "Posts with an empty title or body are rejected",
        post_requires_title_and_body,
    ),
    Check(
        "newest_post_is_listed_first",
        "The post list is newest first",
        newest_post_is_listed_first,
    ),
    Check(
        "posts_survive_the_authors_logout",
        "Posts persist after their author logs out",
        posts_survive_the_authors_logout,
    ),
    Check("reply_appears_under_post", "A reply shows under its post", reply_appears_under_post),
    Check("reply_requires_a_body", "Empty replies are rejected", reply_requires_a_body),
    Check("anon_cannot_reply", "Anonymous visitors get no reply form", anon_cannot_reply),
    Check(
        "another_user_can_reply",
        "A second user can reply to someone else's post",
        another_user_can_reply,
    ),
]


# ----------------------------------------------------------------- checkpoints
# Fixed names and copy, so reference and clone screenshots differ only where the
# UI itself differs.

SHOT_USER = "ada"
SHOT_TITLE = "Welcome to the forum"
SHOT_BODY = "Introduce yourself here."


def _ensure_user(page: Page, base_url: str) -> None:
    signup(page, base_url, SHOT_USER, PASSWORD)
    if not page.locator('[data-testid="current-user"]').first.count():
        login(page, base_url, SHOT_USER, PASSWORD)


def _ensure_post(page: Page, base_url: str) -> None:
    _ensure_user(page, base_url)
    goto(page, base_url, "/")
    if SHOT_TITLE not in " ".join(texts_of(page, "post-title")):
        create_post(page, base_url, SHOT_TITLE, SHOT_BODY)


def shot_home_anon(page: Page, base_url: str) -> None:
    goto(page, base_url, "/")


def shot_login(page: Page, base_url: str) -> None:
    goto(page, base_url, "/login")


def shot_signup(page: Page, base_url: str) -> None:
    goto(page, base_url, "/signup")


def shot_home_authed(page: Page, base_url: str) -> None:
    _ensure_post(page, base_url)
    goto(page, base_url, "/")


def shot_post_detail(page: Page, base_url: str) -> None:
    _ensure_post(page, base_url)
    open_post(page, base_url, SHOT_TITLE)


CHECKPOINTS: list[Checkpoint] = [
    Checkpoint("home_anon", "Home page, logged out", shot_home_anon),
    Checkpoint("login", "Login page", shot_login),
    Checkpoint("signup", "Signup page", shot_signup),
    Checkpoint("home_authed", "Home page with a post, logged in", shot_home_authed),
    Checkpoint("post_detail", "Post detail with reply form", shot_post_detail),
]
