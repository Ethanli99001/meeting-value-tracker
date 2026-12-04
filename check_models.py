"""
Show which Gemini models your API key can use, and which one the app would pick.

    python check_models.py
"""
from dotenv import load_dotenv

load_dotenv()

import ai  # noqa: E402

if __name__ == "__main__":
    if not ai.api_key():
        raise SystemExit("GEMINI_API_KEY is not set. Copy .env.example to .env and add your key.")
    names = ai.list_models()
    print(f"{len(names)} models support text generation with your key:")
    for n in sorted(names):
        print("  " + n)
    print(f"\nConfigured in .env: {ai.model_name()}")
    print(f"Auto-pick if that one is not available: {ai.pick_model(names)}")