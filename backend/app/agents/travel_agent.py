
from google.genai import types

from app.agents.llm_client import LLMClient

from app.tools.location_tools import (
    search_attractions_tool,
    group_locations_tool
)


# =====================================================
# TOOL 1: DISCOVER ATTRACTIONS
# =====================================================

search_attractions_declaration = types.FunctionDeclaration(
    name="search_attractions_tool",
    description=(
        "Search Google Places for real tourist attractions "
        "in a given destination. Returns names, coordinates, "
        "categories, ratings and other location information."
    ),
    parameters_json_schema={
        "type": "object",
        "properties": {
            "destination": {
                "type": "string",
                "description": "The destination to search, e.g. Munnar."
            }
        },
        "required": ["destination"]
    }
)


# =====================================================
# TOOL 2: GROUP NEARBY ATTRACTIONS
# =====================================================

group_locations_declaration = types.FunctionDeclaration(
    name="group_locations_tool",
    description=(
        "Group the attractions already discovered by ATLAS "
        "based on geographical proximity. Use this after "
        "search_attractions_tool has discovered attractions."
    ),
    parameters_json_schema={
        "type": "object",
        "properties": {
            "radius_km": {
                "type": "number",
                "description": "Maximum neighbourhood radius in kilometres."
            },
            "min_samples": {
                "type": "integer",
                "description": "Minimum nearby points required for a cluster."
            }
        }
    }
)


# =====================================================
# COMBINE GEMINI TOOLS
# =====================================================

atlas_tools = types.Tool(
    function_declarations=[
        search_attractions_declaration,
        group_locations_declaration
    ]
)


# =====================================================
# PYTHON TOOL EXECUTION
# =====================================================

def execute_tool(function_name, arguments, discovered_attractions):

    if function_name == "search_attractions_tool":
    
        attractions = search_attractions_tool(
            destination=arguments["destination"]
        )

        discovered_attractions.clear()
        discovered_attractions.extend(attractions)

        return {
            "total_attractions": len(attractions),
            "attractions": attractions
        }

    elif function_name == "group_locations_tool":

        if not discovered_attractions:
            raise ValueError(
                "Discover attractions before grouping locations."
            )

        return group_locations_tool(
            locations=discovered_attractions,
            radius_km=arguments.get("radius_km", 5),
            min_samples=arguments.get("min_samples", 2)
        )

    else:
        raise ValueError(f"Unknown tool: {function_name}")


# =====================================================
# ATLAS AGENT
# =====================================================

def run_agent(user_request: str):

    llm = LLMClient()

    discovered_attractions = []

    # Initial user message
    contents = [
        types.Content(
            role="user",
            parts=[
                types.Part.from_text(text=user_request)
            ]
        )
    ]

    # ATLAS system instructions
    system_instruction = """
    You are ATLAS, an intelligent travel planning agent.

    You have two tools:

    1. search_attractions_tool:
       Discovers real tourist attractions.

    2. group_locations_tool:
       Groups previously discovered attractions geographically.

    First discover attractions before grouping them.
    Never invent attraction data.
    Use the tools when required.

    After receiving tool results, evaluate them and decide
    whether another tool is needed.

    If a tool returns an error, evaluate the error and
    decide whether you can recover or need to explain
    the problem to the user.

    When you have enough information, provide a short summary.
    """

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        tools=[atlas_tools]
    )

    # Initial Gemini request
    response = llm.client.models.generate_content(
        model=llm.model,
        contents=contents,
        config=config
    )

    # =================================================
    # AGENT EXECUTION LOOP
    # =================================================

    max_iterations = 5
    iteration = 0

    while response.function_calls and iteration < max_iterations:

        iteration += 1

        print(f"\nAGENT ITERATION: {iteration}/{max_iterations}")

        # Preserve Gemini's function-call message
        model_content = response.candidates[0].content
        contents.append(model_content)

        for function_call in response.function_calls:

            print("\nGEMINI REQUESTED:", function_call.name)

            arguments = dict(function_call.args or {})

            try:

                # Execute the selected Python tool
                result = execute_tool(
                    function_name=function_call.name,
                    arguments=arguments,
                    discovered_attractions=discovered_attractions
                )

                function_response = {
                    "result": result
                }

                print("TOOL EXECUTED:", function_call.name)

            except Exception as error:

                # Send the error back to Gemini
                function_response = {
                    "error": str(error)
                }

                print(
                    "TOOL FAILED:",
                    function_call.name,
                    str(error)
                )

            # Prepare tool response
            function_response_part = (
                types.Part.from_function_response(
                    name=function_call.name,
                    response=function_response
                )
            )

            # Append tool result to conversation
            contents.append(
                types.Content(
                    role="user",
                    parts=[function_response_part]
                )
            )

        # Send results back to Gemini for evaluation
        response = llm.client.models.generate_content(
            model=llm.model,
            contents=contents,
            config=config
        )

    # =================================================
    # FINAL RESPONSE
    # =================================================

    if response.function_calls:

        print("\nWARNING: Maximum agent iterations reached.")
        print("ATLAS stopped to prevent an endless tool-calling loop.")

        return None

    print("\nATLAS FINAL RESPONSE")
    print("=" * 50)

    print(response.text)

    return response.text
