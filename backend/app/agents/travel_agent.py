
from pprint import pprint

from google.genai import types

from app.agents.llm_client import LLMClient

from app.tools.location_tools import (
    search_attractions_tool,
    group_locations_tool
)

from app.tools.itinerary_tools import (
    allocate_days_tool,
    optimize_day_route_tool
)

from app.engines.location_validation import validate_locations


# =====================================================
# DEFAULT GROUPING SETTINGS
# =====================================================

DEFAULT_RADIUS_KM = 5
DEFAULT_MIN_SAMPLES = 2
DEFAULT_MAX_CLUSTER_DIAMETER_KM = 3


# =====================================================
# TOOL 1: DISCOVER ATTRACTIONS
# =====================================================

search_attractions_declaration = types.FunctionDeclaration(
    name="search_attractions_tool",
    description=(
        "Search Google Places for real tourist attractions "
        "in a destination. Returns names, Place IDs, coordinates, "
        "categories and other location information."
    ),
    parameters_json_schema={
        "type": "object",
        "properties": {
            "destination": {
                "type": "string",
                "description": "Destination to search, e.g. Munnar."
            }
        },
        "required": ["destination"]
    }
)


# =====================================================
# TOOL 2: VALIDATE ATTRACTION DATA
# =====================================================

validate_locations_declaration = types.FunctionDeclaration(
    name="validate_locations_tool",
    description=(
        "Validate all discovered attractions. Detect missing or "
        "invalid coordinates, duplicate Place IDs, nearby locations "
        "and non-attraction categories. Returns flags without "
        "deleting any locations. Call after searching."
    ),
    parameters_json_schema={
        "type": "object",
        "properties": {}
    }
)


# =====================================================
# TOOL 3: APPLY GEMINI'S VALIDATION DECISIONS
# =====================================================

apply_location_decisions_declaration = types.FunctionDeclaration(
    name="apply_location_decisions_tool",
    description=(
        "Apply your decisions to every flagged attraction after "
        "examining the validation results. For each flagged location, "
        "choose keep, exclude or review. Passed locations are kept "
        "automatically. Only locations marked keep will proceed "
        "to geographical grouping."
    ),
    parameters_json_schema={
        "type": "object",
        "properties": {
            "decisions": {
                "type": "array",
                "description": (
                    "A decision for every flagged attraction. "
                    "Use its exact Google Place ID."
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "place_id": {
                            "type": "string",
                            "description": "Exact Google Place ID."
                        },
                        "decision": {
                            "type": "string",
                            "enum": ["keep", "exclude", "review"]
                        },
                        "reason": {
                            "type": "string",
                            "description": "Explain the decision."
                        }
                    },
                    "required": [
                        "place_id",
                        "decision",
                        "reason"
                    ]
                }
            }
        },
        "required": ["decisions"]
    }
)


# =====================================================
# TOOL 4: GROUP NEARBY ATTRACTIONS
# =====================================================

group_locations_declaration = types.FunctionDeclaration(
    name="group_locations_tool",
    description=(
        "Group approved attractions geographically using DBSCAN "
        "and complete-linkage clustering. DBSCAN identifies "
        "neighbouring attractions. Complete linkage then splits "
        "clusters whose maximum pairwise geographic distance "
        "exceeds the configured maximum cluster diameter."
    ),
    parameters_json_schema={
        "type": "object",
        "properties": {
            "radius_km": {
                "type": "number",
                "description": (
                    "DBSCAN neighbourhood radius in kilometres. "
                    "Default is 5."
                )
            },
            "min_samples": {
                "type": "integer",
                "description": (
                    "Minimum points required for a DBSCAN cluster. "
                    "Default is 2."
                )
            },
            "max_cluster_diameter_km": {
                "type": "number",
                "description": (
                    "Maximum allowed pairwise straight-line distance "
                    "between any two attractions in a final cluster. "
                    "Default is 3 kilometres."
                )
            }
        }
    }
)


# =====================================================
# TOOL 5: ALLOCATE ATTRACTIONS ACROSS DAYS
# =====================================================

allocate_days_declaration = types.FunctionDeclaration(
    name="allocate_days_tool",
    description=(
        "Allocate approved and geographically grouped attractions "
        "across the requested number of travel days. Respect the "
        "daily sightseeing time limit."
    ),
    parameters_json_schema={
        "type": "object",
        "properties": {
            "number_of_days": {
                "type": "integer",
                "description": "Number of travel days."
            },
            "daily_limit_minutes": {
                "type": "integer",
                "description": "Maximum sightseeing minutes per day."
            }
        },
        "required": ["number_of_days"]
    }
)


