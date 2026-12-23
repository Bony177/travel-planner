
def allocate_days(
    grouping_result,
    number_of_days,
    daily_limit_minutes=360
):
    """
    Allocate attractions across travel days while prioritizing
    geographical cluster cohesion and balancing sightseeing time.

    Strategy:
    1. Calculate the total sightseeing duration of each cluster.
    2. Sort clusters from largest to smallest.
    3. Allocate entire clusters to days using Best Fit Decreasing.
    4. If a cluster cannot fit into any day, split it into
       individual attractions and allocate what fits.
    5. Preserve source cluster information for route planning.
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

    # Prepare clusters with their total sightseeing duration.
    prepared_clusters = []

    for cluster_index, cluster in enumerate(clusters):

        locations = cluster.get("locations", [])

        if not locations:
            continue

        cluster_locations = []

        for location in locations:

            cluster_locations.append({
                "location": location,
                "duration": get_duration(location),
                "cluster_index": cluster_index
            })

        total_duration = sum(
            item["duration"] for item in cluster_locations
        )

        prepared_clusters.append({
            "cluster_index": cluster_index,
            "locations": cluster_locations,
            "total_duration": total_duration
        })

    if not prepared_clusters:
        raise ValueError("No attractions found inside the clusters.")

    # Process geographically larger clusters first.
    prepared_clusters.sort(
        key=lambda cluster: cluster["total_duration"],
        reverse=True
    )

    # Create travel days.
    days = [
        {
            "day": day_number,
            "locations": [],
            "total_visit_minutes": 0,
            "source_clusters": []
        }
        for day_number in range(1, number_of_days + 1)
    ]

    unallocated_locations = []

    def add_location(day, item):

        location = dict(item["location"])

        location["source_cluster_index"] = item["cluster_index"]

        day["locations"].append(location)

        day["total_visit_minutes"] += item["duration"]

        if item["cluster_index"] not in day["source_clusters"]:
            day["source_clusters"].append(item["cluster_index"])

    # Allocate clusters, prioritizing keeping them intact.
    for cluster in prepared_clusters:

        cluster_locations = cluster["locations"]
        cluster_duration = cluster["total_duration"]

        suitable_days = [
            day for day in days
            if (
                day["total_visit_minutes"] + cluster_duration
                <= daily_limit_minutes
            )
        ]

        if suitable_days:

            # Keep the entire cluster together.
            selected_day = min(
                suitable_days,
                key=lambda day: (
                    daily_limit_minutes
                    - day["total_visit_minutes"]
                    - cluster_duration
                )
            )

            for item in cluster_locations:
                add_location(selected_day, item)

        else:

            # No day can accommodate the complete cluster.
            # Split it into individual attractions.
            cluster_locations.sort(
                key=lambda item: item["duration"],
                reverse=True
            )

            for item in cluster_locations:

                suitable_days = [
                    day for day in days
                    if (
                        day["total_visit_minutes"] + item["duration"]
                        <= daily_limit_minutes
                    )
                ]

                if not suitable_days:
                    unallocated_locations.append(item["location"])
                    continue

                selected_day = min(
                    suitable_days,
                    key=lambda day: (
                        daily_limit_minutes
                        - day["total_visit_minutes"]
                        - item["duration"]
                    )
                )

                add_location(selected_day, item)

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

    # Remove unused days.
    days = [
        day for day in days
        if day["locations"]
    ]

    # Calculate cluster distribution.
    split_clusters = {}

    for day in days:
        for cluster_index in day["source_clusters"]:
            split_clusters.setdefault(cluster_index, []).append(
                day["day"]
            )

    split_cluster_indices = [
        cluster_index
        for cluster_index, assigned_days in split_clusters.items()
        if len(assigned_days) > 1
    ]

    return {
        "number_of_days": number_of_days,
        "daily_limit_minutes": daily_limit_minutes,
        "days": days,
        "unallocated_locations": unallocated_locations,
        "total_unallocated": len(unallocated_locations),
        "is_complete": len(unallocated_locations) == 0,
        "split_clusters": split_cluster_indices,
        "total_split_clusters": len(split_cluster_indices)
    }
