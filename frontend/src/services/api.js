
export const API_BASE_URL = "http://127.0.0.1:8000";

// Get all trips
export async function getTrips() {
    const response = await fetch(`${API_BASE_URL}/trips`);

    if (!response.ok) {
        throw new Error("Failed to fetch trips");
    }

    return response.json();
}

// Create a new trip
export async function createTrip(tripData) {
    const response = await fetch(`${API_BASE_URL}/trips`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify(tripData),
    });

    if (!response.ok) {
        throw new Error("Failed to create trip");
    }

    return response.json();
}

// Update an existing trip
export async function updateTrip(tripId, tripData) {
    const response = await fetch(`${API_BASE_URL}/trips/${tripId}`, {
        method: "PUT",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify(tripData),
    });

    if (!response.ok) {
        throw new Error("Failed to update trip");
    }

    return response.json();
}

export async function discoverAttractions(tripId) {
    const response = await fetch(`${API_BASE_URL}/trips/${tripId}/discover`, { method: "POST" });
    if (!response.ok) throw new Error((await response.json()).detail || "Failed to discover attractions");
    return response.json();
}

export async function submitAttractionSelections(tripId, placeIds) {
    const response = await fetch(`${API_BASE_URL}/trips/${tripId}/selections`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ place_ids: placeIds }),
    });
    if (!response.ok) throw new Error(JSON.stringify((await response.json()).detail || "Selection rejected"));
    return response.json();
}

export async function generateItinerary(tripId) {
    const response = await fetch(`${API_BASE_URL}/trips/${tripId}/itinerary`, { method: "POST" });
    if (!response.ok) throw new Error((await response.json()).detail || "Failed to generate itinerary");
    return response.json();
}

export async function recommendAccommodations(tripId) {
    const response = await fetch(`${API_BASE_URL}/trips/${tripId}/accommodations`, { method: "POST" });
    if (!response.ok) throw new Error((await response.json()).detail || "Failed to recommend accommodation");
    return response.json();
}

export async function selectAccommodation(tripId, accommodation) {
    const response = await fetch(`${API_BASE_URL}/trips/${tripId}/accommodation`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            place_id: accommodation.place_id,
            name: accommodation.name,
        }),
    });
    if (!response.ok) throw new Error((await response.json()).detail || "Failed to select accommodation");
    return response.json();
}

export async function getBudget(tripId) {
    const response = await fetch(`${API_BASE_URL}/trips/${tripId}/budget`);
    if (!response.ok) throw new Error("Failed to fetch budget");
    return response.json();
}
