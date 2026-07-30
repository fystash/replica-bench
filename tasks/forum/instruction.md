A web application is running at **http://localhost:3000**. Reproduce it.

You are graded on whether your clone *behaves* like the original — accounts,
sessions, validation, persistence — not on how closely it matches pixel for
pixel. A replica that looks identical but does not work scores near zero.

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

## The element contract

The grader drives your UI through `data-testid` attributes, so your markup has
to expose these. Everything else — layout, styling, framework, storage — is
yours.

| Where | `data-testid` | What it is |
| --- | --- | --- |
| Every page | `current-user` | Shows the logged-in username. Absent when logged out. |
| Every page | `logout-button` | Ends the session. |
| Every page | `login-link`, `signup-link` | Links to `/login` and `/signup`. Absent when logged in. |
| Any page | `error-message` | Shows the current validation or auth error. |
| `/` | `post-list` | Container for the posts. |
| `/` | `post-item` | One per post. |
| `/` | `post-title` | The post's title, and a link to its page. |
| `/` | `composer` | The new-post form. Only for logged-in users. |
| `/` | `composer-title`, `composer-body`, `composer-submit` | Its fields and submit. |
| `/login` | `login-form`, `login-username`, `login-password`, `login-submit` | The login form. |
| `/signup` | `signup-form`, `signup-username`, `signup-password`, `signup-submit` | The signup form. |
| `/posts/<id>` | `detail-title`, `detail-body`, `detail-author` | The post. |
| `/posts/<id>` | `reply-list`, `reply-item` | The replies. |
| `/posts/<id>` | `reply-body`, `reply-author` | One reply's text and its author. |
| `/posts/<id>` | `reply-form`, `reply-body-input`, `reply-submit` | The reply form. Only for logged-in users. |

Routes `/`, `/login`, `/signup` and `/posts/<id>` must all be reachable
directly by URL.

## What is graded

A behavioural spec drives your app through a browser and checks what happens:
signing up, logging in, being rejected, posting, replying, logging out, and
what the app does for visitors who are not logged in. Your score is the
fraction of those checks that pass.

The original validates its inputs and refuses bad ones. It is worth finding out
exactly what it accepts and what it rejects, and what it does in each case —
those are checks too.
