
import os
from dotenv import load_dotenv
from google import genai
from google.genai import types, errors

load_dotenv(".env")

api_key = os.getenv("GEMINI_API_KEY")
model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

if not api_key:
    raise ValueError("API key missing!")

print("Connecting to Gemini...", flush=True)

client = genai.Client(
    api_key=api_key,
    http_options=types.HttpOptions(
        timeout=15000,
        retry_options=types.HttpRetryOptions(
            attempts=1
        )
    )
)

try:
    response = client.models.generate_content(
        model=model,
        contents="Say hello to ATLAS in one sentence."
    )

    print("\nSUCCESS!")
    print(response.text)

except errors.APIError as e:
    print("\nGEMINI API ERROR")
    print("Status:", e.code)
    print("Message:", e.message)

except Exception as e:
    print("\nCONNECTION ERROR")
    print(type(e).__name__, str(e))
