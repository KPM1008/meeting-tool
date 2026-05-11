#!/usr/bin/env python3
"""
Meeting Notes Tool
Verarbeitet Meeting-Notizen mit einer lokalen KI (Ollama) und erstellt ein schönes PDF.
"""

import json
import sys
import os
import argparse
import requests
from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm, cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether
)
from reportlab.platypus.flowables import HRFlowable
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT


# ── Farben ──────────────────────────────────────────────────────────────────
PRIMARY      = colors.HexColor("#1A3A5C")   # Dunkelblau
ACCENT       = colors.HexColor("#2E86AB")   # Hellblau
LIGHT_BG     = colors.HexColor("#F0F4F8")   # Hintergrund Kacheln
SEPARATOR    = colors.HexColor("#CBD5E0")   # Trennlinien
GREEN        = colors.HexColor("#2D6A4F")   # Entscheidungen
ORANGE       = colors.HexColor("#E07B39")   # Action Items
TEXT_DARK    = colors.HexColor("#1A202C")
TEXT_LIGHT   = colors.HexColor("#4A5568")
WHITE        = colors.white


# ── KI-Verarbeitung via Ollama ───────────────────────────────────────────────

SYSTEM_PROMPT = """Du bist ein professioneller Meeting-Assistent.
Analysiere die folgenden Meeting-Notizen und extrahiere die Informationen strukturiert.
Antworte NUR mit einem validen JSON-Objekt, ohne Markdown-Blöcke oder Erklärungen.

JSON-Schema:
{
  "titel": "Meeting-Titel (erschließe ihn aus dem Kontext, falls nicht explizit genannt)",
  "datum": "Datum im Format TT.MM.JJJJ (oder 'Nicht angegeben')",
  "uhrzeit": "Uhrzeit Start–Ende (oder 'Nicht angegeben')",
  "ort": "Ort oder 'Online' oder 'Nicht angegeben'",
  "teilnehmer": ["Name 1", "Name 2"],
  "zusammenfassung": "2-3 Sätze Kernaussage des Meetings",
  "themen": [
    {"titel": "Thema", "inhalt": "Kurze Beschreibung"}
  ],
  "entscheidungen": ["Entscheidung 1", "Entscheidung 2"],
  "action_items": [
    {"aufgabe": "Beschreibung", "verantwortlich": "Name", "deadline": "Datum oder 'Offen'"}
  ],
  "naechstes_meeting": "Datum/Uhrzeit oder 'Nicht geplant'"
}"""


def process_with_ai(notes: str, model: str, ollama_url: str) -> dict:
    """Sendet die Notizen an Ollama und gibt strukturiertes JSON zurück."""
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": f"Meeting-Notizen:\n\n{notes}"}
        ],
        "stream": False,
        "options": {"temperature": 0.1}
    }

    try:
        resp = requests.post(
            f"{ollama_url}/api/chat",
            json=payload,
            timeout=120
        )
        resp.raise_for_status()
        content = resp.json()["message"]["content"].strip()
        # JSON aus Antwort extrahieren (falls Modell trotzdem Markdown nutzt)
        if "```" in content:
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        return json.loads(content)
    except requests.ConnectionError:
        print("\n[FEHLER] Ollama ist nicht erreichbar. Starte Ollama mit: ollama serve")
        print("         Oder führe das Tool mit --no-ai aus, um ohne KI zu arbeiten.\n")
        sys.exit(1)
    except (json.JSONDecodeError, KeyError) as e:
        print(f"\n[FEHLER] KI-Antwort konnte nicht verarbeitet werden: {e}")
        sys.exit(1)


def parse_notes_without_ai(notes: str) -> dict:
    """Fallback: Notizen direkt als Text verwenden, ohne KI."""
    now = datetime.now()
    return {
        "titel": "Meeting-Protokoll",
        "datum": now.strftime("%d.%m.%Y"),
        "uhrzeit": "Nicht angegeben",
        "ort": "Nicht angegeben",
        "teilnehmer": [],
        "zusammenfassung": notes[:300] + ("…" if len(notes) > 300 else ""),
        "themen": [{"titel": "Rohe Notizen", "inhalt": notes}],
        "entscheidungen": [],
        "action_items": [],
        "naechstes_meeting": "Nicht geplant"
    }


# ── PDF-Erstellung ────────────────────────────────────────────────────────────

