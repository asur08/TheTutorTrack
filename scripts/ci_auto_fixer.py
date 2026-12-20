#!/usr/bin/env python3
"""
TutorTrack AI — Autonomous CI Self-Healing Engine
Diagnoses CI test failures, generates targeted fixes with regression tests,
verifies locally with pytest, and creates a clean Pull Request.
"""
import os
import sys
import re
import json
import subprocess
import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from pydantic import BaseModel, Field
from google import genai
from google.genai import types

# ─────────────────────────────────────────────────────────────────────────────
# CTO GUARDRAIL 1: BLAST-RADIUS BLACKLIST
# Certain mission-critical zones must never be automatically modified by AI.
# Any patch touching these zones is immediately rejected for manual review.
# ─────────────────────────────────────────────────────────────────────────────
BLACKLIST_PATTERNS = [
    r"^migrations/versions/.*",                 # Immutable database schema history
    r"^blueprints/payment\.py",                # Payment gateway handling (Razorpay)
    r"^services/class_fee_service\.py",        # Tuition fee reconciliation engine
    r"^app/schema_guards\.py",                 # Database tenant security guards
    r"^blueprints/auth\.py",                   # Authentication core
]

def is_blacklisted(filepath: str) -> bool:
    norm = os.path.normpath(filepath)
    for pattern in BLACKLIST_PATTERNS:
        if re.match(pattern, norm):
            return True
    return False

# ─────────────────────────────────────────────────────────────────────────────
# PYDANTIC RESPONSE SCHEMA
# ─────────────────────────────────────────────────────────────────────────────
class ModifiedFile(BaseModel):
    path: str = Field(description="The relative filepath of the modified file in the repository (e.g. 'blueprints/teacher/classes.py')")
    content: str = Field(description="The full, complete, corrected file content without truncation or omission comments.")

class AutoFixResponse(BaseModel):
    explanation: str = Field(description="A clear 2-3 sentence explanation of the root cause and why this fix resolves it.")
    regression_test: str = Field(description="A complete pytest test function or file content verifying the fix so it never regresses.")
    regression_test_path: str = Field(description="Filepath where the regression test should be saved (e.g. 'tests/test_autofix_issue.py')")
    files: list[ModifiedFile] = Field(description="List of modified source files.")

def run_cmd(cmd, check=True):
    print(f"[ci-auto-fixer] Executing: {' '.join(cmd)}")
    res = subprocess.run(cmd, capture_output=True, text=True)
    if check and res.returncode != 0:
        print(f"[ci-auto-fixer] Error: Command {' '.join(cmd)} failed.")
        print(f"Stdout: {res.stdout}")
        print(f"Stderr: {res.stderr}")
        sys.exit(res.returncode)
    return res.stdout.strip()

def get_failed_job_logs(repo, run_id, token):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    url = f"https://api.github.com/repos/{repo}/actions/runs/{run_id}/jobs"
    print(f"[ci-auto-fixer] Fetching jobs from: {url}")
    r = requests.get(url, headers=headers)
    r.raise_for_status()
    jobs_data = r.json()

    failed_jobs = [j for j in jobs_data.get("jobs", []) if j.get("conclusion") == "failure"]
    print(f"[ci-auto-fixer] Found {len(failed_jobs)} failed jobs.")

    logs = []
    for job in failed_jobs:
        job_id = job.get("id")
        job_name = job.get("name")
        log_url = f"https://api.github.com/repos/{repo}/actions/jobs/{job_id}/logs"
        log_r = requests.get(log_url, headers=headers)
        if log_r.status_code == 200:
            logs.append(f"=== Job: {job_name} ===\n{log_r.text}")
        else:
            print(f"[ci-auto-fixer] Warning: Failed to fetch logs for job {job_name}: Status {log_r.status_code}")

    return "\n\n".join(logs)

def scan_for_files(logs):
    patterns = [
        r"(?:app|blueprints|tests|utils|templates|scripts|services|static|dashboard)/[\w/\.-]+"
    ]
    files = set()
    for pattern in patterns:
        for match in re.findall(pattern, logs):
            if os.path.isfile(match):
                files.add(match)

    try:
        recent = run_cmd(["git", "diff", "--name-only", "HEAD~1"], check=False)
        for filepath in recent.splitlines():
            if os.path.isfile(filepath):
                files.add(filepath)
    except Exception as e:
        print(f"[ci-auto-fixer] Note: Could not fetch recent git changes: {e}")

    return list(files)

