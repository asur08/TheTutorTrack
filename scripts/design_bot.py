import os
import sys
import base64
import json
import asyncio
from playwright.async_api import async_playwright
from google import genai
from google.genai import types
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class DesignBot:
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            print("🚨 FAIL: GEMINI_API_KEY not found in .env")
            sys.exit(1)
        
        self.client = genai.Client(api_key=self.api_key)
        self.base_url = "http://127.0.0.1:5000" # Default local flask port
        
    async def capture_screenshots(self, route):
        url = f"{self.base_url}{route}" if route.startswith("/") else route
        
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            page = await browser.new_page()
            
            # Desktop Capture
            await page.set_viewport_size({"width": 1920, "height": 1080})
            await page.goto(url, wait_until="networkidle")
            desktop_path = "tests/screenshots/desktop_last.png"
            os.makedirs("tests/screenshots", exist_ok=True)
            await page.screenshot(path=desktop_path, full_page=True)
            
            # Mobile Capture
            await page.set_viewport_size({"width": 390, "height": 844})
            # Reload or just resize? Reloading is safer for responsive logic
            await page.goto(url, wait_until="networkidle")
            mobile_path = "tests/screenshots/mobile_last.png"
            await page.screenshot(path=mobile_path, full_page=True)
            
            await browser.close()
            return desktop_path, mobile_path

    def analyze_visuals(self, desktop_path, mobile_path):
        # Read images
        with open(desktop_path, "rb") as f:
            desktop_data = base64.b64encode(f.read()).decode("utf-8")
        with open(mobile_path, "rb") as f:
            mobile_data = base64.b64encode(f.read()).decode("utf-8")

        prompt = """
        You are a Visual QA Engineer. Analyze these two screenshots (Desktop 1920x1080 and Mobile 390x844) of the same web page.
        Identify the following:
        1. Layout breaks (overlapping elements, text overflow, elements cut off).
        2. Responsive issues (sidebar behavior on mobile, horizontal scrolling on mobile, scaling issues).
        3. "Naked" HTML (missing CSS, default blue links/black text on white without any styling, unstyled buttons).
        
        Output ONLY a JSON object with the following structure:
        {
          "status": "PASS" | "WARNING" | "FAIL",
          "findings": [
            {
              "severity": "WARNING" | "FAIL",
              "element": "Name of the element",
              "issue": "Description of the issue"
            }
          ]
        }
        
        If there are no issues, status should be PASS and findings should be an empty list.
        """

        response = self.client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[
                types.Part.from_bytes(data=base64.b64decode(desktop_data), mime_type="image/png"),
                types.Part.from_bytes(data=base64.b64decode(mobile_data), mime_type="image/png"),
                prompt
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
            )
        )
        
        try:
            # Handle potential markdown wrappers in response
            text = response.text.strip()
            if text.startswith("```json"):
                text = text[7:-3].strip()
            return json.loads(text)
        except Exception as e:
            return {
                "status": "FAIL",
                "findings": [{"severity": "FAIL", "element": "System", "issue": f"Failed to parse Vision API response: {str(e)}"}]
            }

    def report(self, result):
        status = result.get("status", "FAIL")
        findings = result.get("findings", [])
        
        if status == "PASS":
            print("\n✅ PASS: No visual regressions detected.")
        elif status == "WARNING":
            print("\n⚠️ WARNING: Minor visual inconsistencies detected.")
            for f in findings:
                print(f"   - {f['element']}: {f['issue']}")
        else:
            print("\n🚨 FAIL: Critical layout or styling issues detected!")
            for f in findings:
                prefix = "🚨 FAIL" if f['severity'] == "FAIL" else "⚠️ WARNING"
                print(f"   {prefix}: {f['element']} - {f['issue']}")
        print("-" * 50)

    async def run_audit(self, route):
        print(f"\n--- 🤖 Design Bot: Auditing {route} ---")
        desktop, mobile = await self.capture_screenshots(route)
        result = self.analyze_visuals(desktop, mobile)
        self.report(result)
        return result

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python design_bot.py <route_or_url>")
        sys.exit(1)
    
    bot = DesignBot()
    asyncio.run(bot.run_audit(sys.argv[1]))
