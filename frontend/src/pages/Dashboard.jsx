import { useRef, useState } from "react";
import {
  API_BASE_URL,
  createTrip,
  discoverAttractions,
  submitAttractionSelections,
  generateItinerary,
  recommendAccommodations,
  selectAccommodation,
  getBudget,
} from "../services/api";
import MapPage from "./MapPage";
import "./Dashboard.css";

const stages = ["Preferences", "Discover", "Select", "Itinerary", "Map", "Stay", "Budget"];

export default function Dashboard() {
  const [activeStage, setActiveStage] = useState(0);
  const [tripId, setTripId] = useState(null);
  const [trip, setTrip] = useState(null);
  const [form, setForm] = useState({
    destination: "",
    days: "",
    budget: "",
    travellerCount: "1",
    interests: "",
    travelStyle: "balanced",
    accommodationLevel: "",
  });
  const [attractions, setAttractions] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
  const [selectionReview, setSelectionReview] = useState(null);
  const [itinerary, setItinerary] = useState(null);
  const [accommodations, setAccommodations] = useState([]);
  const [budget, setBudget] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const actionInProgressRef = useRef(false);

  async function runAction(action) {
    if (actionInProgressRef.current) return;
    actionInProgressRef.current = true;
    setLoading(true);
    setError("");
    try {
      await action();
    } catch (err) {
      setError(err.message);
    } finally {
      actionInProgressRef.current = false;
      setLoading(false);
    }
  }

  async function handleCreate(event) {
    event.preventDefault();
    await runAction(async () => {
      const result = await createTrip({
        destination: form.destination,
        days: Number(form.days),
        budget: Number(form.budget),
        traveller_count: Number(form.travellerCount),
        interests: form.interests.split(",").map((item) => item.trim()).filter(Boolean),
        travel_style: form.travelStyle,
        accommodation_level: form.accommodationLevel || null,
      });
      setTripId(result.trip.id);
      setTrip(result.trip);
      setActiveStage(1);
    });
  }

  async function handleDiscover() {
    await runAction(async () => {
      const result = await discoverAttractions(tripId);
      setAttractions(result.approved_attractions || []);
      setSelectedIds([]);
      setSelectionReview(null);
      setItinerary(null);
      setAccommodations([]);
      setBudget(null);
      setActiveStage(2);
    });
  }

  async function handleSelections() {
    await runAction(async () => {
      const review = await submitAttractionSelections(tripId, selectedIds);
      setSelectionReview(review);
    });
  }

  async function handleGenerate() {
    await runAction(async () => {
      const result = await generateItinerary(tripId);
      setItinerary(result);
      setActiveStage(3);
    });
  }

  async function handleAccommodationSearch() {
    await runAction(async () => {
      const result = await recommendAccommodations(tripId);
      setAccommodations(result.recommendations || []);
      setActiveStage(4);
    });
  }

  async function handleAccommodationSelect(option) {
    await runAction(async () => {
      const selection = await selectAccommodation(tripId, option);
      setItinerary((current) => current ? {
        ...current,
        selected_accommodation: selection.selected_accommodation || option,
        journey_routes: selection.journey_routes || current.journey_routes,
        warnings: selection.warnings || current.warnings,
      } : current);
      const result = await getBudget(tripId);
      setBudget(result.budget);
      setActiveStage(6);
    });
  }

  function toggleAttraction(placeId) {
    setSelectionReview(null);
    setSelectedIds((current) =>
      current.includes(placeId)
        ? current.filter((id) => id !== placeId)
        : [...current, placeId],
    );
  }

  function canOpenStage(index) {
    return index <= activeStage || (index === 4 && Boolean(itinerary));
  }

  return (
    <div className="dashboard">
      <aside className="sidebar">
        <div className="brand">ATLAS<span>.</span></div>
        <p className="sidebar-label">TRIP WORKSPACE</p>
        <nav>
          {stages.map((stage, index) => (
            <button
              key={stage}
              className={`nav-item ${activeStage === index ? "active" : ""}`}
              onClick={() => canOpenStage(index) && setActiveStage(index)}
            >
              <span>{String(index + 1).padStart(2, "0")}</span>{stage}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <p>YOUR JOURNEY, YOUR CHOICE.</p>
          <span>ATLAS TRAVEL SYSTEM</span>
        </div>
      </aside>

      <main className="dashboard-main">
        <header className="topbar">
          <span>ATLAS / {stages[activeStage].toUpperCase()}</span>
          <div className="profile">A</div>
        </header>

        <div className="progress">
          {stages.map((stage, index) => (
            <button
              key={stage}
              className={canOpenStage(index) ? "complete" : ""}
              onClick={() => canOpenStage(index) && setActiveStage(index)}
            >
              <span>{index + 1}</span>{stage}
            </button>
          ))}
        </div>

        {error && <div className="error-message">{error}</div>}

        {activeStage === 0 && (
          <section className="planner-stage">
            <div className="stage-heading">
              <p className="eyebrow">START YOUR JOURNEY</p>
              <h1>Where do you want to go?</h1>
              <p>Tell ATLAS what matters to you. You will choose every place and stay.</p>
            </div>
            <form className="trip-form extended" onSubmit={handleCreate}>
              <div className="form-field"><label>DESTINATION</label><input required value={form.destination} onChange={(e) => setForm({ ...form, destination: e.target.value })} placeholder="Munnar" /></div>
              <div className="form-field"><label>DAYS</label><input required type="number" min="1" max="30" value={form.days} onChange={(e) => setForm({ ...form, days: e.target.value })} /></div>
              <div className="form-field"><label>TOTAL BUDGET (₹)</label><input required type="number" min="1" value={form.budget} onChange={(e) => setForm({ ...form, budget: e.target.value })} /></div>
              <div className="form-field"><label>TRAVELLERS</label><input type="number" min="1" value={form.travellerCount} onChange={(e) => setForm({ ...form, travellerCount: e.target.value })} /></div>
              <div className="form-field wide"><label>INTERESTS</label><input value={form.interests} onChange={(e) => setForm({ ...form, interests: e.target.value })} placeholder="Photography, waterfalls, local culture" /></div>
              <div className="form-field"><label>TRAVEL STYLE</label><select value={form.travelStyle} onChange={(e) => setForm({ ...form, travelStyle: e.target.value })}><option value="relaxed">Relaxed</option><option value="balanced">Balanced</option><option value="packed">Packed</option></select></div>
              <div className="form-field"><label>ACCOMMODATION</label><select value={form.accommodationLevel} onChange={(e) => setForm({ ...form, accommodationLevel: e.target.value })}><option value="">Any</option><option value="budget">Budget</option><option value="mid-range">Mid-range</option><option value="luxury">Luxury</option><option value="homestay">Homestay</option></select></div>
              <button className="primary-button" type="submit" disabled={loading}>{loading ? "Creating..." : "Create trip ↗"}</button>
            </form>
          </section>
        )}

        {activeStage === 1 && (
          <section className="planner-stage">
            <div className="destination-hero"><div><p className="eyebrow">DISCOVER</p><h1>{trip?.destination}</h1></div><span>{trip?.days} days</span></div>
            <div className="center-action"><p>Search real attractions with Google Places and ATLAS research intelligence.</p><button className="primary-button" onClick={handleDiscover} disabled={loading}>{loading ? "Discovering..." : "Discover attractions"}</button></div>
          </section>
        )}

        {activeStage === 2 && (
          <section className="planner-stage">
            <div className="section-heading"><div><p className="eyebrow">SELECT YOUR EXPERIENCES</p><h2>Discoveries for {trip?.destination}</h2></div><span className="section-number">{selectedIds.length} SELECTED</span></div>
            {attractions.length === 0 ? <p className="empty-message">No attractions were returned. You can adjust the destination or retry discovery.</p> : (
              <div className="attraction-grid">
                {attractions.map((item) => (
                  <article className={`attraction-card ${selectedIds.includes(item.place_id) ? "selected" : ""}`} key={item.place_id || item.name}>
                    {item.place_id && item.photo_name ? (
                      <img
                        className="card-art card-image"
                        src={`${API_BASE_URL}/trips/${tripId}/attractions/${encodeURIComponent(item.place_id)}/photo`}
                        alt={item.name}
                      />
                    ) : (
                      <div className="card-art">✦</div>
                    )}
                    <button className="select-control" onClick={() => toggleAttraction(item.place_id)}>{selectedIds.includes(item.place_id) ? "Selected ✓" : "Select +"}</button>
                    <h3>{item.name}</h3>
                    <p>{item.address || "Address unavailable"}</p>
                    {item.description && <p className="reason">{item.description}</p>}
                    <div className="card-meta"><span>★ {item.rating ?? "Unknown"}{item.rating_count != null ? ` (${item.rating_count})` : ""}</span><span>{item.visit_duration || 60} min</span><span>{item.estimated_cost == null ? "Price unknown" : `₹${item.estimated_cost}`}</span></div>
                  </article>
                ))}
              </div>
            )}
            {selectionReview && (
              <div className={`review-panel ${selectionReview.overloaded ? "warning" : ""}`}>
                <h3>{selectionReview.overloaded ? "This selection may be overloaded" : "Selection looks realistic"}</h3>
                <p>{selectionReview.selected_count} attractions · {selectionReview.total_visit_minutes} sightseeing minutes</p>
                {(selectionReview.suggestions || []).map((suggestion) => <p key={suggestion}>• {suggestion}</p>)}
              </div>
            )}
            <div className="stage-actions"><button className="secondary-button" onClick={handleSelections} disabled={!selectedIds.length || loading}>Review selection</button><button className="primary-button" onClick={handleGenerate} disabled={!selectedIds.length || !selectionReview?.valid || loading}>Confirm & generate itinerary ↗</button></div>
          </section>
        )}

        {activeStage === 3 && (
          <section className="planner-stage">
            <div className="section-heading"><div><p className="eyebrow">YOUR ITINERARY</p><h2>Optimised day plan</h2></div><button className="primary-button" onClick={handleAccommodationSearch} disabled={loading}>{loading ? "Searching..." : "Find accommodation ↗"}</button></div>
            <div className="stage-actions"><button className="secondary-button" onClick={() => setActiveStage(2)}>Edit attractions</button></div>
            {!itinerary?.is_complete && <div className="review-panel warning"><h3>Itinerary incomplete</h3><p>{(itinerary?.warnings || []).join(" ") || "Validation or allocation warnings remain."}</p></div>}
            <div className="itinerary-days">
              {(itinerary?.daily_itinerary || []).map((day) => (
                <article className="day-card" key={day.day}>
                  <div className="day-number">DAY {day.day}</div>
                  <div>{(day.schedule_result?.schedule || []).filter((item) => item.type === "visit").map((item, index) => <p key={item.place_id || item.location}><span>{index + 1}</span>{item.location}<small>{item.start_time} – {item.end_time}</small></p>)}</div>
                  <div className="route-meta"><span>{day.route?.total_distance_km ?? 0} km</span><span>{day.route?.total_travel_minutes ?? 0} travel min</span></div>
                </article>
              ))}
            </div>
            {itinerary?.allocation?.unallocated_locations?.length > 0 && <div className="review-panel"><h3>Unallocated attractions</h3>{itinerary.allocation.unallocated_locations.map((item) => <p key={item.place_id || item.name}>{item.name}</p>)}</div>}
          </section>
        )}

        {activeStage === 4 && (
          <MapPage itinerary={itinerary} trip={trip} />
        )}

        {activeStage === 5 && (
          <section className="planner-stage">
            <div className="section-heading"><div><p className="eyebrow">WHERE YOU WILL STAY</p><h2>Recommendations for your itinerary</h2></div></div>
            {accommodations.length === 0 ? <p className="empty-message">No accommodation recommendations were returned.</p> : (
              <div className="accommodation-grid">
                {accommodations.map((item) => (
                  <article className="accommodation-card" key={item.place_id || item.name}>
                    {item.place_id && item.photo_name ? (
                      <img
                        className="card-art card-image"
                        src={`${API_BASE_URL}/trips/${tripId}/accommodations/${encodeURIComponent(item.place_id)}/photo`}
                        alt={item.name}
                      />
                    ) : (
                      <div className="card-art stay">⌂</div>
                    )}
                    <h3>{item.name}</h3><p>{item.location || "Location unavailable"}</p>
                    <div className="card-meta"><span>★ {item.rating ?? "Unknown"}</span><span>{item.price_per_night == null ? "Price unknown" : `₹${item.price_per_night}/night`}</span><span>{item.distance_from_itinerary_km == null ? "Distance unknown" : `${item.distance_from_itinerary_km} km`}</span></div>
                    <p className="reason">{item.recommendation_reason || "Suitability could not be verified."}</p>
                    <p className="availability">Availability: {item.availability_status || "unknown"} — not confirmed</p>
                    <button className="primary-button" onClick={() => handleAccommodationSelect(item)} disabled={loading}>{loading ? "Selecting..." : "Select stay"}</button>
                  </article>
                ))}
              </div>
            )}
          </section>
        )}

        {activeStage === 6 && budget && (
          <section className="planner-stage">
            <div className="stage-heading"><p className="eyebrow">FINAL TRIP OVERVIEW</p><h1>Your {trip?.destination} journey</h1></div>
            <div className="budget-grid">
              <article className="budget-total"><p>ESTIMATED TOTAL</p><h2>₹{budget.total_estimated_cost?.toLocaleString("en-IN")}</h2><span>₹{budget.cost_per_traveller?.toLocaleString("en-IN")} per traveller</span></article>
              {Object.entries(budget.category_totals || {}).map(([category, amount]) => <article className="budget-category" key={category}><p>{category}</p><h3>₹{amount?.toLocaleString("en-IN")}</h3></article>)}
            </div>
            {budget.remaining_budget != null && <p className="remaining">Remaining budget: ₹{budget.remaining_budget.toLocaleString("en-IN")}{budget.remaining_budget_is_provisional ? " (provisional)" : ""}</p>}
            {(budget.cost_warnings || []).map((warning) => <div className="review-panel warning" key={warning}>{warning}</div>)}
            <button className="secondary-button" onClick={() => setActiveStage(2)}>Edit attractions</button>
            <button className="secondary-button" onClick={() => setActiveStage(4)}>Change accommodation</button>
          </section>
        )}
      </main>
    </div>
  );
}
