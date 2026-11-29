# Peak on the Mac

Peak runs entirely on Addison's MacBook as a normal app: one process serves the screens and the data on
`127.0.0.1`. There is no server, no account to manage, and nothing leaves the machine except the Desmos calculator
page, which loads from desmos.com like it does on test day.

## Install (once, about 5 minutes)

1. Install [Homebrew](https://brew.sh) if it isn't there yet.
2. Get the code somewhere **outside** iCloud-synced folders (`~/Documents` and `~/Desktop` can be synced):
   ```bash
   mkdir -p ~/code && cd ~/code && git clone https://github.com/thematthewturner/peak.git
   ```
3. Put the Question Bank export where the installer looks for it,
   `~/Documents/projects/sat-questions/data/collegeboard_qbank.jsonl`, or pass its path with `--bank`.
4. Run the installer:
   ```bash
   ~/code/peak/scripts/install-mac.sh
   ```
   It installs `uv` and `node` with Homebrew if they're missing, sets up Peak's Python packages, builds the screens,
   loads the question bank, creates `~/Applications/Peak.app`, runs a health check and opens Peak. It is safe to run
   again at any time: it never removes her data, and only adds questions when the bank is empty or you pass `--bank`.

Drag Peak from the Dock's running apps into the Dock to keep it there. It shows Peak's own name and icon.

## Update

```bash
~/code/peak/scripts/update-mac.sh
```

It closes Peak if it's open, pulls the latest version, rebuilds, refreshes the app and reopens it. It refuses to
run over local edits. Her history is kept: Peak backs up the database every time it opens, **before** any database
upgrade, then upgrades it in place.

## Everyday

- **Open:** click Peak in the Dock. Opening it again just brings the window forward (one Peak at a time).
- **Quit:** close the window or Peak menu > Quit Peak.
- **Data:** `~/Library/Application Support/Peak` (database, `backups/`). Turn on Time Machine.
- **Backups:** one every time Peak opens; the last 14 are kept.
- **Logs:** `~/Library/Logs/Peak/peak.log` (rotating JSON lines, 5 × 1 MB, no question text or answers) and
  `launcher.log` (startup steps). If Peak can't open, it says why in an alert and in these logs.

## Health check, restore, and other commands

From `~/code/peak/services/backend`:

```bash
uv run python -m peak.local doctor            # read-only checks; exit code 1 means something needs fixing
uv run python -m peak.local where             # paths, version and counts
uv run python -m peak.local backup            # an extra backup right now
uv run python -m peak.local restore latest    # put the newest backup back (or: restore PATH)
uv run python -m peak.local version
```

`restore` only runs while Peak is closed. It checks the backup's integrity first, copies the current database to
`backups/before-restore-*.db` (never rotated away), then restores and upgrades it.

## Desmos

The Math runner's Desmos panel (⇧D) shows College Board's own graphing calculator, the same one she uses on test day.
It needs no API key and needs the internet; offline, the panel says so and the rest of Peak keeps working.

## Parent access

Peak opens straight into Addison's account using a one-time token from the launcher. A parent account can be
added for the sign-in page:

```bash
cd ~/code/peak/services/backend && uv run python -m peak.local add-parent matt
```

## How the app is put together

`Peak.app/Contents/MacOS/peak` is a small stub that runs `scripts/peak-launch.sh` from the repo, so launch fixes
arrive with an update. The launcher keeps the Python packages current, then runs Peak's Python from inside the bundle
(a copy of the interpreter plus links to its library and to `services/backend/.venv`), which is what makes macOS
show Peak's name and icon instead of "python3". If that step fails it falls back to `uv run`, so Peak still opens.

## Uninstall

Quit Peak, then delete `~/Applications/Peak.app` and `~/code/peak`. Her data stays in
`~/Library/Application Support/Peak` until you delete that folder too.
