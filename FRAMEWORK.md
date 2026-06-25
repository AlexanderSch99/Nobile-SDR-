# nobile SDR Research Scraper: Baseline-Framework (Cowork-Build)

**Owner:** Alexander Schranz, Junior B2B Sales Manager, nobile
**Charakter:** Operatives Bau- und Betriebsframework für das Research-Tool. Ergänzt die Projekt-Custom-Instructions, ersetzt sie nicht. Bei Konflikt gelten die Custom Instructions.
**Status der Daten:** Stand Juni 2026. Marktzahlen und verifizierte Fakten altern, vor jeder Nutzung gegen die aktuellste Quelle prüfen.
**Rechtlicher Hinweis:** Keine Rechtsberatung. Die rechtlichen Einordnungen fassen geltende Normen zusammen und sind durch nobile Legal zu bestätigen.

> Dieses Dokument ist die kanonische Spezifikation für die Research-Engine in diesem Ordner. Der deterministische Code (`research_engine.py`) verdrahtet die hier beschriebenen Regeln als Verhalten; der LLM-Rechercheschritt nutzt `research_prompt.de.txt` (Anhang A).

---

## 0. Was dieses Tool ist und was es nicht ist

Research- und Priorisierungswerkzeug für belegbare Firmen- und Entscheider-Briefings (LANCE-Klasse). Es füllt den HubSpot-Datenblock, taggt jeden Fakt mit Konfidenz und weist jede Lücke mit benannter Quelle aus.

Es ist **kein** Generator für Kaltversand-Listen, **kein** heimlicher Scraper hinter Login-Masken, **kein** Versandsystem. Es sendet nie. Jede Ausgabe ist Entscheidungsgrundlage und braucht menschliche Freigabe.

"Scraper" meint hier: strukturierte Websuche plus Parsing öffentlich zugänglicher Seiten (Impressum, Firmenbuch-Treffer, Unternehmensseite), amtliche Validierung (EU-VIES), Geocoding. Kein Durchgriff hinter Login, kein Brute-Force von E-Mail-Domains, kein Umgehen von Zugangsschranken oder robots-Regeln.

---

## 1. Compliance-Rahmen (steht über allem)

- **Trennung Beschaffung und Versand.** Sammeln öffentlicher Geschäftsdaten ist unter der DSGVO grundsätzlich vertretbar (Art. 6 Abs. 1 lit. f, durch Legal zu bestätigen). Bindend ist der Versand: kalte Werbe-E-Mails und kalte LinkedIn-DMs an Neukontakte ohne Einwilligung sind in DE nach § 7 Abs. 2 Nr. 2 UWG und in AT nach § 174 TKG 2021 grundsätzlich unzulässig. BVerwG 29.01.2025 (Az. 6 C 3.23): auch öffentlich zugängliche Kontaktdaten dürfen ohne Einwilligung nicht für Werbeansprache genutzt werden.
- **Kein Auto-Send, niemals.** Kein Tool-Pfad endet in einer gesendeten Nachricht.
- **Output ist Briefing, kein Listenexport zum Massenversand.**
- **Keine Tracking-Links, keine internen SharePoint-Links** in prospect-nahen Artefakten.
- **Datenschutz im Tooling:** keine personenbezogenen Daten in nicht freigegebene Systeme.

---

## 2. Eingabe

- Unternehmen: [NAME] (Pflicht)
- Land/Region: [AT/DE, Ort] (optional, schärft die Suche)
- Bereits bekannte SDR-Daten (optional): als [SDR-geliefert] übernehmen, nicht hinterfragen außer bei Widerspruch.

---

## 3. Quellen-Hierarchie (Belegkraft → Konfidenz-Default)

