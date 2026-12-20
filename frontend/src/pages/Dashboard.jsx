import { useEffect, useState } from "react";
import { getTrips, createTrip } from "../services/api";
import "./Dashboard.css";

function Dashboard() {
  const [trips, setTrips] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [form, setForm] = useState({
    destination: "",
    days: "",
    budget: "",
  });

  const [creating, setCreating] = useState(false);

  async function loadTrips() {
    try {
      setLoading(true);
      setError("");

      const data = await getTrips();
      setTrips(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadTrips();
  }, []);

  function handleChange(event) {
    const { name, value } = event.target;

    setForm((previous) => ({
      ...previous,
      [name]: value,
    }));
  }

  async function handleSubmit(event) {
    event.preventDefault();

    try {
      setCreating(true);
      setError("");

      await createTrip({
        destination: form.destination,
        days: Number(form.days),
        budget: Number(form.budget),
      });

      setForm({
        destination: "",
        days: "",
        budget: "",
      });

      await loadTrips();
    } catch (err) {
      setError(err.message);
    } finally {
      setCreating(false);
    }
  }

  const totalBudget = trips.reduce(
    (total, trip) => total + Number(trip.budget),
    0,
  );

  return (
    <div className="dashboard">
      {/* SIDEBAR */}
      <aside className="sidebar">
        <div className="brand">
          ATLAS<span>.</span>
        </div>

        <p className="sidebar-label">WORKSPACE</p>

        <nav>
          <a className="nav-item active" href="#">
            <span>◈</span> Overview
          </a>

          <a className="nav-item" href="#">
            <span>✈</span> My Trips
          </a>

          <a className="nav-item" href="#">
            <span>⌖</span> Explore
          </a>
        </nav>

        <div className="sidebar-bottom">
          <p>YOUR JOURNEY STARTS HERE.</p>
          <span>ATLAS TRAVEL SYSTEM</span>
        </div>
      </aside>

      {/* MAIN CONTENT */}
      <main className="dashboard-main">
        <header className="topbar">
          <span>WORKSPACE / OVERVIEW</span>
          <div className="profile">B</div>
        </header>

        <section className="welcome">
          <div>
            <p className="eyebrow">YOUR PERSONAL TRAVEL OPERATIONS SYSTEM</p>
            <h1>
              Every journey begins <br />
              with a destination<span>.</span>
            </h1>
            <p className="welcome-description">
              Plan smarter. Explore further. Make every journey count.
            </p>
          </div>

          <div className="welcome-tag">
            <span>✦</span> YOUR NEXT ADVENTURE AWAITS
          </div>
        </section>

        {/* STATISTICS */}
        <section className="stats-grid">
          <div className="stat-card">
            <p>TOTAL TRIPS</p>
            <h2>{loading ? "—" : trips.length.toString().padStart(2, "0")}</h2>
            <span>Saved journeys</span>
          </div>

          <div className="stat-card">
            <p>TOTAL BUDGET</p>
            <h2>{loading ? "—" : `₹${totalBudget.toLocaleString("en-IN")}`}</h2>
            <span>Across all trips</span>
          </div>

          <div className="stat-card">
            <p>DESTINATIONS</p>
            <h2>
              {loading
                ? "—"
                : new Set(
                    trips.map((trip) => trip.destination.toLowerCase()),
                  ).size
                    .toString()
                    .padStart(2, "0")}
            </h2>
            <span>Unique destinations</span>
          </div>
        </section>

        {/* CREATE TRIP */}
        <section className="create-section">
          <div className="section-heading">
            <div>
              <p className="eyebrow">START EXPLORING</p>
              <h2>Create a new journey</h2>
            </div>
            <span className="section-number">01 / CREATE</span>
          </div>

          <form className="trip-form" onSubmit={handleSubmit}>
            <div className="form-field">
              <label>DESTINATION</label>
              <input
                type="text"
                name="destination"
                placeholder="Where do you want to go?"
                value={form.destination}
                onChange={handleChange}
                minLength={2}
                required
              />
            </div>

            <div className="form-field">
              <label>DURATION (DAYS)</label>
              <input
                type="number"
                name="days"
                placeholder="e.g. 7"
                value={form.days}
                onChange={handleChange}
                min="1"
                max="30"
                required
              />
            </div>

            <div className="form-field">
              <label>BUDGET (₹)</label>
              <input
                type="number"
                name="budget"
                placeholder="e.g. 50000"
                value={form.budget}
                onChange={handleChange}
                min="0.01"
                step="0.01"
                required
              />
            </div>

            <button type="submit" disabled={creating}>
              {creating ? "CREATING..." : "CREATE TRIP ↗"}
            </button>
          </form>

          {error && <p className="error-message">{error}</p>}
        </section>

        {/* SAVED TRIPS */}
        <section className="trips-section">
          <div className="section-heading">
            <div>
              <p className="eyebrow">YOUR COLLECTION</p>
              <h2>Recent journeys</h2>
            </div>
            <span className="section-number">
              {trips.length.toString().padStart(2, "0")} TRIPS
            </span>
          </div>

          {loading ? (
            <p className="empty-message">Loading your journeys...</p>
          ) : error && trips.length === 0 ? (
            <p className="empty-message">
              Unable to load trips. Check your backend connection.
            </p>
          ) : trips.length === 0 ? (
            <p className="empty-message">
              No journeys yet. Create your first trip above!
            </p>
          ) : (
            <div className="trips-grid">
              {trips.map((trip) => (
                <article className="trip-card" key={trip.id}>
                  <div className="trip-card-top">
                    <span>TRIP #{trip.id}</span>
                    <span className="trip-status">SAVED</span>
                  </div>

                  <h3>{trip.destination}</h3>

                  <div className="trip-details">
                    <span>◷ {trip.days} days</span>
                    <span>₹{Number(trip.budget).toLocaleString("en-IN")}</span>
                  </div>

                  <div className="trip-card-footer">
                    <span>YOUR JOURNEY</span>
                    <span>↗</span>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <footer className="dashboard-footer">
          <span>ATLAS © 2026</span>
          <span>EXPLORE WITHOUT LIMITS.</span>
        </footer>
      </main>
    </div>
  );
}

export default Dashboard;
