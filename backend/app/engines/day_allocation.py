from functools import lru_cache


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

    def optimize_assignments():
        if item_count > 22:
            return None

        cluster_sizes = {}
        cluster_last_indices = {}
        for item_index, cluster_index in enumerate(cluster_indices):
            cluster_sizes[cluster_index] = cluster_sizes.get(cluster_index, 0) + 1
            cluster_last_indices[cluster_index] = item_index

        # Days beyond the number of attractions are interchangeable empty bins;
        # the original day-order tie-break always chooses an earlier bin.
        active_days = min(number_of_days, item_count)

        @lru_cache(maxsize=None)
        def search(item_index, loads, cluster_assigned_count, cluster_day_mask):
            if item_index == item_count:
                mean_load = sum(loads) / number_of_days
                balance_variance = sum(
                    (load - mean_load) ** 2
                    for load in loads
                )
                return (
                    (0, 0, 0, -max(loads), -balance_variance),
                    (),
                )

            cluster_index = cluster_indices[item_index]
            is_last_in_cluster = (
                cluster_last_indices[cluster_index] == item_index
            )
            best_score = None
            best_assignments = None
            seen_day_states = set()

            def consider(day_index, next_loads, next_count, next_mask, selected):
                nonlocal best_score, best_assignments

                score_adjustment = (int(selected), 0, 0, 0, 0)
                if is_last_in_cluster:
                    full_cluster = (
                        next_count == cluster_sizes[cluster_index]
                        and next_mask.bit_count() == 1
                    )
                    split_cluster = next_mask.bit_count() > 1
                    score_adjustment = (
                        int(selected),
                        int(full_cluster),
                        -int(split_cluster),
                        0,
                        0,
                    )
                    next_count = 0
                    next_mask = 0

                child_score, child_assignments = search(
                    item_index + 1,
                    next_loads,
                    next_count,
                    next_mask,
                )
                score = tuple(
                    current + following
                    for current, following in zip(score_adjustment, child_score)
                )
                if best_score is None or score > best_score:
                    best_score = score
                    best_assignments = (day_index,) + child_assignments

            for day_index in range(active_days):
                if loads[day_index] + durations[item_index] > daily_limit_minutes:
                    continue
                day_state = (
                    loads[day_index],
                    bool(cluster_day_mask & (1 << day_index)),
                )
                if day_state in seen_day_states:
                    continue
                seen_day_states.add(day_state)
                next_loads = list(loads)
                next_loads[day_index] += durations[item_index]
                consider(
                    day_index,
                    tuple(next_loads),
                    cluster_assigned_count + 1,
                    cluster_day_mask | (1 << day_index),
                    selected=True,
                )

            consider(
                None,
                loads,
                cluster_assigned_count,
                cluster_day_mask,
                selected=False,
            )
            return best_score, best_assignments

        _, best_assignments = search(
            0,
            (0,) * number_of_days,
            0,
            0,
        )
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
