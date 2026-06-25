# nobile Research Engine

Per-company B2B research **briefings** for the SDR team (AT/DE), built to
`FRAMEWORK.md`. You enter one company; the tool pre-classifies the lane, builds
the dated market anchor, hands you a ready research prompt for the Cowork agent,
then validates the returned JSON briefing against the schema and the Definition
of Done. It produces satellite deeplinks for the operator's roof check.

**It never sends anything.** Output is a decision briefing for human review and
HubSpot entry. Cold outreach itself stays a human, legally-gated step
(UWG §7 / TKG §174; BVerwG 6 C 3.23). Not legal advice — confirm with nobile Legal.

This engine sits *downstream* of the OpenStreetMap lead finder: that tool finds
candidate companies in a region, this one researches a named company in depth.

---

## Installation

1. Install **Python 3.10+** — https://www.python.org/downloads/
   (Windows: tick *"Add python.exe to PATH"* during install).
2. Double-click the launcher in this folder:
   - **Windows:** `run_windows.bat`
   - **Mac / Linux:** `run_mac.command`
     (first time on Mac: right-click → Open to clear the unidentified-developer
     prompt; if it won't run, `chmod +x run_mac.command`).
3. First run creates a virtual environment and installs dependencies
   (needs internet, ~1 min), then opens `http://localhost:8501` in your browser.

Manual install (any OS), if you prefer the terminal:

```
cd nobile-research-engine
python -m venv .venv
# Windows:  .venv\Scripts\activate     |  Mac/Linux:  source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

---

## Daily use

**Tab 1 · Recherche vorbereiten** — enter the company (left). You get the lane
pre-screen (sdr / ae / cust / out with the reason), the dated market anchor, the
filled research prompt to paste into the Cowork agent or an API call, and an
empty schema-valid briefing skeleton.

**Tab 2 · Briefing prüfen** — paste the JSON the agent returns. The tool checks
the schema + the full Definition of Done (every fact tagged, every gap sourced,
no switchboard-as-direct-line, lane set, anchor dated, no "keine PV", compliance
status present, nothing sent) and renders the briefing with a satellite deeplink.

**Tab 3 · Werkzeuge** — validate a UID against EU-VIES; geocode a verified
address into coordinates + a Google-Maps satellite deeplink.

---

## Weekly refresh (scheduled)

`weekly_refresh.py` re-runs the deterministic checks over `prospects.csv`,
refreshes the dated market anchor, and **diffs against last week** to flag new
prospects, lane changes, and anchor updates. It writes a short report to
`reports/` and updates `snapshots/last_run.json`.

```
python weekly_refresh.py
```

Add companies to `prospects.csv` (`company,country,region,notes`). A scheduled
task can run this weekly and surface the change report; the deep per-company
research is then run by the Cowork agent using `research_prompt.de.txt`.

---

## Test run

**Offline** (no internet — uses the deterministic core and the demo prospect):

```
python weekly_refresh.py        # writes reports/refresh_<date>.md
python -c "import research_engine as R; print(R.classify_lane('Verbund AG'))"
```

Expected: a refresh report listing the prospect with its lane, and
`{'lane': 'out', ...}` for Verbund (negative screen catches energy peers).

**Online** (needs internet — exercises the two live calls):

- In the app, **Tab 3**: enter `ATU65039148` → *UID gegen VIES prüfen* (live
  EU-VIES validation), and a real address → *Geocoden* (live Nominatim →
  coordinates + satellite deeplink).
- These are the only network calls. Everything else (lane, anchor, schema, DoD)
  is deterministic and works offline.

---

## Files

| File | Purpose |
|------|---------|
| `FRAMEWORK.md` | Canonical spec (sections 0–14). Behaviour is wired to this. |
| `research_engine.py` | Deterministic core: lane screen, anchor, VIES, geocode, PV scan, schema + DoD validator. |
| `research_prompt.de.txt` | The German research prompt for the Cowork agent / API (Anhang A). |
| `app.py` | Streamlit UI (prepare / validate / tools). |
| `weekly_refresh.py` | Weekly prospect re-screen + diff report. |
| `prospects.csv` | Your active prospect list. |
| `market_anchor.json` | Dated market figures the anchors cite (update from the Power Market Report). |
| `requirements.txt`, `run_*.{bat,command}`, `.streamlit/config.toml` | Setup. |

Market figures and verified facts age — update `market_anchor.json` from the
newest nobile Power Market Report before each campaign.