# =====================================================
# TOOL 6: OPTIMIZE DAILY ROUTE
# =====================================================

optimize_day_route_declaration = types.FunctionDeclaration(
    name="optimize_day_route_tool",
    description=(
        "Calculate an efficient driving route for an allocated day. "
        "Returns ordered attractions, driving distance and duration. "
        "Call once for every allocated day."
    ),
    parameters_json_schema={
        "type": "object",
        "properties": {
            "day_number": {
                "type": "integer",
                "description": "Travel day to optimise."
            }
        },
        "required": ["day_number"]
    }
)


# =====================================================
# COMBINE GEMINI TOOLS
# =====================================================

atlas_tools = types.Tool(
    function_declarations=[
        search_attractions_declaration,
        validate_locations_declaration,
        apply_location_decisions_declaration,
        group_locations_declaration,
        allocate_days_declaration,
        optimize_day_route_declaration
    ]
)


# =====================================================
# ALLOCATION DEBUG HELPER
# =====================================================

def print_allocation_debug(
    grouping_result: dict,
    allocation_result: dict,
    planning_attractions: list
):

    print("\n")
    print("=" * 60)
    print("ATLAS DAY ALLOCATION DEBUG")
    print("=" * 60)

    print("\nTOTAL APPROVED ATTRACTIONS:")
    print(len(planning_attractions))

    print("\nGEOGRAPHIC GROUPING RESULT:")
    pprint(grouping_result)

    print("\nCOMPLETE ALLOCATION RESULT:")
    pprint(allocation_result)

    days = allocation_result.get("days", [])

    print("\n" + "=" * 60)
    print("DAILY ALLOCATION SUMMARY")
    print("=" * 60)

    allocated_count = 0

    for day in days:

        day_number = day.get("day", "Unknown")
        locations = day.get("locations", [])

        total_duration = day.get("total_duration_minutes")

        if total_duration is None:
            total_duration = day.get("total_duration")

        if total_duration is None:
            total_duration = sum(
                location.get(
                    "visit_duration",
                    location.get("duration_minutes", 0)
                )
                for location in locations
            )

        allocated_count += len(locations)

        print(f"\nDAY {day_number}")
        print("-" * 40)

        print(
            f"Sightseeing duration: {total_duration} minutes"
        )

        print(
            f"Number of attractions: {len(locations)}"
        )

        print("Locations:")

        for location in locations:

            name = location.get("name", "Unknown")

            duration = location.get(
                "visit_duration",
                location.get("duration_minutes", "Unknown")
            )

            cluster_index = location.get(
                "source_cluster_index",
                "Not available"
            )

            print(
                f" - {name} | "
                f"Duration: {duration} minutes | "
                f"Source cluster: {cluster_index}"
            )

    print("\n" + "=" * 60)
    print("ALLOCATION STATISTICS")
    print("=" * 60)

    print("Approved attractions:", len(planning_attractions))
    print("Allocated attractions:", allocated_count)

    unallocated = allocation_result.get(
        "unallocated_locations", []
    )

    print("Unallocated attractions:", len(unallocated))

    print("\nUNALLOCATED LOCATIONS:")
    pprint(unallocated)

    split_clusters = allocation_result.get(
        "split_clusters", []
    )

    print("\nSPLIT CLUSTERS:")
    pprint(split_clusters)

    print(
        "Total split clusters:",
        allocation_result.get(
            "total_split_clusters",
            len(split_clusters)
            if isinstance(split_clusters, list)
            else "Not available"
        )
    )

    print(
        "\nAllocation complete:",
        allocation_result.get("is_complete")
    )

    print("=" * 60)
    print("END OF ALLOCATION DEBUG")
    print("=" * 60)


# =====================================================
# PYTHON TOOL EXECUTION
# =====================================================