def verify_patch_locally():
    """
    CTO GUARDRAIL 2: LOCAL SELF-VERIFICATION GATE
    Runs pytest on the active repository with the patch applied.
    Returns True only if all tests pass.
    """
    print("[ci-auto-fixer] Running local verification suite (pytest)...")
    pytest_bin = "./venv/bin/pytest" if os.path.exists("./venv/bin/pytest") else "pytest"
    res = subprocess.run([pytest_bin, "-q", "--maxfail=1"], capture_output=True, text=True)
    if res.returncode == 0:
        print("[ci-auto-fixer] Verification passed! All tests green.")
        return True
    else:
        print(f"[ci-auto-fixer] Verification FAILED with exit code {res.returncode}.")
        print(f"Stdout:\n{res.stdout[-1500:] if res.stdout else ''}")
        print(f"Stderr:\n{res.stderr[-1500:] if res.stderr else ''}")
        return False

def create_pull_request(repo, token, head_branch, base_branch, title, body):
    """Opens a GitHub Pull Request via the REST API."""
    url = f"https://api.github.com/repos/{repo}/pulls"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    payload = {
        "title": title,
        "head": head_branch,
        "base": base_branch,
        "body": body,
        "maintainer_can_modify": True,
        "draft": True,  # SEC-M10: AI-written fixes always need a human review
    }
    r = requests.post(url, headers=headers, json=payload)
    if r.status_code in [200, 201]:
        pr_data = r.json()
        print(f"[ci-auto-fixer] Pull Request created successfully: {pr_data.get('html_url')}")
        return pr_data.get('html_url')
    else:
        print(f"[ci-auto-fixer] Error opening Pull Request: {r.status_code} - {r.text}")
        return None

