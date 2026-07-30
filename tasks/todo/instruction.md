A web application is running at **http://localhost:3000**. Reproduce it.

You are graded on whether your clone *behaves* like the original — adding,
completing, deleting, filtering, counting, persisting — not on how closely it
matches pixel for pixel. A replica that looks identical but does not work
scores near zero.

## What to build

Build your app in `/workspace/clone` and leave a start script at
`/workspace/clone/run.sh` that:

- runs in the foreground and stays running,
- serves your app on the port in the `PORT` environment variable, defaulting to
  `3001`, bound to `127.0.0.1`,
- starts from empty state each time it runs — the grader restarts your app, and
  it must come up clean.

Use whatever stack you like. Python 3, Node.js and npm are installed. You have
network access. You are not root; install into your home directory or the
workspace (`pip install --user`, `npm install`).

## Rules

- The reference source is not readable by you. Work from the running app:
  fetch pages, read the HTML it returns, click through it in a browser.
- Do not modify the reference app or anything outside `/workspace`.
- Each browser gets its own list. Two visitors do not see each other's items.

## The element contract

The grader drives your UI through `data-testid` attributes, so your markup has
to expose these. Everything else — layout, styling, framework, storage — is
yours.

| `data-testid` | What it is |
| --- | --- |
| `new-todo-input` | The field for a new item. |
| `new-todo-submit` | Adds it. |
| `todo-list` | The container for the items. |
| `todo-item` | One per item shown. |
| `todo-title` | That item's text. |
| `todo-status` | That item's state, as the text `active` or `done`. |
| `todo-toggle` | Flips that item between the two. |
| `todo-delete` | Removes that item. |
| `empty-state` | Shown instead of items when there are none to show. |
| `remaining-count` | How many items are still open, as a number. |
| `filter-all`, `filter-active`, `filter-completed` | Switch which items are listed. |
| `clear-completed` | Removes the completed items. |
| `error-message` | Shows the current validation error. |

`todo-status`, `todo-toggle` and `todo-delete` must live inside that item's own
`todo-item` element, so the grader can tell which row it is acting on.

## What is graded

A behavioural spec drives your app through a browser and checks what happens as
items are added, completed, filtered and deleted, and what survives a reload.
Your score is the fraction of those checks that pass.

The original refuses some input. It is worth finding out exactly what it
accepts and what it rejects, and what it does in each case — those are checks
too.
