
from app.agents.llm_client import LLMClient
from app.agents.clarification_handler import (
    get_missing_required_fields,
    build_clarification_message
)
llm = LLMClient()

user_request = """
I want to visit Munnar.
I love exploring waterfalls, taking cinematic photographs,
trying local food and discovering hidden places.
I prefer a peaceful vacation without rushing around.
"""

system_instruction = """
You are the Preference Interpreter of ATLAS.

Understand the user's natural language travel request
and extract structured trip preferences.

RULES:

1. Extract only information explicitly provided or
   reasonably implied by the user's wording.

2. Identify interests from their meaning.
   Do not restrict interests to predefined keywords.

3. Interpret travel style:
   - relaxed: peaceful, chill, slow-paced, no rushing.
   - balanced: a reasonable mix of activities and rest.
   - packed: cover many places and maximise sightseeing.

4. Interpret travel preference:
   - minimal: avoid unnecessary or long journeys.
   - moderate: reasonable travel between locations.
   - flexible: willing to travel farther.

5. Do not invent destination, duration, budget
   or traveller count.

6. Return null for missing nullable fields.
   Return an empty list if no interests are provided.

7. Follow the supplied output schema exactly.
"""

print("\nATLAS — PREFERENCE INTERPRETER")
print("=" * 45)

preferences = llm.generate_structured(
    prompt=user_request,
    system_instruction=system_instruction
)

print("\nEXTRACTED PREFERENCES:")
print(preferences.model_dump_json(indent=2))

print("\nVALIDATION SUCCESSFUL!")

print("\nATLAS — CLARIFICATION CHECK")
print("=" * 45)

missing = get_missing_required_fields(preferences)

if missing:
    print("Additional information required.")

    question = build_clarification_message(missing)

    print("\nATLAS ASKS:")
    print(question)

else:
    print("All required information available.")
    print("Ready to start trip planning!")
