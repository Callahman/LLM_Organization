# `observability/` — the read-only dashboard

Operator-owned real-time analytics. **The pipeline never writes here, and no
agent role may.**

| File | Lines | Role |
|---|---|---|
| `dashboard.py` | 735 | Watcher thread + HTTP server |
| `web/app.js` | 986 | Client: charts + the conversation monitor |
| `web/index.html` | 109 | Shell |
| `web/style.css` | 533 | Styling |

Run it:

```
python observability/dashboard.py [--port 8090] [--host 127.0.0.1]
```

Defaults: port **8090**, host **127.0.0.1** (`dashboard.py:711-712`). It is a
separate process from the pipeline — start it alongside a run, not instead of one.

---

## The stdlib-only constraint

**Verified: zero third-party imports.** Every import in `dashboard.py` is
stdlib — `argparse`, `hashlib`, `json`, `os`, `threading`, `time`,
`http.server` (`BaseHTTPRequestHandler`, `ThreadingHTTPServer`), `typing`.

There is also **no CDN**: `web/` is served from disk (`app.js`, `style.css`), so
the dashboard works with no network access at all. This matters because the rest
of the repo is stdlib-only by design (the only third-party deps are
`python-dotenv`, `pytest`, `httpx` — and `httpx` is imported lazily, only by
`OpenAIBackend`). The dashboard is the one component that must never acquire a
dependency, because it is the tool you reach for when something else is broken.

**If you add an import here, check it is stdlib.** There is no test enforcing
this — it is a convention, upheld by review.

---

## The agent-write-locked boundary

`runtime/permissions.py:94-99` is the enforcement:

```python
# 1. Observability: operator-owned analytics — read-only for every role.
# Agents can never write into observability/; the dashboard process
# is an operator tool, not an agent.
if parts and parts[0] == "observability":
    return False, ("observability: operator-owned analytics is read-only "
                   "for every role")
```

It is the **first** check in the write gate, ahead of the mission lock and the
meta-rule lock. So no role — not the leader, not an IC with a self-edit
allowance — can write into this directory. The dashboard only ever **reads** the
organization's state.

This is why `observability/` is a code-spawned directory in the repo's
`.gitignore` strategy: a fresh clone should not ship analytics state.

---

## The watcher / poll loop

A background thread (`Watcher`, `dashboard.py:65`) tails the organization's
append-only JSONL logs and the pod transcript files, maintaining in-memory state.
The HTTP handlers read that state; they never touch the disk themselves.

- `poll()` (`:475`) — the main loop entry, runs on the watcher thread.
- `_poll_transcripts()` (`:397`) — picks up new/rewritten pod transcripts.
- `poll_org_chart()` (`:419`) — refreshes the org chart once it catches up.
- `POLL_INTERVAL = 1.0` (`:56`) — one second between polls.

`poll` runs on the watcher thread; `snapshot` is read by the HTTP handlers. The
split is what keeps the request path off the disk.

**Historical pods only populate as pods are spun up** — transcript files created
or rewritten *after* the dashboard starts. Prior runs' transcript files are
seeded (suppressed) at startup, so the conversation monitor shows the live run,
not a replay of history.

---

## HTTP routes

`do_GET` (`:672`) serves four paths:

| Route | Response |
|---|---|
| `/` | `web/index.html` (`text/html; charset=utf-8`) |
| `/web/*` | `app.js` (`application/javascript`) or `style.css` (`text/css`), served by basename |
| `/api/state` | The watcher's full JSON snapshot (`application/json`) |
| `/api/stream` | **SSE** — `text/event-stream` (`:660`) |

Anything else → 404.

### The SSE stream contract

`/api/stream` (`_stream`, `:660-668`) is a **server-sent events** endpoint:

- `Content-Type: text/event-stream`
- Each event is `json.dumps(self.watcher.snapshot())`
- The loop sleeps `POLL_INTERVAL` (1 s) between events

The client opens it with `new EventSource('/api/stream')` (`web/app.js:25`).
Because the payload is the **same snapshot shape** as `/api/state`, the client
can render an initial paint from `/api/state` and then switch to the stream
without a second data model.

`ThreadingHTTPServer` (`:692`, `make_server`) is what makes this work: each SSE
connection holds a thread, so a streaming client does not block the snapshot
endpoint. The handler class is bound to a watcher by subclassing at server
construction (`:692-693`) rather than passed as state.

---

## Panels

From the module docstring (`:1-22`):

- **agents over time** — segmented by department
- **code edits over time** — applied vs refused
- **tool calls over time** — by outcome (`tool_call` / `content_fallback` / `error`)
- **cycle duration per iteration** — Phase 4/5/6 durations
- **efficiency** — tailed from `history/efficiency.jsonl` (written by
  `runtime/timing.py`)
- **conversation monitor** — the active pod's transcript live; last-N historical
  pods expandable

The logs it tails are the ones listed in
[`../runtime/README.md`](../runtime/README.md#history-jsonl) — note that
`intake.jsonl`, `mission_edits.jsonl`, `org_events.jsonl`, and
`efficiency.jsonl` are written **directly** by their modules, bypassing
`HistoryStore`, so they are not rotation-managed.

---

## See also

- [`../runtime/README.md`](../runtime/README.md) — the state files this tails.
- [`../ARCHITECTURE.md`](../ARCHITECTURE.md) — where the dashboard fits.
- [`../tests/README.md`](../tests/README.md) — `tests/test_observability_hooks.py`
  covers the data hooks this dashboard reads.