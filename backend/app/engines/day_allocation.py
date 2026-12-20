
def allocate_days(
    grouping_result,
    number_of_days,
    daily_limit_minutes=360
):
    """
    Allocate attractions across travel days using
    Best Fit Decreasing (BFD).

    Larger attractions are allocated first.
    Every day respects the sightseeing time limit.
    """

    if number_of_days <= 0:
        raise ValueError("Number of days must be greater than zero.")

    if daily_limit_minutes <= 0:
        raise ValueError("Daily limit must be greater than zero.")

    clusters = grouping_result.get("clusters", [])

    if not clusters:
        raise ValueError("No attraction clusters available.")

    def get_duration(location):
        duration = location.get("visit_duration")

        if duration is None or duration <= 0:
            return 60

        return duration

    # Collect all attractions while retaining their cluster information.
    all_locations = []

    for cluster_index, cluster in enumerate(clusters):

        for location in cluster["locations"]:

            all_locations.append({
                "location": location,
                "duration": get_duration(location),
                "cluster_index": cluster_index
            })

    # Sort attractions from longest visit to shortest visit.
    all_locations.sort(
        key=lambda item: item["duration"],
        reverse=True
    )

    # Create empty travel days.
    days = [
        {
            "day": day_number,
            "locations": [],
            "total_visit_minutes": 0
        }
        for day_number in range(1, number_of_days + 1)
    ]

    unallocated_locations = []

    # Allocate each attraction using Best Fit Decreasing.
    for item in all_locations:

        location = item["location"]
        duration = item["duration"]
        cluster_index = item["cluster_index"]

        suitable_days = [
            day for day in days
            if day["total_visit_minutes"] + duration
            <= daily_limit_minutes
        ]

        if not suitable_days:
            unallocated_locations.append(location)
            continue

        # Choose the day with the least remaining capacity.
        selected_day = min(
            suitable_days,
            key=lambda day: (
                daily_limit_minutes
                - day["total_visit_minutes"]
                - duration
            )
        )

        allocated_location = dict(location)

        # Preserve the original geographical cluster.
        allocated_location["source_cluster_index"] = cluster_index

        selected_day["locations"].append(allocated_location)

        selected_day["total_visit_minutes"] += duration

    # Prepare daily summaries.
    for day in days:

        day["total_locations"] = len(day["locations"])

        day["total_visit_hours"] = round(
            day["total_visit_minutes"] / 60,
            2
        )

        day["remaining_minutes"] = (
            daily_limit_minutes - day["total_visit_minutes"]
        )

        day["exceeds_daily_limit"] = (
            day["total_visit_minutes"] > daily_limit_minutes
        )
    # Remove unused travel days.
    days = [
       day for day in days
       if day["locations"]
  ]    
    return {
        "number_of_days": number_of_days,
        "daily_limit_minutes": daily_limit_minutes,
        "days": days,
        "unallocated_locations": unallocated_locations,
        "total_unallocated": len(unallocated_locations),
        "is_complete": len(unallocated_locations) == 0
    }
