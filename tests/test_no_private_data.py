"""The repository is public: spreadsheets and databases must never be committed."""
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


def test_no_data_files_in_git():
    if not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    files = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.lower().splitlines()
    endings = (".xls", ".xlsx", ".xlsm", ".xlsb", ".xltx", ".ods", ".csv", ".tsv", ".db")
    bad = [f for f in files if f.endswith(endings) or ".db." in f or f.startswith("data/")]
    assert bad == []
