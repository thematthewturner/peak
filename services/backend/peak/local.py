"""Run Peak on this Mac. One process serves the app and its data on 127.0.0.1; nothing leaves the machine.

    python -m peak.local                 open Peak (native window if pywebview is installed, else the browser)
    python -m peak.local import FILE     load a Question Bank export into this Mac's Peak
    python -m peak.local where           show where data lives and what's in it
    python -m peak.local backup          copy the database to a dated file (keeps the last 14)
    python -m peak.local add-parent NAME create a parent sign-in (asks for a password)
    python -m peak.local doctor          check this Mac's Peak (read-only); exits 1 if something needs fixing
    python -m peak.local restore FILE    put a backup back (Peak must be closed; the current data is kept aside)
    python -m peak.local version         print the version

Data lives in ~/Library/Application Support/Peak on a Mac (never in iCloud-synced Documents); logs in
~/Library/Logs/Peak (rotating JSON lines with an allowlist, so no question text or answers).
Everything that touches the database is imported only after the environment is configured.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

DEFAULT_PORT = 8765
REPO = Path(__file__).resolve().parents[3]


def default_home() -> Path:
    if os.getenv("PEAK_HOME"):
        return Path(os.environ["PEAK_HOME"]).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Peak"
    return Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "peak"


def log_dir() -> Path:
    if os.getenv("PEAK_LOG_DIR"):
        return Path(os.environ["PEAK_LOG_DIR"]).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "Peak"
    return default_home() / "logs"


def version() -> str:
    """The launcher passes PEAK_VERSION; a checkout falls back to its git commit."""
    if os.getenv("PEAK_VERSION"):
        return os.environ["PEAK_VERSION"]
    try:
        out = subprocess.run(["git", "-C", str(REPO), "describe", "--always", "--dirty"], capture_output=True,
                             text=True, timeout=3)
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


class AlreadyRunning(RuntimeError):
    pass


def single_instance(home: Path):
    """Hold an exclusive lock on the data folder for the life of the process: two Peaks never share a database.
    Returns the open lock file (keep a reference; the OS releases the lock when the process ends)."""
    import fcntl

    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle = open(home / "peak.lock", "a+")  # noqa: SIM115 - held open on purpose
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise AlreadyRunning("Peak is already open") from None
    return handle


def is_running(home: Path) -> bool:
    try:
        handle = single_instance(home)
    except AlreadyRunning:
        return True
    handle.close()
    return False


def alert(title: str, message: str) -> None:
    """A native alert when Peak was opened as the app (a terminal run just prints). Never raises."""
    print(f"{title}: {message}", file=sys.stderr)
    if sys.platform != "darwin" or not os.getenv("PEAK_APP_BUNDLE"):
        return
    script = ["-e", "on run argv", "-e", "display alert (item 1 of argv) message (item 2 of argv) as critical",
              "-e", "end run"]
    try:
        subprocess.run(["osascript", *script, title, message], timeout=600, capture_output=True)
    except (OSError, subprocess.SubprocessError):
        pass


def free_port(preferred: int) -> int:
    for port in (preferred, 0):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("No free local port")


def configure(home: Path, port: int) -> str:
    """Set the environment peak.config reads. Must run before anything imports peak.config or peak.db."""
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    token = secrets.token_urlsafe(32)
    os.environ.update({
        "PEAK_LOCAL": "1",
        "PEAK_LOCAL_TOKEN": token,
        "DATA_DIR": str(home / "files"),
        "DATABASE_URL": f"sqlite:///{home / 'peak.db'}",
        "APP_BASE_URL": f"http://127.0.0.1:{port}",
        "PEAK_WEB_DIR": os.getenv("PEAK_WEB_DIR") or str(REPO / "apps" / "web" / "out"),
        "LOG_FORMAT": os.getenv("LOG_FORMAT", "text"),
        "LOG_LEVEL": os.getenv("LOG_LEVEL", "INFO"),
        "PEAK_LOG_FILE": os.getenv("PEAK_LOG_FILE") or str(log_dir() / "peak.log"),
    })
    return token


def prepare(student: str) -> None:
    """Migrate, seed the skill tree, and make sure the student account exists."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import select

    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "migrations"))
    command.upgrade(cfg, "head")

    from .auth import passwords
    from .db import SessionLocal, User
    from .seed import seed_skills

    from .cards_seed import seed_cards

    with SessionLocal() as db:
        seed_skills(db)
        for u in db.scalars(select(User).where(User.role == "student")):
            seed_cards(db, u.id)  # refresh card text; each card keeps its review schedule
        refresh_templates(db)
        if not db.scalar(select(User).where(User.username == student)):
            # Opening Peak uses the launcher's one-time token; this password is random and never shown.
            db.add(User(username=student, role="student", password_hash=passwords.hash(secrets.token_urlsafe(24))))
            db.commit()


