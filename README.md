# Organization

A **company of LLM agents** that takes an initial prompt and, through a
bounded pipeline of intake → mission → org bootstrap → plan → staff →
execute → evaluate → decide, produces a coherent, **auditable** record of
work — with strict visibility/communication/pod invariants enforced by
construction.

The initial setup and deployment steps (on your machine) are in `SETUP.md`;
the open issues and their implementation plans are in `ADDRESSING_ISSUES.md`.

## The pipeline (Phases 1–8)

Phases **1–3 run once**; phases **4–8 iterate** for up to `MAX_ITERATIONS`
passes (default 2, `run_session.py:273`) — or until the Decide phase says the
deliverable is genuinely polished. The stop is **bounded** (the iteration cap)
**and goal-based** (the Leader can stop early on "complete").

1. **Intake** — the Leader asks clarifying questions until it is confident
   (or marks assumptions at the question budget).
2. **Mission** — the Leader drafts `MISSION.md`; the user
   approves (the only write path to the mission).
3. **Org bootstrap + resourcing** — department heads are proposed, the
   **governance** department reviews, directories/policies are created; the
   required `governance` department (`runtime/org.py:45`) is always present.
   It consolidates safety, morality, and HR resourcing into one supervisor
   that runs at the end of each iteration's work, listens to the pods, and
   interrupts on misbehavior.
4. **Plan** — the Leader decomposes the mission; department heads set
   policies, decompose into teams, and hire managers.
5. **Staff** — per-team managers decompose work into IC tasks and hire ICs.
6. **Execute** — leader → heads → managers → ICs; work propagates
   up in structured reports (the leader never reads code).
7. **Evaluate** — the Leader checks progress against the mission's success
   criteria.
8. **Decide** — a bounded **continue/complete** decision (the
   self-improving loop). The iteration cap is checked **here**, not in
   Execute.

## Process diagram

The full process — entry points → configuration → the LLM backend chain → the
8-phase pipeline → state files → observability. Cylinder nodes `[(…)]` are
on-disk state files; the backend-chain subgraph shows the **call flow**
(outermost wrapper → innermost raw backend).

```mermaid
flowchart TD
    subgraph ENTRY["Entry points"]
        RS["run_session.py<br/>(--interactive / --revisit / --dry-run)"]
        RO["reset_org.py<br/>(--yes)"]
        BAT["run_org.bat<br/>(one-shot live run)"]
    end

    ENV[(".env")]
    CFG["runtime/config.py<br/>load_config()"]
    MKB["runtime/llm_api.py<br/>make_backend()"]

    subgraph BACKEND["LLM backend chain<br/>assembled by session.build_backend + Session.__init__<br/>call flow: outermost → innermost"]
        CK["CheckpointBackend<br/>(work-item crash recovery)"]
        TM["TimingBackend<br/>(per-role / per-dept wall clock)"]
        MB["MemoryBackend<br/>(isolated per-role memory)"]
        RB["RoutingBackend<br/>(complexity routing + thinking budget)"]
        TB["TimeoutBackend<br/>(idle timeout + wall-clock backstop)"]
        RAW["raw backend<br/>OpenAIBackend (api) / StubBackend (stub)"]
    end

    subgraph PIPE["8-phase pipeline (runtime/session.py)<br/>Phases 1-3 run once; 4-8 iterate"]
        P1["Phase 1 · Intake<br/>clarifying Q&A"]
        P2["Phase 2 · Mission<br/>draft + user approval"]
        P3["Phase 3 · Org bootstrap<br/>+ resourcing"]
        P4["Phase 4 · Plan<br/>leader decomposition +<br/>dept policies / team caps"]
        P5["Phase 5 · Staff<br/>IC decomposition + hiring"]
        P6["Phase 6 · Execute<br/>top-down + upward reports"]
        P7["Phase 7 · Evaluate<br/>progress vs mission"]
        P8["Phase 8 · Decide<br/>continue / complete"]
    end

    MISSION[("MISSION.md")]
    ORGCHART[("state/org_chart.json")]
    CKPT[("state/checkpoint.json")]
    MEM[("state/role_memory/*.json")]
    DEPT[("departments/*_POLICY.md")]
    HIST[("history/*.jsonl")]
    PODS[("pods/transcripts/*")]

    subgraph OBS["Observability (operator-owned, agent-write-locked)"]
        DASH["observability/dashboard.py<br/>(read-only, stdlib)"]
        WEB["web/ (index.html, app.js, style.css)"]
        BROWSE["browser<br/>http://127.0.0.1:8090"]
    end

    DONE["SessionResult"]

    BAT --> RS
    BAT --> DASH
    ENV --> CFG
    ENV --> MKB
    CFG --> RS
    MKB --> RAW
    RS --> CK
    CK --> TM
    TM --> MB
    MB --> RB
    RB --> TB
    TB --> RAW

    RS --> P1
    P1 --> P2 --> P3 --> P4
    P4 --> P5 --> P6 --> P7 --> P8
    P8 -->|continue (bounded by MAX_ITERATIONS)| P4
    P8 -->|complete| DONE

    P2 -->|approve (only write path)| MISSION
    P3 --> DEPT
    P3 --> ORGCHART
    P1 --> HIST
    P2 --> HIST
    P3 --> HIST
    P4 --> HIST
    P6 --> PODS
    P7 --> PODS
    MB --> MEM
    RS --> CKPT

    HIST --> DASH
    PODS --> DASH
    DASH --> WEB --> BROWSE

    RO -->|wipe| DEPT
    RO -->|wipe| ORGCHART
    RO -->|wipe| MISSION
```

