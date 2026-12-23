"""Add one trailing space to 10-20 random files, then remove it on the next run.

The state file records which files currently carry the extra space:

* empty state    -> pick random files, append one space to each, record them
* recorded files -> strip that one space from each, clear the state

Driving the toggle from recorded state (not from the calendar) keeps it correct when
GitHub delays or skips a scheduled run.
"""

import json
import random
import subprocess
from pathlib import Path

STATE_FILE = Path(".github/daily-commit-state.json")
MIN_FILES, MAX_FILES = 10, 20
SPACE = b" "

# Never touched:
# - .github/   GITHUB_TOKEN may not push workflow changes, and the state file lives here
# - migrations/  Liquibase stores a checksum for every applied changeset
# - uv.lock    machine generated
EXCLUDED_PREFIXES = (".github/", "migrations/")
EXCLUDED_FILES = {"uv.lock"}


def is_eligible(path: str) -> bool:
    if path.startswith(EXCLUDED_PREFIXES) or path in EXCLUDED_FILES:
        return False
    file = Path(path)
    if file.is_symlink() or not file.is_file():
        return False
    content = file.read_bytes()
    return bool(content) and b"\0" not in content and not content.endswith(SPACE)


def add_spaces() -> list[str]:
    tracked = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
    eligible = [path for path in tracked if path and is_eligible(path)]
    count = min(random.randint(MIN_FILES, MAX_FILES), len(eligible))
    chosen = sorted(random.sample(eligible, count))
    for path in chosen:
        with Path(path).open("ab") as file:
            file.write(SPACE)
    return chosen


def remove_spaces(paths: list[str]) -> None:
    for path in paths:
        file = Path(path)
        # The file may have been deleted, renamed or reformatted since yesterday.
        if file.is_file() and (content := file.read_bytes()).endswith(SPACE):
            file.write_bytes(content[: -len(SPACE)])


def main() -> None:
    spaced = json.loads(STATE_FILE.read_text("utf-8"))["files"] if STATE_FILE.exists() else []
    if spaced:
        remove_spaces(spaced)
        print(f"Removed the extra space from {len(spaced)} file(s).")
        spaced = []
    else:
        spaced = add_spaces()
        print(f"Added one space to {len(spaced)} file(s):", *spaced, sep="\n  ")
    STATE_FILE.write_text(json.dumps({"files": spaced}, indent=2) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