def refresh_templates(db) -> bool:
    """Give template rows made by an older family version today's keys and paths. Best effort: a content refresh
    must never stop Peak from opening, so a failure rolls back and is reported without item content."""
    from .templates.materialize import refresh_all

    try:
        refresh_all(db)
        db.commit()
        return True
    except Exception as error:
        db.rollback()
        print(f"Peak: template refresh skipped ({type(error).__name__})", file=sys.stderr)
        return False


def counts() -> dict:
    from sqlalchemy import func, select

    from .db import SessionLocal
    from .models import Attempt, Item, Ticket

    with SessionLocal() as db:
        return {
            "questions_ready": db.scalar(select(func.count()).select_from(Item).where(Item.status == "verified")) or 0,
            "questions_held": db.scalar(select(func.count()).select_from(Item).where(Item.status != "verified")) or 0,
            "answers": db.scalar(select(func.count()).select_from(Attempt)) or 0,
            "fixes": db.scalar(select(func.count()).select_from(Ticket)) or 0,
        }


def backup(home: Path, keep: int = 14, prefix: str = "peak") -> Path:
    """Consistent copy via SQLite's online backup API, safe while Peak is open. Only the dated launch backups
    (prefix "peak") rotate; a "before-restore" copy is kept until someone deletes it."""
    folder = home / "backups"
    folder.mkdir(exist_ok=True, mode=0o700)
    target = folder / f"{prefix}-{datetime.now():%Y%m%d-%H%M%S}.db"
    with sqlite3.connect(home / "peak.db") as src, sqlite3.connect(target) as dst:
        src.backup(dst)
    for old in sorted(folder.glob("peak-*.db"))[:-keep]:
        old.unlink()
    return target


def serve(port: int):
    import uvicorn

    from .api import app

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(200):
        if server.started:
            return server, thread
        time.sleep(0.05)
    raise RuntimeError("Peak's local engine did not start")


def _brand_mac_app() -> None:
    """Set the native app's name and icon before pywebview starts Cocoa."""
    if sys.platform != "darwin":
        return
    try:
        import AppKit
    except Exception:
        return

    try:
        AppKit.NSProcessInfo.processInfo().setProcessName_("Peak")
    except Exception:
        pass
    try:
        AppKit.NSBundle.mainBundle().infoDictionary().setObject_forKey_("Peak", "CFBundleName")
    except Exception:
        pass
    try:
        icon = REPO / "apps" / "web" / "public" / "icons" / "icon-512.png"
        if bundle := os.getenv("PEAK_APP_BUNDLE"):
            installed_icon = Path(bundle) / "Contents" / "Resources" / "Peak.icns"
            if installed_icon.is_file():
                icon = installed_icon
        if icon.is_file():
            image = AppKit.NSImage.alloc().initWithContentsOfFile_(str(icon))
            if image is not None:
                AppKit.NSApplication.sharedApplication().setApplicationIconImage_(image)
    except Exception:
        pass


def open_window(url: str, *, window: bool) -> None:
    if window:
        try:
            import webview  # pywebview: a native Mac window using the system's WebKit
        except ImportError:
            webview = None
        if webview is not None:
            webview.create_window("Peak", url, width=1240, height=820, min_size=(960, 640))
            _brand_mac_app()
            webview.start()
            return
    import webbrowser

    webbrowser.open(url)
    print(f"Peak is open in your browser. Keep this window running; press Ctrl+C to quit.\n{url.split('/api')[0]}")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


def _quick_check(db: Path) -> str:
    try:
        with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
            return conn.execute("PRAGMA quick_check").fetchone()[0]
    except sqlite3.DatabaseError as error:
        return f"unreadable ({type(error).__name__})"


