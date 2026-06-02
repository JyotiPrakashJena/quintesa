"""
Git Sync Utility
Commits and pushes DB files to remote after data-modifying operations.
"""
import subprocess
import shutil
from pathlib import Path
from logger import get_logger

logger = get_logger(__name__)

BASE_DIR = Path(__file__).parent

# Resolve full path to git binary to avoid partial-path subprocess risk
_GIT = shutil.which("git") or "git"

_SYNC_FILES = ["data/quintesa.db", "data/backtest.db", "data/nifty500.csv"]


def git_sync(message: str = "Auto-sync: DB update") -> tuple[bool, str]:
    """
    Stage data/*.db and data/nifty500.csv, commit, and push to origin.
    Returns (success, message).
    """
    try:
        subprocess.run(
            [_GIT, "add"] + _SYNC_FILES,
            cwd=BASE_DIR, capture_output=True, check=True
        )

        # Nothing staged — no-op
        result = subprocess.run(
            [_GIT, "diff", "--cached", "--quiet"],
            cwd=BASE_DIR, capture_output=True
        )
        if result.returncode == 0:
            return True, "No changes to sync"

        subprocess.run(
            [_GIT, "commit", "-m", message],
            cwd=BASE_DIR, capture_output=True, check=True
        )
        subprocess.run(
            [_GIT, "push", "origin", "HEAD"],
            cwd=BASE_DIR, capture_output=True, check=True
        )

        logger.info(f"Git sync success: {message}")
        return True, "Synced to git"

    except subprocess.CalledProcessError as e:
        err = e.stderr.decode().strip() if e.stderr else str(e)
        logger.warning(f"Git sync failed: {err}")
        return False, err
    except Exception as e:
        logger.warning(f"Git sync error: {e}")
        return False, str(e)
