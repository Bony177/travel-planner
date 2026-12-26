# India Travel Guidelines

**Document type:** General travel guidance  
**Geographic coverage:** India  
**Last reviewed:** 26 December 2026  
**Data classification:** General guidance; not live operational data  
**Intended use:** Retrieval-Augmented Generation (RAG) context for ATLAS

---

## 1. Purpose and Scope

This document provides general guidance for planning and managing trips within India.

It covers:

- Pre-trip planning and preparation.
- Transport and accommodation considerations.
- Weather and seasonal planning.
- Personal safety and emergency preparation.
- Cultural awareness and responsible tourism.
- Accessibility and traveller-specific requirements.
- Data-quality rules for automated travel recommendations.

This document is not a source of live prices, current transport schedules, hotel availability, weather forecasts, or legal advice.

ATLAS must verify time-sensitive information using appropriate live services or authoritative sources before presenting it as current.

---

## 2. Pre-Trip Planning

Before generating an itinerary, ATLAS should identify the traveller's basic requirements.

Recommended information:

- Destination or destinations.
- Travel dates or approximate travel period.
- Number of travellers.
- Number of travel days.
- Total trip budget.
- Preferred travel style.
- Accommodation preference.
- Interests and preferred activities.
- Mobility or accessibility requirements.
- Dietary preferences.
- Transport preferences.

### 2.1 Budget planning

A travel budget should account for more than accommodation and sightseeing.

Possible expenditure categories:

1. Travel to and from the destination.
2. Local transportation.
3. Accommodation.
4. Food and beverages.
5. Attraction entrance fees.
6. Activities and experiences.
7. Parking and tolls.
8. Shopping and miscellaneous expenses.
9. Emergency reserve.

ATLAS should distinguish between:

- Confirmed prices.
- Prices returned by a live service.
- Historical observations.
- Estimated costs.
- Costs that are currently unavailable.

Do not present an estimated amount as a confirmed price.

### 2.2 Travel duration

The number of sightseeing days should not automatically include arrival and departure days as full sightseeing days.

ATLAS should consider:

- Arrival time.
- Departure time.
- Airport or railway-station transfer.
- Check-in and check-out.
- Travel between destinations.
- Rest periods.
- Attraction operating hours.

A realistic itinerary should leave sufficient time for unexpected delays.

---

## 3. Booking and Reservation Guidance

Travellers should verify important booking details before confirming a reservation.

### 3.1 Transport bookings

For flights, trains and buses, verify:

- Departure and arrival locations.
- Travel date.
- Departure and arrival times.
- Ticket class or seat category.
- Baggage restrictions where applicable.
- Cancellation and refund conditions.
- Boarding requirements.
- Current service status.

For Indian railway journeys, use official Indian Railways and IRCTC services for current schedules, availability and booking information.

Official reference:
https://www.irctc.co.in/

### 3.2 Accommodation bookings

Before booking accommodation, check:

- Exact property address.
- Distance from planned attractions.
- Check-in and check-out times.
- Number of guests permitted.
- Room type and occupancy.
- Taxes and additional charges.
- Cancellation policy.
- Included meals.
- Parking availability.
- Accessibility facilities.
- Recent guest reviews.

A property listing does not establish that a room is available.

ATLAS must not interpret a Google Places result or a property profile as confirmation of room availability.

### 3.3 Price transparency

Display the following separately whenever possible:

- Base price.
- Taxes.
- Service charges.
- Additional fees.
- Refundable deposits.
- Cancellation penalties.

If the source does not disclose whether taxes are included, ATLAS should state that the tax treatment is unknown.

---

## 4. Transportation Within India

India has several forms of local and intercity transportation. Their availability varies substantially between cities, towns and rural destinations.

### 4.1 Railways

Railways are an important transport option for intercity travel.

Before recommending a train journey, verify:

- Station names and locations.
- Current train schedule.
- Travel duration.
- Ticket availability.
- Class and fare.
- Transfer requirements.

Do not assume that every destination has a railway station nearby.

A station-location dataset can identify possible stations, but it cannot establish that a suitable train service is currently operating.

### 4.2 Metro and urban rail

Metro systems operate in selected Indian cities.

Availability must be checked for the specific destination.

ATLAS should not infer that a city has a metro service merely because it is a large city.

When recommending metro travel, verify:

- Operating network.
- Station locations.
- Service hours.
- Route connectivity.
- Current fares.
- Service disruptions.

### 4.3 Public buses

Public buses may be operated by state transport corporations, city transport agencies or private operators.

Service frequency and route coverage differ by location.

ATLAS should distinguish between:

- Urban city buses.
- Intercity buses.
- State transport services.
- Private buses.
- Tourist buses.

