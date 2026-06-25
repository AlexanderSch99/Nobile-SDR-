"""
nobile Research Engine - Streamlit UI
=====================================
Single-company B2B research briefings per FRAMEWORK.md. Two jobs:
  1) Prepare a research run: pre-classify the lane, pre-build the dated market
     anchor, and emit the filled research prompt to hand to the Cowork agent / API.
  2) Validate the JSON briefing the agent returns against the schema + the
     Definition of Done, render it, and produce satellite deeplinks for the
     operator's mandatory roof check.

HARD RULE (wired in, not optional): this tool never sends anything. Output is a
briefing for human review and HubSpot entry only.
"""
from __future__ import annotations

import json
import os
import time

import streamlit as st

import research_engine as R

APP_DIR = os.path.dirname(os.path.abspath(__file__))

st.set_page_config(page_title="nobile Research Engine", page_icon=":mag:", layout="wide")

GREEN, AMBER, SLATE = "#1E7A46", "#F5A623", "#1F2937"
LANE_COLOR = {"sdr": "#1E7A46", "ae": "#2A7DE1", "cust": "#7A5AF5", "out": "#9AA0A6"}

st.markdown(
    f"""<div style="background:{GREEN};padding:14px 20px;border-radius:8px;margin-bottom:6px">
    <span style="color:white;font-size:23px;font-weight:700">nobile Research Engine</span>
    <span style="color:#CDEBD8;font-size:14px;margin-left:10px">
    Belegbare B2B-Briefings (AT/DE) &middot; kein Versand</span></div>""",
    unsafe_allow_html=True,
)
st.warning("Dieses Tool **sendet nie**. Es erstellt Briefings als Entscheidungsgrundlage. "
           "Versand braucht immer menschliche Freigabe (UWG §7 / TKG §174, BVerwG 6 C 3.23). "
           "Rechtliche Einordnung durch nobile Legal zu bestätigen.")

anchor = R.load_market_anchor()

# --------------------------------------------------------------------------
# SIDEBAR - input (FRAMEWORK section 2)
# --------------------------------------------------------------------------
with st.sidebar:
    st.subheader("Eingabe")
    name = st.text_input("Unternehmen *", placeholder="z. B. Mittelstand Logistik GmbH")
    country = st.selectbox("Land", ["AT", "DE"], index=0)
    region = st.text_input("Region / Ort (optional)", placeholder="z. B. Burgenland, Eisenstadt")
    industry = st.text_input("Branche (Hook-Zuordnung)", placeholder="z. B. Logistik, Bäckerei, Immobilien")
    st.caption("Bereits bekannte SDR-Daten (optional, werden als [SDR-geliefert] übernommen):")
    k_contact = st.text_input("Kontaktperson")
    k_phone = st.text_input("Telefon Zentrale")
    k_email = st.text_input("E-Mail")
    st.divider()
    st.metric("Marktanker (Datenstand)", anchor["data_month"],
              help=f"PV Capture {anchor['pv_capture_pct_of_baseload']}% des Baseload, "
                   f"Stand {anchor['report_date']} ({anchor['source']})")

known = {k: v for k, v in {"Kontaktperson": k_contact, "Telefon": k_phone,
                           "E-Mail": k_email}.items() if v.strip()}

tab_prep, tab_validate, tab_tools = st.tabs(
    ["1 · Recherche vorbereiten", "2 · Briefing prüfen", "Werkzeuge"])

# --------------------------------------------------------------------------
# TAB 1 - prepare run
# --------------------------------------------------------------------------
with tab_prep:
    if not name.strip():
        st.info("Unternehmensnamen links eingeben, dann erscheinen Lane-Vorabprüfung, "
                "Marktanker und der fertige Research-Prompt.")
    else:
        lane = R.classify_lane(name, extra_text=f"{region} {industry}")
        c = LANE_COLOR[lane["lane"]]
        st.markdown(f"#### Lane-Vorabprüfung (Negativ-Screen)")
        st.markdown(
            f'<span style="background:{c};color:white;padding:3px 10px;border-radius:6px;'
            f'font-weight:700">{lane["lane"].upper()}</span> &nbsp; {lane["laneLabel"]}',
            unsafe_allow_html=True)
        st.caption("Begründung: " + lane["reason"])
        if lane["lane"] == "out":
            st.error("Negativ-Screen: Peer/Wettbewerber. Kein Vertriebsziel.")
        elif lane["lane"] in ("ae", "cust"):
            st.warning("Kein Setter-Kaltversand. Intern an AE/Management routen.")

        st.markdown("#### Branchen-Anker (datiert)")
        st.write(R.build_anchor(industry))

        st.markdown("#### Research-Prompt für den Cowork-Agent / API")
        with open(os.path.join(APP_DIR, "research_prompt.de.txt"), encoding="utf-8") as fh:
            base_prompt = fh.read()
        filled = (f"UNTERNEHMEN: {name}\nLAND/REGION: {country}, {region or '-'}\n"
                  f"BRANCHE (Hook): {industry or '-'}\n"
                  f"BEKANNTE SDR-DATEN: {json.dumps(known, ensure_ascii=False) or '-'}\n\n"
                  f"{base_prompt}")
        st.text_area("Kopieren und an den Recherche-Agenten geben:", filled, height=260)

        st.markdown("#### Leeres, schema-gültiges Briefing-Gerüst (Startpunkt)")
        tpl = R.empty_briefing_template(name, country, region, known, industry)
        st.code(json.dumps(tpl, ensure_ascii=False, indent=2), language="json")

