"""
Weekly prospect refresh harness
===============================
Re-runs the deterministic parts of the research engine over prospects.csv,
refreshes the dated market anchor, and DIFFS against last week's snapshot to
flag changes (new prospects, lane changes, market-anchor date change). Writes a
change report the SDR/AE can scan in a minute, then updates the snapshot.

The deep web research per company (PV, Firmenbuch, decision-maker) is done by
the scheduled Cowork agent using research_prompt.de.txt; this harness gives that
run its structure, its before/after diff, and its ROI run log. It SENDS NOTHING.

Usage:  python weekly_refresh.py
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os

import research_engine as R

HERE = os.path.dirname(os.path.abspath(__file__))
SNAP_DIR = os.path.join(HERE, "snapshots")
REPORT_DIR = os.path.join(HERE, "reports")


def load_prospects() -> list[dict]:
    path = os.path.join(HERE, "prospects.csv")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if (r.get("company") or "").strip()]


def build_snapshot(prospects: list[dict], anchor: dict) -> dict:
    rows = {}
    for p in prospects:
        name = p["company"].strip()
        lane = R.classify_lane(name, extra_text=f"{p.get('region','')} {p.get('notes','')}")
        rows[name.lower()] = {
            "company": name, "country": p.get("country", ""),
            "region": p.get("region", ""), "lane": lane["lane"],
            "laneLabel": lane["laneLabel"], "reason": lane["reason"],
        }
    return {"generated": dt.datetime.now().isoformat(timespec="seconds"),
            "anchor_report_date": anchor["report_date"],
            "anchor_data_month": anchor["data_month"], "prospects": rows}


def diff(prev: dict | None, curr: dict) -> list[str]:
    changes: list[str] = []
    prev_rows = (prev or {}).get("prospects", {})
    curr_rows = curr["prospects"]
    for key, row in curr_rows.items():
        if key not in prev_rows:
            changes.append(f"NEU: {row['company']} → Lane {row['lane'].upper()} ({row['reason']})")
        elif prev_rows[key]["lane"] != row["lane"]:
            changes.append(f"LANE-WECHSEL: {row['company']} "
                           f"{prev_rows[key]['lane'].upper()} → {row['lane'].upper()}")
    for key, row in prev_rows.items():
        if key not in curr_rows:
            changes.append(f"ENTFERNT aus Liste: {row['company']}")
    if prev and prev.get("anchor_data_month") != curr["anchor_data_month"]:
        changes.append(f"MARKTANKER aktualisiert: Datenstand "
                       f"{prev.get('anchor_data_month')} → {curr['anchor_data_month']}")
    return changes


def main() -> None:
    os.makedirs(SNAP_DIR, exist_ok=True)
    os.makedirs(REPORT_DIR, exist_ok=True)
    anchor = R.load_market_anchor()
    prospects = load_prospects()
    curr = build_snapshot(prospects, anchor)

    snap_path = os.path.join(SNAP_DIR, "last_run.json")
    prev = None
    if os.path.exists(snap_path):
        with open(snap_path, encoding="utf-8") as fh:
            prev = json.load(fh)

    changes = diff(prev, curr)
    today = dt.date.today().isoformat()
    report = os.path.join(REPORT_DIR, f"refresh_{today}.md")
    with open(report, "w", encoding="utf-8") as fh:
        fh.write(f"# nobile Prospect-Refresh {today}\n\n")
        fh.write(f"Prospects: {len(prospects)} · Marktanker-Datenstand "
                 f"{anchor['data_month']} (Report {anchor['report_date']})\n\n")
        fh.write("## Änderungen seit letztem Lauf\n\n")
        fh.write("\n".join(f"- {c}" for c in changes) if changes
                 else "- keine strukturellen Änderungen\n")
        fh.write("\n\n## Aktuelle Lane-Zuordnung\n\n")
        for row in curr["prospects"].values():
            fh.write(f"- **{row['company']}** ({row['region'] or row['country']}): "
                     f"{row['lane'].upper()} — {row['laneLabel']}\n")
        fh.write("\n## Nächster Schritt\n\n")
        fh.write("Für jeden SDR-Prospect den Research-Prompt (research_prompt.de.txt) "
                 "ausführen, Briefing mit der Engine prüfen, dann menschliche Freigabe. "
                 "Kein Versand durch dieses Tool.\n")

    with open(snap_path, "w", encoding="utf-8") as fh:
        json.dump(curr, fh, ensure_ascii=False, indent=2)
    with open(os.path.join(HERE, "runs_log.csv"), "a", encoding="utf-8") as fh:
        fh.write(f'{dt.datetime.now().isoformat(timespec="seconds")},'
                 f'weekly_refresh,{len(prospects)},{len(changes)}\n')

    print(f"Refresh fertig. {len(prospects)} Prospects, {len(changes)} Änderungen.")
    print(f"Report: {report}")


if __name__ == "__main__":
    main()
