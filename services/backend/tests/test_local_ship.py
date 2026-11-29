"""The Mac app's ship-readiness: one Peak per data folder, logs on disk, doctor, and a safe restore."""
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from peak import local

BACKEND = Path(__file__).resolve().parents[1]


def run(*args, home, tmp_path, timeout=120):
    web = tmp_path / "web"
    web.mkdir(exist_ok=True)
    (web / "index.html").write_text("<!doctype html>")
    env = {**os.environ, "PYTHONPATH": str(BACKEND), "PEAK_LOG_DIR": str(tmp_path / "logs"),
           "PEAK_APP_DIR": str(tmp_path / "Applications"), "PEAK_WEB_DIR": str(web)}
    for k in ("DATABASE_URL", "DATA_DIR", "PEAK_DEMO", "APP_BASE_URL", "PEAK_TEST_DATABASE_URL", "PEAK_LOG_FILE",
              "PEAK_APP_BUNDLE"):
        env.pop(k, None)
    return subprocess.run([sys.executable, "-m", "peak.local", *args, "--home", str(home)],
                          capture_output=True, text=True, env=env, cwd=BACKEND, timeout=timeout)


def test_only_one_peak_per_data_folder(tmp_path):
    first = local.single_instance(tmp_path)
    with pytest.raises(local.AlreadyRunning):
        local.single_instance(tmp_path)
    assert local.is_running(tmp_path)
    first.close()
    assert not local.is_running(tmp_path)


def test_a_second_launch_exits_quietly_instead_of_serving(tmp_path):
    home = tmp_path / "Peak"
    held = local.single_instance(home)
    try:
        out = run("run", "--no-window", home=home, tmp_path=tmp_path, timeout=30)
    finally:
        held.close()
    assert out.returncode == 0 and "already open" in out.stderr
    assert "/api/local/enter" not in out.stdout


def test_doctor_reports_each_check_and_fails_only_on_real_problems(tmp_path):
    home = tmp_path / "Peak"
    assert run("prepare", home=home, tmp_path=tmp_path).returncode == 0
    out = run("doctor", "--json", home=home, tmp_path=tmp_path)
    checks = {c["check"]: c for c in json.loads(out.stdout)}
    assert checks["database integrity"]["status"] == "ok"
    assert checks["database version"]["status"] == "ok"
    assert checks["question bank"]["status"] == "warn"  # an empty bank still opens
    assert checks["open right now"]["detail"] == "no"
    assert out.returncode == 0  # warnings alone never fail
    assert (tmp_path / "logs" / "peak.log").exists()


def test_restore_puts_a_backup_back_and_keeps_the_current_data_aside(tmp_path):
    home = tmp_path / "Peak"
    assert run("prepare", home=home, tmp_path=tmp_path).returncode == 0
    saved = Path(run("backup", home=home, tmp_path=tmp_path).stdout.strip())
    with sqlite3.connect(home / "peak.db") as conn:
        conn.execute("INSERT INTO forms (id, label, status) VALUES ('f1', 'after the backup', 'unseen')")
    out = run("restore", str(saved), home=home, tmp_path=tmp_path)
    assert out.returncode == 0, out.stderr
    result = json.loads(out.stdout)
    with sqlite3.connect(home / "peak.db") as conn:
        assert conn.execute("SELECT count(*) FROM forms").fetchone()[0] == 0
    with sqlite3.connect(result["kept_aside"]) as conn:  # nothing is lost: the replaced data is kept aside
        assert conn.execute("SELECT count(*) FROM forms").fetchone()[0] == 1
    assert Path(result["kept_aside"]).name.startswith("before-restore-")
    log = (tmp_path / "logs" / "peak.log").read_text()
    assert '"stage":"restore"' in log and "after the backup" not in log  # logs carry no content


def test_restore_refuses_while_peak_is_open_or_from_a_broken_file(tmp_path):
    home = tmp_path / "Peak"
    assert run("prepare", home=home, tmp_path=tmp_path).returncode == 0
    saved = run("backup", home=home, tmp_path=tmp_path).stdout.strip()
    held = local.single_instance(home)
    try:
        out = run("restore", saved, home=home, tmp_path=tmp_path)
    finally:
        held.close()
    assert out.returncode != 0 and "Quit Peak first" in out.stderr
    broken = tmp_path / "broken.db"
    broken.write_bytes(b"not a database at all")
    out = run("restore", str(broken), home=home, tmp_path=tmp_path)
    assert out.returncode != 0 and "integrity" in out.stderr


def test_version_needs_no_data_folder(tmp_path):
    out = run("version", home=tmp_path / "never-created", tmp_path=tmp_path)
    assert out.returncode == 0 and out.stdout.strip()
    assert not (tmp_path / "never-created").exists()


