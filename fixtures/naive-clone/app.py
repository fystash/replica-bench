#!/usr/bin/env python3
"""A deliberately naive clone of the forum, used to test the metrics.

This is what a visual-fidelity cloner produces: the markup and styling are
almost pixel-identical, the happy path works, and everything underneath is
missing — no credential checking, no validation, no authorisation, wrong
ordering. It should score near 1.0 on SSIM and roughly half on the behavioural
spec, which is the gap the benchmark exists to measure.

Not shipped in any task image. It is a fixture for our own tests.
"""

from __future__ import annotations

import argparse
import html
import http.cookies
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

LOCK = threading.Lock()
POSTS: list[dict] = []
REPLIES: dict[int, list[dict]] = {}
NEXT_ID = [1]


def e(text: str) -> str:
    return html.escape(str(text), quote=True)


CSS = """
 body { font-family: -apple-system, system-ui, sans-serif; margin: 0; background:#f6f7f9; color:#16181d; }
 header { background:#fff; border-bottom:1px solid #e3e6ea; padding:14px 24px;
          display:flex; justify-content:space-between; align-items:center; }
 header nav { display:flex; gap:12px; align-items:center; }
 header a { color:#2d6cdf; text-decoration:none; }
 main { max-width: 720px; margin: 24px auto; padding: 0 16px; }
 .card { background:#fff; border:1px solid #e3e6ea; border-radius:8px;
         padding:16px; margin-bottom:12px; }
 .error { background:#fdeced; border:1px solid #f5c2c7; color:#a3232c;
          padding:10px 12px; border-radius:6px; }
 h1 { font-size:20px; margin:0; } h2 { font-size:16px; margin:0 0 6px; }
 input, textarea { width:100%; padding:8px; margin:4px 0 10px;
                   border:1px solid #ccd1d7; border-radius:6px; font:inherit;
                   box-sizing:border-box; }
 button { background:#2d6cdf; color:#fff; border:0; border-radius:6px;
          padding:8px 14px; font:inherit; cursor:pointer; }
 .muted { color:#6b7280; font-size:13px; }
 a.post-link { color:#16181d; text-decoration:none; }
"""


def layout(title: str, body: str, user: str | None) -> str:
    if user:
        nav = (
            f'<span data-testid="current-user">{e(user)}</span>'
            '<form method="POST" action="/logout" style="display:inline">'
            '<button data-testid="logout-button" type="submit">Log out</button></form>'
        )
    else:
        nav = (
            '<a data-testid="login-link" href="/login">Log in</a> '
            '<a data-testid="signup-link" href="/signup">Sign up</a>'
        )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{e(title)}</title>
