#!/usr/bin/env python3
"""Reference forum app for Replica Bench.

Deliberately dependency-free and server-rendered: the benchmark grades whether
a clone reproduces *behaviour*, so the reference has to be something a grader
can drive deterministically and an agent can observe entirely over HTTP.

The agent never reads this file. It sees the rendered pages and has to rebuild
an app that satisfies the same behavioural spec.
"""

from __future__ import annotations

import argparse
import html
import http.cookies
import json
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
MIN_PASSWORD = 6


class Store:
    """In-process state. One forum per server, reset on restart."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.users: dict[str, str] = {}
        self.sessions: dict[str, str] = {}
        self.posts: list[dict] = []
        self.replies: dict[int, list[dict]] = {}
        self._next_id = 1

    def create_user(self, username: str, password: str) -> str | None:
        with self._lock:
            if username in self.users:
                return "That username is taken"
            self.users[username] = password
            return None

    def check_login(self, username: str, password: str) -> bool:
        with self._lock:
            return self.users.get(username) == password

    def new_session(self, username: str) -> str:
        token = secrets.token_hex(16)
        with self._lock:
            self.sessions[token] = username
        return token

    def user_for(self, token: str | None) -> str | None:
        if not token:
            return None
        with self._lock:
            return self.sessions.get(token)

    def drop_session(self, token: str | None) -> None:
        if not token:
            return
        with self._lock:
            self.sessions.pop(token, None)

    def add_post(self, author: str, title: str, body: str) -> int:
        with self._lock:
            post_id = self._next_id
            self._next_id += 1
            self.posts.append(
                {"id": post_id, "author": author, "title": title, "body": body}
            )
            self.replies[post_id] = []
            return post_id

    def get_post(self, post_id: int) -> dict | None:
        with self._lock:
            for post in self.posts:
                if post["id"] == post_id:
                    return post
            return None

    def add_reply(self, post_id: int, author: str, body: str) -> None:
        with self._lock:
            self.replies.setdefault(post_id, []).append(
                {"author": author, "body": body}
            )

    def list_posts(self) -> list[dict]:
        with self._lock:
            # Newest first — the spec asserts on ordering.
            return list(reversed(self.posts))

    def list_replies(self, post_id: int) -> list[dict]:
        with self._lock:
            return list(self.replies.get(post_id, []))


def e(text: str) -> str:
    return html.escape(str(text), quote=True)


def layout(title: str, body: str, user: str | None, error: str | None = None) -> str:
    if user:
        nav = (
            f'<span data-testid="current-user">{e(user)}</span>'
            '<form method="POST" action="/logout" style="display:inline">'
            '<button data-testid="logout-button" type="submit">Log out</button>'
            "</form>"
        )
    else:
        nav = (
            '<a data-testid="login-link" href="/login">Log in</a> '
            '<a data-testid="signup-link" href="/signup">Sign up</a>'
        )
    err = (
        f'<p data-testid="error-message" class="error">{e(error)}</p>' if error else ""
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{e(title)}</title>
<style>
 body {{ font-family: -apple-system, system-ui, sans-serif; margin: 0; background:#f6f7f9; color:#16181d; }}
 header {{ background:#fff; border-bottom:1px solid #e3e6ea; padding:14px 24px;
          display:flex; justify-content:space-between; align-items:center; }}
 header nav {{ display:flex; gap:12px; align-items:center; }}
 header a {{ color:#2d6cdf; text-decoration:none; }}
 main {{ max-width: 720px; margin: 24px auto; padding: 0 16px; }}
 .card {{ background:#fff; border:1px solid #e3e6ea; border-radius:8px;
         padding:16px; margin-bottom:12px; }}
 .error {{ background:#fdeced; border:1px solid #f5c2c7; color:#a3232c;
          padding:10px 12px; border-radius:6px; }}
 h1 {{ font-size:20px; margin:0; }} h2 {{ font-size:16px; margin:0 0 6px; }}
 input, textarea {{ width:100%; padding:8px; margin:4px 0 10px;
                   border:1px solid #ccd1d7; border-radius:6px; font:inherit;
                   box-sizing:border-box; }}
 button {{ background:#2d6cdf; color:#fff; border:0; border-radius:6px;
          padding:8px 14px; font:inherit; cursor:pointer; }}
 .muted {{ color:#6b7280; font-size:13px; }}
 a.post-link {{ color:#16181d; text-decoration:none; }}
</style></head>
<body>
<header><h1><a class="post-link" href="/">Forum</a></h1><nav>{nav}</nav></header>
<main>{err}{body}</main>
</body></html>"""