# --------------------------------------------------------------------------
# TAB 2 - validate a returned briefing
# --------------------------------------------------------------------------
with tab_validate:
    st.markdown("Briefing-JSON des Recherche-Agenten einfügen. Das Tool prüft Schema "
                "und Definition of Done (Abschnitt 13) und rendert das Ergebnis.")
    raw = st.text_area("Briefing JSON", height=240, placeholder='{ "name": "...", ... }')
    if st.button("Prüfen", type="primary"):
        try:
            obj = json.loads(raw)
        except Exception as e:  # noqa: BLE001
            st.error(f"Kein gültiges JSON: {e}")
            obj = None
        if obj is not None:
            t0 = time.time()
            res = R.validate_briefing(obj)
            st.session_state["briefing"] = obj
            st.session_state["valid"] = res
            st.session_state["dur"] = round(time.time() - t0, 3)
            # ROI run log (section 14) - timestamp + duration, no prospect PII
            try:
                with open(os.path.join(APP_DIR, "runs_log.csv"), "a", encoding="utf-8") as fh:
                    fh.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")},'
                             f'{obj.get("lane","")},{res["passed"]}\n')
            except Exception:  # noqa: BLE001
                pass

    res = st.session_state.get("valid")
    obj = st.session_state.get("briefing")
    if res is not None and obj is not None:
        if res["passed"]:
            st.success("Definition of Done erfüllt. Briefing ist strukturell vollständig. "
                       "Inhalt trotzdem menschlich prüfen, bevor irgendetwas passiert.")
        else:
            st.error(f"{len(res['errors'])} Blocker. Briefing ist noch nicht fertig.")
            for e in res["errors"]:
                st.markdown(f"- ❌ {e}")
        for w in res["warnings"]:
            st.markdown(f"- ⚠️ {w}")

        st.divider()
        lane = obj.get("lane", "")
        c = LANE_COLOR.get(lane, "#9AA0A6")
        st.markdown(f"### {obj.get('name','(ohne Namen)')}")
        st.markdown(
            f'<span style="background:{c};color:white;padding:3px 10px;border-radius:6px;'
            f'font-weight:700">{lane.upper()}</span> &nbsp; {obj.get("laneLabel","")}',
            unsafe_allow_html=True)

        fields = obj.get("fields", [])
        if isinstance(fields, list):
            import pandas as pd
            tag_label = {"cert": "Certain", "lik": "Likely", "guess": "Guessing", "gap": "LÜCKE"}
            rows = [{"Feld": r[0], "Wert": r[1],
                     "Konfidenz": tag_label.get(r[2], r[2]) if len(r) > 2 else "",
                     "Notiz/Quelle": r[3] if len(r) > 3 else ""}
                    for r in fields if isinstance(r, list)]
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**PV:** " + str(obj.get("pv", "")))
            if obj.get("multi"):
                st.markdown("**Multi-Entity:** " + obj["multi"])
            st.markdown("**Anker:** " + str(obj.get("anchor", "")))
            st.markdown("**Winkel:** " + str(obj.get("angle", "") or "_(offen)_"))
            st.markdown("**Compliance:** " + str(obj.get("compliance", "")))
        with col2:
            lat, lon = obj.get("lat"), obj.get("lon")
            if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
                st.link_button("📍 Satelliten-Dachprüfung (Pflicht-Klick)",
                               R.satellite_deeplink(lat, lon), width="stretch")
                import pandas as pd
                st.map(pd.DataFrame([{"lat": lat, "lon": lon}]), zoom=12)
            else:
                st.info("Koordinaten GAP. Adresse verifizieren, dann im Werkzeuge-Tab geocoden.")

        st.divider()
        st.markdown("**JSON für HubSpot / Cockpit (kopieren):**")
        st.code(json.dumps(obj, ensure_ascii=False, indent=2), language="json")

# --------------------------------------------------------------------------
# TAB 3 - helper tools (VIES, geocode)
# --------------------------------------------------------------------------
with tab_tools:
    st.markdown("#### EU-VIES UID-Validierung")
    uid = st.text_input("UID", placeholder="z. B. ATU65039148")
    if st.button("UID gegen VIES prüfen"):
        with st.spinner("VIES wird abgefragt…"):
            st.session_state["vies"] = R.validate_uid_vies(uid)
    if st.session_state.get("vies"):
        v = st.session_state["vies"]
        (st.success if v.get("valid") else st.warning)(
            f"{v.get('uid','')}: {v.get('status','')}"
            + (f" · {v.get('name','')}" if v.get("name") else ""))
        st.caption("VIES validiert nur die UID (gültig/ungültig), keine inhaltliche "
                   "Bestätigung der Geschäftstätigkeit.")

    st.divider()
    st.markdown("#### Geocoding (Nominatim) + Satelliten-Deeplink")
    addr = st.text_input("Verifizierte Adresse inkl. PLZ",
                         placeholder="z. B. Industriestraße 12, 7000 Eisenstadt")
    if st.button("Geocoden"):
        with st.spinner("Nominatim…"):
            st.session_state["geo"] = R.geocode_nominatim(addr)
    if st.session_state.get("geo"):
        g = st.session_state["geo"]
        if g.get("lat") is not None:
            st.success(f"lat {g['lat']}, lon {g['lon']} — {g['note']}")
            st.link_button("📍 Google-Maps-Satellit öffnen", g["deeplink"], width="stretch")
        else:
            st.warning(g["note"])
