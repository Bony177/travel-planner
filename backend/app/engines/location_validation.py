
import math


# Google Places categories that may indicate a business or service
# rather than an actual sightseeing attraction.
NON_ATTRACTION_CATEGORIES = {
    "travel_agency",
    "tourist_information_center",
    "real_estate_agency",
    "lodging",
    "restaurant",
    "cafe",
    "store"
}


def calculate_distance_meters(lat1, lon1, lat2, lon2):
    """
    Calculate straight-line distance between two coordinates
    using the Haversine formula.
    """

    earth_radius = 6371000

    lat1 = math.radians(lat1)
    lon1 = math.radians(lon1)
    lat2 = math.radians(lat2)
    lon2 = math.radians(lon2)

    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(delta_lon / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return earth_radius * c


def validate_locations(locations, duplicate_radius_m=100):
    """
    Validate enriched attraction records.

    Checks:
    1. Missing or invalid coordinates.
    2. Duplicate Google Place IDs.
    3. Different places with suspiciously close coordinates.
    4. Categories that may represent businesses or services.

    All locations are preserved.
    Suspicious records receive validation flags.
    """

    if not locations:
        raise ValueError("No locations provided for validation.")

    if duplicate_radius_m < 0:
        raise ValueError("Duplicate radius cannot be negative.")

    validated_locations = []

    # Make copies so the original records are not modified.
    for location in locations:
        record = dict(location)
        record["validation_flags"] = []
        record["validation_status"] = "passed"
        validated_locations.append(record)

    # -----------------------------------------
    # 1. Check missing or invalid coordinates
    # -----------------------------------------

    for location in validated_locations:

        latitude = location.get("latitude")
        longitude = location.get("longitude")

        if latitude is None or longitude is None:
            location["validation_flags"].append(
                "missing_coordinates"
            )
            continue

        try:
            latitude = float(latitude)
            longitude = float(longitude)

            if (
                not math.isfinite(latitude)
                or not math.isfinite(longitude)
                or not -90 <= latitude <= 90
                or not -180 <= longitude <= 180
            ):
                location["validation_flags"].append(
                    "invalid_coordinates"
                )

        except (TypeError, ValueError):
            location["validation_flags"].append(
                "invalid_coordinates"
            )

    # -----------------------------------------
    # 2. Detect duplicate Google Place IDs
    # -----------------------------------------

    place_id_map = {}

    for index, location in enumerate(validated_locations):

        place_id = location.get("place_id")

        if not place_id:
            continue

        if place_id in place_id_map:
            previous_index = place_id_map[place_id]

            validated_locations[index]["validation_flags"].append(
                "duplicate_place_id"
            )

            validated_locations[previous_index]["validation_flags"].append(
                "duplicate_place_id"
            )

        else:
            place_id_map[place_id] = index

    # -----------------------------------------
    # 3. Detect suspiciously close coordinates
    # -----------------------------------------

    for i in range(len(validated_locations)):

        first = validated_locations[i]

        if (
            "missing_coordinates" in first["validation_flags"]
            or "invalid_coordinates" in first["validation_flags"]
        ):
            continue

        for j in range(i + 1, len(validated_locations)):

            second = validated_locations[j]

            if (
                "missing_coordinates" in second["validation_flags"]
                or "invalid_coordinates" in second["validation_flags"]
            ):
                continue

            distance = calculate_distance_meters(
                float(first["latitude"]),
                float(first["longitude"]),
                float(second["latitude"]),
                float(second["longitude"])
            )

            if distance <= duplicate_radius_m:

                first["validation_flags"].append(
                    f"near_duplicate_location:{second.get('name')}"
                )

                second["validation_flags"].append(
                    f"near_duplicate_location:{first.get('name')}"
                )

    # -----------------------------------------
    # 4. Flag suspicious business categories
    # -----------------------------------------

    for location in validated_locations:

        categories = set(location.get("category") or [])

        suspicious_categories = categories.intersection(
            NON_ATTRACTION_CATEGORIES
        )

        if suspicious_categories:
            location["validation_flags"].append(
                "non_attraction_category:"
                + ", ".join(sorted(suspicious_categories))
            )

    # -----------------------------------------
    # 5. Assign validation status
    # -----------------------------------------

    for location in validated_locations:

        if location["validation_flags"]:
            location["validation_status"] = "review"

    passed_count = sum(
        location["validation_status"] == "passed"
        for location in validated_locations
    )

    flagged_count = len(validated_locations) - passed_count

    return {
        "total_locations": len(validated_locations),
        "passed_count": passed_count,
        "flagged_count": flagged_count,
        "locations": validated_locations
    }
