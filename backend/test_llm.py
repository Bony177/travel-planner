
from app.agents.llm_client import LLMClient


llm = LLMClient()

response = llm.generate_text(
    prompt="""
    A user wants a relaxed 3-day trip to Munnar.

    They enjoy:
    - Waterfalls
    - Photography
    - Nature

    They prefer minimal travelling.

    Explain how ATLAS should approach planning this trip.
    """,

    system_instruction="""
    You are the AI assistant of ATLAS,
    an intelligent AI-powered travel planning system.

    Give practical and concise travel planning suggestions.
    """
)

print("\nATLAS AI")
print("=" * 50)
print(response)