def render_index(store: Store, user: str | None, error: str | None) -> str:
    if user:
        composer = """<div class="card"><h2>New post</h2>
<form data-testid="composer" method="POST" action="/posts">
 <input data-testid="composer-title" name="title" placeholder="Title">
 <textarea data-testid="composer-body" name="body" rows="3" placeholder="Body"></textarea>
 <button data-testid="composer-submit" type="submit">Post</button>
</form></div>"""
    else:
        composer = '<div class="card muted" data-testid="composer-locked">Log in to post.</div>'

    items = []
    for post in store.list_posts():
        items.append(
            f'<div class="card" data-testid="post-item">'
            f'<h2><a class="post-link" data-testid="post-title" '
            f'href="/posts/{post["id"]}">{e(post["title"])}</a></h2>'
            f'<p class="muted" data-testid="post-author">{e(post["author"])}</p>'
            f"</div>"
        )
    listing = "".join(items) or '<p class="muted" data-testid="empty-state">No posts yet.</p>'
    return layout(
        "Forum", composer + f'<div data-testid="post-list">{listing}</div>', user, error
    )


def render_post(store: Store, post: dict, user: str | None, error: str | None) -> str:
    replies = store.list_replies(post["id"])
    items = "".join(
        f'<div class="card" data-testid="reply-item">'
        f'<p data-testid="reply-body">{e(r["body"])}</p>'
        f'<p class="muted" data-testid="reply-author">{e(r["author"])}</p></div>'
        for r in replies
    )
    if user:
        form = f"""<div class="card"><h2>Reply</h2>
<form data-testid="reply-form" method="POST" action="/posts/{post["id"]}/replies">
 <textarea data-testid="reply-body-input" name="body" rows="3"></textarea>
 <button data-testid="reply-submit" type="submit">Reply</button>
</form></div>"""
    else:
        form = '<div class="card muted" data-testid="reply-locked">Log in to reply.</div>'
    body = (
        f'<div class="card"><h2 data-testid="detail-title">{e(post["title"])}</h2>'
        f'<p data-testid="detail-body">{e(post["body"])}</p>'
        f'<p class="muted" data-testid="detail-author">{e(post["author"])}</p></div>'
        f'<div data-testid="reply-list">{items}</div>{form}'
    )
    return layout(post["title"], body, user, error)


def render_login(user: str | None, error: str | None) -> str:
    body = """<div class="card"><h2>Log in</h2>
<form data-testid="login-form" method="POST" action="/login">
 <input data-testid="login-username" name="username" placeholder="Username">
 <input data-testid="login-password" name="password" type="password" placeholder="Password">
 <button data-testid="login-submit" type="submit">Log in</button>
</form></div>"""
    return layout("Log in", body, user, error)


def render_signup(user: str | None, error: str | None) -> str:
    body = """<div class="card"><h2>Sign up</h2>
<form data-testid="signup-form" method="POST" action="/signup">
 <input data-testid="signup-username" name="username" placeholder="Username">
 <input data-testid="signup-password" name="password" type="password" placeholder="Password">
 <button data-testid="signup-submit" type="submit">Sign up</button>
</form></div>"""
    return layout("Sign up", body, user, error)


