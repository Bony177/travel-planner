from app.agents.travel_agent import atlas_tools

print("ATLAS — GEMINI TOOL DECLARATIONS")
print("=" * 45)

for function in atlas_tools.function_declarations:
    print(f"\nTool: {function.name}")
    print(f"Description: {function.description}")

print("\nTOOL DECLARATIONS SUCCESSFUL!")