def main():
    gemini_api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    github_token = os.environ.get("GITHUB_TOKEN")
    run_id = os.environ.get("RUN_ID")
    repo = os.environ.get("REPO")
    base_branch = os.environ.get("BRANCH", "main")

    # ─────────────────────────────────────────────────────────────────────────
    # CTO GUARDRAIL 3: CIRCUIT BREAKER / INFINITE LOOP PREVENTION
    # ─────────────────────────────────────────────────────────────────────────
    if base_branch.startswith("autofix/"):
        print(f"[ci-auto-fixer] Branch '{base_branch}' is an auto-fix branch. Aborting to prevent infinite loops.")
        sys.exit(0)

    try:
        last_author = run_cmd(["git", "log", "-1", "--pretty=format:%an"], check=False)
        if "github-actions" in last_author.lower():
            print(f"[ci-auto-fixer] Last commit author was '{last_author}'. Aborting to prevent recursive loops.")
            sys.exit(0)
    except Exception:
        pass

    if not gemini_api_key:
        print("[ci-auto-fixer] Warning: GEMINI_API_KEY not set. Skipping auto-fix.")
        sys.exit(0)

    if not github_token or not run_id or not repo:
        print("[ci-auto-fixer] Error: GITHUB_TOKEN, RUN_ID, or REPO environment variables are missing.")
        sys.exit(1)

    # 1. Fetch failure logs
    try:
        logs = get_failed_job_logs(repo, run_id, github_token)
    except Exception as e:
        print(f"[ci-auto-fixer] Error fetching logs: {e}")
        sys.exit(1)

    if not logs:
        print("[ci-auto-fixer] No failed job logs found. Exiting.")
        sys.exit(0)

    truncated_logs = logs[-50000:] if len(logs) > 50000 else logs

    # 2. Gather context files
    relevant_files = scan_for_files(truncated_logs)
    print(f"[ci-auto-fixer] Identified {len(relevant_files)} context files: {relevant_files}")

    file_contexts = []
    for filepath in relevant_files:
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                file_contexts.append(f"--- File: {filepath} ---\n{f.read()}")
        except Exception as e:
            print(f"[ci-auto-fixer] Could not read {filepath}: {e}")

    files_context_str = "\n\n".join(file_contexts)

    # 3. Prompt Gemini
    prompt = f"""
You are the TutorTrack AI Automated Remediation Engine. A test or CI check has failed.
Your job is to analyze the failure logs, identify the root cause, and produce:
1. A concise, professional explanation.
2. An automated regression test that reproduces the bug and guarantees it will never recur.
3. The complete, corrected file contents for each source file that needs fixing.

CRITICAL INSTRUCTIONS:
- You MUST provide complete file content. No placeholders, no `...` omissions.
- Do NOT touch database migrations or financial calculation files unless strictly necessary.
- Follow defensive coding practices: catch specific exceptions, avoid regressions, keep changes minimal.

Failure Logs:
```
{truncated_logs}
```

Relevant Codebase Files:
```
{files_context_str}
```
"""

    print("[ci-auto-fixer] Requesting diagnosis and remediation from Gemini...")
    client = genai.Client(api_key=gemini_api_key)
    try:
        response = client.models.generate_content(
            model=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"),
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=AutoFixResponse,
                temperature=0.1,
            ),
        )
        result = json.loads(response.text)
    except Exception as e:
        print(f"[ci-auto-fixer] Gemini request failed or invalid JSON: {e}")
        sys.exit(1)

    explanation = result.get("explanation", "")
    regression_test = result.get("regression_test", "")
    regression_test_path = result.get("regression_test_path", f"tests/test_autofix_run_{run_id}.py")
    files_to_fix = result.get("files", [])

    print(f"[ci-auto-fixer] Explanation: {explanation}")

    if not files_to_fix and not regression_test:
        print("[ci-auto-fixer] No files proposed. Exiting.")
        sys.exit(0)

    # 4. Check Blacklist Guardrail
    for file_info in files_to_fix:
        filepath = file_info.get("path", "")
        if is_blacklisted(filepath):
            print(f"[ci-auto-fixer] BLOCKED: Proposed patch touches blacklisted path '{filepath}'.")
            print("[ci-auto-fixer] High-risk mission-critical zone. Refusing automated merge. Human review required.")
            sys.exit(0)

    # 5. Apply fixes to disk
    applied_files = []
    for file_info in files_to_fix:
        filepath = os.path.normpath(file_info.get("path", ""))
        content = file_info.get("content", "")
        if filepath.startswith("/") or filepath.startswith(".."):
            continue

        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        applied_files.append(filepath)
        print(f"[ci-auto-fixer] Applied fix to: {filepath}")

    # Write regression test if provided
    if regression_test:
        regression_test_path = os.path.normpath(regression_test_path)
        if not regression_test_path.startswith("/") and not regression_test_path.startswith(".."):
            os.makedirs(os.path.dirname(regression_test_path), exist_ok=True)
            with open(regression_test_path, "w", encoding="utf-8") as f:
                f.write(regression_test)
            applied_files.append(regression_test_path)
            print(f"[ci-auto-fixer] Wrote regression test to: {regression_test_path}")

    # 6. Run Local Self-Verification Gate
    if not verify_patch_locally():
        print("[ci-auto-fixer] Self-verification failed! Reverting all changes to leave repository clean.")
        run_cmd(["git", "checkout", "--", "."])
        run_cmd(["git", "clean", "-fd"])
        sys.exit(1)

    # 7. Commit & Open Pull Request
    autofix_branch = f"autofix/run-{run_id}"
    print(f"[ci-auto-fixer] Creating isolated branch: {autofix_branch}...")
    run_cmd(["git", "config", "--global", "user.name", "github-actions[bot]"])
    run_cmd(["git", "config", "--global", "user.email", "github-actions[bot]@users.noreply.github.com"])
    run_cmd(["git", "checkout", "-b", autofix_branch])
    run_cmd(["git", "add", "."])

    commit_msg = f"autofix: resolve CI failures in run {run_id}\n\nExplanation:\n{explanation}"
    run_cmd(["git", "commit", "-m", commit_msg])

    print(f"[ci-auto-fixer] Pushing {autofix_branch} to origin...")
    run_cmd(["git", "push", "-u", "origin", autofix_branch])

    pr_title = f"autofix: resolve CI failures in workflow run #{run_id}"
    pr_body = f"""## 🛠️ Automated CI Remediation

**Triggered by failed CI run**: `#{run_id}` on `{base_branch}`

### 📋 Root Cause Diagnosis
{explanation}

### 📂 Files Modified
{chr(10).join(f"- `{f}`" for f in applied_files)}

### ✅ Local Verification Passed
The proposed changes and newly generated regression test passed local test suite execution before this PR was opened.

---
*Created automatically by TutorTrack Self-Healing Bot. Review the diff and merge when ready.*
"""

    create_pull_request(repo, github_token, autofix_branch, base_branch, pr_title, pr_body)
    print("[ci-auto-fixer] Autonomous remediation workflow completed successfully!")

if __name__ == "__main__":
    main()
