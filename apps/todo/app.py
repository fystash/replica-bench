#!/usr/bin/env python3
"""Reference todo app for Replica Bench — the easy rung.

No accounts: each browser gets its own list through a session cookie, so the
graded behaviours are CRUD, filtering and counting rather than auth. That also
means every check starts from an empty list, whatever order the checks run in.

The agent never reads this file. It sees the rendered pages and has to rebuild
an app that satisfies the same behavioural spec.
"""

from __future__ import annotations

import argparse
import html
import http.cookies
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

MAX_TITLE = 100


class Store:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.lists: dict[str, list[dict]] = {}
        self._next_id = 1

    def items(self, session: str) -> list[dict]:
        with self._lock:
            return list(self.lists.get(session, []))

    def add(self, session: str, title: str) -> None:
        with self._lock:
            item_id = self._next_id
            self._next_id += 1
            # Append: the list reads oldest first.
            self.lists.setdefault(session, []).append(
                {"id": item_id, "title": title, "done": False}
            )

    def toggle(self, session: str, item_id: int) -> None:
        with self._lock:
            for item in self.lists.get(session, []):
                if item["id"] == item_id:
                    item["done"] = not item["done"]
                    return

    def delete(self, session: str, item_id: int) -> None:
        with self._lock:
            kept = [i for i in self.lists.get(session, []) if i["id"] != item_id]
            self.lists[session] = kept

    def clear_completed(self, session: str) -> None:
        with self._lock:
            kept = [i for i in self.lists.get(session, []) if not i["done"]]
            self.lists[session] = kept


def e(text: str) -> str:
    return html.escape(str(text), quote=True)


