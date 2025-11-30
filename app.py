from flask import Flask, render_template, request, jsonify
import spacy
import re
import googlemaps
import random

app = Flask(__name__)

# Load spaCy model
nlp = spacy.load("en_core_web_sm")

# Google Maps client
gmaps = googlemaps.Client(key="AIzaSyCBmORwugS8TTnmJPdm8OjyR3MEu49t_lw")

TRANSPORT_MODES = ["keke", "bus", "bike", "okada"]

# ✅ Conversation memory
session = {
    "origin": None,
    "destination": None,
    "distance": None,
    "duration": None,
    "last_mode": None,
    "last_directions": None
}


# ✅ Detect slang intent (Stage 10)
def detect_slang_intent(msg):
    msg = msg.lower()

    if "cheap" in msg or "cheapest" in msg or "how much" in msg or "collect" in msg:
        return "price_check"

    if "show road" in msg or "how i go reach" in msg or "how to reach" in msg or "show me road" in msg:
        return "directions_again"

    if "stress" in msg or "less stress" in msg or "stress free" in msg:
        return "less_stress"

    if "safe" in msg or "safety" in msg:
        return "safety"

    return None


def extract_transport_mode(message):
    message = message.lower()
    for mode in TRANSPORT_MODES:
        if mode in message:
            return mode
    return None


def extract_locations_spacy(message):
    doc = nlp(message)
    places = [ent.text for ent in doc.ents if ent.label_ in ["GPE", "LOC"]]
    if len(places) >= 2:
        return places[0], places[1]
    return None, None


def extract_locations_regex(message):
    message = message.lower()
    match = re.search(r"from (.+?) to (.+)", message)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return None, None


def extract_origin_destination(message):
    o, d = extract_locations_spacy(message)
    if o and d:
        return o, d
    return extract_locations_regex(message)


def normalize_location(place):
    return f"{place.strip().title()}, Kaduna, Nigeria"


def get_distance_time(origin, destination):
    try:
        result = gmaps.distance_matrix(
            origins=origin,
            destinations=destination,
            mode="driving"
        )
        element = result["rows"][0]["elements"][0]

        if element["status"] != "OK":
            return None, None

        km = float(element["distance"]["text"].replace("km", "").strip())
        duration = element["duration"]["text"]
        return km, duration

    except Exception as e:
        print("Google Maps error:", e)
        return None, None


# ✅ Stage 12 — Multi-hop 3‑stop Kaduna routes
def generate_multi_hop_route(origin, destination, mode):
    # Different junction pools for each mode
    keke_junctions = [
        "Command Junction", "Ahmadu Bello Way", "NNPC Junction",
        "Kawo Under Bridge", "Sabo Roundabout", "Barnawa Junction"
    ]

    bus_junctions = [
        "Central Market", "Leventis Roundabout", "Stadium Roundabout",
        "Kaduna Polytechnic", "Katsina Road", "UTC Junction"
    ]

    bike_junctions = [
        "Refinery Junction", "Unguwan Rimi", "Malali Roundabout",
        "Nagogo Road", "Independence Way", "Ali Akilu Road"
    ]

    if mode == "keke":
        pool = keke_junctions
    elif mode == "bus":
        pool = bus_junctions
    else:
        pool = bike_junctions

    # Pick 2 unique stops
    stop1, stop2 = random.sample(pool, 2)

    directions = f"""
Directions for {mode.title()} from {origin.title()} to {destination.title()} ✅

1. Start for {origin.title()}
2. Move go {origin.title()} Junction
3. Enter {mode} wey dey go {stop1}
4. Drop for {stop1}
5. Enter another {mode} go {stop2}
6. Drop for {stop2}
7. Enter last {mode} go {destination.title()}
8. Drop for {destination.title()}

Make you dey go steady.
"""
    return directions


# ✅ Fare rules
def calculate_fare(mode, km):
    mode = mode.lower()
    if mode == "keke":
        base, per_km, minimum = 100, 70, 200
    elif mode == "bus":
        base, per_km, minimum = 50, 40, 100
    elif mode in ["bike", "okada"]:
        base, per_km, minimum = 150, 100, 300
    else:
        base, per_km, minimum = 100, 70, 200

    fare = base + (km * per_km)
    return max(minimum, round(fare))


@app.route("/")
def index():
    return render_template("chat.html")


@app.route("/chat", methods=["POST"])
def chat():
    msg = request.json.get("message", "").lower().strip()

    # ✅ Stage 10 slang intent
    slang = detect_slang_intent(msg)

    if slang == "price_check":
        if not session["distance"]:
            return jsonify({"reply": "Oga calm down, tell me where you dey go first."})

        km = session["distance"]
        fares = {
            "keke": calculate_fare("keke", km),
            "bus": calculate_fare("bus", km),
            "bike": calculate_fare("bike", km)
        }

        return jsonify({"reply":
            f"Keke go collect ₦{fares['keke']}\n"
            f"Bus na ₦{fares['bus']} (cheap pass)\n"
            f"Bike go run am ₦{fares['bike']} sharp sharp"
        })

    if slang == "directions_again":
        if session["last_directions"]:
            return jsonify({"reply": "Oya make I show you road again:\n\n" + session["last_directions"]})
        return jsonify({"reply": "I never show you road before. Tell me where you dey go."})

    if slang == "less_stress":
        return jsonify({"reply": "If na less stress you want, bike dey always sharp. Keke sef no bad."})

    if slang == "safety":
        return jsonify({"reply": "For safety, bus steady pass. Bike fast but shine your eye."})

    # ✅ User chooses transport mode
    if msg in ["keke", "bus", "bike", "okada"]:
        if not session["origin"]:
            return jsonify({"reply": "Tell me where you dey go first."})

        origin = session["origin"]
        destination = session["destination"]
        km = session["distance"]

        directions = generate_multi_hop_route(origin, destination, msg)
        fare = calculate_fare(msg, km)

        session["last_mode"] = msg
        session["last_directions"] = directions

        reply = f"""{directions}

If na {msg.title()} you wan use, e go collect around ₦{fare}.
"""
        return jsonify({"reply": reply})

    # ✅ New route detection
    origin, destination = extract_origin_destination(msg)

    if not origin or not destination:
        return jsonify({"reply": "Try am like: from Barnawa to Kawo."})

    origin_norm = normalize_location(origin)
    destination_norm = normalize_location(destination)

    km, duration = get_distance_time(origin_norm, destination_norm)

    if not km:
        return jsonify({"reply": "Google Maps no fit find this route. Try another landmark."})

    # ✅ Save route
    session["origin"] = origin
    session["destination"] = destination
    session["distance"] = km
    session["duration"] = duration
    session["last_mode"] = None
    session["last_directions"] = None

    fares = {
        "keke": calculate_fare("keke", km),
        "bus": calculate_fare("bus", km),
        "bike": calculate_fare("bike", km)
    }

    reply = f"""
Oya we don see your trip ✅

From: {origin.title()}
To: {destination.title()}
Distance: {km:.1f} km
Time: {duration}

Transport wey dey available:
- Keke: ₦{fares['keke']}
- Bus: ₦{fares['bus']}
- Bike: ₦{fares['bike']}

Oya choose your ride — just type: keke, bus or bike.
"""

    return jsonify({"reply": reply})


if __name__ == "__main__":
    app.run(debug=True)