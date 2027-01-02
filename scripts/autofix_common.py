"""Shared by the two repair bots.

What the model writes starts from error text that strangers can influence, so
it is only ever saved and proposed. Nothing it wrote is run here, where the
repository token is.
"""
import base64
import os
import subprocess
import sys

EDITABLE = ("app", "blueprints", "dashboard", "services", "static", "templates", "utils")


def safe_path(path, tests_only=False):
    """The path relative to the repository, or None if it may not be written.

    Links are followed first, so none can lead to .git or out of the folder."""
    root = os.path.realpath(".")
    full = os.path.realpath(path or ".")
    if not full.startswith(root + os.sep):
        return None
    relative = os.path.relpath(full, root)
    allowed = ("tests",) if tests_only else EDITABLE
    return relative if relative.split(os.sep)[0] in allowed and os.sep in relative else None


def push(repo, token, branch):
    """Push with the token in the environment: not on disk, not in the log."""
    login = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    done = subprocess.run(
        ["git", "push", f"https://github.com/{repo}.git", f"HEAD:refs/heads/{branch}"],
        env={**os.environ, "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
             "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {login}"},
    )
    if done.returncode != 0:
        sys.exit(done.returncode)