def _scalar(db: Path, sql: str):
    try:
        with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
            row = conn.execute(sql).fetchone()
            return row[0] if row else None
    except sqlite3.Error:
        return None


def _migration_head() -> str | None:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "migrations"))
    return ScriptDirectory.from_config(cfg).get_current_head()


def doctor(home: Path) -> list[dict]:
    """Read-only checks. Each is ok, warn (Peak still works) or fail (Peak can't open or data is at risk)."""
    import platform
    import shutil

    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str, *, level: str = "fail") -> None:
        checks.append({"check": name, "status": "ok" if ok else level, "detail": detail})

    add("version", True, version())
    add("python", sys.version_info >= (3, 12), platform.python_version())
    web = Path(os.getenv("PEAK_WEB_DIR") or REPO / "apps" / "web" / "out") / "index.html"
    add("screens built", web.exists(), str(web.parent) if web.exists() else "run scripts/update-mac.sh")
    try:
        import webview  # noqa: F401

        add("native window", True, "pywebview installed")
    except ImportError:
        add("native window", False, "pywebview missing: run scripts/update-mac.sh", level="warn")
    db = home / "peak.db"
    if db.exists():
        integrity = _quick_check(db)
        add("database integrity", integrity == "ok", integrity)
        current, head = _scalar(db, "SELECT version_num FROM alembic_version"), _migration_head()
        add("database version", current == head, f"{current} (latest {head}; Peak upgrades on open)", level="warn")
        ready = _scalar(db, "SELECT count(*) FROM items WHERE status = 'verified'") or 0
        add("question bank", ready > 0, f"{ready} questions ready", level="warn")
        answers = _scalar(db, "SELECT count(*) FROM attempts") or 0
        add("her history", True, f"{answers} answers saved")
    else:
        add("database", False, "not created yet: open Peak once", level="warn")
    backups = sorted((home / "backups").glob("peak-*.db"))
    if backups:
        age = (time.time() - backups[-1].stat().st_mtime) / 86400
        add("latest backup", age <= 7, f"{backups[-1].name} ({age:.0f} days old, {len(backups)} kept)", level="warn")
    else:
        add("latest backup", False, "none yet: Peak makes one every time it opens", level="warn")
    logs = log_dir()
    try:
        logs.mkdir(parents=True, exist_ok=True)
        add("logs", os.access(logs, os.W_OK), str(logs))
    except OSError:
        add("logs", False, f"can't write {logs}", level="warn")
    free = shutil.disk_usage(home).free / 1e9
    add("free disk", free > 1, f"{free:.1f} GB", level="warn")
    app = Path(os.getenv("PEAK_APP_DIR") or Path.home() / "Applications") / "Peak.app"
    add("Peak.app", app.exists(), str(app) if app.exists() else "run scripts/install-mac.sh", level="warn")
    add("open right now", True, "yes" if is_running(home) else "no")
    return checks


def restore(home: Path, source: str) -> tuple[Path, Path | None]:
    """Put a backup back. Peak must be closed; the current database is first copied aside (never rotated)."""
    if source == "latest":
        found = sorted((home / "backups").glob("peak-*.db"))
        if not found:
            raise SystemExit("There are no backups yet.")
        path = found[-1]
    else:
        path = Path(source).expanduser().resolve()
    if not path.is_file():
        raise SystemExit(f"No backup at {path}")
    if _quick_check(path) != "ok":
        raise SystemExit("That backup failed its integrity check, so nothing was changed.")
    try:
        lock = single_instance(home)
    except AlreadyRunning:
        raise SystemExit("Quit Peak first (Peak menu > Quit Peak), then run restore again.") from None
    try:
        db = home / "peak.db"
        kept = backup(home, prefix="before-restore") if db.exists() else None
        with sqlite3.connect(path) as src, sqlite3.connect(db) as dst:
            src.backup(dst)
        return path, kept
    finally:
        lock.close()


def _print_checks(checks: list[dict]) -> None:
    mark = {"ok": "ok  ", "warn": "WARN", "fail": "FAIL"}
    width = max(len(c["check"]) for c in checks)
    for c in checks:
        print(f"{mark[c['status']]}  {c['check'].ljust(width)}  {c['detail']}")