def render(items: list[dict], active_filter: str, error: str | None) -> str:
    if active_filter == "active":
        shown = [i for i in items if not i["done"]]
    elif active_filter == "completed":
        shown = [i for i in items if i["done"]]
    else:
        shown = items

    remaining = sum(1 for i in items if not i["done"])
    rows = "".join(
        f'<li class="row" data-testid="todo-item">'
        f'<form method="POST" action="/todos/{i["id"]}/toggle">'
        f'<button class="ghost" data-testid="todo-toggle" type="submit">'
        f'{"☑" if i["done"] else "☐"}</button></form>'
        f'<span class="title{" done" if i["done"] else ""}" data-testid="todo-title">'
        f'{e(i["title"])}</span>'
        f'<span class="muted" data-testid="todo-status">{"done" if i["done"] else "active"}</span>'
        f'<form method="POST" action="/todos/{i["id"]}/delete">'
        f'<button class="ghost" data-testid="todo-delete" type="submit">✕</button></form>'
        f"</li>"
        for i in shown
    )
    listing = rows or '<li class="muted" data-testid="empty-state">Nothing here.</li>'
    err = f'<p data-testid="error-message" class="error">{e(error)}</p>' if error else ""

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Todo</title>
<style>
 body {{ font-family: -apple-system, system-ui, sans-serif; margin:0; background:#f6f7f9; color:#16181d; }}
 header {{ background:#fff; border-bottom:1px solid #e3e6ea; padding:14px 24px; }}
 h1 {{ font-size:20px; margin:0; }}
 main {{ max-width:560px; margin:24px auto; padding:0 16px; }}
 .card {{ background:#fff; border:1px solid #e3e6ea; border-radius:8px; padding:16px; margin-bottom:12px; }}
 .error {{ background:#fdeced; border:1px solid #f5c2c7; color:#a3232c; padding:10px 12px; border-radius:6px; }}
 form.add {{ display:flex; gap:8px; }}
 input {{ flex:1; padding:8px; border:1px solid #ccd1d7; border-radius:6px; font:inherit; }}
 button {{ background:#2d6cdf; color:#fff; border:0; border-radius:6px; padding:8px 14px; font:inherit; cursor:pointer; }}
 button.ghost {{ background:none; color:#6b7280; padding:2px 6px; }}
 ul {{ list-style:none; margin:0; padding:0; }}
 li.row {{ display:flex; align-items:center; gap:8px; padding:8px 0; border-bottom:1px solid #f0f2f4; }}
 li.row form {{ margin:0; }}
 .title {{ flex:1; }}
 .title.done {{ text-decoration:line-through; color:#9aa1ab; }}
 .muted {{ color:#6b7280; font-size:13px; }}
 nav {{ display:flex; gap:12px; align-items:center; }}
 nav a {{ color:#2d6cdf; text-decoration:none; }}
</style></head><body>
<header><h1>Todo</h1></header>
<main>
 {err}
 <div class="card"><form class="add" method="POST" action="/todos">
  <input data-testid="new-todo-input" name="title" placeholder="What needs doing?">
  <button data-testid="new-todo-submit" type="submit">Add</button>
 </form></div>
 <div class="card"><ul data-testid="todo-list">{listing}</ul></div>
 <div class="card">
  <nav>
   <a data-testid="filter-all" href="/?filter=all">All</a>
   <a data-testid="filter-active" href="/?filter=active">Active</a>
   <a data-testid="filter-completed" href="/?filter=completed">Completed</a>
   <span class="muted" data-testid="remaining-count">{remaining}</span>
   <form method="POST" action="/todos/clear-completed" style="margin-left:auto">
    <button data-testid="clear-completed" type="submit">Clear completed</button>
   </form>
  </nav>
 </div>
</main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    store: Store

    def log_message(self, *args) -> None:  # noqa: ANN002
        pass

    def _session(self) -> tuple[str, bool]:
        raw = self.headers.get("Cookie")
        if raw:
            jar = http.cookies.SimpleCookie()
            try:
                jar.load(raw)
            except http.cookies.CookieError:
                jar = http.cookies.SimpleCookie()
            morsel = jar.get("list")
            if morsel and morsel.value:
                return morsel.value, False
        return secrets.token_hex(12), True

    def _form(self) -> dict[str, str]:
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode("utf-8", "replace") if n else ""
        return {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}

    def _cookie(self, session: str, fresh: bool) -> str | None:
        return f"list={session}; Path=/" if fresh else None

    def _html(self, body: str, cookie: str | None) -> None:
        payload = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(payload)

    def _redirect(self, to: str, cookie: str | None) -> None:
        self.send_response(303)
        self.send_header("Location", to)
        self.send_header("Content-Length", "0")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        session, fresh = self._session()

        if path == "/health":
            payload = json.dumps({"ok": True}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if path != "/":
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        active_filter = (query.get("filter") or ["all"])[0]
        if active_filter not in ("all", "active", "completed"):
            active_filter = "all"
        error = (query.get("error") or [None])[0]
        self._html(
            render(self.store.items(session), active_filter, error),
            self._cookie(session, fresh),
        )

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path.rstrip("/") or "/"
        form = self._form()
        session, fresh = self._session()
        cookie = self._cookie(session, fresh)

        if path == "/todos":
            title = (form.get("title") or "").strip()
            if not title:
                return self._redirect("/?error=Enter+something+to+do", cookie)
            if len(title) > MAX_TITLE:
                return self._redirect("/?error=That+is+too+long", cookie)
            self.store.add(session, title)
            return self._redirect("/", cookie)

        if path == "/todos/clear-completed":
            self.store.clear_completed(session)
            return self._redirect("/", cookie)

        parts = path.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "todos" and parts[1].isdigit():
            item_id = int(parts[1])
            if parts[2] == "toggle":
                self.store.toggle(session, item_id)
            elif parts[2] == "delete":
                self.store.delete(session, item_id)
            return self._redirect("/", cookie)

        self._redirect("/", cookie)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=3000)
    args = ap.parse_args()

    Handler.store = Store()
    print(f"reference todo on http://{args.host}:{args.port}", flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
