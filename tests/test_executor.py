import subprocess

import pytest

from zzzyra_installer import executor
from zzzyra_installer.plan import Step


def test_dry_run_never_runs_commands(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("should not run")

    monkeypatch.setattr(subprocess, "run", boom)
    log = tmp_path / "log.txt"
    steps = [Step("Format", ("mkfs.ext4", "-F", "/dev/sda2")), Step("Action", action=lambda ctx: boom())]
    events = []
    executor.run_plan(steps, log, lambda k, t: events.append(k), dry_run=True)
    assert "mkfs.ext4 -F /dev/sda2" in log.read_text(encoding="utf-8")
    assert events[-1] == "done"


def test_failure_stops_and_cleans_up(tmp_path, monkeypatch):
    cleaned = []
    monkeypatch.setattr(executor, "_cleanup", lambda log, ctx: cleaned.append(True))
    steps = [Step("ok", ("true",)), Step("quebra", ("false",)), Step("nunca", ("true",))]
    events = []
    with pytest.raises(executor.StepError):
        executor.run_plan(steps, tmp_path / "log.txt", lambda k, t: events.append((k, t)))
    assert cleaned == [True]
    assert events[-1][0] == "error"


def test_capture_and_retry(tmp_path, monkeypatch):
    attempts = {"n": 0}
    real_run = subprocess.run

    def flaky(argv, **kw):
        attempts["n"] += 1
        if attempts["n"] == 1:
            return subprocess.CompletedProcess(argv, 1, "", "rede caiu")
        return real_run(["echo", "abc-123"], capture_output=True, text=True)

    monkeypatch.setattr(subprocess, "run", flaky)
    ctx = executor.run_plan(
        [Step("baixar", ("pacstrap",), retries=1, capture="uuid")],
        tmp_path / "log.txt",
        lambda k, t: None,
    )
    assert attempts["n"] == 2
    assert ctx["uuid"] == "abc-123"


def test_unexpected_errors_also_stop_and_clean_up(tmp_path, monkeypatch):
    cleaned, events = [], []
    monkeypatch.setattr(executor, "_cleanup", lambda log, ctx: cleaned.append(True))

    def broken(ctx):
        raise ValueError("unrecognised partition")

    with pytest.raises(executor.StepError):
        executor.run_plan([Step("Broken", action=broken)], tmp_path / "log", lambda *event: events.append(event))
    assert cleaned and events[-1][0] == "error"
