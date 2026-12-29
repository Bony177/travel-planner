import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import "./MapPage.css";

const MAP_ID = import.meta.env.VITE_GOOGLE_MAP_ID || "DEMO_MAP_ID";
let mapsPromise;

function loadGoogleMaps() {
  if (window.google?.maps?.importLibrary) return Promise.resolve(window.google.maps);
  if (mapsPromise) return mapsPromise;

  const key = import.meta.env.VITE_GOOGLE_MAPS_API_KEY;
  if (!key) return Promise.reject(new Error("Add VITE_GOOGLE_MAPS_API_KEY to the frontend environment to load the map."));

  mapsPromise = new Promise((resolve, reject) => {
    const callbackName = "__atlasGoogleMapsReady";
    const timeout = window.setTimeout(() => reject(new Error("Google Maps took too long to load. Check the API key and Maps JavaScript API access.")), 20000);
    window[callbackName] = () => {
      window.clearTimeout(timeout);
      resolve(window.google.maps);
      delete window[callbackName];
    };
    const script = document.createElement("script");
    script.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&v=weekly&loading=async&callback=${callbackName}`;
    script.async = true;
    script.onerror = () => {
      window.clearTimeout(timeout);
      reject(new Error("Google Maps could not load. Check the browser key and network connection."));
    };
    document.head.append(script);
  });
  return mapsPromise;
}

function validPosition(location) {
  const lat = Number(location?.latitude ?? location?.lat);
  const lng = Number(location?.longitude ?? location?.lng);
  return Number.isFinite(lat) && Number.isFinite(lng) && Math.abs(lat) <= 90 && Math.abs(lng) <= 180
    ? { lat, lng }
    : null;
}

function decodePolyline(encoded) {
  const points = [];
  let index = 0;
  let lat = 0;
  let lng = 0;
  while (index < encoded.length) {
    let result = 0;
    let shift = 0;
    let byte;
    do {
      byte = encoded.charCodeAt(index++) - 63;
      result |= (byte & 0x1f) << shift;
      shift += 5;
    } while (byte >= 0x20 && index < encoded.length);
    lat += result & 1 ? ~(result >> 1) : result >> 1;
    result = 0;
    shift = 0;
    do {
      byte = encoded.charCodeAt(index++) - 63;
      result |= (byte & 0x1f) << shift;
      shift += 5;
    } while (byte >= 0x20 && index < encoded.length);
    lng += result & 1 ? ~(result >> 1) : result >> 1;
    points.push({ lat: lat / 1e5, lng: lng / 1e5 });
  }
  return points;
}

function routeGeometry(route) {
  const value = route?.encoded_polyline || route?.polyline?.encodedPolyline;
  if (!value) return [];
  try {
    return decodePolyline(value);
  } catch {
    return [];
  }
}

function titleFor(kind) {
  return { attraction: "Attraction", accommodation: "Accommodation", arrival: "Arrival", departure: "Departure" }[kind];
}

function MapCanvas({ stops, routes, extras, selectedStop, onMapReady, onMapError }) {
  const nodeRef = useRef(null);
  const mapRef = useRef(null);
  const resourcesRef = useRef([]);
  const infoRef = useRef(null);
  const markerClassRef = useRef(null);
  useEffect(() => {
    let cancelled = false;
    loadGoogleMaps().then(async (maps) => {
      const [{ Map }, { AdvancedMarkerElement }] = await Promise.all([
        maps.importLibrary("maps"),
        maps.importLibrary("marker"),
      ]);
      if (cancelled || !nodeRef.current) return;
      mapRef.current = new Map(nodeRef.current, {
        center: { lat: 20, lng: 0 },
        zoom: 2,
        mapId: MAP_ID,
        backgroundColor: "#151515",
        mapTypeControl: false,
        streetViewControl: false,
        fullscreenControl: true,
      });
      markerClassRef.current = AdvancedMarkerElement;
      infoRef.current = new maps.InfoWindow();
      onMapReady({ map: mapRef.current, AdvancedMarkerElement, InfoWindow: maps.InfoWindow });
    }).catch((error) => {
      if (!cancelled) onMapError(error.message);
    });
    return () => { cancelled = true; };
  }, [onMapReady, onMapError]);

  useEffect(() => {
    if (!mapRef.current || !window.google?.maps) return;
    const map = mapRef.current;
    resourcesRef.current.forEach((resource) => {
      if (resource.marker) resource.marker.map = null;
      if (resource.polyline) resource.polyline.setMap(null);
      if (resource.listener) resource.marker?.removeEventListener("gmp-click", resource.listener);
    });
    resourcesRef.current = [];
    const bounds = new window.google.maps.LatLngBounds();
    let hasPosition = false;
    const allMarkers = [
      ...stops.map((stop, index) => ({ ...stop, kind: "attraction", number: index + 1 })),
      ...extras,
    ];

    allMarkers.forEach((item) => {
      const position = validPosition(item);
      if (!position) return;
      hasPosition = true;
      bounds.extend(position);
      const pin = document.createElement("div");
      pin.className = `atlas-map-pin atlas-map-pin-${item.kind}${selectedStop === (item.place_id || item.name) ? " selected" : ""}`;
      pin.textContent = item.kind === "attraction" ? String(item.number) : ({ accommodation: "H", arrival: "A", departure: "D" }[item.kind] || "•");
      pin.setAttribute("aria-label", `${titleFor(item.kind)}: ${item.name || item.location || "Unknown location"}`);
      const marker = new markerClassRef.current({ map, position, title: item.name || item.location, content: pin, gmpClickable: true });
      const listener = () => {
        const details = document.createElement("div");
        details.className = "atlas-map-info";
        const heading = document.createElement("strong");
        heading.textContent = item.name || item.location || titleFor(item.kind);
        details.append(heading);
        [item.address, item.location && item.location !== item.name ? item.location : "", item.start_time && item.end_time ? `${item.start_time}–${item.end_time}` : "", item.visit_duration ? `${item.visit_duration} min visit` : "", item.details].filter(Boolean).forEach((text) => {
          const line = document.createElement("p");
          line.textContent = text;
          details.append(line);
        });
        infoRef.current.setContent(details);
        infoRef.current.open({ map, anchor: marker });
      };
      marker.addEventListener("gmp-click", listener);
      resourcesRef.current.push({ marker, listener });
    });

    routes.forEach((entry) => {
      const path = routeGeometry(entry.route);
      if (path.length < 2) return;
      const polyline = new window.google.maps.Polyline({ path, geodesic: false, strokeColor: entry.color || "#ff5722", strokeOpacity: 0.9, strokeWeight: 4, map });
      path.forEach((point) => bounds.extend(point));
      resourcesRef.current.push({ polyline });
      hasPosition = true;
    });
    if (hasPosition) map.fitBounds(bounds, 60);
    else map.setCenter({ lat: 20, lng: 0 });
  }, [stops, routes, extras, selectedStop]);

  useEffect(() => {
    if (!mapRef.current || !selectedStop) return;
    const item = stops.find((stop) => stop.place_id === selectedStop);
    const position = validPosition(item);
    if (position) mapRef.current.panTo(position);
  }, [selectedStop, stops]);

  return <div className="map-canvas" ref={nodeRef} aria-label="Interactive day itinerary map" />;
}

function joinName(location) {
  return location?.name || location?.location || location?.address || "Location";
}

export default function MapPage({ itinerary, trip }) {
  const [dayNumber, setDayNumber] = useState(null);
  const [selectedStop, setSelectedStop] = useState(null);
  const [mapStatus, setMapStatus] = useState("loading");
  const [mapError, setMapError] = useState("");
  const [mapApi, setMapApi] = useState(null);
  const days = itinerary?.daily_itinerary || [];
  const day = days.find((item) => item.day === dayNumber) || days[0];
  const dayIndex = days.indexOf(day);

  const stops = useMemo(() => {
    if (!day) return [];
    const locations = day.route?.ordered_locations || [];
    const schedule = (day.schedule_result?.schedule || []).filter((item) => item.type === "visit");
    const used = new Set();
    return schedule.map((visit) => {
      const index = locations.findIndex((location, i) => !used.has(i) && (
        (visit.place_id && location.place_id === visit.place_id) || joinName(location) === joinName(visit)
      ));
      if (index >= 0) used.add(index);
      const loc = index >= 0 ? locations[index] : {};
      const attraction = (itinerary?.selected_attractions || itinerary?.attractions?.approved || [])
        .find((item) => item.place_id && item.place_id === (visit.place_id || loc.place_id));
      return {
        ...loc,
        ...visit,
        latitude: loc.latitude ?? attraction?.latitude,
        longitude: loc.longitude ?? attraction?.longitude,
        name: visit.location || loc.name || attraction?.name,
        address: attraction?.address || loc.address,
        visit_duration: visit.duration_minutes ?? attraction?.visit_duration,
        place_id: visit.place_id || loc.place_id || attraction?.place_id,
      };
    });
  }, [day, itinerary]);

  const extras = useMemo(() => {
    const result = [];
    const accommodation = itinerary?.selected_accommodation;
    if (accommodation) result.push({ ...accommodation, kind: "accommodation", name: accommodation.name || "Selected accommodation" });
    const routes = itinerary?.journey_routes || {};
    const firstRoute = dayIndex === 0 ? routes.arrival_to_accommodation : null;
    const lastRoute = dayIndex === days.length - 1 ? routes.last_attraction_to_departure : null;
    const endpoint = (route, isStart, kind, configured) => {
      const locations = route?.ordered_locations || [];
      const point = validPosition(configured) ? configured : (isStart ? locations[0] : locations[locations.length - 1]);
      if (point) result.push({ ...point, kind, name: joinName(point) });
    };
    if (dayIndex === 0 && itinerary?.arrival) endpoint(firstRoute, true, "arrival", itinerary.arrival);
    if (dayIndex === days.length - 1 && itinerary?.departure) endpoint(lastRoute, false, "departure", itinerary.departure);
    return result;
  }, [itinerary, dayIndex, days.length]);

  const route = day?.route;
  const routePoints = routeGeometry(route);
  const visibleRoutes = [
    { route, color: "#ff5722" },
    ...(dayIndex === 0 ? [{ route: itinerary?.journey_routes?.arrival_to_accommodation, color: "#477b9a" }] : []),
    ...(dayIndex === 0 ? [{ route: itinerary?.journey_routes?.accommodation_to_first_attraction, color: "#6d8d65" }] : []),
    ...(dayIndex === days.length - 1 ? [{ route: itinerary?.journey_routes?.last_attraction_to_departure, color: "#9b6a9d" }] : []),
  ].filter((entry) => routeGeometry(entry.route).length > 1);
  const routeAvailable = routePoints.length > 1;
  const totalDistance = Number(route?.total_distance_km || 0);
  const totalMinutes = Number(route?.total_travel_minutes || 0);

  const onMapReady = useCallback((api) => { setMapApi(api); setMapStatus("ready"); }, []);
  const onMapError = useCallback((message) => { setMapError(message); setMapStatus("error"); }, []);
  function focusStop(stop) {
    setSelectedStop(stop.place_id || stop.name);
    const position = validPosition(stop);
    if (position && mapApi) mapApi.map.panTo(position);
  }

  return (
    <section className="planner-stage map-stage">
      <div className="map-heading"><div><p className="eyebrow">MAP / YOUR TRIP</p><h1>{trip?.destination || itinerary?.destination || "Trip map"}</h1></div><div className="map-day-control"><label htmlFor="map-day">DAY</label><select id="map-day" value={day?.day ?? ""} onChange={(event) => { setDayNumber(Number(event.target.value)); setSelectedStop(null); }} disabled={!days.length}>{days.map((item) => <option key={item.day} value={item.day}>Day {item.day}</option>)}</select></div></div>
      {!days.length ? <div className="map-empty">Generate an itinerary to see its day-by-day map.</div> : (
        <>
          <div className="map-summary"><span>DAY {day?.day}</span><span>{stops.length} stops</span><span>{totalDistance.toLocaleString()} km</span><span>{totalMinutes.toLocaleString()} min travel</span></div>
          <div className="map-layout">
            <div className="map-frame">
              <MapCanvas stops={stops} routes={visibleRoutes} extras={extras} selectedStop={selectedStop} onMapReady={onMapReady} onMapError={onMapError} />
              {mapStatus === "loading" && <div className="map-overlay">Loading interactive map…</div>}
              {mapStatus === "error" && <div className="map-overlay map-overlay-error">{mapError}</div>}
              {mapStatus === "ready" && !routeAvailable && <div className="map-route-note">Road route geometry is not available for this day.</div>}
            </div>
            <aside className="map-side-panel">
              <div className="map-panel-title"><p className="eyebrow">DAY {day?.day} STOPS</p><strong>{stops.length ? `${stops.length} places` : "No scheduled stops"}</strong></div>
              <div className="map-stops">{stops.length ? stops.map((stop, index) => <button key={stop.place_id || `${stop.name}-${index}`} className={`map-stop ${selectedStop === (stop.place_id || stop.name) ? "active" : ""}`} onClick={() => focusStop(stop)}><span className="map-stop-number">{index + 1}</span><span className="map-stop-copy"><strong>{stop.name || "Unnamed attraction"}</strong><small>{stop.start_time && stop.end_time ? `${stop.start_time} – ${stop.end_time}` : "Time unavailable"}{stop.visit_duration ? ` · ${stop.visit_duration} min` : ""}</small></span><span className="map-stop-arrow">↗</span></button>) : <p className="map-no-stops">This itinerary day has no scheduled attractions.</p>}</div>
              <div className="map-legend"><span><i className="legend-attraction">1</i>Attraction</span>{extras.some((item) => item.kind === "accommodation") && <span><i className="legend-hotel">H</i>Stay</span>}{extras.some((item) => item.kind === "arrival") && <span><i className="legend-arrival">A</i>Arrival</span>}{extras.some((item) => item.kind === "departure") && <span><i className="legend-departure">D</i>Departure</span>}</div>
            </aside>
          </div>
        </>
      )}
    </section>
  );
}
