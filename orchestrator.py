import os
import sys
import subprocess
import json

class TutorTrackOrchestrator:
    def __init__(self):
        self.state_path = os.path.join("tests", "data", "shared_state.json")
        self.bots_dir = os.path.join("tests", "bots")
        self.ensure_state_exists()

    def ensure_state_exists(self):
        os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
        if not os.path.exists(self.state_path):
            with open(self.state_path, "w") as f:
                json.dump({}, f)

    def clear_state(self):
        with open(self.state_path, "w") as f:
            json.dump({}, f)
        print("Orchestrator: Shared state cleared.")

    def run_bot(self, bot_name):
        spec_file = os.path.join(self.bots_dir, f"{bot_name}.bot.spec.ts")
        if not os.path.exists(spec_file):
            print(f"Orchestrator Error: Bot '{bot_name}' not found at {spec_file}")
            return False

        print(f"\n--- Orchestrator: Starting {bot_name.upper()} Bot ---")
        try:
            # Run playwright test for this specific bot
            process = subprocess.Popen(
                ["npx", "playwright", "test", spec_file, "--reporter=list"],
                env={**os.environ, "APP_ENV": "testing", "CI": "1"},
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1
            )
            
            for line in process.stdout:
                print(f"[{bot_name}] {line}", end="")
                
            process.wait()
            
            if process.returncode == 0:
                print(f"Orchestrator: {bot_name.upper()} Bot completed successfully.")
                
                # Trigger Design Bot Audit
                self.trigger_design_audit(bot_name)
                return True
            else:
                print(f"Orchestrator Error: {bot_name.upper()} Bot failed with exit code {process.returncode}.")
                return False
        except Exception as e:
            print(f"Orchestrator Exception: {str(e)}")
            return False

    def trigger_design_audit(self, bot_name):
        """Trigger the DesignBot using the last URL from shared state."""
        try:
            if not os.path.exists(self.state_path):
                return

            with open(self.state_path, "r") as f:
                state = json.load(f)
            
            last_url = state.get("last_url")
            if not last_url:
                print(f"Orchestrator: No 'last_url' found for {bot_name} audit.")
                return

            # Call DesignBot
            print(f"Orchestrator: Triggering Design Audit for {last_url}...")
            # Use the venv python
            python_path = os.path.join("venv", "bin", "python")
            design_script = os.path.join("scripts", "design_bot.py")
            
            # Start web server in background
            server_process = subprocess.Popen(
                [python_path, "wsgi.py"],
                env={**os.environ, "APP_ENV": "testing", "TEST_SECRET_KEY": "super_secret_test_key_2026", "ENABLE_MOCK_OAUTH": "true", "IS_PULL_REQUEST": "true"},
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            import time
            time.sleep(3) # Wait for server to start
            
            try:
                subprocess.run([python_path, design_script, last_url], check=False)
            finally:
                server_process.terminate()
                server_process.wait()
            
        except Exception as e:
            print(f"Orchestrator: Design Audit failed: {e}")

    def execute_command(self, command):
        command = command.lower()
        
        if "full system check" in command:
            self.clear_state()
            # Order matters: Admin -> Teacher -> Student -> Parent
            # Actually, Student needs to go first to generate a code if we want to link them?
            # Let's do: Admin -> Student (Capture Code) -> Teacher (Link Student) -> Parent (Claim Student)
            sequence = ["admin", "student", "teacher", "parent"]
            for bot in sequence:
                success = self.run_bot(bot)
                if not success:
                    print(f"Orchestrator: Sequence halted due to failure in '{bot}'.")
                    break
        
        elif "run onboarding" in command:
            # Specific flow for linking a new student
            self.clear_state()
            sequence = ["student", "teacher", "parent"]
            for bot in sequence:
                success = self.run_bot(bot)
                if not success:
                    break
        
        elif "check admin" in command:
            self.run_bot("admin")
        
        elif "check teacher" in command:
            self.run_bot("teacher")
            
        else:
            print(f"Orchestrator: Unknown command '{command}'")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python orchestrator.py \"[command]\"")
        sys.exit(1)
    
    orchestrator = TutorTrackOrchestrator()
    orchestrator.execute_command(sys.argv[1])
