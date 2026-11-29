# Peak

**SAT prep that finds the points you're still losing, fixes them once, and proves it on a question you've never seen.**

[![Verify Peak](https://github.com/thematthewturner/peak/actions/workflows/ci.yml/badge.svg)](https://github.com/thematthewturner/peak/actions/workflows/ci.yml)

Peak is a private study app for one student, Addison, running entirely on her MacBook. It doesn't hand out more
practice. It finds the specific mistakes that cost her points, applies the smallest fix that works, and only calls a
mistake fixed when she gets a fresh question right, on her own, days later.

![Today: one recommended session and the reason for it](docs/images/today.png)

## How it works

Every miss starts a small loop. Nothing is revealed until she has committed to an answer, and a mistake is only
"fixed" when it holds up on a different question, a week later, mixed in with everything else.

```mermaid
flowchart LR
    A["Answer<br/>and say how sure"] --> B{Right?}
    B -- yes --> M["Counts as evidence"]
    B -- no --> C["Retry it cold<br/>no hints, no answer yet"]
    C --> D["Name the cause<br/>two taps"]
    D --> E["Smallest fix<br/>a cue, a rule card,<br/>a worked example"]
    E --> F["Fresh question<br/>2 days later"]
    F --> G["Proof<br/>unlabeled mix, 1 week later"]
    G --> H["Fixed, then maintained"]
    F -. missed again .-> D
    G -. missed again .-> D
```

The methods come from the learning-science evidence: retrieval practice, spacing, interleaving, worked examples, and
catching confident errors early. "Careless" is never an answer; every miss maps to something she can practice.

## What's in it

| | |
| --- | --- |
| **Today** | One recommended session, sized to her time, with the reason it was picked. It resumes unfinished work first and never builds a guilt backlog. |
| **Practice** | Keyboard-first questions, a cold retry before any answer shows, and a diagnosis she confirms in two taps. Generated math questions also show an Algebra path and a Desmos path, with which one is faster. |
| **Timed** | Test conditions on a stamina ladder: paced sets → micro-sets → full modules → Hard Module 2 → Bluebook. Real test-day tools: a calm timer, eliminator, flag for review, question menu, reference sheet and College Board's own Desmos. |
| **Fixes** | Every mistake as a ticket that moves from repair to proof on fresh, unaided questions from a different source. |
| **Cards** | Rule cards (formulas, grammar, transitions, Desmos syntax) on a spaced schedule driven by what she does, not what she says. |
| **Progress** | Clean Bluebook results as the only score trend, skill by skill evidence, and how well her confidence matches her accuracy. |
| **Question supply** | The official Question Bank she downloaded, plus 10 families of generated math questions for her weakest areas, each verified by SymPy before it's ever shown. |

<p>
  <img src="docs/design/runner-reference-nudge.png" alt="The timed runner with a gentle 90-second nudge" width="49%">
  <img src="docs/images/timed.png" alt="The stamina ladder for Math and Reading and Writing" width="49%">
</p>
<p>
  <img src="docs/images/cards.png" alt="A rule card with typeset math" width="49%">
</p>

## Quickstart: Peak on her MacBook

About 30 minutes, mostly downloads. The full guide, with checks and troubleshooting, is in [`docs/MAC.md`](docs/MAC.md).

1. **Copy the question bank** (private, never in git) to her Mac by AirDrop, then in Terminal:
   ```bash
   mkdir -p ~/Documents/projects/sat-questions/data
   mv ~/Downloads/collegeboard_qbank.jsonl ~/Documents/projects/sat-questions/data/
   ```
2. **Install [Homebrew](https://brew.sh)** if `brew --version` prints nothing, then run the "Next steps" lines it shows.
3. **Get the code**, outside iCloud-synced folders:
   ```bash
   mkdir -p ~/code && cd ~/code && git clone https://github.com/thematthewturner/peak.git
   ```
4. **Install.** This installs `uv` and `node`, builds Peak, loads the bank, creates `~/Applications/Peak.app` and opens it:
   ```bash
   ~/code/peak/scripts/install-mac.sh
   ```
5. **Check:** every health-check line says `ok` (one `WARN latest backup` is normal the first time). Keep Peak in the
   Dock: right-click its icon > Options > Keep in Dock.

| Everyday | |
| --- | --- |
| Update | `~/code/peak/scripts/update-mac.sh` closes Peak, updates it, reopens it, and keeps her history |
| Health check | `cd ~/code/peak/services/backend && uv run python -m peak.local doctor` |
| Restore a backup | Quit Peak, then `uv run python -m peak.local restore latest` (her current data is set aside first) |
| Her data | `~/Library/Application Support/Peak`, backed up every time Peak opens (last 14 kept) |
| Logs | `~/Library/Logs/Peak`, rotating, with no question text or answers |

## How it's built

One process on the Mac serves both the screens and the data on `127.0.0.1`. There's no server and no account, and
nothing about her leaves the machine.

```mermaid
flowchart LR
    subgraph Mac["Her MacBook"]
        App["Peak.app<br/>native WebKit window"] --> API["FastAPI engine<br/>127.0.0.1"]
        API --> Screens["Next.js screens<br/>static export"]
        API --> DB[("SQLite<br/>Application Support/Peak")]
        DB --> Backups[("Backups<br/>before every change")]
    end
    App -. "Desmos panel" .-> Desmos["desmos.com<br/>College Board calculator"]
```

- **Backend:** Python 3.12, FastAPI, SQLAlchemy and Alembic on SQLite, py-fsrs for cards, SymPy to verify generated
  math. Lives in `services/backend/peak`.
- **Screens:** Next.js 16 and React 19 as a static export, with KaTeX for formulas. Lives in `apps/web`.
- **The app:** `scripts/install-mac.sh` builds `Peak.app`, which runs Peak's Python from inside the bundle, so it
  has its own name and icon. It runs one copy at a time, backs up before any database change, and shows a native
  alert when something's wrong.
- **Rules it never breaks:** no answer before an attempt is recorded; nothing revealed during a timed module;
  attempts are append-only and every write is idempotent; a mistake only closes on fresh, unaided evidence; only
  clean Bluebook results count as a score; no streaks or guilt mechanics.

## Develop

```bash
cd services/backend
uv sync && uv run alembic upgrade head
PEAK_DEMO=1 uv run uvicorn peak.api:app --port 8000     # demo logins: student/peak-student-demo, parent/peak-parent-demo
uv run pytest -q && uv run ruff check peak tests
```

```bash
cd apps/web
npm ci && API_INTERNAL_URL=http://127.0.0.1:8000 npm run dev
npm run typecheck && npm run lint && npm test
```

Every change passes the full suites before it lands (330+ backend tests, the template audit, and the web checks), and
CI runs them on every pull request.

## How Peak 1.0 was built

Peak 1.0 was built by several AI models working together, each given the role it won in a head-to-head on Peak's own work:

- **Captain:** Claude Opus led, merged and verified.
- **Runner design:** Claude Fable 5.2.
- **React port and design pass:** GPT-6.2 Sol.
- **Question specs:** Gemini 4 Carbon wrote the trap-mapped specs for the math templates.
- **Review:** GPT-6.2 Astra reviewed every workstream from outside.

The plan, the bake-off results and the lessons are in [`docs/V2.md`](docs/V2.md).

## Docs

| | |
| --- | --- |
| [`docs/MAC.md`](docs/MAC.md) | Install, update, health check, restore and troubleshooting on the Mac |
| [`docs/PRD.md`](docs/PRD.md) | The product plan: goals, learning methods, features, data model |
| [`docs/V2.md`](docs/V2.md) | v2 scope, API contracts, model routing and outcome |
| [`docs/STATUS.md`](docs/STATUS.md) | What's built and what's next |
| [`docs/DATA.md`](docs/DATA.md) | Private question-bank rules and import |
| [`docs/design/`](docs/design) | The timed-runner design reference |
| [`docs/LAUNCH.md`](docs/LAUNCH.md) | The dormant hosted deployment, kept for reference |

## Content and privacy

The repository ships with **zero official content**. College Board questions come from files downloaded for private
study. They are imported on her Mac and never committed, shared or uploaded. Generated questions are original and
verified before use. Logs carry no question text, answers or personal details.
