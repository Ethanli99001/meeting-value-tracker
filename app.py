"""
Meeting Value Tracker - Flask backend.

Workflow:  user input (web page) -> AI analysis (Gemini) -> SQLite storage -> results shown on the page.

Routes
  GET    /                         the web page
  GET    /api/meetings             list all saved meetings (with latest AI analysis)
  GET    /api/meetings/<id>        one meeting with its latest analysis and all past analyses
  POST   /api/meetings             save a new meeting, analyze it with AI, store the result
  POST   /api/meetings/<id>/analyze  run the AI analysis again and store a new result
  DELETE /api/meetings/<id>        delete a meeting and its analyses
"""
import os

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request

import ai
import db

load_dotenv()  # reads GEMINI_API_KEY etc. from the .env file

app = Flask(__name__)
db.init_db()


def read_meeting_input(data):
    """Validate the JSON body sent by the page and return a clean dict."""
    def num(key, default=0):
        try:
            return max(0, float(data.get(key, default) or 0))
        except (TypeError, ValueError):
            return default

    meeting = {
        "title": (data.get("title") or "").strip(),
        "date": (data.get("date") or "").strip(),
        "duration_min": int(num("duration_min")),
        "attendees": int(num("attendees")),
        "needed": int(num("needed")),
        "hourly_rate": num("hourly_rate"),
        "goal": (data.get("goal") or "").strip(),
        "had_agenda": bool(data.get("had_agenda")),
        "notes": (data.get("notes") or "").strip(),
    }
    errors = []
    if not meeting["title"]:
        errors.append("Meeting title is required.")
    if not meeting["notes"]:
        errors.append("Meeting notes are required so the AI has something to analyze.")
    if meeting["attendees"] < 1:
        errors.append("Attendees must be at least 1.")
    if meeting["duration_min"] < 1:
        errors.append("Duration must be at least 1 minute.")
    meeting["needed"] = min(meeting["needed"], meeting["attendees"])
    return meeting, errors


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/meetings")
def list_meetings():
    return jsonify(db.list_meetings())


@app.get("/api/meetings/<int:meeting_id>")
def get_meeting(meeting_id):
    meeting = db.get_meeting(meeting_id)
    if not meeting:
        return jsonify({"error": "Meeting not found."}), 404
    return jsonify(meeting)


@app.post("/api/meetings")
def create_meeting():
    meeting, errors = read_meeting_input(request.get_json(silent=True) or {})
    if errors:
        return jsonify({"error": " ".join(errors)}), 400

    # 1) AI processing
    try:
        analysis = ai.analyze_meeting(meeting)
    except ai.AIError as e:
        return jsonify({"error": str(e)}), 502

    # 2) Database storage (meeting + its analysis)
    meeting_id = db.insert_meeting(meeting)
    db.insert_analysis(meeting_id, analysis)

    # 3) Send the saved record back so the page can display it
    return jsonify(db.get_meeting(meeting_id)), 201


@app.post("/api/meetings/<int:meeting_id>/analyze")
def reanalyze(meeting_id):
    meeting = db.get_meeting(meeting_id)
    if not meeting:
        return jsonify({"error": "Meeting not found."}), 404
    try:
        analysis = ai.analyze_meeting(meeting)
    except ai.AIError as e:
        return jsonify({"error": str(e)}), 502
    db.insert_analysis(meeting_id, analysis)
    return jsonify(db.get_meeting(meeting_id))


@app.delete("/api/meetings/<int:meeting_id>")
def delete_meeting(meeting_id):
    if not db.delete_meeting(meeting_id):
        return jsonify({"error": "Meeting not found."}), 404
    return jsonify({"ok": True})


@app.get("/api/status")
def status():
    """Lets the page show whether a real AI key is configured."""
    return jsonify({"ai_mode": ai.mode(), "model": ai.model_name()})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=True, port=port)
