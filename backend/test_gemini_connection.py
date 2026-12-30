import os

import pytest
from dotenv import load_dotenv

load_dotenv(".env")

pytestmark = pytest.mark.skipif(
    os.getenv("ATLAS_RUN_LIVE_TESTS") != "1",
    reason="Live Gemini connection test requires ATLAS_RUN_LIVE_TESTS=1.",
)


def test_gemini_connection():
    from google import genai
    from google.genai import types

    api_key = os.getenv("GEMINI_API_KEY")
    assert api_key, "GEMINI_API_KEY is missing from backend/.env"
    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=15000,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    response = client.models.generate_content(
        model=model,
        contents="Say hello to ATLAS in one sentence.",
    )
    assert response.text