def execute_tool(
    function_name,
    arguments,
    discovered_attractions,
    planning_attractions,
    validation_result,
    decisions_applied,
    grouping_result,
    allocation_result
):

    # -------------------------------------------------
    # TOOL 1: SEARCH ATTRACTIONS
    # -------------------------------------------------

    if function_name == "search_attractions_tool":

        attractions = search_attractions_tool(
            destination=arguments["destination"]
        )

        print("\n========== ATTRACTION SEARCH ==========")
        print("Total attractions:", len(attractions))

        for attraction in attractions:
            print(
                attraction["name"],
                "| Latitude:", attraction["latitude"],
                "| Longitude:", attraction["longitude"]
            )

        print("=======================================\n")

        discovered_attractions.clear()
        discovered_attractions.extend(attractions)

        return {
            "total_attractions": len(attractions),
            "attractions": attractions
        }

    # -------------------------------------------------
    # TOOL 2: VALIDATE LOCATIONS
    # -------------------------------------------------

    elif function_name == "validate_locations_tool":

        if not discovered_attractions:
            raise ValueError(
                "Search attractions before validating locations."
            )

        result = validate_locations(
            locations=discovered_attractions
        )

        print("\n========== ATLAS VALIDATION ==========")
        print("Total:", result["total_locations"])
        print("Passed:", result["passed_count"])
        print("Flagged:", result["flagged_count"])

        print("\n========== FLAGGED LOCATIONS ==========")

        for location in result["locations"]:

            if location["validation_status"] == "review":

                print("\nName:", location["name"])
                print("Place ID:", location.get("place_id"))

                for flag in location["validation_flags"]:
                    print(" -", flag)

        print("======================================\n")

        return result

    # -------------------------------------------------
    # TOOL 3: APPLY GEMINI'S DECISIONS
    # -------------------------------------------------

    elif function_name == "apply_location_decisions_tool":

        if not validation_result:
            raise ValueError(
                "Validate attractions before applying decisions."
            )

        flagged_locations = [
            location
            for location in validation_result["locations"]
            if location["validation_status"] == "review"
        ]

        decisions = arguments.get("decisions", [])

        decision_map = {}

        for item in decisions:

            place_id = item["place_id"]

            if place_id in decision_map:
                raise ValueError(
                    f"Duplicate decision for Place ID: {place_id}"
                )

            if item["decision"] not in [
                "keep", "exclude", "review"
            ]:
                raise ValueError(
                    f"Invalid decision: {item['decision']}"
                )

            decision_map[place_id] = item

        flagged_ids = {
            location["place_id"]
            for location in flagged_locations
        }

        supplied_ids = set(decision_map.keys())

        if flagged_ids != supplied_ids:

            missing = flagged_ids - supplied_ids
            unknown = supplied_ids - flagged_ids

            raise ValueError(
                f"Decision mismatch. Missing IDs: {missing}. "
                f"Unexpected IDs: {unknown}."
            )

        planning_attractions.clear()

        kept = []
        excluded = []
        held_for_review = []

        for location in validation_result["locations"]:

            if location["validation_status"] == "passed":

                planning_attractions.append(location)
                kept.append(location["name"])

                continue

            place_id = location["place_id"]
            decision = decision_map[place_id]

            decision_type = decision["decision"]
            reason = decision["reason"]

            location["ai_decision"] = decision_type
            location["ai_decision_reason"] = reason

            if decision_type == "keep":

                planning_attractions.append(location)
                kept.append(location["name"])

            elif decision_type == "exclude":

                excluded.append({
                    "name": location["name"],
                    "reason": reason
                })

            elif decision_type == "review":

                held_for_review.append({
                    "name": location["name"],
                    "reason": reason
                })

        print("\n========== ATLAS AI DECISIONS ==========")

        print("Automatically retained:", len(kept))
        print("Excluded:", len(excluded))
        print("Held for review:", len(held_for_review))

        print("\nEXCLUDED LOCATIONS:")

        for location in excluded:
            print(
                "-",
                location["name"],
                "|",
                location["reason"]
            )

        print("\nHELD FOR REVIEW:")

        for location in held_for_review:
            print(
                "-",
                location["name"],
                "|",
                location["reason"]
            )

        print("========================================\n")

        return {
            "total_approved_for_planning": len(
                planning_attractions
            ),
            "kept": kept,
            "excluded": excluded,
            "held_for_review": held_for_review,
            "message": (
                "Validation decisions applied. Only approved "
                "locations will proceed to grouping."
            )
        }

    # -------------------------------------------------
    # TOOL 4: GROUP LOCATIONS
    # -------------------------------------------------

    elif function_name == "group_locations_tool":

        if not planning_attractions:
            raise ValueError(
                "No approved attractions are available for grouping."
            )

        if not decisions_applied:
            raise ValueError(
                "Apply validation decisions before grouping."
            )

        radius_km = arguments.get(
            "radius_km",
            DEFAULT_RADIUS_KM
        )

        min_samples = arguments.get(
            "min_samples",
            DEFAULT_MIN_SAMPLES
        )

        max_cluster_diameter_km = arguments.get(
            "max_cluster_diameter_km",
            DEFAULT_MAX_CLUSTER_DIAMETER_KM
        )

        print("\n========== GROUPING PARAMETERS ==========")
        print("DBSCAN radius:", radius_km, "km")
        print("Minimum samples:", min_samples)
        print(
            "Maximum cluster diameter:",
            max_cluster_diameter_km,
            "km"
        )
        print("==========================================\n")

        result = group_locations_tool(
            locations=planning_attractions,
            radius_km=radius_km,
            min_samples=min_samples,
            max_cluster_diameter_km=max_cluster_diameter_km
        )

        print("\n========== GEOGRAPHIC GROUPING ==========")
        pprint(result)
        print("==========================================\n")

        return result

    # -------------------------------------------------
    # TOOL 5: ALLOCATE DAYS
    # -------------------------------------------------

    elif function_name == "allocate_days_tool":

        if not grouping_result:
            raise ValueError(
                "Group attractions before allocating travel days."
            )

        number_of_days = arguments["number_of_days"]

        daily_limit = arguments.get(
            "daily_limit_minutes", 360
        )

        if number_of_days <= 0:
            raise ValueError(
                "Number of travel days must be greater than zero."
            )

        if daily_limit <= 0:
            raise ValueError(
                "Daily sightseeing limit must be greater than zero."
            )

        result = allocate_days_tool(
            grouping_result=grouping_result,
            number_of_days=number_of_days,
            daily_limit_minutes=daily_limit
        )

        return result

    # -------------------------------------------------
    # TOOL 6: OPTIMIZE DAILY ROUTE
    # -------------------------------------------------

    elif function_name == "optimize_day_route_tool":

        if not allocation_result:
            raise ValueError(
                "Allocate attractions before optimizing routes."
            )

        day_number = arguments["day_number"]

        selected_day = next(
            (
                day for day in allocation_result["days"]
                if day["day"] == day_number
            ),
            None
        )

        if selected_day is None:
            raise ValueError(
                f"Day {day_number} was not found."
            )

        route_result = optimize_day_route_tool(
            locations=selected_day["locations"]
        )

        print(f"\n========== DAY {day_number} ROUTE ==========")
        pprint(route_result)
        print("============================================\n")

        return {
            "day": day_number,
            **route_result
        }

    else:
        raise ValueError(
            f"Unknown tool: {function_name}"
        )


