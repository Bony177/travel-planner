
import os
import json

from dotenv import load_dotenv
from google import genai
from google.genai import types
from app.schemas.trip_preferences import TripPreferences


load_dotenv()


class LLMClient:

    def __init__(self):

        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise ValueError("GEMINI_API_KEY missing from .env")

        self.model = os.getenv("GEMINI_MODEL")

        if not self.model:
            raise ValueError("GEMINI_MODEL missing from .env")

        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=30000,
                retry_options=types.HttpRetryOptions(
                    attempts=2
                )
            )
        )

    def generate_text(
        self,
        prompt: str,
        system_instruction: str | None = None
    ) -> str:

        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction
            )
        )

        if not response.text:
            raise RuntimeError("LLM returned an empty response")

        return response.text
    def generate_structured(
        self,
        prompt: str,
        system_instruction: str | None = None
    ) -> TripPreferences:

        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                response_schema=TripPreferences
            )
        )

        if not response.text:
            raise RuntimeError("LLM returned an empty response")

        return TripPreferences.model_validate_json(response.text)    

    def generate_json(
        self,
        prompt: str,
        system_instruction: str | None = None
    ) -> dict:
        """Generate a JSON object for agent data that is not TripPreferences."""
        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
            )
        )
        if not response.text:
            raise RuntimeError("LLM returned an empty response")
        try:
            parsed = json.loads(response.text)
        except json.JSONDecodeError as error:
            raise RuntimeError("LLM returned malformed JSON") from error
        if not isinstance(parsed, dict):
            raise RuntimeError("LLM JSON response must be an object")
        return parsed