A historical GTFS feed should not be presented as a live timetable.

### 4.4 Auto-rickshaws and taxis

Auto-rickshaws and taxis are common in many Indian destinations, but availability, fare structures and operating practices vary.

Before displaying a fare estimate, identify:

- Applicable locality.
- Fare source.
- Effective date.
- Distance or time basis.
- Minimum fare.
- Additional charges, if applicable.

Where local fares are unavailable, ATLAS should label the amount as an estimate or leave it unavailable.

Do not apply one city's fare structure to another city.

### 4.5 Rental vehicles

Travellers may use rental cars, motorcycles or bicycles where available.

Before recommending a rental option, verify:

- Provider legitimacy.
- Rental duration.
- Deposit.
- Insurance coverage.
- Fuel policy.
- Included kilometres.
- Additional kilometre charges.
- Required documents.
- Cancellation terms.
- Local restrictions.

ATLAS should not assume that rental services are available at every destination.

### 4.6 Walking

Walking can be practical for attractions located close together.

However, route distance alone does not establish that a walking route is safe or accessible.

Consider:

- Footpaths and pedestrian crossings.
- Road traffic.
- Road surface.
- Terrain and elevation.
- Weather.
- Lighting.
- Accessibility requirements.

---

## 5. Accommodation Selection

Accommodation recommendations should reflect the planned itinerary rather than only the destination name.

### 5.1 Location suitability

Evaluate:

- Distance from the main sightseeing cluster.
- Access to public transportation.
- Road connectivity.
- Distance from the arrival point.
- Access to restaurants and essential services.
- Travel time to planned activities.

The nearest property is not necessarily the most convenient property.

### 5.2 Accommodation categories

Possible categories include:

- Hostels.
- Homestays.
- Guest houses.
- Budget hotels.
- Mid-range hotels.
- Premium hotels.
- Resorts.
- Serviced apartments.

Category labels alone do not establish quality or price.

### 5.3 Price estimation

Accommodation costs depend on:

- Destination.
- Season.
- Dates.
- Number of guests.
- Room occupancy.
- Property category.
- Booking channel.
- Cancellation conditions.

Historical price observations may be used as background only when their date, location and collection method are known.

ATLAS must not calculate a reliable destination-wide average from a very small or unrepresentative sample.

---

## 6. Weather and Seasonal Planning

Weather can significantly affect travel feasibility and comfort.

India has substantial regional and seasonal variation.

### 6.1 General seasonal considerations

Common planning considerations include:

- Summer heat in many inland regions.
- Southwest monsoon rainfall across many parts of India.
- Northeast monsoon influence in parts of southeastern India.
- Winter conditions in northern and higher-altitude regions.
- Local variations caused by elevation, geography and coastal exposure.

These are broad patterns, not destination-specific forecasts.

### 6.2 Weather-sensitive activities

ATLAS should identify activities that may be affected by:

- Heavy rainfall.
- Flooding.
- Landslides.
- Strong winds.
- Extreme heat.
- Poor visibility.
- Rough sea conditions.
- High-altitude weather.

Examples include:

- Trekking.
- Mountain driving.
- Water sports.
- Boating.
- Beach activities.
- Wildlife excursions.
- Outdoor sightseeing.

### 6.3 Weather data requirements

For current conditions and forecasts, use a current weather provider.

For historical climate information, prefer official meteorological datasets where available.

Every climate dataset should record:

- Geographic coverage.
- Observation period.
- Measurement unit.
- Data source.
- Publication or retrieval date.
- Whether values represent observations, normals or forecasts.

Historical rainfall averages must not be presented as a prediction for a specific travel date.

### 6.4 Severe weather

If an official authority issues a relevant warning, ATLAS should:

1. Identify the affected location.
2. Identify the warning period.
3. Explain which planned activities may be affected.
4. Recommend checking local authority updates.
5. Avoid recommending risky travel through affected areas.

---

## 7. Personal Safety

Safety conditions differ by destination, locality and time.

ATLAS should avoid describing an entire city, state or region as universally safe or unsafe.

### 7.1 General precautions

Travellers should consider:

- Keeping valuables secure.
- Using recognised transport providers.
- Confirming vehicle and driver details.
- Sharing travel plans with a trusted person.
- Keeping emergency contacts accessible.
- Avoiding isolated areas when appropriate.
- Following local instructions.
- Keeping copies of important travel documents securely.

### 7.2 Road safety

Road conditions and driving practices vary across India.

Travellers should:

- Use appropriate seat belts and helmets.
- Avoid distracted driving.
- Avoid driving when tired.
- Follow local traffic rules.
- Check vehicle condition before long journeys.
- Allow extra time for congested roads.
- Avoid unsafe shortcuts.

