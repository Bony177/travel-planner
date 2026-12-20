
const API_BASE_URL = "http://127.0.0.1:8000";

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