# =====================================================
# ATLAS AGENT
# =====================================================

def run_agent(user_request: str):

    llm = LLMClient()

    # -------------------------------------------------
    # AGENT STATE
    # -------------------------------------------------

    discovered_attractions = []
    planning_attractions = []

    validation_result = None
    decisions_applied = False

    grouping_result = None
    allocation_result = None

    # -------------------------------------------------
    # INITIAL USER MESSAGE
    # -------------------------------------------------

    contents = [
        types.Content(
            role="user",
            parts=[
                types.Part.from_text(text=user_request)
            ]
        )
    ]

    # -------------------------------------------------
    # SYSTEM INSTRUCTIONS
    # -------------------------------------------------

    system_instruction = """
    You are ATLAS, an intelligent autonomous travel planning agent.

    You have six tools:

    1. search_attractions_tool
       Discovers real attractions using Google Places.

    2. validate_locations_tool
       Checks discovered locations for suspicious data,
       nearby locations, invalid coordinates and categories.

    3. apply_location_decisions_tool
       Applies your decisions to flagged locations.

    4. group_locations_tool
       Groups approved attractions geographically using
       DBSCAN followed by complete-linkage clustering.

    5. allocate_days_tool
       Allocates attractions across travel days.

    6. optimize_day_route_tool
       Optimizes the driving route for each day.

    STRICT EXECUTION ORDER:

    STEP 1:
    Search for attractions.

    STEP 2:
    Validate every discovered attraction.

    STEP 3:
    Carefully inspect the validation results.

    STEP 4:
    Call apply_location_decisions_tool and provide a decision
    for EVERY flagged location.

    Choose one of three decisions:

    - keep: Retain the attraction for itinerary planning.
    - exclude: Remove it from automatic itinerary planning.
    - review: Hold it back for the user to review manually.

    DECISION GUIDELINES:

    A nearby-location warning does not automatically prove
    that two attractions are duplicates.

    Compare names, categories, available addresses and coordinates.

    If two records clearly represent the same physical attraction,
    keep the more credible or informative record and exclude
    the redundant listing.

    Do not exclude a genuine attraction just because another
    attraction is nearby.

    A travel agency, hotel, restaurant or information centre
    should not be included as a sightseeing attraction unless
    it independently offers a genuine tourist experience.

    If you cannot confidently decide, choose review.

    Never invent information about a location.

    STEP 5:
    Group only the approved attractions.

    Use these default geographic grouping parameters:

    - DBSCAN radius: 5 kilometres.
    - Minimum samples: 2.
    - Maximum cluster diameter: 3 kilometres.

    IMPORTANT DISTINCTION:

    DBSCAN radius determines the neighbourhood distance
    used to discover nearby groups.

    Maximum cluster diameter determines the maximum
    pairwise straight-line distance allowed inside
    a final sightseeing cluster.

    These are two different constraints.

    Complete linkage must split oversized DBSCAN clusters.
    Do not treat the DBSCAN radius as the maximum final
    cluster diameter.

    STEP 6:
    Allocate grouped attractions across the requested days.

    STEP 7:
    Optimize the route for EVERY allocated day.
    Call optimize_day_route_tool once per day.

    IMPORTANT:

    Never skip validation decisions.
    Never group the original unfiltered search results.
    Never allocate attractions before grouping.
    Never optimize routes before allocation.

    Python tools perform all geographical calculations,
    allocation and route calculations.

    Evaluate tool results before proceeding.

    Do not invent route distances, travel durations or attraction data.

    Once all days are processed, provide a clear final itinerary.

    Include:
    - Ordered attractions for each day.
    - Sightseeing duration.
    - Driving duration.
    - Driving distance.
    - Locations held for manual review, if any.
    """

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        tools=[atlas_tools]
    )

    # -------------------------------------------------
    # INITIAL GEMINI REQUEST
    # -------------------------------------------------

    response = llm.client.models.generate_content(
        model=llm.model,
        contents=contents,
        config=config
    )

    # =================================================
    # AGENT EXECUTION LOOP
    # =================================================

    max_iterations = 15
    iteration = 0

    while response.function_calls and iteration < max_iterations:

        iteration += 1

        print(
            f"\nAGENT ITERATION: {iteration}/{max_iterations}"
        )

        model_content = response.candidates[0].content
        contents.append(model_content)

        for function_call in response.function_calls:

            function_name = function_call.name

            print("\nGEMINI REQUESTED:", function_name)

            arguments = dict(function_call.args or {})

            try:

                result = execute_tool(
                    function_name=function_name,
                    arguments=arguments,
                    discovered_attractions=discovered_attractions,
                    planning_attractions=planning_attractions,
                    validation_result=validation_result,
                    decisions_applied=decisions_applied,
                    grouping_result=grouping_result,
                    allocation_result=allocation_result
                )

                # -------------------------------------
                # UPDATE AGENT STATE
                # -------------------------------------

                if function_name == "search_attractions_tool":

                    validation_result = None
                    decisions_applied = False

                    planning_attractions.clear()
                    grouping_result = None
                    allocation_result = None

                elif function_name == "validate_locations_tool":

                    validation_result = result
                    decisions_applied = False

                    planning_attractions.clear()
                    grouping_result = None
                    allocation_result = None

                elif function_name == "apply_location_decisions_tool":

                    decisions_applied = True

                    grouping_result = None
                    allocation_result = None

                elif function_name == "group_locations_tool":

                    grouping_result = result
                    allocation_result = None

                elif function_name == "allocate_days_tool":

                    allocation_result = result

                    # ---------------------------------
                    # PRINT ALLOCATION DEBUG INFORMATION
                    # ---------------------------------

                    print_allocation_debug(
                        grouping_result=grouping_result,
                        allocation_result=allocation_result,
                        planning_attractions=planning_attractions
                    )

                function_response = {
                    "result": result
                }

                print(
                    "TOOL EXECUTED:",
                    function_name
                )

            except Exception as error:

                function_response = {
                    "error": str(error)
                }

                print(
                    "TOOL FAILED:",
                    function_name,
                    str(error)
                )

            # -----------------------------------------
            # SEND TOOL RESULT BACK TO GEMINI
            # -----------------------------------------

            function_response_part = (
                types.Part.from_function_response(
                    name=function_name,
                    response=function_response
                )
            )

            contents.append(
                types.Content(
                    role="user",
                    parts=[function_response_part]
                )
            )

        # ---------------------------------------------
        # GEMINI EVALUATES THE RESULTS
        # ---------------------------------------------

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
        print("ATLAS stopped to prevent an endless tool loop.")

        return None

    print("\nATLAS FINAL RESPONSE")
    print("=" * 50)

    print(response.text)

    return response.text
