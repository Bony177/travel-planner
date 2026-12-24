def allocate_days(
    grouping_result,
    number_of_days,
    daily_limit_minutes=360,
):
    """
    Allocate attractions across travel days with cluster-aware optimization.

    For small plans, the engine exhaustively compares deterministic
    day/unallocated assignments and optimizes:
    1. number of allocated attractions,
    2. number of complete geographic clusters,
    3. fewest split clusters,
    4. balanced sightseeing loads.

    Larger plans use a deterministic cluster-first fallback.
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

    prepared_clusters = []
    flattened = []
    for cluster_index, cluster in enumerate(clusters):
        locations = cluster.get("locations", [])
        if not locations:
            continue
        items = []
        for location in locations:
            item = {
                "location": location,
                "duration": get_duration(location),
                "cluster_index": cluster_index,
            }
            items.append(item)
            flattened.append(item)
        prepared_clusters.append({
            "cluster_index": cluster_index,
            "locations": items,
            "total_duration": sum(item["duration"] for item in items),
        })

    if not prepared_clusters:
        raise ValueError("No attractions found inside the clusters.")

    durations = [item["duration"] for item in flattened]
    cluster_indices = [item["cluster_index"] for item in flattened]
    item_count = len(flattened)

    def empty_days():
        return [
            {
                "day": day_number,
                "locations": [],
                "total_visit_minutes": 0,
                "source_clusters": [],
            }
            for day_number in range(1, number_of_days + 1)
        ]

    def add_location(day, item):
        location = dict(item["location"])
        location["source_cluster_index"] = item["cluster_index"]
        day["locations"].append(location)
        day["total_visit_minutes"] += item["duration"]
        if item["cluster_index"] not in day["source_clusters"]:
            day["source_clusters"].append(item["cluster_index"])

    def greedy_fallback():
        days = empty_days()
        unallocated = []

        for prepared in sorted(
            prepared_clusters,
            key=lambda cluster: (
                -cluster["total_duration"],
                cluster["cluster_index"],
            ),
        ):
            items = sorted(
                prepared["locations"],
                key=lambda item: (
                    -item["duration"],
                    item["location"].get("place_id")
                    or item["location"].get("name", ""),
                ),
            )
            cluster_duration = prepared["total_duration"]
            suitable = [
                day for day in days
                if day["total_visit_minutes"] + cluster_duration <= daily_limit_minutes
            ]
            if suitable:
                selected = min(
                    suitable,
                    key=lambda day: (
                        daily_limit_minutes - day["total_visit_minutes"] - cluster_duration,
                        day["day"],
                    ),
                )
                for item in items:
                    add_location(selected, item)
                continue

            for item in items:
                suitable = [
                    day for day in days
                    if day["total_visit_minutes"] + item["duration"] <= daily_limit_minutes
                ]
                if not suitable:
                    unallocated.append(dict(item["location"]))
                    continue
                selected = min(
                    suitable,
                    key=lambda day: (
                        daily_limit_minutes - day["total_visit_minutes"] - item["duration"],
                        day["day"],
                    ),
                )
                add_location(selected, item)

        return days, unallocated

    def evaluate(assignments):
        loads = [0] * number_of_days
        selected_count = 0
        for item_index, day_index in enumerate(assignments):
            if day_index is not None:
                selected_count += 1
                loads[day_index] += durations[item_index]

        cluster_members = {}
        for item_index, cluster_index in enumerate(cluster_indices):
            cluster_members.setdefault(cluster_index, []).append(item_index)

        full_clusters = 0
        split_clusters = 0
        for cluster_index, member_indices in cluster_members.items():
            assigned_days = {
                assignments[item_index]
                for item_index in member_indices
                if assignments[item_index] is not None
            }
            selected_members = sum(
                assignments[item_index] is not None
                for item_index in member_indices
            )
            if selected_members == len(member_indices) and len(assigned_days) == 1:
                full_clusters += 1
            elif len(assigned_days) > 1:
                split_clusters += 1

        mean_load = sum(loads) / number_of_days
        balance_variance = sum(
            (load - mean_load) ** 2
            for load in loads
        )
        return (
            selected_count,
            full_clusters,
            -split_clusters,
            -max(loads),
            -balance_variance,
        ), loads

    def optimize_assignments():
        if item_count > 22:
            return None

        assignments = [None] * item_count
        best_score = None
        best_assignments = None

        def search(item_index):
            nonlocal best_score, best_assignments
            if item_index == item_count:
                score, _ = evaluate(assignments)
                if best_score is None or score > best_score:
                    best_score = score
                    best_assignments = list(assignments)
                return

            assigned_load = [0] * number_of_days
            for previous_index in range(item_index):
                day_index = assignments[previous_index]
                if day_index is not None:
                    assigned_load[day_index] += durations[previous_index]

            for day_index in range(number_of_days):
                if assigned_load[day_index] + durations[item_index] <= daily_limit_minutes:
                    assignments[item_index] = day_index
                    search(item_index + 1)

            assignments[item_index] = None
            search(item_index + 1)

        search(0)
        return best_assignments

    optimized = optimize_assignments()
    if optimized is None:
        days, unallocated_locations = greedy_fallback()
    else:
        days = empty_days()
        unallocated_locations = []
        for item_index, day_index in enumerate(optimized):
            item = flattened[item_index]
            if day_index is None:
                unallocated_locations.append(dict(item["location"]))
            else:
                add_location(days[day_index], item)

    for day in days:
        day["total_locations"] = len(day["locations"])
        day["total_visit_hours"] = round(day["total_visit_minutes"] / 60, 2)
        day["remaining_minutes"] = (
            daily_limit_minutes - day["total_visit_minutes"]
        )
        day["exceeds_daily_limit"] = (
            day["total_visit_minutes"] > daily_limit_minutes
        )

    days = [day for day in days if day["locations"]]

    split_clusters = {}
    for day in days:
        for cluster_index in day["source_clusters"]:
            split_clusters.setdefault(cluster_index, []).append(day["day"])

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
        "total_split_clusters": len(split_cluster_indices),
    }