ATLAS should not optimise a route solely for minimum travel time when relevant safety constraints are known.

### 7.3 Outdoor and adventure activities

For trekking, boating, wildlife activities and adventure sports, verify:

- Operator legitimacy.
- Required permits.
- Activity restrictions.
- Weather conditions.
- Safety equipment.
- Guide requirements.
- Physical difficulty.
- Emergency arrangements.

Do not recommend restricted or hazardous activities without checking current official guidance.

### 7.4 Personal belongings and documents

Travellers should protect:

- Identity documents.
- Tickets.
- Booking confirmations.
- Payment cards.
- Mobile devices.
- Medication and prescriptions where applicable.

ATLAS should not request unnecessary sensitive personal information.

---

## 8. Health and Emergency Preparation

This section provides general preparation guidance, not medical advice.

Before travelling, travellers may wish to:

- Carry essential medication.
- Keep necessary prescriptions accessible.
- Identify nearby medical facilities.
- Check whether travel insurance is appropriate.
- Consider local environmental conditions.
- Carry drinking water where appropriate.
- Follow official health advisories.

For medical emergencies, contact local emergency services or seek assistance from the nearest appropriate medical facility.

### 8.1 Emergency information

Emergency numbers and service availability must be verified using current official sources.

Do not assume that an old contact list is still valid.

ATLAS should store emergency information with:

- Service name.
- Geographic coverage.
- Phone number.
- Official source.
- Last verification date.

If the number has not been verified, ATLAS should not present it as confirmed.

### 8.2 Natural hazards

Depending on the destination, travellers may encounter:

- Flooding.
- Landslides.
- Cyclones.
- Extreme heat.
- Forest fires.
- Coastal hazards.
- Earthquakes.

Follow local government and disaster-management authority instructions.

Do not encourage travel into an area subject to an official evacuation or safety restriction.

---

## 9. Cultural Awareness and Local Etiquette

India has diverse languages, customs, food traditions and religious practices.

Travellers should respect local expectations.

General considerations:

- Dress appropriately for the location and activity.
- Follow rules at religious and cultural sites.
- Ask permission before photographing people.
- Respect photography restrictions.
- Avoid disturbing wildlife or local communities.
- Follow local waste-disposal practices.
- Respect queues and public spaces.
- Be considerate of local customs.

ATLAS should avoid treating one cultural practice as universal across India.

When giving destination-specific cultural advice, retrieve information relevant to the actual destination.

---

## 10. Food and Dietary Requirements

Food preferences can influence both itinerary planning and budget estimation.

ATLAS should allow travellers to specify:

- Vegetarian preference.
- Vegan preference.
- Food allergies.
- Religious or personal dietary restrictions.
- Preferred cuisine.
- Spice tolerance.
- Meal frequency.

When recommending food options:

- Verify restaurant existence and location.
- Distinguish restaurant listings from confirmed opening hours.
- Avoid assuming that a restaurant can accommodate an allergy.
- Encourage direct confirmation for serious dietary restrictions.
- Label menu prices with their source and observation date.

A restaurant's listed cuisine does not guarantee that every listed dish is currently available.

---

## 11. Accessibility and Traveller Requirements

Accessibility should be treated as a planning requirement, not an optional convenience.

Where relevant, evaluate:

- Step-free access.
- Wheelchair access.
- Lift availability.
- Accessible toilets.
- Road and footpath conditions.
- Walking distance.
- Seating and rest opportunities.
- Accessible accommodation.
- Accessible transport.

A place's general listing does not prove that it is accessible.

If accessibility information is unavailable, ATLAS should state that it has not been verified.

The itinerary should not silently include activities that conflict with known mobility requirements.

---

## 12. Responsible Tourism

ATLAS should favour recommendations that respect local communities and the environment.

General principles:

- Avoid littering.
- Reduce unnecessary single-use plastics.
- Respect wildlife.
- Avoid disturbing natural habitats.
- Follow protected-area rules.
- Support legitimate local businesses.
- Respect local communities and cultural sites.
- Follow responsible wildlife-viewing practices.
- Avoid activities involving animal cruelty or illegal wildlife trade.

Where an attraction has official restrictions or visitor rules, those rules should take precedence over generic recommendations.

---

## 13. Itinerary Reliability

An itinerary should be practical, explainable and adaptable.

ATLAS should consider:

- Actual route distances and travel times.
- Attraction operating hours.
- Visit duration.
- Meal breaks.
- Rest periods.
- Arrival and departure constraints.
- Weather-sensitive activities.
- User-selected attractions.
- Transport availability.