def build_styles():
    base = getSampleStyleSheet()

    styles = {
        "title": ParagraphStyle(
            "MeetingTitle",
            fontName="Helvetica-Bold",
            fontSize=22,
            textColor=WHITE,
            leading=28,
            alignment=TA_CENTER,
            spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "MeetingSubtitle",
            fontName="Helvetica",
            fontSize=10,
            textColor=colors.HexColor("#BEE3F8"),
            leading=14,
            alignment=TA_CENTER,
        ),
        "section_heading": ParagraphStyle(
            "SectionHeading",
            fontName="Helvetica-Bold",
            fontSize=11,
            textColor=PRIMARY,
            leading=16,
            spaceBefore=14,
            spaceAfter=6,
        ),
        "body": ParagraphStyle(
            "Body",
            fontName="Helvetica",
            fontSize=9.5,
            textColor=TEXT_DARK,
            leading=14,
            spaceAfter=4,
        ),
        "body_light": ParagraphStyle(
            "BodyLight",
            fontName="Helvetica",
            fontSize=9,
            textColor=TEXT_LIGHT,
            leading=13,
        ),
        "bullet": ParagraphStyle(
            "Bullet",
            fontName="Helvetica",
            fontSize=9.5,
            textColor=TEXT_DARK,
            leading=14,
            leftIndent=12,
            bulletIndent=0,
            spaceAfter=3,
        ),
        "meta_label": ParagraphStyle(
            "MetaLabel",
            fontName="Helvetica-Bold",
            fontSize=8.5,
            textColor=TEXT_LIGHT,
            leading=12,
        ),
        "meta_value": ParagraphStyle(
            "MetaValue",
            fontName="Helvetica",
            fontSize=9.5,
            textColor=TEXT_DARK,
            leading=13,
        ),
        "action_task": ParagraphStyle(
            "ActionTask",
            fontName="Helvetica-Bold",
            fontSize=9.5,
            textColor=TEXT_DARK,
            leading=14,
        ),
        "tag": ParagraphStyle(
            "Tag",
            fontName="Helvetica",
            fontSize=8,
            textColor=WHITE,
            leading=11,
        ),
        "summary": ParagraphStyle(
            "Summary",
            fontName="Helvetica-Oblique",
            fontSize=10,
            textColor=PRIMARY,
            leading=15,
            leftIndent=8,
            rightIndent=8,
        ),
        "footer": ParagraphStyle(
            "Footer",
            fontName="Helvetica",
            fontSize=7.5,
            textColor=TEXT_LIGHT,
            alignment=TA_CENTER,
        ),
    }
    return styles


def header_canvas(canvas, doc, data):
    """Zeichnet den farbigen Header-Bereich auf jeder Seite."""
    w, h = A4
    header_h = 52 * mm

    # Hintergrundrechteck (Gradient-Simulation mit zwei Rechtecken)
    canvas.saveState()
    canvas.setFillColor(PRIMARY)
    canvas.rect(0, h - header_h, w, header_h, fill=1, stroke=0)

    # Dezenter Akzentstreifen oben
    canvas.setFillColor(ACCENT)
    canvas.rect(0, h - 3 * mm, w, 3 * mm, fill=1, stroke=0)

    # Seitenanzahl-Footer
    canvas.setFillColor(TEXT_LIGHT)
    canvas.setFont("Helvetica", 7.5)
    footer_text = f"Erstellt am {datetime.now().strftime('%d.%m.%Y')}  ·  Seite {doc.page}"
    canvas.drawCentredString(w / 2, 10 * mm, footer_text)

    canvas.restoreState()


def section_header(text: str, styles: dict) -> list:
    """Gibt eine formatierte Abschnittsüberschrift mit Linie zurück."""
    return [
        Paragraph(text.upper(), styles["section_heading"]),
        HRFlowable(
            width="100%", thickness=1.5,
            color=ACCENT, spaceAfter=6
        ),
    ]


