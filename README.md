# Replica Bench

A benchmark for cloning web applications, graded on whether the clone **works**
— not on whether it looks right.

An agent is put in a container with a running web app on `localhost:3000` and
told to reproduce it. It never sees the source. A behavioural spec then drives
both the original and the clone through a real browser and checks what actually
happens: can you sign up, is a bad password refused, does the session survive a
reload, does a card land in the column you moved it to. The fraction of those
checks the clone passes is the score.

## Why

Visual cloning is already measured — [Cloning Bench](https://github.com/vibrantlabsai/cloning-bench)
scores pixel similarity, and its own launch result is the problem: the winning
model reached 0.91 SSIM while, in the authors' words, lacking interactive
functionality. A benchmark whose winner builds something that looks right but
does not work is measuring the wrong axis. Nobody was grading functional
fidelity; that is what this is.

Our own fixture makes the gap concrete. `fixtures/naive-clone` is what a good
visual cloner produces — same markup, same CSS, happy path intact, nothing
underneath:

| | Visual (mean SSIM) | Functional (spec pass rate) |
| --- | --- | --- |
| Oracle (the reference itself) | 1.00 | 1.00 |
| Naive visual clone | **1.00** | **0.60** |
| No-op agent | 0.00 | 0.00 |

A pixel-perfect score and eight of twenty behaviours broken: no duplicate
username check, no password rules, no rejection of bad credentials, no input
validation, wrong ordering, and a reply form shown to logged-out visitors.

For calibration on how little SSIM discriminates here: the reference's own
login and signup pages — visibly different, different heading, different button
— score **0.998** against each other.

## Tasks

Three purpose-built apps, authored rather than scraped, so they are
redistributable and deterministic:

| Task | What it exercises | Checks |
| --- | --- | --- |
| `replica-bench/todo` | CRUD, filtering, counting, per-session state | 17 |
| `replica-bench/forum` | accounts, sessions, validation, authorisation, persistence | 20 |
| `replica-bench/kanban` | client-rendered UI over a JSON API, moves, boundaries | 17 |

The kanban board is the interesting one for cloning: the page served on the
first request is a shell, and everything the user sees is built at runtime, so
there is nothing to copy from the HTML.

## How it is graded

One spec, two targets. It runs against a freshly started reference *and* the
clone in the same container. Against the reference it must score 1.0 — that is
the spec's own sanity check, and it is reported as `reference_pass_rate`, so a
broken task image is visible instead of being blamed on the agent.

Rewards, written to `/logs/verifier/reward.json`:

| Metric | Meaning |
| --- | --- |
| `reward` | the functional pass rate — the headline number |
| `functional_passed` / `functional_total` | checks passed |
| `visual_mean_ssim` | secondary: SSIM against the reference at each UI checkpoint |
| `reference_pass_rate` | health check; anything below 1.0 means discard the run |

Screenshots are taken before the functional checks run, on a clean server, so
the visual comparison is not polluted by the random accounts and posts the
checks create.

### Source hiding

The reference implementation and the spec live in root-only directories; the
agent runs as an unprivileged user. Neither Harbor's Docker environment nor
Fystash runs the image entrypoint — both replace the container command with
`sleep infinity` — so the app is brought up from shell hooks (`BASH_ENV` for
`bash -c`, `/etc/profile.d` for `bash -lc`) that call a single `sudo` rule
permitting exactly one command and no arguments. The agent can start the
reference app; it cannot read it.

The oracle does not use that back door either. It copies from `/solution`,
which Harbor uploads only for oracle runs, so it runs as the same unprivileged
user a real agent does.

## Running it

```bash
python3 scripts/render_tasks.py                       # assemble dist/tasks
harbor run -p dist/tasks -a oracle -e docker          # the reference environment
harbor run -p dist/tasks -a oracle -e fystash         # or anywhere else
```

Each task is a single container with no compose file, so it runs on every
Harbor environment. Task images are published and world-readable at
`us-east1-docker.pkg.dev/fystash/replica-bench/{forum,todo,kanban}:0.1.0`.

`scripts/smoke.sh` exercises an image the way Harbor does without Harbor,
including checking that the agent genuinely cannot read the answer.

## Layout

```
apps/<app>/app.py         reference implementations
spec/<app>.py             behavioural spec for that app
spec/runner.py            spec harness — runs checks, captures checkpoints
spec/verify.py            grader — starts both targets, scores, writes the reward
spec/ssim.py              the visual metric
image/                    Dockerfile and the shared task scripts
tasks/<app>/              per-task instruction and task.toml
scripts/render_tasks.py   assembles self-contained Harbor task directories
fixtures/naive-clone/     a clone that looks right and does not work
```

Shared files live in one place and are copied into each task directory at
render time, because a Harbor task has to be a single directory whose Docker
build context is its own `environment/`.

## Adding an app

1. Write `apps/<name>/app.py`.
2. Write `spec/<name>.py` exporting `CHECKS` and `CHECKPOINTS`.
3. Write `tasks/<name>/instruction.md` and `task.toml`.
4. Add the name to `APPS` in `scripts/render_tasks.py`.
5. Prove the spec scores 1.0 against the reference before shipping it.

## Scope

This repository is the dataset and the verifier. It deliberately ships no
agents.