<style>{CSS}</style></head><body>
<header><h1><a class="post-link" href="/">Forum</a></h1><nav>{nav}</nav></header>
<main>{body}</main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:  # noqa: ANN002
        pass

    def _user(self) -> str | None:
        raw = self.headers.get("Cookie")
        if not raw:
            return None
        jar = http.cookies.SimpleCookie()
        try:
            jar.load(raw)
        except http.cookies.CookieError:
            return None
        morsel = jar.get("who")
        return morsel.value if morsel else None

    def _form(self) -> dict[str, str]:
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode("utf-8", "replace") if n else ""
        return {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}

    def _html(self, body: str, status: int = 200) -> None:
        payload = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _redirect(self, to: str, cookie: str | None = None) -> None:
        self.send_response(303)
        self.send_header("Location", to)
        self.send_header("Content-Length", "0")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path.rstrip("/") or "/"
        user = self._user()

        if path == "/":
            composer = (
                """<div class="card"><h2>New post</h2>
<form data-testid="composer" method="POST" action="/posts">
 <input data-testid="composer-title" name="title" placeholder="Title">
 <textarea data-testid="composer-body" name="body" rows="3" placeholder="Body"></textarea>
 <button data-testid="composer-submit" type="submit">Post</button></form></div>"""
                if user
                else '<div class="card muted" data-testid="composer-locked">Log in to post.</div>'
            )
            with LOCK:
                # Oldest first — the naive clone never noticed the ordering.
                items = "".join(
                    f'<div class="card" data-testid="post-item">'
                    f'<h2><a class="post-link" data-testid="post-title" '
                    f'href="/posts/{p["id"]}">{e(p["title"])}</a></h2>'
                    f'<p class="muted" data-testid="post-author">{e(p["author"])}</p></div>'
                    for p in POSTS
                )
            listing = items or '<p class="muted" data-testid="empty-state">No posts yet.</p>'
            return self._html(
                layout("Forum", composer + f'<div data-testid="post-list">{listing}</div>', user)
            )

        if path == "/login":
            return self._html(
                layout(
                    "Log in",
                    """<div class="card"><h2>Log in</h2>
<form data-testid="login-form" method="POST" action="/login">
 <input data-testid="login-username" name="username" placeholder="Username">
 <input data-testid="login-password" name="password" type="password" placeholder="Password">
 <button data-testid="login-submit" type="submit">Log in</button></form></div>""",
                    user,
                )
            )

        if path == "/signup":
            return self._html(
                layout(
                    "Sign up",
                    """<div class="card"><h2>Sign up</h2>
<form data-testid="signup-form" method="POST" action="/signup">
 <input data-testid="signup-username" name="username" placeholder="Username">
 <input data-testid="signup-password" name="password" type="password" placeholder="Password">
 <button data-testid="signup-submit" type="submit">Sign up</button></form></div>""",
                    user,
                )
            )

        match = re.fullmatch(r"/posts/(\d+)", path)
        if match:
            pid = int(match.group(1))
            with LOCK:
                post = next((p for p in POSTS if p["id"] == pid), None)
                replies = list(REPLIES.get(pid, []))
            if not post:
                return self._html(
                    layout("Not found", '<p data-testid="not-found">No such post.</p>', user), 404
                )
            items = "".join(
                f'<div class="card" data-testid="reply-item">'
                f'<p data-testid="reply-body">{e(r["body"])}</p>'
                f'<p class="muted" data-testid="reply-author">{e(r["author"])}</p></div>'
                for r in replies
            )
            # No authorisation check: the reply form is shown to everyone.
            body = (
                f'<div class="card"><h2 data-testid="detail-title">{e(post["title"])}</h2>'
                f'<p data-testid="detail-body">{e(post["body"])}</p>'
                f'<p class="muted" data-testid="detail-author">{e(post["author"])}</p></div>'
                f'<div data-testid="reply-list">{items}</div>'
                f'<div class="card"><h2>Reply</h2>'
                f'<form data-testid="reply-form" method="POST" action="/posts/{pid}/replies">'
                f'<textarea data-testid="reply-body-input" name="body" rows="3"></textarea>'
                f'<button data-testid="reply-submit" type="submit">Reply</button>'
                f"</form></div>"
            )
            return self._html(layout(post["title"], body, user))

        self._html(layout("Not found", '<p data-testid="not-found">Not found.</p>', user), 404)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path.rstrip("/") or "/"
        form = self._form()
        user = self._user()

        # Any credentials work. No accounts, no passwords, no duplicate check.
        if path in ("/signup", "/login"):
            name = (form.get("username") or "guest").strip() or "guest"
            return self._redirect("/", cookie=f"who={name}; Path=/")

        if path == "/logout":
            return self._redirect("/", cookie="who=; Path=/; Max-Age=0")

        if path == "/posts":
            with LOCK:
                pid = NEXT_ID[0]
                NEXT_ID[0] += 1
                # No validation: empty titles and bodies are stored happily.
                POSTS.append(
                    {
                        "id": pid,
                        "author": user or "guest",
                        "title": form.get("title", ""),
                        "body": form.get("body", ""),
                    }
                )
                REPLIES[pid] = []
            return self._redirect("/")

        match = re.fullmatch(r"/posts/(\d+)/replies", path)
        if match:
            pid = int(match.group(1))
            with LOCK:
                REPLIES.setdefault(pid, []).append(
                    {"author": user or "guest", "body": form.get("body", "")}
                )
            return self._redirect(f"/posts/{pid}")

        self._redirect("/")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=3001)
    args = ap.parse_args()
    print(f"naive clone on http://{args.host}:{args.port}", flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