| Quelle | Wofür | Konfidenz-Default |
|---|---|---|
| Impressum-Direktabruf (/impressum/) | Entität, GF, Adresse, UID, FN | cert wenn direkt gelesen |
| Firmenbuch Austria | FN, Rechtsform, Vertretung | cert |
| Handelsregister DE, NorthData | DE-Entität, HRB, Eigentümer | cert amtlich, lik Aggregat |
| EU-VIES | UID-Validierung (gültig ja/nein) | cert (Validierungsergebnis) |
| Unternehmensseite | Standorte, dokumentierte PV, Selbstbeschreibung | lik, Selbstangabe |
| LinkedIn | Rolle, Mitarbeiter-Range | lik, Selbstangabe |
| Hunter | E-Mail-Muster der Domain | lik Muster, nie Person-Adresse cert, kein Brute-Force |
| Nominatim (OSM) | Geocoding lat/lon | lik, Geocode kann abweichen |
| nobile Power Market Report | Marktanker (SPOT, PV Capture, Spread) | cert mit Datumsstempel |
| nobile.energy | ausschließlich nobile-eigene Fakten | cert wenn direkt gelesen |

**Regel zu nobile.energy:** https://nobile.energy/ ist die kanonische Quelle für nobile-eigene Aussagen. Für Kaltkontakte wird auf nobile.energy verwiesen, nie auf einen namentlich genannten Referenzkunden ohne Freigabe. nobile.energy liefert keine Prospect-Daten.

---

## 4. Technische Bausteine

1. **Impressum-Parser** — /impressum/ → Entität, Rechtsform, GF, Adresse, FN, UID.
2. **UID-Validierung via EU-VIES** — gültig/ungültig (Validierung, keine inhaltliche Bestätigung).
3. **PV-Keyword-Suche** — Photovoltaik, PV-Anlage, kWp, MWp, Eigenverbrauch, Dachanlage, Einspeisung. Liefert dokumentierte PV (cert mit Quelle) oder Standardsatz. Schreibt nie "keine PV".
4. **Nominatim-Geocoding** — verifizierte Adresse → lat/lon, nur bei eindeutigem Treffer, sonst null. Daraus Satelliten-Deeplink.

Kartenkacheln für Sichtprüfung: basemap.at-Orthofoto primär, Esri World Imagery Fallback. Maßgeblich bleibt der Google-Maps-Deeplink.

---

## 5. Verarbeitungs-Pipeline (pro Firma)

1. Entität verifizieren (Impressum + Firmenbuch/HR). 2. UID prüfen (VIES). 3. Standorte/Adressen (AT/DE getrennt). 4. Entscheider prüfen (Energie-/Facility-Verantwortung; Widerspruch = Lücke). 5. PV-Keyword-Lauf. 6. Geocoding → Deeplink. 7. Lane bestimmen. 8. Marktanker setzen (Datumsstempel). 9. Branchen-Anker + ein Satz Winkel. 10. Konfidenz/Lücken final (DoD §13).

---

## 6. Ausgabe-Schema (ein JSON-Objekt, kein Vortext/Markdown/Codefences)

```
{
  "name": string,
  "type": string,
  "lane": "sdr" | "ae" | "cust" | "out",
  "laneLabel": string,
  "lat": number | null,
  "lon": number | null,
  "fields": [ [label, value, "cert"|"lik"|"guess"|"gap", noteWennGap], ... ],
  "pv": string,
  "multi": string,
  "anchor": string,
  "angle": string,
  "compliance": string
}
```

**`fields` enthält mindestens diese zehn HubSpot-Pflichtfelder (jeweils getaggt oder Lücke mit Quelle):**
Firma; Unternehmenstyp; Website; Adresse(n)/Standorte; Telefon Zentrale; Anzahl Standorte AT/DE; Kontaktperson (Entscheider); E-Mail; Mitarbeiterzahl; Firmenbuch/Handelsregister + UID.

Lücken-Format: `LÜCKE → Quelle: [Firmenbuch AT / Handelsregister DE / NorthData / Impressum / LinkedIn / Hunter]`

---

## 7. Konfidenz- und Lücken-Regeln (nicht verhandelbar)

- Nur belegbare Daten; Unverifiziertes = Lücke mit Quelle, nicht erfunden.
- Tags: cert (belegt), lik (starke Schlussfolgerung), guess (Lückenfüllung), gap (nicht verifiziert, Quelle benannt).
- Eine Hauptnummer ist eine Zentrale, nie eine Durchwahl. So kennzeichnen.
- Namen nie zusammenführen; Widerspruch notieren, Entscheider als Lücke.
- Kein Domain-Brute-Force. E-Mail-Muster ist Muster, nicht bestätigte Adresse.
- Keine erfundenen Referenzen. nobile ist nur in AT und DE aktiv.
- Großkunden-Claims nicht für SME. "Ausgleichsrisiko vollständig übernommen" nur 100 MWh–1 GWh. "Kein Mehraufwand" nur laufender Betrieb, nie Onboarding.
- HubSpot-Opens nie als Signal (Microsoft-365-Scanner-Fehltreffer), nie gegenüber Prospect zitieren.