def meta_table(data: dict, styles: dict):
    """Erstellt die Metadaten-Kacheln (Datum, Uhrzeit, Ort, Teilnehmer)."""
    items = [
        ("Datum",       data.get("datum", "—")),
        ("Uhrzeit",     data.get("uhrzeit", "—")),
        ("Ort / Format", data.get("ort", "—")),
        ("Teilnehmer",  ", ".join(data.get("teilnehmer", [])) or "—"),
    ]

    cells = []
    for label, value in items:
        cell_content = [
            Paragraph(label.upper(), styles["meta_label"]),
            Paragraph(value, styles["meta_value"]),
        ]
        cells.append(cell_content)

    # 2×2-Raster
    table_data = [cells[:2], cells[2:]]
    t = Table(table_data, colWidths=[85 * mm, 85 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND",  (0, 0), (-1, -1), LIGHT_BG),
        ("BOX",         (0, 0), (-1, -1), 0.5, SEPARATOR),
        ("INNERGRID",   (0, 0), (-1, -1), 0.5, SEPARATOR),
        ("TOPPADDING",  (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("VALIGN",      (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def action_items_table(items: list, styles: dict):
    """Erstellt eine formatierte Action-Items-Tabelle."""
    if not items:
        return Paragraph("Keine Action Items erfasst.", styles["body_light"])

    header = [
        Paragraph("AUFGABE", styles["meta_label"]),
        Paragraph("VERANTWORTLICH", styles["meta_label"]),
        Paragraph("DEADLINE", styles["meta_label"]),
    ]
    rows = [header]
    for item in items:
        rows.append([
            Paragraph(item.get("aufgabe", "—"), styles["body"]),
            Paragraph(item.get("verantwortlich", "—"), styles["body"]),
            Paragraph(item.get("deadline", "Offen"), styles["body"]),
        ])

    t = Table(rows, colWidths=[95 * mm, 42 * mm, 33 * mm])
    t.setStyle(TableStyle([
        # Header-Zeile
        ("BACKGROUND",    (0, 0), (-1, 0), PRIMARY),
        ("TEXTCOLOR",     (0, 0), (-1, 0), WHITE),
        ("TOPPADDING",    (0, 0), (-1, 0), 7),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 7),
        # Datenzeilen alternierend
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, LIGHT_BG]),
        ("TOPPADDING",    (0, 1), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 6),
        ("LEFTPADDING",   (0, 0), (-1, -1), 8),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 8),
        ("GRID",          (0, 0), (-1, -1), 0.5, SEPARATOR),
        ("VALIGN",        (0, 0), (-1, -1), "TOP"),
        # Linker Akzentstreifen
        ("LINEBEFORECOL", (0, 1), (0, -1), 3, ORANGE),
    ]))
    return t


def build_pdf(data: dict, output_path: str):
    styles = build_styles()

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        topMargin=58 * mm,
        bottomMargin=22 * mm,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        title=data.get("titel", "Meeting-Protokoll"),
        author="Meeting Notes Tool",
    )

    story = []

    # ── Zusammenfassung ─────────────────────────────────────────────────────
    zusammenfassung = data.get("zusammenfassung", "")
    if zusammenfassung:
        summary_table = Table(
            [[Paragraph(zusammenfassung, styles["summary"])]],
            colWidths=[170 * mm]
        )
        summary_table.setStyle(TableStyle([
            ("BACKGROUND",    (0, 0), (-1, -1), colors.HexColor("#EBF8FF")),
            ("LEFTPADDING",   (0, 0), (-1, -1), 12),
            ("RIGHTPADDING",  (0, 0), (-1, -1), 12),
            ("TOPPADDING",    (0, 0), (-1, -1), 10),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
            ("LINEBEFORECOL", (0, 0), (0, -1), 4, ACCENT),
        ]))
        story += section_header("Zusammenfassung", styles)
        story.append(summary_table)
        story.append(Spacer(1, 6))

    # ── Metadaten ────────────────────────────────────────────────────────────
    story += section_header("Meeting-Details", styles)
    story.append(meta_table(data, styles))
    story.append(Spacer(1, 4))

    # ── Diskutierte Themen ───────────────────────────────────────────────────
    themen = data.get("themen", [])
    if themen:
        story += section_header("Diskutierte Themen", styles)
        for i, thema in enumerate(themen, 1):
            titel  = thema.get("titel", "")
            inhalt = thema.get("inhalt", "")
            block = [
                Paragraph(f"{i}.  {titel}", ParagraphStyle(
                    "ThemaTitel",
                    fontName="Helvetica-Bold",
                    fontSize=10,
                    textColor=ACCENT,
                    leading=14,
                    spaceBefore=6,
                    spaceAfter=2,
                )),
                Paragraph(inhalt, styles["body"]),
                Spacer(1, 4),
            ]
            story.append(KeepTogether(block))

    # ── Entscheidungen ───────────────────────────────────────────────────────
    entscheidungen = data.get("entscheidungen", [])
    if entscheidungen:
        story += section_header("Entscheidungen", styles)
        rows = [[
            Paragraph("✓", ParagraphStyle(
                "Check", fontName="Helvetica-Bold", fontSize=11,
                textColor=GREEN, leading=14
            )),
            Paragraph(e, styles["body"])
        ] for e in entscheidungen]

        t = Table(rows, colWidths=[10 * mm, 160 * mm])
        t.setStyle(TableStyle([
            ("VALIGN",        (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING",   (0, 0), (-1, -1), 4),
            ("TOPPADDING",    (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(t)
        story.append(Spacer(1, 4))

    # ── Action Items ─────────────────────────────────────────────────────────
    story += section_header("Action Items", styles)
    story.append(action_items_table(data.get("action_items", []), styles))
    story.append(Spacer(1, 8))

    # ── Nächstes Meeting ─────────────────────────────────────────────────────
    naechstes = data.get("naechstes_meeting", "Nicht geplant")
    next_block = Table(
        [[
            Paragraph("Nächstes Meeting", styles["meta_label"]),
            Paragraph(naechstes, styles["meta_value"]),
        ]],
        colWidths=[45 * mm, 125 * mm]
    )
    next_block.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, -1), colors.HexColor("#FFFBEB")),
        ("LEFTPADDING",   (0, 0), (-1, -1), 10),
        ("TOPPADDING",    (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LINEBEFORECOL", (0, 0), (0, -1), 4, ORANGE),
        ("GRID",          (0, 0), (-1, -1), 0.5, SEPARATOR),
    ]))
    story.append(next_block)

    # ── Canvas-Callback für Header/Footer ────────────────────────────────────
    def on_page(canvas, doc):
        # Header-Hintergrund
        w, h = A4
        canvas.saveState()
        canvas.setFillColor(PRIMARY)
        canvas.rect(0, h - 52 * mm, w, 52 * mm, fill=1, stroke=0)
        canvas.setFillColor(ACCENT)
        canvas.rect(0, h - 3 * mm, w, 3 * mm, fill=1, stroke=0)

        # Titel im Header
        canvas.setFillColor(WHITE)
        canvas.setFont("Helvetica-Bold", 18)
        titel = data.get("titel", "Meeting-Protokoll")
        canvas.drawCentredString(w / 2, h - 24 * mm, titel)

        # Untertitel
        canvas.setFillColor(colors.HexColor("#BEE3F8"))
        canvas.setFont("Helvetica", 9)
        meta_parts = []
        if data.get("datum") and data["datum"] != "Nicht angegeben":
            meta_parts.append(data["datum"])
        if data.get("uhrzeit") and data["uhrzeit"] != "Nicht angegeben":
            meta_parts.append(data["uhrzeit"])
        if data.get("ort") and data["ort"] != "Nicht angegeben":
            meta_parts.append(data["ort"])
        if data.get("teilnehmer"):
            count = len(data["teilnehmer"])
            meta_parts.append(f"{count} Teilnehmer")
        canvas.drawCentredString(w / 2, h - 35 * mm, "  ·  ".join(meta_parts))

        # Footer
        canvas.setFillColor(TEXT_LIGHT)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawCentredString(
            w / 2, 10 * mm,
            f"Erstellt am {datetime.now().strftime('%d.%m.%Y %H:%M')}  ·  Seite {doc.page}"
        )
        canvas.restoreState()

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"\nPDF erstellt: {output_path}")


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Meeting-Notizen mit lokaler KI aufbereiten und als PDF exportieren",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Beispiele:
  python3 meeting_tool.py notizen.txt
  python3 meeting_tool.py notizen.txt --output protokoll.pdf
  python3 meeting_tool.py notizen.txt --model llama3.2
  python3 meeting_tool.py notizen.txt --no-ai
        """
    )
    parser.add_argument("input",   help="Pfad zur Textdatei mit den Meeting-Notizen")
    parser.add_argument("--output", "-o", help="Ausgabe-PDF-Pfad (Standard: <input>.pdf)")
    parser.add_argument("--model",  "-m", default="llama3.2",
                        help="Ollama-Modell (Standard: llama3.2)")
    parser.add_argument("--ollama-url", default="http://localhost:11434",
                        help="Ollama-Server-URL (Standard: http://localhost:11434)")
    parser.add_argument("--no-ai", action="store_true",
                        help="KI-Verarbeitung überspringen (rohe Notizen ins PDF)")
    parser.add_argument("--json-only", action="store_true",
                        help="Nur das strukturierte JSON ausgeben, kein PDF erstellen")
    args = parser.parse_args()

    # Eingabedatei lesen
    input_path = Path(args.input)
    if not input_path.exists():
        print(f"[FEHLER] Datei nicht gefunden: {input_path}")
        sys.exit(1)

    notes = input_path.read_text(encoding="utf-8")
    if not notes.strip():
        print("[FEHLER] Die Eingabedatei ist leer.")
        sys.exit(1)

    # Ausgabepfad bestimmen
    output_path = args.output or str(input_path.with_suffix(".pdf"))

    # KI-Verarbeitung
    if args.no_ai:
        print("KI-Verarbeitung übersprungen.")
        data = parse_notes_without_ai(notes)
    else:
        print(f"Verarbeite Notizen mit Modell '{args.model}'…")
        data = process_with_ai(notes, args.model, args.ollama_url)
        print("KI-Verarbeitung abgeschlossen.")

    if args.json_only:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return

    # PDF erstellen
    print("Erstelle PDF…")
    build_pdf(data, output_path)
    print(f"Fertig! Öffne mit: open \"{output_path}\"")


if __name__ == "__main__":
    main()
