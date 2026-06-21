import os
from dotenv import load_dotenv
import google.generativeai as genai

# Load environment variables
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    print("[!] GEMINI_API_KEY not found in your .env file.")
    exit(1)

print(f"[*] Configuring Gemini API with key: {api_key[:8]}...{api_key[-4:] if len(api_key) > 4 else ''}")
genai.configure(api_key=api_key)

try:
    print("[*] Requesting list of supported models from Google...")
    models = list(genai.list_models())
    print("\n[+] Successfully connected! Available models for your API key:")
    for m in models:
        if "generateContent" in m.supported_generation_methods:
            # Strip the 'models/' prefix for readability
            model_id = m.name.replace("models/", "")
            print(f"  - {model_id} ({m.display_name})")
except Exception as e:
    print(f"\n[!] Error calling Gemini API: {e}")