COMMANDS = ["run", "import", "where", "backup", "prepare", "add-parent", "doctor", "restore", "version"]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="peak", description="Peak, on this Mac")
    parser.add_argument("command", nargs="?", default="run", choices=COMMANDS)
    parser.add_argument("file", nargs="?")
    parser.add_argument("--home", type=Path, default=None, help="data folder (default: Application Support/Peak)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--student", default=os.getenv("PEAK_LOCAL_STUDENT", "addison"))
    parser.add_argument("--no-window", action="store_true", help="serve only; print the address instead of opening it")
    parser.add_argument("--reprocess", action="store_true", help="import: re-run an already imported file")
    parser.add_argument("--json", action="store_true", help="doctor: print JSON")
    args = parser.parse_args(argv)

    if args.command == "version":
        print(version())
        return
    home = (args.home or default_home()).expanduser().resolve()
    os.environ["PEAK_LOCAL_STUDENT"] = args.student
    lock = None
    if args.command == "run":
        try:
            lock = single_instance(home)  # noqa: F841 - held for the life of the process
        except AlreadyRunning:
            print("Peak is already open.", file=sys.stderr)
            return
    port = free_port(args.port) if args.command == "run" else args.port
    token = configure(home, port)

    import logging

    from . import logs

    logs.setup("local")
    log = logging.getLogger("peak.local")

    if args.command == "doctor":
        checks = doctor(home)
        print(json.dumps(checks, indent=1)) if args.json else _print_checks(checks)
        raise SystemExit(1 if any(c["status"] == "fail" for c in checks) else 0)
    if args.command == "restore":
        if not args.file:
            raise SystemExit("Usage: python -m peak.local restore FILE   (or: restore latest)")
        restored, kept = restore(home, args.file)
        prepare(args.student)  # an older backup is brought up to today's schema
        log.info("restore", extra={"stage": "restore"})
        print(json.dumps({"restored": str(restored), "kept_aside": str(kept) if kept else None, **counts()}, indent=1))
        return
    if args.command in ("run", "import") and (home / "peak.db").exists():
        try:
            backup(home)  # before migrations or an import touch anything
        except sqlite3.Error:
            log.warning("backup before start failed", extra={"stage": "backup"})

    if args.command == "run":
        log.info(f"peak start {version()}", extra={"stage": "start"})
        import atexit

        atexit.register(lambda: log.info("peak stop", extra={"stage": "stop"}))  # Quit from the menu ends here too
        try:
            prepare(args.student)
            if not Path(os.environ["PEAK_WEB_DIR"], "index.html").exists():
                alert("Peak needs an update", "Peak's screens aren't built yet. In Terminal, run: "
                      f"{REPO}/scripts/update-mac.sh")
                raise SystemExit(1)
            server, _ = serve(port)
        except SystemExit:
            raise
        except Exception:
            log.exception("peak start failed", extra={"stage": "start"})
            alert("Peak couldn't open", "Her work is safe: Peak backed it up just before. "
                  f"Details are in {log_dir() / 'peak.log'}. Try opening Peak again; if it happens twice, run "
                  f"{REPO}/scripts/update-mac.sh")
            raise SystemExit(1) from None
        url = f"http://127.0.0.1:{port}/api/local/enter?t={token}"
        if args.no_window:
            print(url, flush=True)
            try:
                while True:
                    time.sleep(3600)
            except KeyboardInterrupt:
                pass
        else:
            open_window(url, window=True)
        server.should_exit = True
        return

    prepare(args.student)
    if args.command == "prepare":
        print(json.dumps({"home": str(home), **counts()}))
        return
    if args.command == "where":
        print(json.dumps({"home": str(home), "database": str(home / "peak.db"), "logs": str(log_dir()),
                          "web": os.environ["PEAK_WEB_DIR"], "version": version(), **counts()}, indent=1))
        return
    if args.command == "backup":
        print(backup(home))
        return
    if args.command == "add-parent":
        if not args.file:
            raise SystemExit("Usage: python -m peak.local add-parent NAME")
        from .manage import main as manage_main

        manage_main([args.file, "--role", "parent"])
        return
    if args.command == "import":
        if not args.file:
            raise SystemExit("Usage: python -m peak.local import FILE.jsonl")
        from .qbank import main as qbank_main

        qbank_main([args.file] + (["--reprocess"] if args.reprocess else []))
        print(json.dumps(counts()))
        return


if __name__ == "__main__":
    main()