class Handler(BaseHTTPRequestHandler):
    server_version = "ReplicaForum/1.0"
    store: Store

    def log_message(self, *args) -> None:  # noqa: ANN002
        pass

    # ----------------------------------------------------------------- helpers
    def _token(self) -> str | None:
        raw = self.headers.get("Cookie")
        if not raw:
            return None
        jar = http.cookies.SimpleCookie()
        try:
            jar.load(raw)
        except http.cookies.CookieError:
            return None
        morsel = jar.get("session")
        return morsel.value if morsel else None

    def _user(self) -> str | None:
        return self.store.user_for(self._token())

    def _form(self) -> dict[str, str]:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        return {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}

    def _send_html(self, body: str, status: int = 200, cookie: str | None = None) -> None:
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(payload)

    def _redirect(self, location: str, cookie: str | None = None) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def _json(self, payload: dict, status: int = 200) -> None:
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    # -------------------------------------------------------------------- GET
    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        error = (query.get("error") or [None])[0]
        user = self._user()

        if path == "/health":
            return self._json({"ok": True})
        if path == "/":
            return self._send_html(render_index(self.store, user, error))
        if path == "/login":
            return self._send_html(render_login(user, error))
        if path == "/signup":
            return self._send_html(render_signup(user, error))

        match = re.fullmatch(r"/posts/(\d+)", path)
        if match:
            post = self.store.get_post(int(match.group(1)))
            if not post:
                return self._send_html(
                    layout("Not found", '<p data-testid="not-found">No such post.</p>', user),
                    status=404,
                )
            return self._send_html(render_post(self.store, post, user, error))

        self._send_html(
            layout("Not found", '<p data-testid="not-found">Not found.</p>', user),
            status=404,
        )

    # ------------------------------------------------------------------- POST
    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path.rstrip("/") or "/"
        form = self._form()
        user = self._user()

        if path == "/signup":
            username = (form.get("username") or "").strip()
            password = form.get("password") or ""
            if not USERNAME_RE.fullmatch(username):
                return self._redirect("/signup?error=Username+must+be+3-20+characters")
            if len(password) < MIN_PASSWORD:
                return self._redirect("/signup?error=Password+must+be+at+least+6+characters")
            problem = self.store.create_user(username, password)
            if problem:
                return self._redirect(f"/signup?error={problem.replace(' ', '+')}")
            token = self.store.new_session(username)
            return self._redirect("/", cookie=f"session={token}; Path=/; HttpOnly")

        if path == "/login":
            username = (form.get("username") or "").strip()
            password = form.get("password") or ""
            if not self.store.check_login(username, password):
                return self._redirect("/login?error=Invalid+username+or+password")
            token = self.store.new_session(username)
            return self._redirect("/", cookie=f"session={token}; Path=/; HttpOnly")

        if path == "/logout":
            self.store.drop_session(self._token())
            return self._redirect("/", cookie="session=; Path=/; Max-Age=0")

        if path == "/posts":
            if not user:
                return self._redirect("/login?error=Log+in+to+post")
            title = (form.get("title") or "").strip()
            body = (form.get("body") or "").strip()
            if not title or not body:
                return self._redirect("/?error=Title+and+body+are+required")
            self.store.add_post(user, title, body)
            return self._redirect("/")

        match = re.fullmatch(r"/posts/(\d+)/replies", path)
        if match:
            post_id = int(match.group(1))
            if not self.store.get_post(post_id):
                return self._redirect("/?error=No+such+post")
            if not user:
                return self._redirect("/login?error=Log+in+to+reply")
            body = (form.get("body") or "").strip()
            if not body:
                return self._redirect(f"/posts/{post_id}?error=Reply+cannot+be+empty")
            self.store.add_reply(post_id, user, body)
            return self._redirect(f"/posts/{post_id}")

        self._redirect("/")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=3000)
    args = ap.parse_args()

    Handler.store = Store()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"reference forum on http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
