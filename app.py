#!/usr/bin/env python3
"""
Meeting Notes Tool — Web Interface
"""

import json
import os
import tempfile
import uuid
from pathlib import Path
from flask import Flask, render_template, request, jsonify, send_file

from meeting_tool import process_with_ai, parse_notes_without_ai, build_pdf

app = Flask(__name__)
EXPORT_DIR = Path(tempfile.gettempdir()) / "meeting_pdfs"
EXPORT_DIR.mkdir(exist_ok=True)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/process", methods=["POST"])
def process():
    body = request.get_json()
    notes      = body.get("notes", "").strip()
    model      = body.get("model", "llama3.2")
    ollama_url = body.get("ollama_url", "http://localhost:11434")
    use_ai     = body.get("use_ai", True)

    if not notes:
        return jsonify({"error": "Keine Notizen übergeben."}), 400

    try:
        if use_ai:
            data = process_with_ai(notes, model, ollama_url)
        else:
            data = parse_notes_without_ai(notes)
        return jsonify({"ok": True, "data": data})
    except SystemExit:
        return jsonify({"error": "Ollama ist nicht erreichbar. Starte Ollama mit: ollama serve"}), 503
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/export", methods=["POST"])
def export_pdf():
    body = request.get_json()
    data = body.get("data")
    if not data:
        return jsonify({"error": "Keine Daten übergeben."}), 400

    filename = f"protokoll_{uuid.uuid4().hex[:8]}.pdf"
    out_path  = EXPORT_DIR / filename

    try:
        build_pdf(data, str(out_path))
        return send_file(
            out_path,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"{data.get('titel', 'Meeting-Protokoll')}.pdf"
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    print("\nMeeting Notes Tool läuft auf http://localhost:5000\n")
    app.run(debug=False, port=5000)
