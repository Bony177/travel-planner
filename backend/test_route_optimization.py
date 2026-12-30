
import os
from unittest.mock import Mock

import pytest

from app.engines.route_optimization import optimize_day_route, parse_duration


LOCATIONS = [
    {"place_id": "a", "name": "Museum A", "latitude": 9.5916, "longitude": 76.5222},
    {"place_id": "b", "name": "Museum B", "latitude": 9.6040, "longitude": 76.5370},
    {"place_id": "c", "name": "Museum C", "latitude": 9.6180, "longitude": 76.5490},
]


def _mock_response(route):
    response = Mock()
    response.ok = True
    response.status_code = 200
    response.text = ""
    response.json.return_value = {"routes": [route]}
    return response


def test_empty_locations_are_rejected():
    with pytest.raises(ValueError, match="No locations"):
        optimize_day_route([])


def test_single_attraction_requires_no_api_request():
    http_post = Mock()
    result = optimize_day_route([LOCATIONS[0]], api_key="test-key", http_post=http_post)

    assert result["ordered_locations"] == [LOCATIONS[0]]
    assert result["legs"] == []
    assert result["total_distance_km"] == 0
    assert result["total_travel_minutes"] == 0
    http_post.assert_not_called()


def test_missing_coordinates_are_rejected():
    locations = [
        {"place_id": "a", "name": "Museum A", "latitude": None, "longitude": 76.52},
        {"place_id": "b", "name": "Museum B", "latitude": 9.60, "longitude": 76.53},
    ]
    with pytest.raises(ValueError, match="Missing coordinates"):
        optimize_day_route(locations, api_key="test-key")


def test_duplicate_place_ids_do_not_appear_twice():
    route = {
        "legs": [
            {"distanceMeters": 5000, "duration": "600s"},
            {"distanceMeters": 4000, "duration": "480s"},
        ],
        "optimizedIntermediateWaypointIndex": [0],
    }
    duplicate = [LOCATIONS[0], LOCATIONS[1], LOCATIONS[0], LOCATIONS[2]]
    result = optimize_day_route(
        duplicate,
        api_key="test-key",
        http_post=Mock(return_value=_mock_response(route)),
    )

    place_ids = [location["place_id"] for location in result["ordered_locations"]]
    assert len(place_ids) == len(set(place_ids))
    assert set(place_ids) == {"a", "b", "c"}


def test_routes_api_returns_valid_structured_route():
    route = {
        "legs": [
            {"distanceMeters": 5000, "duration": "600s"},
            {"distanceMeters": 4000, "duration": "480s"},
        ],
        "optimizedIntermediateWaypointIndex": [0],
        "polyline": {"encodedPolyline": "_p~iF~ps|U_ulLnnqC_mqNvxq`@"},
    }
    http_post = Mock(return_value=_mock_response(route))

    result = optimize_day_route(LOCATIONS, api_key="test-key", http_post=http_post)

    assert len(result["ordered_locations"]) == 3
    assert len(set(location["place_id"] for location in result["ordered_locations"])) == 3
    assert len(result["legs"]) == 2
    assert all(leg["distance_km"] >= 0 for leg in result["legs"])
    assert all(leg["travel_minutes"] >= 0 for leg in result["legs"])
    assert result["total_distance_km"] == pytest.approx(
        sum(leg["distance_km"] for leg in result["legs"])
    )
    assert result["total_travel_minutes"] == pytest.approx(
        sum(leg["travel_minutes"] for leg in result["legs"])
    )
    assert result["encoded_polyline"] == "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
    field_mask = http_post.call_args.kwargs["headers"]["X-Goog-FieldMask"]
    assert "routes.polyline.encodedPolyline" in field_mask
    http_post.assert_called_once()


def test_invalid_api_response_is_rejected():
    route = {
        "legs": [{"distanceMeters": -1, "duration": "60s"}],
    }
    with pytest.raises(RuntimeError, match="negative route distance"):
        optimize_day_route(
            LOCATIONS[:2],
            api_key="test-key",
            http_post=Mock(return_value=_mock_response(route)),
        )


def test_parse_duration_supports_google_strings_and_objects():
    assert parse_duration("300s") == 5
    assert parse_duration({"seconds": 180}) == 3


@pytest.mark.skipif(
    os.getenv("ATLAS_RUN_LIVE_ROUTES_TESTS") != "true",
    reason="Live Google Routes test requires explicit ATLAS_RUN_LIVE_ROUTES_TESTS=true",
)
def test_real_google_routes_api():
    result = optimize_day_route(
        [
            {"place_id": "one", "name": "Kottayam Railway Station", "latitude": 9.5954, "longitude": 76.5215},
            {"place_id": "two", "name": "St. Mary's Church", "latitude": 9.5918, "longitude": 76.5222},
        ]
    )
    assert result["total_distance_km"] >= 0
    assert result["total_travel_minutes"] >= 0
    assert len(result["ordered_locations"]) == 2
