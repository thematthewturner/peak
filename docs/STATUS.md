# Status

**Peak is a local Mac app** (see `docs/MAC.md`). One process on 127.0.0.1 serves the screens (a static export) and
the data (SQLite in `~/Library/Application Support/Peak`). The hosted path in `docs/LAUNCH.md` is dormant.

## Peak 1.0 (Nov 29, 2026): v1's coaching plus the v2 "Test-ready" build (plan and model routing in `docs/V2.md`)
- **Timed** (`/timed`): a stamina ladder per section (untimed → paced → micro-set → full module → Hard Module 2 →
  Bluebook) that recommends the next step, and starts any of them
- **Runner**: module assembled to the official blueprint (22 Math / 27 R&W, domain mix, R&W in official order, Hard
  Module 2 hardest first), server-held clock that survives a reload, hideable timer with a calm 5-minute state,
  eliminator, flag for review, question menu, Desmos panel (embedded with `NEXT_PUBLIC_DESMOS_API_KEY`, else a link to
  the College Board Desmos), reference sheet with drawings, a 90-second "flag it and move on" nudge, full keyboard
  control; answers buffered in IndexedDB and saved every 5 s
- **Module review**: counts, by-domain, pacing (p50/p90, over-nudge, blanks, last-quarter pace), per-question times;
  no scaled score; a missed question still needs its cold retry before its answer shows; results feed fixes as
  unlabeled mixed-set evidence
- **Math templates** (`peak/templates/`): 10 families in her weak cells (vertex value, exponential base rate, hidden
  powers, sum/product of roots, discriminant, extraneous roots, linear-system constants, stacked percents, circle
  standard form, cofunctions). Each instance is verified by SymPy before it is stored; `python -m peak.templates audit
  --n 200` checks 2,000 instances. They fill a cell only when no unseen official question is left, and a family never
  closes its own fix. Algebra and Desmos solution tabs with a "faster here" tag
- **Study day**: every day-based rule uses her time zone (`APP_TIMEZONE`), so evening study is dated correctly
- **Mac app**: one-command install and update (`scripts/install-mac.sh`, `scripts/update-mac.sh`); Peak's own name and
  icon (Python runs from inside the bundle); one Peak at a time; a backup before any database upgrade; rotating logs
  in `~/Library/Logs/Peak`; native alerts when it can't open; `doctor` and `restore` commands
- **Desmos**: College Board's own calculator in the panel (no key)

## v1 (built)
- Today, guided sessions, practice with cold retry and two-tap diagnosis, Fixes ladder, FSRS rule cards,
  Progress with the clean Bluebook trend, the local launcher and `scripts/install-mac-app.sh`

## Next
- Run the key check on the real bank; parent digest; scratch-work photos (F11); generated R&W items (F15)
- 15 more math families (P16); FSRS math cards that render a fresh template variant (F13)

Earlier hosted-launch notes are kept in git history and `docs/LAUNCH.md`.
