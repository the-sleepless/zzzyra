import subprocess
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from zzzyra_installer.i18n import tr
from zzzyra_installer.plan import AUR_SUDO_RULE, MAPPER, MNT, Step


class StepError(RuntimeError):
    pass


Emit = Callable[[str, str], None]


def _log(log: Path, text: str) -> None:
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as fh:
        fh.write(f"{datetime.now():%H:%M:%S} {text}\n")


def _execute(step: Step, ctx: dict, log: Path) -> None:
    if step.action is not None:
        step.action(ctx)
    if step.argv is not None:
        shown = step.description if step.secret else " ".join(step.argv)
        _log(log, f"$ {shown}")
        result = subprocess.run(
            step.argv,
            input=step.stdin,
            capture_output=True,
            text=True,
        )
        if result.stdout and not step.secret:
            _log(log, result.stdout.rstrip())
        if result.returncode != 0:
            if result.stderr:
                _log(log, result.stderr.rstrip())
            raise StepError(tr("{} (exit code {})").format(step.description, result.returncode))
        if step.capture:
            ctx[step.capture] = result.stdout.strip()
        if step.out_file:
            Path(step.out_file).parent.mkdir(parents=True, exist_ok=True)
            with open(step.out_file, "a" if step.append else "w", encoding="utf-8") as fh:
                fh.write(result.stdout)


def _cleanup(log: Path, ctx: dict) -> None:
    Path(MNT + AUR_SUDO_RULE).unlink(missing_ok=True)
    swaps = [("swapoff", path) for path in ctx.get("swaps", [])]
    for argv in (*swaps, ("umount", "-R", MNT), ("cryptsetup", "close", MAPPER)):
        subprocess.run(argv, capture_output=True)
    _log(log, "Cleanup after failure done.")


def run_plan(steps: list[Step], log: Path, emit: Emit, *, dry_run: bool = False) -> dict:
    ctx: dict = {}
    try:
        for index, step in enumerate(steps, 1):
            emit("step", f"{index}/{len(steps)} {step.description}")
            if dry_run:
                shown = step.description if step.secret or not step.argv else " ".join(step.argv)
                _log(log, f"[dry-run] {shown}")
                continue
            attempts = step.retries + 1
            for attempt in range(1, attempts + 1):
                try:
                    _execute(step, ctx, log)
                    if step.argv and step.argv[0] == "swapon":
                        ctx.setdefault("swaps", []).append(step.argv[1])
                    break
                except Exception as error:  # anything left uncaught skips the cleanup and freezes the screen
                    stderr = getattr(error, "stderr", None)
                    if stderr and not step.secret:
                        _log(log, stderr.decode(errors="replace").rstrip() if isinstance(stderr, bytes) else stderr.rstrip())
                    if attempt == attempts:
                        if step.optional:
                            emit("warning", tr("{} failed and was skipped").format(step.description))
                            _log(log, f"Ignored: {error}")
                            break
                        raise StepError(str(error)) from error
                    emit("retry", tr("{}: attempt {}").format(step.description, attempt + 1))
                    _log(log, f"Retrying: {error}")
        emit("done", tr("Installation finished."))
        return ctx
    except StepError as error:
        if not dry_run:
            _cleanup(log, ctx)
        emit("error", str(error))
        raise
