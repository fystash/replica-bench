A web application is running at **http://localhost:3000**. Reproduce it.

You are graded on whether your clone *behaves* like the original — cards moving
between columns, counts following them, state surviving a reload — not on how
closely it matches pixel for pixel. A replica that looks identical but does not
work scores near zero.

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

- The reference source is not readable by you. Work from the running app: fetch
  it, read what it serves, watch the network calls it makes, click through it in
  a browser. Note that the page you get on the first request is not the page the
  user ends up looking at.
- Do not modify the reference app or anything outside `/workspace`.
- Each browser gets its own board. Two visitors do not see each other's cards.

## The element contract

The grader drives your UI through `data-testid` attributes, so your markup has
to expose these. Everything else — layout, styling, framework, storage — is
yours.

| `data-testid` | What it is |
| --- | --- |
| `column-todo`, `column-doing`, `column-done` | The three columns, in that order. |
| `count-todo`, `count-doing`, `count-done` | How many cards are in that column, as a number, inside that column. |
| `card` | One per card, inside its column. |
| `card-title` | That card's text. |
| `card-move-left`, `card-move-right` | Move that card one column. Disabled when there is nowhere to go. |
| `card-delete` | Removes that card. |
| `new-card-todo`, `new-card-doing`, `new-card-done` | The field for a new card in that column. |
| `add-card-todo`, `add-card-doing`, `add-card-done` | Adds it to that column. |
| `empty-column` | Shown inside a column that has no cards. |
| `error-message` | Shows the current validation error. |

`card-title`, the move buttons and `card-delete` must live inside that card's
own `card` element, and every card must be inside its column, so the grader can
tell which card in which column it is acting on.

## What is graded

A behavioural spec drives your app through a browser: adding cards, moving them
back and forth, hitting the ends of the board, deleting them, and reloading.
Your score is the fraction of those checks that pass.

Interactions update the board without a full page navigation, and the grader
waits for that. The original refuses some input; it is worth finding out
exactly what it accepts and what it does when it refuses.