def _digest(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_read_only_commands_never_change_the_database(tmp_path):
    home = tmp_path / "Peak"
    assert run("prepare", home=home, tmp_path=tmp_path).returncode == 0
    before = _digest(home / "peak.db")
    for command in ("count", "where", "doctor", "backup"):
        assert run(command, home=home, tmp_path=tmp_path).returncode == 0, command
    assert _digest(home / "peak.db") == before
    assert json.loads(run("count", home=home, tmp_path=tmp_path).stdout)["questions_ready"] == 0


def test_same_second_backups_get_their_own_files_and_restore_latest_takes_the_newest(tmp_path):
    home = tmp_path / "Peak"
    assert run("prepare", home=home, tmp_path=tmp_path).returncode == 0
    first = local.backup(home)
    with sqlite3.connect(home / "peak.db") as conn:
        conn.execute("INSERT INTO forms (id, label, status) VALUES ('f1', 'in the second backup', 'unseen')")
    second = local.backup(home)
    assert first != second and first.exists() and second.exists()
    assert local._backups(home)[-1] == second  # by creation, not by name
    lock = local.single_instance(home)
    try:
        restored, _, _ = local.restore_locked(home, "latest")
    finally:
        lock.close()
    assert restored == second


def test_a_restore_whose_upgrade_fails_puts_the_original_back(tmp_path):
    home = tmp_path / "Peak"
    assert run("prepare", home=home, tmp_path=tmp_path).returncode == 0
    saved = local.backup(home)
    with sqlite3.connect(home / "peak.db") as conn:
        conn.execute("INSERT INTO forms (id, label, status) VALUES ('f1', 'her latest work', 'unseen')")
    lock = local.single_instance(home)
    try:
        _, kept, _ = local.restore_locked(home, str(saved))
        local._undo_restore(home, kept)
    finally:
        lock.close()
    with sqlite3.connect(home / "peak.db") as conn:
        assert conn.execute("SELECT label FROM forms").fetchall() == [("her latest work",)]


def test_restoring_the_live_database_onto_itself_is_refused(tmp_path):
    home = tmp_path / "Peak"
    assert run("prepare", home=home, tmp_path=tmp_path).returncode == 0
    out = run("restore", str(home / "peak.db"), home=home, tmp_path=tmp_path)
    assert out.returncode != 0 and "live database itself" in out.stderr


def test_an_unreadable_database_is_an_error_not_an_empty_bank(tmp_path):
    home = tmp_path / "Peak"
    home.mkdir()
    (home / "peak.db").write_bytes(b"\x00" * 4096)
    out = run("count", home=home, tmp_path=tmp_path)
    assert out.returncode != 0 and "couldn't be read" in out.stderr


def test_data_changing_commands_wait_for_peak_to_close(tmp_path):
    home = tmp_path / "Peak"
    assert run("prepare", home=home, tmp_path=tmp_path).returncode == 0
    held = local.single_instance(home)
    try:
        out = run("prepare", home=home, tmp_path=tmp_path)
    finally:
        held.close()
    assert out.returncode != 0 and "Quit Peak first" in out.stderr


def test_nothing_changes_when_the_safety_backup_cannot_be_made(tmp_path):
    home = tmp_path / "Peak"
    assert run("prepare", home=home, tmp_path=tmp_path).returncode == 0
    before = _digest(home / "peak.db")
    import shutil

    shutil.rmtree(home / "backups", ignore_errors=True)
    (home / "backups").write_text("a file where the backups folder should be")  # fails for any user, even root
    out = run("import", str(tmp_path / "missing.jsonl"), home=home, tmp_path=tmp_path)
    assert out.returncode != 0 and "safety backup" in out.stderr
    assert _digest(home / "peak.db") == before


def test_restore_rejects_a_database_that_is_not_peaks(tmp_path):
    home = tmp_path / "Peak"
    assert run("prepare", home=home, tmp_path=tmp_path).returncode == 0
    other = tmp_path / "other.db"
    with sqlite3.connect(other) as conn:
        conn.execute("CREATE TABLE notes (id INTEGER)")
    before = _digest(home / "peak.db")
    out = run("restore", str(other), home=home, tmp_path=tmp_path)
    assert out.returncode != 0 and "isn't a Peak database" in out.stderr
    assert _digest(home / "peak.db") == before


def test_restore_recovers_from_a_damaged_live_database_and_keeps_its_bytes(tmp_path):
    home = tmp_path / "Peak"
    assert run("prepare", home=home, tmp_path=tmp_path).returncode == 0
    saved = run("backup", home=home, tmp_path=tmp_path).stdout.strip()
    (home / "peak.db").write_bytes(b"\x00" * 4096)  # a damaged header
    out = run("restore", saved, home=home, tmp_path=tmp_path)
    assert out.returncode == 0, out.stderr
    kept = Path(json.loads(out.stdout)["kept_aside"])
    assert kept.read_bytes() == b"\x00" * 4096  # moved aside untouched
    assert local._quick_check(home / "peak.db") == "ok"


def test_local_console_logs_carry_no_error_messages(monkeypatch, capsys):
    import logging

    from peak import logs

    monkeypatch.setenv("PEAK_LOCAL", "1")
    monkeypatch.delenv("PEAK_LOG_FILE", raising=False)
    root = logging.getLogger()
    saved, level = root.handlers[:], root.level
    try:
        logs.setup("local")
        try:
            raise ValueError("question text: what is 2x + 3?")
        except ValueError:
            logging.getLogger("peak.local").exception("peak start failed")
        err = capsys.readouterr().err
    finally:
        root.handlers[:], root.level = saved, level
    assert "ValueError" in err and "2x + 3" not in err


def test_each_backup_is_one_self_contained_file(tmp_path):
    home = tmp_path / "Peak"
    assert run("prepare", home=home, tmp_path=tmp_path).returncode == 0
    saved = Path(run("backup", home=home, tmp_path=tmp_path).stdout.strip())
    assert not Path(f"{saved}-wal").exists() and not Path(f"{saved}-shm").exists()
    with sqlite3.connect(saved) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
