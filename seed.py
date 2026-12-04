"""
Load 3 sample meetings into the database so the app can be tried right away.
Each sample is analyzed by the same AI function the web page uses (Gemini if a key is set,
otherwise the rule-based fallback).

    python seed.py
"""
from dotenv import load_dotenv

load_dotenv()

import ai  # noqa: E402
import db  # noqa: E402

SAMPLES = [
    {
        "title": "Q1 pricing decision", "date": "2026-11-24", "duration_min": 45,
        "attendees": 6, "needed": 5, "hourly_rate": 50, "had_agenda": True,
        "goal": "Choose between pricing plan A and plan B",
        "notes": """Finance shared revenue estimates for both plans.
Plan B earns ~12% more in year one but may lose small customers.
Sales confirmed most small customers are on annual contracts.
Decided: adopt plan B, Pro tier at $19/month.
Decided: annual billing gets 20% off.
Action: Lily to update the pricing page by Nov 28.
Action: James to brief the sales team by Nov 26.""",
    },
    {
        "title": "Monday all-hands status", "date": "2026-11-25", "duration_min": 60,
        "attendees": 12, "needed": 4, "hourly_rate": 50, "had_agenda": False,
        "goal": "",
        "notes": """Each team read out their status update in turn.
Design: still working on onboarding screens.
Backend: fixed some bugs.
Marketing: preparing the newsletter.
Someone asked about last week's open issues, nobody knew.
We should follow up on that.""",
    },
    {
        "title": "New hire onboarding process", "date": "2026-11-27", "duration_min": 90,
        "attendees": 5, "needed": 4, "hourly_rate": 50, "had_agenda": False,
        "goal": "Plan the first week for new engineers",
        "notes": """Talked through problems from the last two new hires: laptops late, no mentor.
Long side discussion about the office seating plan.
Decided: every new engineer gets a mentor on day one.
Action: Chen to draft an onboarding checklist by Dec 5.
Still open: who owns laptop ordering.""",
    },
]

if __name__ == "__main__":
    db.init_db()
    print(f"AI mode: {ai.mode()}")
    for m in SAMPLES:
        analysis = ai.analyze_meeting(m)
        meeting_id = db.insert_meeting(m)
        db.insert_analysis(meeting_id, analysis)
        print(f"  #{meeting_id} {m['title']}: {analysis['score']} ({analysis['verdict']})")
    print("Done. Start the app with: python app.py")
