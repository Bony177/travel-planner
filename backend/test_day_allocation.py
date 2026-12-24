import pytest

from app.engines.day_allocation import allocate_days


def cluster(*locations):
    return {"locations": list(locations)}


def location(name, duration, place_id=None):
    return {
        "name": name,
        "place_id": place_id or name.lower().replace(" ", "-"),
        "visit_duration": duration,
    }


def test_all_attractions_fit_without_limit_violation():
    grouping = cluster(
        location("A", 120),
        location("B", 120),
        location("C", 120),
    )
    grouping = {"clusters": [grouping]}

    result = allocate_days(grouping, number_of_days=2, daily_limit_minutes=360)

    assert result["is_complete"]
    assert result["total_unallocated"] == 0
    assert sum(day["total_locations"] for day in result["days"]) == 3
    assert all(day["total_visit_minutes"] <= 360 for day in result["days"])


def test_cluster_must_be_split_when_no_single_day_fits():
    grouping = {"clusters": [
        cluster(location("A", 240), location("B", 240)),
    ]}

    result = allocate_days(grouping, number_of_days=2, daily_limit_minutes=360)

    assert sum(day["total_locations"] for day in result["days"]) == 2
    assert all(day["total_visit_minutes"] <= 360 for day in result["days"])
    assert result["split_clusters"] == [0]


def test_genuinely_too_long_attraction_remains_unallocated():
    grouping = {"clusters": [cluster(location("Too Long", 400))]}

    result = allocate_days(grouping, number_of_days=2, daily_limit_minutes=360)

    assert not result["is_complete"]
    assert result["total_unallocated"] == 1
    assert result["unallocated_locations"][0]["name"] == "Too Long"


def test_uneven_clusters_are_optimized_for_balance():
    grouping = {"clusters": [
        cluster(location("A", 100), location("B", 100)),
        cluster(location("C", 150), location("D", 50)),
    ]}

    result = allocate_days(grouping, number_of_days=2, daily_limit_minutes=360)

    assert result["is_complete"]
    loads = [day["total_visit_minutes"] for day in result["days"]]
    assert max(loads) - min(loads) <= 100
    assert all(day["total_visit_minutes"] <= 360 for day in result["days"])


def test_capacity_remains_but_allocation_stays_partial_for_overcapacity_plan():
    grouping = {"clusters": [
        cluster(location("A", 200), location("B", 200)),
        cluster(location("C", 200), location("D", 200)),
    ]}

    result = allocate_days(grouping, number_of_days=2, daily_limit_minutes=360)

    assert sum(day["remaining_minutes"] for day in result["days"]) > 0
    assert sum(day["total_locations"] for day in result["days"]) == 2
    assert result["total_unallocated"] == 2
    assert all(day["total_visit_minutes"] <= 360 for day in result["days"])