### 13.1 Avoid false precision

Do not present uncertain estimates as exact values.

Examples:

- A route estimate is not a guarantee of arrival time.
- A historical fare is not necessarily the current fare.
- A property listing is not a confirmed reservation.
- A tourist-visit count is not an attraction's current visitor capacity.
- A historical climate average is not a weather forecast.

### 13.2 Preserve user decisions

When a traveller selects attractions, accommodation or transport preferences, ATLAS should preserve those decisions.

If the itinerary cannot satisfy every constraint:

1. Identify the conflict.
2. Explain why it occurs.
3. Present alternatives.
4. Ask for approval before removing user-selected items.
5. Recalculate dependent route, schedule and budget values after changes.

### 13.3 Handle unavailable information

When information is missing:

- Mark the field as unavailable.
- Identify what source would be required.
- Avoid inventing a replacement value.
- Continue planning where possible.
- Explain how the missing information affects confidence.

---

## 14. Source and Data Quality Requirements

ATLAS should maintain provenance for factual information.

Each dataset or document should record, where available:

- Source organisation.
- Source URL.
- Dataset or document title.
- Geographic coverage.
- Collection date.
- Publication date.
- Effective date.
- Observation period.
- Licence or usage conditions.
- Units.
- Known limitations.

### 14.1 Source priority

For factual travel information, prefer:

1. Relevant government departments and official authorities.
2. Official transport operators.
3. Official tourism organisations.
4. Official meteorological and disaster-management agencies.
5. Reputable research institutions.
6. Established service providers.
7. Secondary sources with transparent methodology.

A source being available online does not automatically make it authoritative.

### 14.2 Conflicting sources

When sources disagree:

- Compare publication and effective dates.
- Compare geographic coverage.
- Check whether the values measure the same thing.
- Prefer the most relevant authoritative source.
- Retain the disagreement where it cannot be resolved.
- Avoid silently combining incompatible values.

### 14.3 Historical data

Historical information may be useful for context and trend analysis.

It must not be labelled current unless its validity has been verified.

Examples include:

- Old public transport schedules.
- Historical fare tables.
- Old hotel prices.
- Previous tourism statistics.
- Historical weather observations.

---

## 15. ATLAS Retrieval and Recommendation Rules

When retrieving information from this document, ATLAS should follow these rules:

1. Use this document for general travel-planning guidance.
2. Use destination-specific documents for local customs, attractions and regional context.
3. Use structured datasets for numerical benchmarks.
4. Use live services for current prices, schedules, routes and availability.
5. Distinguish estimates from confirmed values.
6. Preserve source dates and geographic scope.
7. Do not infer current conditions from historical records.
8. Do not invent missing information.
9. Respect user constraints and selected attractions.
10. Explain uncertainty when it affects a recommendation.

### Recommended data separation

| Information                        | Preferred source                      |
| ---------------------------------- | ------------------------------------- |
| General travel guidance            | RAG documents                         |
| Destination descriptions           | Destination knowledge documents       |
| Historical fare observations       | Structured datasets                   |
| Current public transport fares     | Official operator or authority        |
| Current train schedules            | Official railway service              |
| Current road routes and ETAs       | Routing service                       |
| Current weather                    | Weather provider                      |
| Actual accommodation listings      | Accommodation search provider         |
| Confirmed room availability        | Booking provider confirmation         |
| Attraction details and coordinates | Places or official attraction sources |
| Current safety warnings            | Relevant government authority         |

---

## 16. Official Reference Sources

These are starting points for verification, not guarantees that every required dataset is available.

### National tourism

Ministry of Tourism, Government of India:
https://tourism.gov.in/

Incredible India:
https://www.incredibleindia.gov.in/

### Meteorological information

India Meteorological Department:
https://mausam.imd.gov.in/

### Railways

Indian Railways:
https://indianrailways.gov.in/

IRCTC:
https://www.irctc.co.in/

### Disaster management

National Disaster Management Authority:
https://ndma.gov.in/

### Government open data

Open Government Data Platform India:
https://www.data.gov.in/

### Road transport

Ministry of Road Transport and Highways:
https://morth.nic.in/

Always verify that a specific page or dataset is relevant, current and legally reusable before incorporating it into ATLAS.

---

## 17. Important Limitations

This document does not provide:

- Live transport schedules.
- Live transport fares.
- Current hotel prices.
- Confirmed room availability.
- Current restaurant menu prices.
- Live weather forecasts.
- Real-time road conditions.
- Destination-specific safety guarantees.
- Medical or legal advice.

These require separate sources and verification.

**Final rule:** ATLAS should be useful without pretending to know information that it cannot verify.
