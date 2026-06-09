#!/usr/bin/env python3
import os
import sys
import json
from pydantic import BaseModel, Field
from dotenv import load_dotenv

load_dotenv()

# Insert scripts folder to import or write mock classes
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Import classes to verify structure
from scripts.ci_auto_fixer import ModifiedFile, AutoFixResponse

def test_gemini_client():
    gemini_api_key = os.environ.get("GEMINI_API_KEY")
    if not gemini_api_key:
        print("GEMINI_API_KEY not set. Skipping Gemini connection test.")
        return False
        
    try:
        from google import genai
        from google.genai import types
        
        client = genai.Client(api_key=gemini_api_key)
        print("Successfully initialized Google GenAI client.")
        
        # Test prompt
        prompt = """
        You are verifying connectivity and schema parsing.
        Return a single mock modification to 'scratch/test_generated_file.txt' containing 'Hello from Auto Fixer!'
        """
        
        print("Sending test request to Gemini...")
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=AutoFixResponse,
                temperature=0.1,
            ),
        )
        
        result = json.loads(response.text)
        print("Parsed response successfully:")
        print(json.dumps(result, indent=2))
        
        # Check generated values
        assert "files" in result
        assert len(result["files"]) > 0
        assert result["files"][0]["path"] == "scratch/test_generated_file.txt"
        assert "Hello from Auto Fixer!" in result["files"][0]["content"]
        print("Verification SUCCESS: Gemini responded with correct structured schema!")
        return True
    except Exception as e:
        print(f"Verification FAILED with error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    test_gemini_client()