---

## 8. PV- und Satelliten-Check (Operator-Schritt)

- Pro Standort ein Deeplink: `https://www.google.com/maps/@LAT,LON,250m/data=!3m1!1e3`
- Das Tool wertet Satellitenbilder nicht selbst aus; Dachprüfung ist Pflicht-Klick des Operators.
- PV-Potenzial als lik einschätzbar. "Keine PV" nie ohne Sichtprüfung.
- Keine dokumentierte PV → `PV nicht bestätigt, Satellitenprüfung der Standorte nötig. [GAP]`
- Fehlt lat/lon: kein Fake-Pin, Hinweis "Koordinaten GAP, Adresse vorher verifizieren".

---

## 9. Lane-Klassifikation und Negativ-Screen

Genau eine Lane pro Lead.

- **sdr (Setter):** mittel–groß, mehrere Standorte AT, erreichbarer Energie-/Facility-Entscheider statt Konzern-Procurement. Zielprofil.
- **ae (Strategic/AE/Management):** Großkonzern mit zentraler Beschaffung, Multi-Entity, CEO-/Procurement-Ebene. Nicht setterseitig kalt; an AE/Management routen.
- **cust (Bestand, AE-owned):** bestehende nobile-Beziehung. Nicht kalt; intern routen.
- **out (kein Prospect):** Energieversorger/EEG-Betreiber, Peer/Wettbewerber.

**Negativ-Screen (auto out/ae):** Energieversorger & EEG-Betreiber (OMV, Verbund, EVN, Wien Energie, Burgenland Energie, Energie Steiermark, …) → out. Gemeinden/öffentliche Auftraggeber (BVergG) → ae. Kommunen mit eigenem Stadtwerk → ae. Globalkonzerne mit RE100/PPA → strukturell ungeeignet.

**Besseres Zielprofil:** PV vorhanden, Einspeisung zu schwachen Capture-Preisen, lokale Verwertung nicht optimiert. Anker: Multi-Site-BEG, Mehrzähler-EEG oder Wechsel des EEG-Betreibers auf nobile:connected. Multi-Entity vorab klären (welche Rechtsperson hält Verträge und Zählpunkte).

---

## 10. Branchen-Anker-Logik und Marktanker

Genau ein Anker pro Lead. Relevanz, nicht Volumen. Mit aktueller Marktzahl + Quelle belegen.

**Hooks:** Logistik → operative Kosten. Produktion/energieintensiv → Energiekosten/Intensität/EEG-Berechtigungen. ESG → CSRD-Scope-2. Steinverarbeitung/Bergbau → Produktionsintensität/Netzkosten. Kfz/Autohaus → Grundlast. Bäckerei/Lebensmittel → PV+Kühllast+Eigenverbrauch. Großhandel/Multi-Site-Retail → BEG/Mehrzähler-EEG. Hotel/Wellness → Doppelwinkel Nachhaltigkeit+Gästemarketing+Mitarbeiterbenefit.

**Bauträger/Immobilien (5 Winkel):** (1) EEG senkt Käufer-Energiekosten, in Verkaufsdoku ausweisbar. (2) PV Capture gegen EPEX Spot, lokale Verwertung schlägt Einspeisung. (3) CSRD: EEG liefert Scope-2-Daten. (4) Makler-Listing "Strom aus Hausanlage". (5) Multi-Entity: Zählpunkte bei Projektgesellschaft, nicht Holding.

