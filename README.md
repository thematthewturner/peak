# Peak

SAT prep for Addison. Find the points she's still losing, fix them once, prove it on a question she's never seen.

- **Put it on her Mac: [Quickstart](#quickstart-peak-on-her-macbook)** · full guide [`docs/MAC.md`](docs/MAC.md) (a local app; no server)
- Plan: [`docs/PRD.md`](docs/PRD.md) · v2 plan and model routing: [`docs/V2.md`](docs/V2.md) · Build status: [`docs/STATUS.md`](docs/STATUS.md)
- Hosted deployment (dormant; kept for reference): [`docs/LAUNCH.md`](docs/LAUNCH.md)
- Private corpus rules and import: [`docs/DATA.md`](docs/DATA.md)

## Quickstart: Peak on her MacBook

About 30 minutes, mostly downloads. The full guide, with checks and troubleshooting, is in [`docs/MAC.md`](docs/MAC.md).

1. **Copy the question bank** (private, never in git) to her Mac by AirDrop, then in Terminal:
   ```bash
   mkdir -p ~/Documents/projects/sat-questions/data
   mv ~/Downloads/collegeboard_qbank.jsonl ~/Documents/projects/sat-questions/data/
   ```
2. **Install [Homebrew](https://brew.sh)** if `brew --version` prints nothing, and run the "Next steps" lines it shows.
3. **Get the code** (outside iCloud-synced folders):
   ```bash
   mkdir -p ~/code && cd ~/code && git clone https://github.com/thematthewturner/peak.git
   ```
4. **Install** (installs `uv` and `node`, builds Peak, loads the bank, creates `~/Applications/Peak.app`, opens it):
   ```bash
   ~/code/peak/scripts/install-mac.sh
   ```
5. **Check:** every health-check line says `ok` (one `WARN latest backup` is normal on a first install). Keep Peak in
   the Dock: right-click its icon > Options > Keep in Dock.

**Update later:** `~/code/peak/scripts/update-mac.sh` (closes Peak, updates, reopens; her history is kept).
**Health check:** `cd ~/code/peak/services/backend && uv run python -m peak.local doctor`.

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

The repo ships with zero official content.
