#!/usr/bin/env python3
"""Reference kanban board for Replica Bench — the hard rung.

Unlike the forum and todo apps this one is client-rendered: the page is a shell
that talks to a JSON API and mutates the DOM without navigating. Cloning it
means reproducing behaviour that only exists at runtime, which is exactly the
part a screenshot-driven cloner cannot see.

Each browser gets its own board through a session cookie, so checks are
independent.
"""

from __future__ import annotations

import argparse
import http.cookies
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

COLUMNS = ["todo", "doing", "done"]
MAX_TITLE = 80


class Store:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.boards: dict[str, list[dict]] = {}
        self._next_id = 1

    def board(self, session: str) -> list[dict]:
        with self._lock:
            return [dict(card) for card in self.boards.get(session, [])]

    def add(self, session: str, column: str, title: str) -> dict:
        with self._lock:
            card = {"id": self._next_id, "title": title, "column": column}
            self._next_id += 1
            self.boards.setdefault(session, []).append(card)
            return dict(card)

    def move(self, session: str, card_id: int, direction: str) -> bool:
        step = 1 if direction == "right" else -1
        with self._lock:
            for card in self.boards.get(session, []):
                if card["id"] != card_id:
                    continue
                index = COLUMNS.index(card["column"]) + step
                if not 0 <= index < len(COLUMNS):
                    return False
                card["column"] = COLUMNS[index]
                return True
        return False

    def delete(self, session: str, card_id: int) -> bool:
        with self._lock:
            cards = self.boards.get(session, [])
            kept = [c for c in cards if c["id"] != card_id]
            self.boards[session] = kept
            return len(kept) != len(cards)


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Board</title>
<style>
 body { font-family: -apple-system, system-ui, sans-serif; margin:0; background:#f6f7f9; color:#16181d; }
 header { background:#fff; border-bottom:1px solid #e3e6ea; padding:14px 24px; }
 h1 { font-size:20px; margin:0; }
 main { max-width:1000px; margin:24px auto; padding:0 16px; }
 .board { display:grid; grid-template-columns:repeat(3,1fr); gap:16px; align-items:start; }
 .col { background:#eef0f3; border-radius:8px; padding:12px; }
 .col h2 { font-size:14px; margin:0 0 10px; display:flex; justify-content:space-between;
           text-transform:uppercase; letter-spacing:.04em; color:#4b5563; }
 .card { background:#fff; border:1px solid #e3e6ea; border-radius:6px; padding:10px;
         margin-bottom:8px; }
 .card .title { display:block; margin-bottom:8px; }
 .card .actions { display:flex; gap:6px; }
 .card button { background:none; border:1px solid #d3d8de; border-radius:4px;
                padding:2px 8px; cursor:pointer; color:#4b5563; font:inherit; font-size:13px; }
 .card button[disabled] { opacity:.35; cursor:not-allowed; }
 form.add { display:flex; gap:6px; margin-top:10px; }
 form.add input { flex:1; min-width:0; padding:6px; border:1px solid #ccd1d7;
                  border-radius:6px; font:inherit; }
 form.add button { background:#2d6cdf; color:#fff; border:0; border-radius:6px;
                   padding:6px 10px; font:inherit; cursor:pointer; }
 .empty { color:#8b939e; font-size:13px; padding:6px 0; }
 .error { background:#fdeced; border:1px solid #f5c2c7; color:#a3232c;
          padding:10px 12px; border-radius:6px; margin-bottom:12px; }
</style></head>
<body>
<header><h1>Board</h1></header>
<main>
 <div id="error-slot"></div>
 <div class="board" id="board"></div>
</main>
<script>
const COLUMNS = ["todo", "doing", "done"];
const LABEL = { todo: "To do", doing: "Doing", done: "Done" };

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => (
    { "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }[c]));
}

function showError(message) {
  const slot = document.getElementById("error-slot");
  slot.innerHTML = message
    ? `<p class="error" data-testid="error-message">${esc(message)}</p>` : "";
}

async function load() {
  const res = await fetch("/api/board");
  render((await res.json()).cards);
}

function render(cards) {
  const board = document.getElementById("board");
  board.innerHTML = COLUMNS.map(col => {
    const mine = cards.filter(c => c.column === col);
    const items = mine.map(c => {
      const first = COLUMNS.indexOf(col) === 0;
      const last = COLUMNS.indexOf(col) === COLUMNS.length - 1;
      return `<div class="card" data-testid="card">
        <span class="title" data-testid="card-title">${esc(c.title)}</span>
        <span class="actions">
          <button data-testid="card-move-left" data-id="${c.id}" ${first ? "disabled" : ""}>&larr;</button>
          <button data-testid="card-move-right" data-id="${c.id}" ${last ? "disabled" : ""}>&rarr;</button>
          <button data-testid="card-delete" data-id="${c.id}">&times;</button>
        </span></div>`;
    }).join("");
    const body = items || `<p class="empty" data-testid="empty-column">Nothing here.</p>`;
    return `<section class="col" data-testid="column-${col}">
      <h2>${LABEL[col]} <span data-testid="count-${col}">${mine.length}</span></h2>
      ${body}
      <form class="add" data-testid="add-form-${col}" data-column="${col}">
        <input data-testid="new-card-${col}" placeholder="Add a card">
        <button data-testid="add-card-${col}" type="submit">Add</button>
      </form></section>`;
  }).join("");
}

async function post(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) { showError(data.error || "Something went wrong"); return null; }
  showError("");
  return data;
}

document.addEventListener("submit", async (event) => {
  const form = event.target.closest("form.add");
  if (!form) return;
  event.preventDefault();
  const column = form.dataset.column;
  const input = form.querySelector("input");
  const result = await post("/api/cards", { column, title: input.value });
  if (result) input.value = "";
  await load();
});

document.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-id]");
  if (!button || button.disabled) return;
  const id = button.dataset.id;
  const kind = button.dataset.testid;
  if (kind === "card-delete") await post(`/api/cards/${id}/delete`);
  else if (kind === "card-move-left") await post(`/api/cards/${id}/move`, { direction: "left" });
  else if (kind === "card-move-right") await post(`/api/cards/${id}/move`, { direction: "right" });
  else return;
  await load();
});

load();
</script>
</body></html>"""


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
            morsel = jar.get("board")
            if morsel and morsel.value:
                return morsel.value, False
        return secrets.token_hex(12), True

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8", "replace"))
        except (ValueError, TypeError):
            return {}

    def _send(self, payload: bytes, content_type: str, status: int, cookie: str | None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(payload)

    def _json(self, data: dict, status: int = 200, cookie: str | None = None) -> None:
        self._send(json.dumps(data).encode(), "application/json", status, cookie)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path.rstrip("/") or "/"
        session, fresh = self._session()
        cookie = f"board={session}; Path=/" if fresh else None

        if path == "/health":
            return self._json({"ok": True}, cookie=cookie)
        if path == "/":
            return self._send(PAGE.encode(), "text/html; charset=utf-8", 200, cookie)
        if path == "/api/board":
            return self._json({"cards": self.store.board(session)}, cookie=cookie)
        self._json({"error": "not found"}, status=404, cookie=cookie)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path.rstrip("/") or "/"
        session, fresh = self._session()
        cookie = f"board={session}; Path=/" if fresh else None
        body = self._body()

        if path == "/api/cards":
            title = str(body.get("title") or "").strip()
            column = str(body.get("column") or "todo")
            if not title:
                return self._json({"error": "A card needs a title"}, 400, cookie)
            if len(title) > MAX_TITLE:
                return self._json({"error": "That title is too long"}, 400, cookie)
            if column not in COLUMNS:
                return self._json({"error": "No such column"}, 400, cookie)
            return self._json(self.store.add(session, column, title), 201, cookie)

        parts = path.strip("/").split("/")
        if len(parts) == 4 and parts[:2] == ["api", "cards"] and parts[2].isdigit():
            card_id = int(parts[2])
            if parts[3] == "move":
                direction = str(body.get("direction") or "")
                if direction not in ("left", "right"):
                    return self._json({"error": "Move left or right"}, 400, cookie)
                if not self.store.move(session, card_id, direction):
                    return self._json({"error": "That card cannot move there"}, 400, cookie)
                return self._json({"ok": True}, 200, cookie)
            if parts[3] == "delete":
                if not self.store.delete(session, card_id):
                    return self._json({"error": "No such card"}, 404, cookie)
                return self._json({"ok": True}, 200, cookie)

        self._json({"error": "not found"}, 404, cookie)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=3000)
    args = ap.parse_args()

    Handler.store = Store()
    print(f"reference kanban on http://{args.host}:{args.port}", flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
