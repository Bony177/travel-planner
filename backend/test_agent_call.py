from google.genai import types

from app.agents.llm_client import LLMClient
from app.agents.travel_agent import atlas_tools


llm = LLMClient()

response = llm.client.models.generate_content(
    model=llm.model,

    contents=(
        "I want to plan a 3-day trip to Munnar. "
        "Find real tourist attractions before creating the itinerary. "
        "Use the appropriate tool to discover them."
    ),

    config=types.GenerateContentConfig(
        system_instruction=(
            "You are ATLAS, an intelligent travel planning agent. "
            "You have access to tools for discovering and grouping "
            "real tourist attractions. Use the attraction discovery "
            "tool when real location information is required. "
            "Never invent attraction data."
        ),

        tools=[atlas_tools]
    )
)


print("\nATLAS — GEMINI FUNCTION CALL TEST")
print("=" * 50)

if response.function_calls:

    for function_call in response.function_calls:

        print("\nGEMINI REQUESTED A TOOL!")
        print("Function:", function_call.name)
        print("Arguments:", function_call.args)

else:

    print("\nGEMINI RESPONSE:")
    print(response.text)