**Marktanker (Stand 18.06.2026, Datenstand Mai 2026, cert, nobile Power Market Report):**
- EPEX Spot AT Baseload Mai 2026 ≈ 99,98 EUR/MWh = 100 % Referenz.
- PV Capture Price Mai 2026 ≈ 37,60 EUR/MWh = 38 % des Baseload.
- Vergleich April 2026: EPEX Spot 86,65 EUR/MWh, PV Capture 17,00 EUR/MWh = 20 %.
- Kernaussage: eingespeister Solarstrom erzielt nur einen Bruchteil des Baseload-Preises; Hebel = lokale Verwertung über Energiegemeinschaft, nicht Einspeisung.

**Regel:** Zahlen altern. Vor jeder Nutzung aktuellen Wert aus dem neuesten Power Market Report ziehen, Datumsstempel mitführen. Max. ein Marktanker pro Nachricht.

---

## 11. Outreach-Winkel-Regel

Ein deutscher Satz. Beginnt mit nobile-Tatsachen-Einleitung ("Als Energieversorger und Betreiber von Energiegemeinschaften …"), enthält den verifizierten Anker, mündet weich in einen unverbindlichen Microsoft-Teams-Termin (30–45 Min), koordiniert vom Setter, geführt von der zuständigen Kollegin. Keine Preise, keine Superlative, keine Bindestriche als Satzzeichen, kein Telefonvorschlag, keine Produktpräsentation.

Compliance-Feld: Kontaktstatus (kalt/warm/consented/Bestand) + Routing. Bei kalt: dokumentierte Risikoübernahme, menschliche Freigabe, Ein-Klick-Abmeldung, echte Impressum-Daten.

---

## 12. Trainierte Baseline-Beispiele (Kalibrierung)

- **Wolfgang Denzel Auto AG (DENZEL Gruppe)** — lane ae, Multi-Entity. FN 329075i HG Wien, UID ATU65039148 (cert). 19 Standorte, 16 Marken (cert). Mitarbeiter 1.001–5.000 (lik). Energie-Entscheider GAP (widersprüchliche Aggregator-Angabe, nicht übernehmen). Lehre: Entscheider-Konflikt bleibt Lücke; Multi-Entity vor Outreach klären.
- **SPAR-Gruppe Österreich** — lane ae. ~120 PV-Dachanlagen, >6,7 GWh/Jahr (cert). SES/INTERSPAR eigene Einheiten. Lehre: Multi-Site-Retail mit Eigenerzeugung, Anker BEG/Mehrzähler-EEG, aber strategische Flughöhe → AE.
- **XXXLutz** — lane cust. 5,5 MWp Zurndorf, Erweiterung 20 MWp (cert). Lehre: kein Cold Outreach, intern routen.
- **voestalpine** — lane ae. PV u.a. über Sun Contracting (2025 insolvent, lik). Lehre: AE/Management, kein Setter-Versand; Insolvenz-Hook ist AE-Gesprächsanlass, kein Cold-Mail-Anker.

---

## 13. Definition of Done (Selbsttest vor Ausgabe)

Fertig, wenn: jeder Fakt getaggt (cert/lik/guess/gap); jede Lücke mit benannter Quelle; nichts geraten als Fakt dargestellt; Zentrale nicht als Durchwahl; widersprüchliche Namen markiert statt gemergt; Lane gesetzt und Negativ-Screen geprüft; Marktanker mit Datumsstempel; Compliance-Status genannt; nichts versandt + Hinweis auf menschliche Freigabe.

---

## 14. Anbindung an die ROI-Baseline (Messung)

Pro Lauf Zeitstempel und (wo möglich) Bearbeitungsdauer protokollieren. Mess-Zahlen aus HubSpot/RevOps/AE: (1) Anzahl SDRs; (2) gebuchte Meetings/SDR/Monat (Pre-Claude); (3) Stunden/Woche Recherche+Entwurf+Follow-up; (4) Meeting→SQL→Abschluss-Rate + Ø Vertragswert. Kopfzahlen: Aufwand pro Meeting runter, Meetings/SDR rauf. Pipeline-Wert ist AE-zugerechnet.

---

*Quellenbasis: Projekt-Custom-Instructions, Projektbewertung Claude-Nutzung im SDR-Team, nobile Solar Lead Cockpit v4, nobile Power Market Report 18.06.2026. Rechtsangaben sind keine Rechtsberatung und durch nobile Legal zu bestätigen.*
