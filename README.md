# Meeting Value Tracker

**Author:** Ethan Li (individual project)
**Reflection:** [Vibe Coding Reflection (Google Doc)](https://docs.google.com/document/d/1hemS37g6b4Bg0CQuSU6I2Fk5_55D4uHzkXsqoX1EL6w/edit?usp=sharing)
Many meetings cost hours of people's time and produce nothing. Meeting Value Tracker lets you paste the raw notes of a meeting. An AI model reads them, pulls out the decisions and action items, scores the meeting from 0 to 100, says whether it was worth holding, and suggests how to run the next one better. Every meeting and its AI analysis is saved in a database, so the team can look back at past meetings and see how much time and money went into meetings that were not worth it.

## Workflow

```
Web page form  ──POST /api/meetings──▶  Flask (app.py)
                                           │
                                           ├─▶ ai.py  ──▶ Google Gemini API (score, verdict, decisions, action items, tips)
                                           │
                                           └─▶ db.py  ──▶ SQLite (meetings.db): tables `meetings` + `analyses`
                                           │
Web page scorecard + history table  ◀──────┘  (GET /api/meetings, GET /api/meetings/<id>)
```

1. **Input:** the user enters the meeting title, date, length, number of attendees, how many were really needed, average hourly cost, the goal, whether an agenda was sent, and the raw notes.
2. **AI processing:** the backend sends these details to Google Gemini with a prompt that asks for JSON output. The reply is checked and cleaned (score clamped to 0–100, lists forced to the right types) before it is used.
3. **Database storage:** the meeting is stored in the `meetings` table and the AI result in the `analyses` table, linked by `meeting_id`.
4. **Results:** the page shows the score gauge, verdict, cost, decisions, action items with owners, and tips.
5. **Retrieval:** the "Saved meetings" table loads every meeting from the database, with totals (average score, total cost, money spent on "Not worth it" meetings). Click **Open** to reload any meeting, or **Re-analyze** to run the AI again. Each analysis is stored as a new row, so earlier ones are kept. When a meeting has been analyzed more than once, the scorecard shows an **Analysis history** row (e.g. "3 runs, scores 72–78"); click any run to see that analysis again.

## What is stored

| Table | Columns |
|---|---|
| `meetings` | id, title, date, duration_min, attendees, needed, hourly_rate, goal, had_agenda, notes, created_at |
| `analyses` | id, meeting_id, score, verdict, summary, reasons (JSON), decisions (JSON), action_items (JSON), tips (JSON), could_be_async, model, created_at |

Cost is calculated, not stored: `attendees × duration / 60 × hourly_rate`.

## Tools

| Part | Tool |
|---|---|
| Frontend | HTML, CSS, plain JavaScript (`templates/index.html`, `static/`) |
| Backend | Python 3, Flask |
| Database | SQLite (Python's built-in `sqlite3` module; file `meetings.db`) |
| AI | Google Gemini API, free tier (`gemini-3.1-flash-lite` by default, set in `.env`), called with `requests` |
| Config | `python-dotenv` to read the API key from `.env` |
| AI coding assistant | Claude Code |

## How to run

You need Python 3.10 or newer.

1. **Get a free Gemini API key** at <https://aistudio.google.com/apikey> (sign in with a Google account).

2. **Install the dependencies** (from inside the project folder):

   ```bash
   python -m venv venv
   ```
   Activate it. **Windows (PowerShell):**

   ```powershell
   .\venv\Scripts\Activate.ps1
   ```

   If PowerShell says "running scripts is disabled on this system", run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then activate again.

   **macOS / Linux:**

   ```bash
   source venv/bin/activate
   ```
   ```bash
   pip install -r requirements.txt
   ```

3. **Add your key:** copy `.env.example` to `.env` (Windows: `copy .env.example .env`, then `notepad .env`) and replace `your-gemini-api-key-here` with your key. `.env` is in `.gitignore`, so the key is never committed.

   To see which models your key can use, run `python check_models.py`. If the model in `.env` is not available (HTTP 404), the app automatically switches to the newest available Flash model and prints which one it chose.

4. **(Optional) Load 3 sample meetings:**

   ```bash
   python seed.py
   ```

5. **Start the app:**

   ```bash
   python app.py
   ```

   Open <http://localhost:5000>.

6. **Try it:** click **Load sample notes**, then **Analyze & save**. The result appears on the right and the meeting appears in **Saved meetings**. Stop the server and start it again: the meetings are still there.

The badge at the top right shows which AI is in use. Without a key the app still runs, using a simple rule-based fallback, and every result is labeled "rule-based fallback" so it is never mistaken for AI output.

## Project structure

```
app.py              Flask routes (the API and the page)
ai.py               Prompt, Gemini API call, JSON parsing/cleaning, fallback
db.py               SQLite schema and queries
seed.py             Loads sample meetings
check_models.py     Lists the Gemini models your key can use
templates/index.html
static/app.js       Calls the API, renders the scorecard and history
static/style.css
.env.example        Placeholder config (copy to .env)
requirements.txt
```

## Contributions

This was an individual project. **Ethan Li** did all of the work: choosing the idea, directing the AI coding assistant, setting up and running the app on Windows, configuring the Gemini API key, diagnosing the API errors (404, 503, timeouts) and choosing a working model, testing the full save-and-retrieve workflow, publishing the code to GitHub, and writing the reflection and demo video.

## Known limitations

- The Gemini free tier has a rate limit. If you analyze many meetings quickly you will see a "rate limit reached" message; wait a minute and try again.
- There are no user accounts, so everyone using the same server shares the same meeting list.
- The score is the AI's judgment and can change a little between runs. The Analysis history row shows this range so the user can see how stable the score is.
- Meetings cannot be edited after saving; delete one and save it again instead.
- On the free tier, the newest Gemini Flash models (e.g. `gemini-3.5-flash`, `gemini-3.8-flash`) were often overloaded during testing: HTTP 503 or no answer within 60 seconds. `gemini-3.1-flash-lite` answered in about 3 seconds, so it is the default. The app retries 503 errors up to 3 times and shows a clear message on timeout.
- Google retires Gemini model names over time. The app falls back to an available Flash model automatically, but you can pin one with `GEMINI_MODEL` in `.env`.
- Cost is an estimate based on one average hourly rate for everyone.
