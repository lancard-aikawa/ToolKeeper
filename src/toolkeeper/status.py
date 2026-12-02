"""使える状態か（docs/design.md §9.2）。ネットに出ない。winget と choco は版を聞くだけ"""
import subprocess
from pathlib import Path

from . import __version__, check, choco, clean, ghostscript, store, winget

TASK_NAME = "ToolKeeper check"  # scripts/register-task.ps1 の -Name の既定と同じ
CLEAN_TASK_NAME = "ToolKeeper clean"  # register-task.ps1 -Clean の既定（§11.1）


def task_registered(name: str = TASK_NAME) -> bool:
    try:
        r = subprocess.run(["schtasks", "/query", "/tn", name], capture_output=True, timeout=30,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def run(cfg: dict, data: Path) -> dict:
    last = store.read_json(data / check.CHECK_FILE) or {}
    root = Path(cfg["cygwin_root"]) if cfg.get("cygwin_root") else None
    return {
        "toolkeeper": __version__,
        "schema": check.SCHEMA,
        "data_dir": str(data),
        "last_check": last.get("checked_at"),
        "task": {"registered": task_registered()},
        "clean": {"registered": task_registered(CLEAN_TASK_NAME), **(clean.last_run(data) or {"last": None, "failed": 0})},
        "sources": {
            "winget": winget.version(),
            "choco": choco.version() if cfg["choco"] else None,
            "cygwin": str(root) if root and (root / "etc" / "setup" / "installed.db").is_file() else None,
            "ghostscript": bool(cfg["ghostscript"] and ghostscript.installed()),
        },
    }
