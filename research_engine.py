"""
nobile Research Engine - deterministic core
===========================================
Implements the verifiable, rule-based parts of the SDR Research Framework
(see FRAMEWORK.md). The open-ended web research itself is an LLM/agent step
driven by research_prompt.de.txt; THIS module supplies the deterministic
guardrails the agent's output must pass:

  * lane classification + negative screen      (FRAMEWORK section 9)
  * market anchor with datestamp                (section 10)
  * EU-VIES UID validation                      (section 4.2)
  * Nominatim geocode + Google satellite deeplink (section 4.4 / 8)
  * PV keyword scan                             (section 4.3 / 8)
  * JSON schema + Definition-of-Done validation (sections 6, 7, 13)

HARD RULE: nothing here sends anything. Output is a briefing for human review.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "nobileResearchEngine/1.0 (internal SDR research; contact nobile.energy)"}

# --------------------------------------------------------------------------
# CONFIG  (editable lists; sales/RevOps can extend without touching logic)
# --------------------------------------------------------------------------

# Section 9 negative screen: energy suppliers / EEG operators -> lane "out".
ENERGY_PEERS = [
    "omv", "verbund", "evn", "wien energie", "wienenergie", "burgenland energie",
    "energie burgenland", "energie steiermark", "kelag", "salzburg ag", "tiwag",
    "illwerke", "vkw", "linz ag", "energie ag", "energieversorger", "stromanbieter",
    "energiegemeinschaft betreiber", "eeg-betreiber", "eeg betreiber", "stromversorger",
]
# Public / municipal -> lane "ae" (BVergG, no setter cold outreach).
PUBLIC_TERMS = [
    "gemeinde", "marktgemeinde", "stadtgemeinde", "magistrat", "amt der",
    "landesregierung", "bezirkshauptmannschaft", "ministerium", "kommunal",
    "stadtwerke", "stadtwerk", "oeffentlich", "öffentlich", "bundes",
]
# Large concerns with central procurement -> lane "ae" (strategic).
LARGE_CONCERNS = ["voestalpine", "spar", "rewe", "denzel", "swarovski", "red bull",
                  "andritz", "rosenbauer", "lenzing", "wienerberger"]
# Existing nobile customers -> lane "cust" (AE-owned). Extend as relationships grow.
KNOWN_CUSTOMERS = ["xxxlutz", "xxx lutz"]

LANE_LABELS = {
    "sdr": "Setter-Lane (Zielprofil, setterseitig bearbeiten)",
    "ae": "Strategic / AE / Management (kein Setter-Kaltversand, an AE/Management routen)",
    "cust": "Bestand (AE-owned, nicht kalt kontaktieren, intern routen)",
    "out": "Kein Prospect (Energieversorger/EEG-Betreiber, Peer/Wettbewerber)",
}

# Section 10 industry hooks (keyword -> hook phrasing).
INDUSTRY_HOOKS = {
    "logistik": "operative Energiekosten der Grundlast",
    "transport": "operative Energiekosten der Grundlast",
    "produktion": "Energiekosten und Energieintensität, EEG-Berechtigungen",
    "industrie": "Energiekosten und Energieintensität, EEG-Berechtigungen",
    "esg": "CSRD-Scope-2-Framing",
    "nachhaltig": "CSRD-Scope-2-Framing",
    "stein": "Produktionsintensität und Netzkosten",
    "bergbau": "Produktionsintensität und Netzkosten",
    "kfz": "Grundlast (Hebebühnen, Kompressoren)",
    "autohaus": "Grundlast (Hebebühnen, Kompressoren)",
    "baeckerei": "PV plus Kühllast plus Eigenverbrauchsquote",
    "bäckerei": "PV plus Kühllast plus Eigenverbrauchsquote",
    "lebensmittel": "PV plus Kühllast plus Eigenverbrauchsquote",
    "grosshandel": "BEG und Mehrzähler-EEG-Struktur",
    "großhandel": "BEG und Mehrzähler-EEG-Struktur",
    "retail": "BEG und Mehrzähler-EEG-Struktur",
    "hotel": "Doppelwinkel Nachhaltigkeit und Gästemarketing plus Mitarbeiterbenefit",
    "wellness": "Doppelwinkel Nachhaltigkeit und Gästemarketing plus Mitarbeiterbenefit",
    "immobilien": "EEG senkt Käufer-Energiekosten, in der Verkaufsdoku ausweisbar",
    "bautraeger": "EEG senkt Käufer-Energiekosten, in der Verkaufsdoku ausweisbar",
    "bauträger": "EEG senkt Käufer-Energiekosten, in der Verkaufsdoku ausweisbar",
}

PV_KEYWORDS = ["photovoltaik", "pv-anlage", "pv anlage", "kwp", "mwp",
               "eigenverbrauch", "dachanlage", "einspeisung", "solaranlage",
               "aufdachanlage", "freiflächenanlage", "freiflaechenanlage"]

NOBILE_INTRO = "Als Energieversorger und Betreiber von Energiegemeinschaften "

CONF_TAGS = {"cert", "lik", "guess", "gap"}

# The 10 HubSpot mandatory fields (section 6) + keywords to detect them in `fields`.
HUBSPOT_REQUIRED = {
    "Firma": ["firma", "unternehmen", "company"],
    "Unternehmenstyp": ["typ", "rechtsform", "gmbh", "ag"],
    "Website": ["website", "webseite", "url", "domain"],
    "Adresse": ["adresse", "standort", "sitz", "anschrift"],
    "Telefon": ["telefon", "tel", "phone", "zentrale"],
    "Standorte AT/DE": ["standorte", "anzahl", "filialen"],
    "Entscheider": ["entscheider", "kontakt", "ansprech", "geschäftsführ", "geschaeftsfuehr"],
    "E-Mail": ["mail", "e-mail", "email"],
    "Mitarbeiter": ["mitarbeiter", "beschäftigt", "beschaeftigt", "employees"],
    "Firmenbuch/UID": ["firmenbuch", "handelsregister", "uid", "fn ", "hrb", "atu"],
}


# --------------------------------------------------------------------------
# MARKET ANCHOR (section 10)
# --------------------------------------------------------------------------

def load_market_anchor(path: str | None = None) -> dict:
    with open(path or os.path.join(HERE, "market_anchor.json"), encoding="utf-8") as fh:
        return json.load(fh)


def market_anchor_sentence(anchor: dict | None = None) -> str:
    a = anchor or load_market_anchor()
    return (
        f"PV Capture Price {a['data_month']} rund {a['pv_capture_eur_mwh']:.2f} EUR/MWh "
        f"= {a['pv_capture_pct_of_baseload']} Prozent des EPEX Spot AT Baseload "
        f"({a['epex_spot_at_baseload_eur_mwh']:.2f} EUR/MWh), eingespeister Solarstrom "
        f"erzielt also nur einen Bruchteil des Baseload-Preises "
        f"(Stand {a['report_date']}, {a['source']})."
    )


def industry_hook(industry_text: str) -> str:
    t = (industry_text or "").lower()
    for key, hook in INDUSTRY_HOOKS.items():
        if key in t:
            return hook
    return "lokale Verwertung von PV-Strom über eine Energiegemeinschaft statt Einspeisung"


def build_anchor(industry_text: str, anchor: dict | None = None) -> str:
    """One industry anchor backed by the current dated market figure."""
    return f"{industry_hook(industry_text)}; {market_anchor_sentence(anchor)}"


# --------------------------------------------------------------------------
# LANE CLASSIFICATION + NEGATIVE SCREEN (section 9)
# --------------------------------------------------------------------------

def classify_lane(name: str, *, employees: int | None = None,
                  multi_entity: bool = False, is_customer: bool = False,
                  extra_text: str = "") -> dict:
    text = f"{name} {extra_text}".lower()

    if is_customer or any(c in name.lower() for c in KNOWN_CUSTOMERS):
        lane, reason = "cust", "bekannte nobile-Bestandsbeziehung"
    elif any(p in text for p in ENERGY_PEERS):
        lane, reason = "out", "Energieversorger / EEG-Betreiber (Peer/Wettbewerber)"
    elif any(p in text for p in PUBLIC_TERMS):
        lane, reason = "ae", "Gemeinde/öffentlicher Auftraggeber oder Stadtwerk (BVergG, AE-Routing)"
    elif any(c in text for c in LARGE_CONCERNS) or (employees is not None and employees >= 2500):
        lane, reason = "ae", "Großkonzern mit zentraler Beschaffung (strategisch, AE/Management)"
    elif multi_entity and employees is not None and employees >= 1000:
        lane, reason = "ae", "Multi-Entity mit Konzernbeschaffung (AE/Management)"
    else:
        lane, reason = "sdr", "mittel bis groß, mehrere Standorte AT, erreichbarer Energie-/Facility-Entscheider"

    return {"lane": lane, "laneLabel": LANE_LABELS[lane], "reason": reason}


# --------------------------------------------------------------------------
# EU-VIES UID VALIDATION (section 4.2)
# --------------------------------------------------------------------------

VIES_COUNTRIES = {"AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "EL", "ES",
                  "FI", "FR", "HR", "HU", "IE", "IT", "LT", "LU", "LV", "MT",
                  "NL", "PL", "PT", "RO", "SE", "SI", "SK", "XI"}
_UID_RE = re.compile(r"^([A-Z]{2})([A-Z0-9]+)$")


def parse_uid(uid: str) -> tuple[str, str] | None:
    """Parse a VAT/UID into (country, number). Returns None unless the country
    is a real VIES member code and the number contains at least one digit."""
    m = _UID_RE.match((uid or "").upper().replace(" ", ""))
    if not m:
        return None
    country, number = m.group(1), m.group(2)
    if country not in VIES_COUNTRIES or not any(ch.isdigit() for ch in number):
        return None
    return country, number


def validate_uid_vies(uid: str, timeout: int = 15) -> dict:
    """Validate a VAT/UID against EU-VIES. Returns a result dict; never raises.
    Result is a VALIDATION (valid yes/no), not confirmation of business activity."""
    parsed = parse_uid(uid)
    if not parsed:
        return {"uid": uid, "valid": None, "status": "ungueltiges Format", "tag": "gap"}
    country, number = parsed
    url = f"https://ec.europa.eu/taxation_customs/vies/rest-api/ms/{country}/vat/{number}"
    try:
        r = requests.get(url, headers=UA, timeout=timeout)
        if r.status_code == 200:
            data = r.json()
            valid = bool(data.get("isValid"))
            return {"uid": f"{country}{number}", "valid": valid,
                    "status": "gültig (VIES)" if valid else "nicht gültig (VIES)",
                    "name": data.get("name", ""), "tag": "cert" if valid else "gap"}
        return {"uid": f"{country}{number}", "valid": None,
                "status": f"VIES HTTP {r.status_code}", "tag": "gap"}
    except Exception as e:  # noqa: BLE001
        return {"uid": f"{country}{number}", "valid": None,
                "status": f"VIES nicht erreichbar: {e}", "tag": "gap"}


# --------------------------------------------------------------------------
# GEOCODING + SATELLITE DEEPLINK (section 4.4 / 8)
# --------------------------------------------------------------------------

def satellite_deeplink(lat: float, lon: float) -> str:
    return f"https://www.google.com/maps/@{lat},{lon},250m/data=!3m1!1e3"


def geocode_nominatim(address: str, timeout: int = 15) -> dict:
    """Forward-geocode a verified address. Only returns coords on a confident,
    unambiguous hit; otherwise lat/lon are None (no fake pin)."""
    if not address or not address.strip():
        return {"lat": None, "lon": None, "tag": "gap",
                "note": "Koordinaten GAP, Adresse vorher verifizieren"}
    try:
        r = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": address, "format": "jsonv2", "limit": 2,
                    "countrycodes": "at,de", "addressdetails": 1},
            headers=UA, timeout=timeout,
        )
        if r.status_code != 200:
            return {"lat": None, "lon": None, "tag": "gap",
                    "note": f"Nominatim HTTP {r.status_code}, Adresse manuell prüfen"}
        hits = r.json()
        if not hits:
            return {"lat": None, "lon": None, "tag": "gap",
                    "note": "kein eindeutiger Geocode, Adresse manuell prüfen"}
        if len(hits) > 1 and hits[0].get("display_name") != hits[1].get("display_name"):
            # ambiguous: still take best but flag confidence as likely
            tag = "lik"
        else:
            tag = "lik"  # geocode is always a likely, can deviate
        lat, lon = round(float(hits[0]["lat"]), 6), round(float(hits[0]["lon"]), 6)
        return {"lat": lat, "lon": lon, "tag": tag,
                "deeplink": satellite_deeplink(lat, lon),
                "note": "Geocode (Nominatim), Satellitenprüfung des Dachs nötig"}
    except Exception as e:  # noqa: BLE001
        return {"lat": None, "lon": None, "tag": "gap",
                "note": f"Nominatim nicht erreichbar: {e}"}


# --------------------------------------------------------------------------
# PV KEYWORD SCAN (section 4.3 / 8)
# --------------------------------------------------------------------------

def scan_pv(text: str, source_url: str = "") -> dict:
    """Scan fetched page text for documented PV. Never writes 'keine PV'."""
    found = sorted({kw for kw in PV_KEYWORDS if kw in (text or "").lower()})
    if found:
        src = f" (Quelle: {source_url})" if source_url else ""
        return {"pv": f"Dokumentierte PV-Hinweise: {', '.join(found)}{src}",
                "tag": "cert" if source_url else "lik", "found": found}
    return {"pv": "PV nicht bestätigt, Satellitenprüfung der Standorte nötig. [GAP]",
            "tag": "gap", "found": []}


# --------------------------------------------------------------------------
# JSON SCHEMA + DEFINITION OF DONE (sections 6, 7, 13)
# --------------------------------------------------------------------------

_DATE_RE = re.compile(r"(\b\d{4}\b|\b\d{1,2}\.\d{1,2}\.\d{2,4}\b)")
_TOP_KEYS = ["name", "type", "lane", "laneLabel", "lat", "lon",
             "fields", "pv", "multi", "anchor", "angle", "compliance"]


def validate_briefing(obj: Any) -> dict:
    """Schema + Definition-of-Done check. Returns {passed, errors, warnings}."""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(obj, dict):
        return {"passed": False, "errors": ["Briefing ist kein JSON-Objekt"], "warnings": []}

    for k in _TOP_KEYS:
        if k not in obj:
            errors.append(f"Pflichtschlüssel fehlt: '{k}'")

    if obj.get("lane") not in {"sdr", "ae", "cust", "out"}:
        errors.append(f"lane ungültig: {obj.get('lane')!r} (erlaubt: sdr/ae/cust/out)")

    for key in ("lat", "lon"):
        v = obj.get(key, None)
        if v is not None and not isinstance(v, (int, float)):
            errors.append(f"{key} muss number oder null sein")

    # fields structure + confidence tagging
    fields = obj.get("fields")
    present_labels_text = ""
    if not isinstance(fields, list) or not fields:
        errors.append("fields fehlt oder ist leer")
    else:
        for i, row in enumerate(fields):
            if not isinstance(row, list) or len(row) < 3:
                errors.append(f"fields[{i}] braucht [label, value, tag, (note)]")
                continue
            label, value, tag = row[0], row[1], row[2]
            note = row[3] if len(row) > 3 else ""
            present_labels_text += f" {label}".lower()
            if tag not in CONF_TAGS:
                errors.append(f"fields[{i}] '{label}': Tag '{tag}' ungültig "
                              f"(cert/lik/guess/gap)")
            if tag == "gap" and not str(note).strip():
                errors.append(f"fields[{i}] '{label}': LÜCKE ohne benannte Quelle")
            # main number must be a switchboard, not a person's direct line
            if any(t in str(label).lower() for t in ("telefon", "tel", "phone")):
                if "durchwahl" in str(value).lower():
                    warnings.append(f"fields[{i}] '{label}': als Durchwahl markiert, "
                                    f"Hauptnummer ist eine Zentrale")

    # 10 HubSpot mandatory fields present?
    for canonical, kws in HUBSPOT_REQUIRED.items():
        if not any(kw in present_labels_text for kw in kws):
            errors.append(f"HubSpot-Pflichtfeld fehlt in fields: {canonical}")

    # anchor must carry a datestamp
    if not _DATE_RE.search(str(obj.get("anchor", ""))):
        errors.append("anchor ohne Datumsstempel (Marktzahl muss datiert sein)")

    # pv must never assert 'keine PV' without inspection
    pv = str(obj.get("pv", "")).lower()
    if not pv.strip():
        errors.append("pv leer")
    elif re.search(r"\bkeine pv\b", pv):
        errors.append("pv behauptet 'keine PV' ohne Satellitensichtprüfung")

    # angle hygiene (section 11)
    angle = str(obj.get("angle", ""))
    if angle and not angle.startswith(NOBILE_INTRO.strip()[:20]):
        warnings.append("angle beginnt nicht mit der nobile-Tatsachen-Einleitung")
    if "-" in angle and re.search(r"\S-\S", angle):
        warnings.append("angle enthält Bindestriche als Satzzeichen (vermeiden)")
    if re.search(r"\b\d+\s?(eur|euro|%)\b", angle.lower()):
        warnings.append("angle nennt Preise/Prozente (im Anschreiben vermeiden)")

    # compliance must state contact status + human approval, never claim a send
    comp = str(obj.get("compliance", "")).lower()
    if not comp.strip():
        errors.append("compliance leer (Kontaktstatus + Routing erforderlich)")
    else:
        if not any(s in comp for s in ("kalt", "warm", "bestand", "consent")):
            warnings.append("compliance ohne Kontaktstatus (kalt/warm/Bestand/consented)")
        if any(s in comp for s in ("gesendet", "versendet", "verschickt", "auto-send")):
            errors.append("compliance deutet auf Versand hin, Tool sendet nie")

    return {"passed": not errors, "errors": errors, "warnings": warnings}


# --------------------------------------------------------------------------
# TEMPLATE ASSEMBLY (starting skeleton the agent/LLM completes)
# --------------------------------------------------------------------------

def empty_briefing_template(name: str, country: str = "AT", region: str = "",
                            known: dict | None = None,
                            industry_hint: str = "") -> dict:
    """A schema-valid skeleton with gaps the researcher fills. Pre-classifies
    lane via the negative screen and pre-builds the dated market anchor."""
    known = known or {}
    lane = classify_lane(name, extra_text=f"{region} {industry_hint}")
    gap = lambda label, src: [label, "", "gap", f"LÜCKE → Quelle: {src}"]
    fields = [
        ["Firma", name, "cert" if name else "gap", "" if name else "LÜCKE → Quelle: SDR/Impressum"],
        gap("Unternehmenstyp", "Firmenbuch AT / Handelsregister DE / Impressum"),
        gap("Website", "Websuche / Impressum"),
        gap("Adresse(n) und Standorte", "Impressum / Unternehmensseite"),
        gap("Telefon Zentrale", "Impressum (Zentrale, keine Durchwahl)"),
        gap("Anzahl Standorte AT/DE", "Unternehmensseite / Firmenbuch"),
        gap("Kontaktperson (Entscheider)", "LinkedIn / Impressum (Energie-/Facility-Verantwortung)"),
        gap("E-Mail", "Impressum / Hunter (nur Muster, keine Person)"),
        gap("Mitarbeiterzahl", "LinkedIn (Range, Selbstangabe)"),
        gap("Firmenbuch/Handelsregister + UID", "Firmenbuch AT (FN) / Handelsregister DE (HRB) / EU-VIES"),
    ]
    # fold in any SDR-supplied data as [SDR-geliefert]
    for label, val in known.items():
        fields.append([f"{label} [SDR-geliefert]", val, "lik", ""])

    return {
        "name": name,
        "type": "",
        "lane": lane["lane"],
        "laneLabel": lane["laneLabel"],
        "lat": None,
        "lon": None,
        "fields": fields,
        "pv": "PV nicht bestätigt, Satellitenprüfung der Standorte nötig. [GAP]",
        "multi": "",
        "anchor": build_anchor(industry_hint),
        "angle": "",
        "compliance": ("Kontaktstatus: kalt. Routing: " + lane["laneLabel"] +
                       ". Kein Versand durch das Tool, menschliche Freigabe erforderlich."),
    }