## Revisiting the mission (`--revisit`)

Roles remember their past: each role's isolated memory is loaded from / saved
to `state/role_memory/` around every run, so a later run starts with the
context of what already happened. `python run_session.py --revisit` goes
further — it **revisits the current mission**:

1. **Intake** re-clarifies the goal against the existing `MISSION.md` (the
   goal may have changed).
2. **Mission codification** continues the version number (v1 → v2 → …) and
   revises the existing mission.
3. **Org bootstrap** runs additively — it only adds roles, never drops or
   overwrites one that already exists.
4. **Plan → Staff → Execute → Evaluate → Decide** run as usual (the
   iterating half of the pipeline), then the org chart is re-saved to
   `state/org_chart.json` for the next revisit.

To start from a clean slate, run `python reset_org.py --yes` (it wipes
`departments/`, `state/`, `MISSION.md`, and the `history/*.jsonl` audit
trails).

## The invariants (enforced by construction)

- **A role can only read its team's department directory.**
- **Department heads and the Leader cannot read any code** — they see work
  only as it is brought to them (reports, summaries, decision artifacts).
- **Communication** is chain-of-command + team-mates + the Leader (apex); no
  reaching into another sub-agent's direct reports.
- **Pods** require max 1-tier spread across all members (2–6 size); the
  starter manages the conversation; the senior member shares the outcome out;
  chained pods carry decision artifacts up.

## Layout

```
MISSION.md            the global mission markdown (Leader-owned, generated)
ARCHITECTURE.md       orientation: phase->module->state table + "where does
                      behavior live" lookup  <-- start here
org/                  tier math + the rule checks        -> org/README.md
roles/                role contracts (base, leader, worker) -> roles/README.md
departments/          one directory per department (policy + team dirs)
runtime/              the session runtime - 31 modules -> runtime/README.md
                      (the complete per-module map is the docstring of
                      `runtime/__init__.py`)
pods/                 transcripts + decision artifacts
prompts/              prompt templates used by the LLM calls -> prompts/README.md
state/role_memory/    per-role memory (persistent across runs)
state/org_chart.json  the saved org chart (loaded on a --revisit run)
history/              audit trail (intake, mission edits, org events, ...)
archives/             rolled-over sessions (size-capped)
automations/          scheduled / automated tasks
reports/              offloading plans + evaluation reports
observability/        read-only dashboard (operator-owned, agent-write-locked)
                      -> observability/README.md
tests/                unit tests (offline, deterministic) -> tests/README.md
conftest.py           pytest fixtures (temp dirs, offline backend)
run_session.py        main entry point (--interactive / --revisit / --dry-run)
reset_org.py          wipe generated state and restart (--yes)
run_org.bat           Windows one-shot launcher (KoboldCpp + pipeline + dashboard)
verify_work.py        post-run verification
requirements.txt      third-party deps (core is stdlib-only)
.env.example          configuration template
SETUP.md              setup & deployment steps
ADDRESSING_ISSUES.md  open issues + implementation plans
AUDIT_REPORT.md       the repo audit: final summary, metrics, defect log
```

Six directories carry a `README.md` — `org/`, `roles/`, `runtime/`, `prompts/`,
`observability/`, `tests/`. Each is ≤150 lines and written for a reader who has
never seen the repo. `ARCHITECTURE.md` is the root-level orientation doc; the six
READMEs are the detail behind it.

## Offline by design

The code ships with a deterministic `StubBackend` (scripted per role) so every
loop, budget, and schema check is testable **without a live model** — the same
offline-iteration idea as the prior design's `--feed-file`. A real backend is
wired behind the same `LLMBackend` interface (see `SETUP.md`).

## Observability

`observability/` is a **read-only** dashboard (stdlib-only, no dependencies)
that tails the audit trail and state in real time: it reads `history/*.jsonl`,
`state/`, and `pods/transcripts/`, and serves a local web UI. It is
**operator-owned and agent-write-locked** — the pipeline never writes to it.
Start it with:

```
python observability/dashboard.py --port 8090
```

then open http://127.0.0.1:8090.

## Quick start

See `SETUP.md` for the full deployment (git, venv, deps, tests) and for
wiring a real LLM backend.
