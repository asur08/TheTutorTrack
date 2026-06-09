#!/usr/bin/env python3
import os
import sys
import re
import json
import subprocess
import requests
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

class ModifiedFile(BaseModel):
    path: str = Field(description="The relative filepath of the modified file in the repository (e.g. 'app/models/user.py')")
    content: str = Field(description="The full, corrected, and complete content of the file. Do NOT include placeholders, comments indicating omission, or truncated sections.")

class AutoFixResponse(BaseModel):
    explanation: str = Field(description="A brief explanation of why the CI run failed and how the proposed changes resolve it.")
    files: list[ModifiedFile] = Field(description="The list of files that were modified to resolve the failures.")

def run_cmd(cmd, check=True):
    print(f"Executing: {' '.join(cmd)}")
    res = subprocess.run(cmd, capture_output=True, text=True)
    if check and res.returncode != 0:
        print(f"Error: Command {' '.join(cmd)} failed.")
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
    
    # 1. Get jobs for the workflow run
    url = f"https://api.github.com/repos/{repo}/actions/runs/{run_id}/jobs"
    print(f"Fetching jobs from: {url}")
    r = requests.get(url, headers=headers)
    r.raise_for_status()
    jobs_data = r.json()
    
    failed_jobs = []
    for job in jobs_data.get("jobs", []):
        if job.get("conclusion") == "failure":
            failed_jobs.append(job)
            
    print(f"Found {len(failed_jobs)} failed jobs.")
    
    logs = []
    for job in failed_jobs:
        job_id = job.get("id")
        job_name = job.get("name")
        log_url = f"https://api.github.com/repos/{repo}/actions/jobs/{job_id}/logs"
        print(f"Fetching logs for job '{job_name}' (ID: {job_id}) from: {log_url}")
        
        # Requests automatically follows redirect
        log_r = requests.get(log_url, headers=headers)
        if log_r.status_code == 200:
            logs.append(f"=== Job: {job_name} ===\n{log_r.text}")
        else:
            print(f"Failed to fetch logs for job {job_name}: Status {log_r.status_code}")
            
    return "\n\n".join(logs)

def scan_for_files(logs):
    # Scan logs for references to files in common repository directories
    patterns = [
        r"(?:app|blueprints|tests|utils|templates|scripts|migrations|static|dashboard)/[\w/\.-]+"
    ]
    files = set()
    for pattern in patterns:
        matches = re.findall(pattern, logs)
        for match in matches:
            if os.path.isfile(match):
                files.add(match)
                
    # Also add files from recent git commit
    try:
        recent_changes = run_cmd(["git", "diff", "--name-only", "HEAD~1"], check=False)
        for filepath in recent_changes.splitlines():
            if os.path.isfile(filepath):
                files.add(filepath)
    except Exception as e:
        print(f"Could not fetch recent changes from git: {e}")
        
    return list(files)

def main():
    gemini_api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    github_token = os.environ.get("GITHUB_TOKEN")
    run_id = os.environ.get("RUN_ID")
    repo = os.environ.get("REPO")
    
    if not gemini_api_key:
        print("Warning: GEMINI_API_KEY (or GOOGLE_API_KEY) environment variable is not set.")
        print("Please add GEMINI_API_KEY to your GitHub Repository Secrets to enable the CI Auto Fixer bot.")
        sys.exit(0)
        
    if not github_token or not run_id or not repo:
        print("Error: GITHUB_TOKEN, RUN_ID, or REPO environment variables are missing.")
        sys.exit(1)
        
    # 1. Fetch failure logs
    try:
        logs = get_failed_job_logs(repo, run_id, github_token)
    except Exception as e:
        print(f"Error fetching job logs: {e}")
        sys.exit(1)
        
    if not logs:
        print("No failed job logs could be downloaded. Exiting.")
        sys.exit(0)
        
    # Limit logs size to prevent huge prompts
    truncated_logs = logs[-50000:] if len(logs) > 50000 else logs
    
    # 2. Scan for relevant files to provide context
    relevant_files = scan_for_files(truncated_logs)
    print(f"Found {len(relevant_files)} relevant files for context: {relevant_files}")
    
    file_contexts = []
    for filepath in relevant_files:
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
            file_contexts.append(f"--- File: {filepath} ---\n{content}")
        except Exception as e:
            print(f"Could not read {filepath}: {e}")
            
    files_context_str = "\n\n".join(file_contexts)
    
    # 3. Prompt Gemini
    prompt = f"""
You are an AI automated coding assistant. You are running in a CI environment and a test run has failed.
Your task is to analyze the failure logs, find the bug in the code, and propose a clean, correct fix.

Here are the failure logs from the GitHub Actions run:
```
{truncated_logs}
```

Here are the contents of the files that were modified recently or mentioned in the logs:
```
{files_context_str}
```

Please analyze the failure and generate the corrected versions of the files that need fixing.
You must return a structured response containing:
1. An explanation of what went wrong and how you fixed it.
2. A list of objects containing the path of each modified file and its FULL, COMPLETE corrected content. Do not truncate the file content or leave placeholders.
"""

    print("Sending prompt to Gemini...")
    client = genai.Client(api_key=gemini_api_key)
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=AutoFixResponse,
                temperature=0.2,
            ),
        )
    except Exception as e:
        print(f"Gemini API request failed: {e}")
        sys.exit(1)
        
    try:
        result = json.loads(response.text)
        explanation = result.get("explanation", "")
        files_to_fix = result.get("files", [])
    except Exception as e:
        print(f"Failed to parse Gemini response as JSON: {e}")
        print("Raw response text:")
        print(response.text)
        sys.exit(1)
        
    print(f"Explanation: {explanation}")
    
    if not files_to_fix:
        print("No files modified. Exiting without making changes.")
        sys.exit(0)
        
    # 4. Write fixes to disk
    for file_info in files_to_fix:
        filepath = file_info.get("path")
        content = file_info.get("content")
        
        if not filepath or not content:
            continue
            
        print(f"Applying fix to: {filepath}")
        # Safeguard: ensure path is relative and within repo
        filepath = os.path.normpath(filepath)
        if filepath.startswith("/") or filepath.startswith(".."):
            print(f"Warning: Skipped unsafe path {filepath}")
            continue
            
        # Create directories if they do not exist
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
            
    # 5. Commit and Push fixes back to GitHub
    print("Committing and pushing changes...")
    run_cmd(["git", "config", "--global", "user.name", "github-actions[bot]"])
    run_cmd(["git", "config", "--global", "user.email", "github-actions[bot]@users.noreply.github.com"])
    run_cmd(["git", "add", "."])
    
    # Check if there are actual changes to commit
    diff_status = subprocess.run(["git", "diff", "--cached", "--quiet"])
    if diff_status.returncode == 0:
        print("No changes detected in git diff. Nothing to commit.")
        sys.exit(0)
        
    run_cmd(["git", "commit", "-m", f"auto-fix: resolve CI failures in run {run_id}\n\nExplanation:\n{explanation}"])
    
    branch = os.environ.get("BRANCH", "main")
    run_cmd(["git", "push", "origin", f"HEAD:{branch}"])
    print("Successfully pushed auto-fix commit!")

if __name__ == "__main__":
    main()
