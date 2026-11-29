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
