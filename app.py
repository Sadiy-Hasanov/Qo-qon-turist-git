import json
import os
from pathlib import Path
from flask import Flask, jsonify, render_template, request
import requests

app = Flask(__name__)

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "places.json"

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")


def load_places_data():
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_to_supabase(table: str, payload: dict):
    if not SUPABASE_URL or not SUPABASE_KEY:
        return {"ok": False, "reason": "Supabase env variables not set"}

    url = f"{SUPABASE_URL}/rest/v1/{table}"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    resp = requests.post(url, json=payload, headers=headers, timeout=10)
    return {"ok": resp.status_code in (200, 201), "status": resp.status_code, "data": resp.text}


def send_telegram_message(chat_id: int, text: str):
    if not BOT_TOKEN:
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    requests.post(
        url,
        json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
        timeout=10,
    )


@app.route("/")
def index():
    data = load_places_data()
    return render_template("index.html", data=data)


@app.route("/api/places")
def api_places():
    data = load_places_data()
    query = request.args.get("q", "").strip().lower()
    if query:
        filtered = [
            p for p in data["places"]
            if query in p["name"].lower()
            or query in p["category"].lower()
            or query in p["description"].lower()
        ]
        return jsonify({"places": filtered})
    return jsonify(data)


@app.route("/api/reviews", methods=["POST"])
def add_review():
    body = request.get_json(silent=True) or {}
    tourist_name = (body.get("tourist_name") or "").strip()
    place_name = (body.get("place_name") or "").strip()
    comment = (body.get("comment") or "").strip()

    if not tourist_name or not comment:
        return jsonify({"error": "Ism va izoh majburiy"}), 400

    record = {
        "tourist_name": tourist_name,
        "place_name": place_name or "Umumiy Qo'qon",
        "comment": comment,
    }

    result = save_to_supabase("tourist_reviews", record)
    if not result["ok"]:
        return jsonify({"status": "saved_locally_only", "record": record, "supabase": result}), 200

    return jsonify({"status": "saved", "record": record}), 201


@app.route("/webhook", methods=["POST"])
def telegram_webhook():
    update = request.get_json(silent=True) or {}
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    text = (message.get("text") or "").strip()

    if not chat_id or not text:
        return jsonify({"ok": True})

    data = load_places_data()
    places = data["places"]

    if text in ("/start", "Start"):
        reply = (
            "Assalomu alaykum! <b>Qo'qon Turist Gid</b> botiga xush kelibsiz.\n\n"
            "• /places — barcha tarixiy joylar ro'yxati\n"
            "• Joy nomini yozing (masalan: <i>Xudoyorxon</i> yoki <i>Jome</i>)"
        )
    elif text == "/places":
        lines = ["<b>Qo'qondagi asosiy joylar:</b>\n"]
        for p in places:
            lines.append(f"• <b>{p['name']}</b> ({p['category']}) — {p['hours']}")
        reply = "\n".join(lines)
    else:
        q = text.lower()
        matches = [p for p in places if q in p["name"].lower() or q in p["category"].lower()]
        if matches:
            p = matches[0]
            reply = (
                f"<b>{p['name']}</b>\n"
                f"Toifa: {p['category']}\n"
                f"Manzil: {p['address']}\n"
                f"Ish vaqti: {p['hours']}\n\n"
                f"{p['description']}\n"
                f"<i>Maslahat: {p['tips']}</i>"
            )
        else:
            reply = "Bu so'rov bo'yicha joy topilmadi. <b>/places</b> buyrug'ini yuborib ko'ring."

    send_telegram_message(chat_id, reply)
    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
