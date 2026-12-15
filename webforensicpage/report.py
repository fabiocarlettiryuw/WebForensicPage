"""Relazione tecnica di acquisizione.

Produce un documento leggibile da un non tecnico (avvocato, giudice, cliente)
che descrive cosa e' stato acquisito, come, con quali strumenti e come un terzo
puo' verificarlo in autonomia. Il formato di base e' Markdown; se e' presente
reportlab viene prodotto anche un PDF.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .hashing import PRIMARY
from .manifest import MANIFEST_NAME, MANIFEST_SEALED_NAME


def build_markdown(case_dir: Path) -> str:
    """Compone la relazione a partire dai file del pacchetto."""
    manifest = json.loads((case_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
    sealed_path = case_dir / MANIFEST_SEALED_NAME
    sealed = json.loads(sealed_path.read_text(encoding="utf-8")) if sealed_path.is_file() else {}
    context = manifest.get("context", {})
    capture = manifest.get("capture", {})
    environment = manifest.get("environment", {})

    lines = [
        "# Relazione tecnica di acquisizione forense di pagina web",
        "",
        "## 1. Identificazione del reperto",
        "",
        "| Voce | Valore |",
        "| --- | --- |",
        f"| Identificativo acquisizione | `{manifest.get('acquisition_id')}` |",
        f"| URL richiesto | {manifest.get('target_url')} |",
        f"| URL finale | {(capture.get('rendered', {}).get('main_response', {}) or {}).get('final_url', 'n/d')} |",
        f"| Data e ora di acquisizione (UTC) | {manifest.get('created_at_utc')} |",
        f"| Riferimento pratica | {manifest.get('case_reference') or 'non indicato'} |",
        f"| Operatore | {manifest.get('operator')} |",
        f"| File acquisiti | {manifest.get('file_count')} ({manifest.get('total_bytes')} byte) |",
        f"| Radice di Merkle del pacchetto | `{manifest.get('merkle_root')}` |",
        "",
        "## 2. Strumenti e ambiente di acquisizione",
        "",
        "| Voce | Valore |",
        "| --- | --- |",
        f"| Software | WebForensicPage {environment.get('webforensicpage_version', __version__)} |",
        f"| Sistema operativo | {environment.get('platform')} |",
        f"| Macchina | {environment.get('hostname')} ({environment.get('machine')}) |",
        f"| Python | {environment.get('python')} |",
        ("| Browser | "
         f"{(capture.get('rendered', {}).get('browser', {}) or {}).get('name', 'n/d')} "
         f"{(capture.get('rendered', {}).get('browser', {}) or {}).get('version', '')} |"),
        f"| Eseguibile compilato | {'si' if environment.get('frozen_build') else 'no'} |",
        "",
    ]

    sessione = (capture.get("rendered", {}) or {}).get("session")
    if sessione:
        lines += [
            "### Sessione di accesso",
            "",
            "L'acquisizione e' stata eseguita con una **sessione autenticata**",
            f"(profilo `{sessione.get('authenticated_profile')}`). Il contenuto",
            "documentato era quindi visibile all'utenza con cui si e' effettuato",
            "l'accesso e non necessariamente al pubblico indistinto. Le modalita'",
            "dell'accesso e il titolo che lo legittima sono riportati nel verbale",
            "di acquisizione.",
            "",
        ]

    clock = context.get("clock", {})
    if clock:
        lines += [
            "### Riferimento orario",
            "",
            f"- Ora locale della macchina al momento dell'acquisizione: `{clock.get('local_utc')}`",
            f"- Riferimento NTP consultato: `{clock.get('ntp_server', 'non disponibile')}`",
            f"- Scarto rilevato rispetto a NTP: `{clock.get('offset_seconds', 'n/d')}` secondi",
            "",
            "> L'ora della macchina ha valore puramente descrittivo. La data opponibile",
            "> a terzi e' quella attestata dalla marca temporale, riportata al punto 4.",
            "",
        ]

    lines += ["## 3. Dati di provenienza", ""]
    dns = context.get("dns", {})
    addresses = context.get("resolved_addresses", [])
    if addresses:
        lines.append("**Indirizzi IP del server contattato**")
        lines.append("")
        for item in addresses:
            if "address" in item:
                lines.append(f"- `{item['address']}` ({item.get('family')}), "
                             f"reverse DNS: `{item.get('reverse') or 'assente'}`")
        lines.append("")
    if dns.get("A") or dns.get("NS"):
        lines.append("**Record DNS rilevati**")
        lines.append("")
        for record_type in ("A", "AAAA", "NS", "MX", "CAA"):
            if dns.get(record_type):
                lines.append(f"- `{record_type}`: {', '.join(dns[record_type])}")
        if "dnssec_ad_flag" in dns:
            lines.append(f"- DNSSEC (flag AD nella risposta): "
                         f"{'presente' if dns['dnssec_ad_flag'] else 'assente'}")
        lines.append("")
    tls = context.get("tls", {})
    if tls and not tls.get("error"):
        lines += [
            "**Certificato TLS presentato dal server**",
            "",
            f"- Soggetto: `{tls.get('subject')}`",
            f"- Emesso da: `{tls.get('issuer')}`",
            f"- Numero di serie: `{tls.get('serial_number')}`",
            f"- Validita': dal `{tls.get('not_valid_before')}` al `{tls.get('not_valid_after')}`",
            f"- Impronta SHA-256 del certificato: `{tls.get('fingerprint_sha256')}`",
            f"- Protocollo negoziato: `{tls.get('protocol')}`",
            "",
        ]

    lines += ["## 4. Sigillo crittografico e data certa", ""]
    manifest_digest = (sealed.get("manifest_digest") or {}).get(PRIMARY, "n/d")
    lines += [
        "L'integrita' del pacchetto e' garantita da una struttura a due livelli:",
        "",
        f"1. ogni file e' impresso con {PRIMARY.upper()}, SHA3-512 e BLAKE2b;",
        "2. le impronte sono combinate in un albero di Merkle la cui radice e'",
        f"   `{manifest.get('merkle_root')}`;",
        f"3. la radice e' inclusa nel manifesto `{MANIFEST_NAME}`, la cui impronta",
        f"   {PRIMARY.upper()} e' `{manifest_digest}`;",
        "4. quell'impronta e' stata sottoposta alle autorita' di marcatura temporale",
        "   elencate di seguito.",
        "",
        "Alterare un solo byte di un solo file del pacchetto cambia la radice di",
        "Merkle, quindi l'impronta del manifesto, rendendo la marca non piu'",
        "corrispondente e l'alterazione immediatamente rilevabile.",
        "",
    ]
    timestamps = sealed.get("timestamps", [])
    if timestamps:
        lines += ["| Autorita' | Esito | Ora attestata | Numero di serie | File |",
                  "| --- | --- | --- | --- | --- |"]
        for item in timestamps:
            lines.append(
                f"| {item.get('name')} | {'rilasciata' if item.get('ok') else 'fallita'} | "
                f"{item.get('gen_time', '-')} | `{item.get('serial', '-')}` | "
                f"`{item.get('token_path', '-')}` |")
        lines.append("")
        granted = [t for t in timestamps if t.get("ok")]
        if granted:
            earliest = min(t["gen_time"] for t in granted)
            lines += [
                "**Conseguenza probatoria.** Il contenuto acquisito esisteva, nella",
                f"forma qui documentata, gia' alla data del **{earliest}**.",
                "",
            ]
    ots_info = sealed.get("opentimestamps")
    if ots_info and ots_info.get("ok"):
        lines += [
            "### Ancoraggio su blockchain",
            "",
            ("Il manifesto e' stato ancorato anche tramite OpenTimestamps "
             f"(`{ots_info.get('proof_file')}`), che registra l'impronta in una"),
            "transazione Bitcoin. Questo ancoraggio non dipende da alcuna autorita' e",
            "resta verificabile anche se la TSA cessasse l'attivita'.",
            "",
        ]

    lines += [
        "## 5. Contenuto del pacchetto",
        "",
        "| File | Byte | " + PRIMARY.upper() + " |",
        "| --- | --- | --- |",
    ]
    for entry in manifest.get("files", []):
        lines.append(f"| `{entry['path']}` | {entry['size']} | "
                     f"`{entry['digests'][PRIMARY][:32]}…` |")

    lines += [
        "",
        "## 6. Come verificare questo pacchetto",
        "",
        "Chiunque disponga della cartella del reperto puo' ripetere la verifica:",
        "",
        "```bash",
        "webforensicpage verify ./" + case_dir.name,
        "```",
        "",
        "La verifica ricalcola le impronte di tutti i file, ricostruisce la radice di",
        "Merkle, confronta l'impronta del manifesto con quella marcata dalla TSA e",
        "controlla la coerenza della catena di custodia. In alternativa, con i soli",
        "strumenti di sistema:",
        "",
        "```bash",
        f"openssl ts -verify -in timestamps/{(timestamps[0].get('token_path') if timestamps else 'tsa.tsr')} \\",
        f"  -token_in -digest {manifest_digest} -CAfile <certificato-radice-della-tsa>.pem",
        "```",
        "",
        "## 7. Limiti dichiarati",
        "",
        "- L'acquisizione documenta lo stato della risorsa come servita al client in",
        "  quel momento e da quella rete; contenuti personalizzati per area",
        "  geografica, sessione o profilazione possono differire per altri utenti.",
        "- La marca temporale attesta la data di esistenza del pacchetto, non la",
        "  veridicita' del contenuto della pagina.",
        "- Se le marche presenti non sono qualificate ai sensi del Regolamento (UE)",
        "  910/2014, la data gode di piena validita' tecnica ma non della presunzione",
        "  legale riservata alle marche emesse da un prestatore qualificato.",
        "",
        "---",
        "",
        (f"Relazione generata automaticamente da WebForensicPage {__version__} il "
         f"{datetime.now(timezone.utc).isoformat()}."),
        "",
    ]
    return "\n".join(lines)


def write_report(case_dir: Path, pdf: bool = True) -> dict:
    """Scrive la relazione in Markdown e, se possibile, in PDF."""
    case_dir = Path(case_dir)
    markdown = build_markdown(case_dir)
    md_path = case_dir / "relazione-tecnica.md"
    md_path.write_text(markdown, encoding="utf-8")
    written = {"markdown": md_path.name}
    if pdf:
        pdf_path = _write_pdf(markdown, case_dir / "relazione-tecnica.pdf")
        if pdf_path:
            written["pdf"] = pdf_path.name
    return written


def _write_pdf(markdown: str, destination: Path) -> Path | None:
    """Rende la relazione in PDF con reportlab, se disponibile."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError:
        return None

    styles = getSampleStyleSheet()
    body = ParagraphStyle("corpo", parent=styles["BodyText"], fontSize=9.5, leading=13,
                          alignment=TA_LEFT)
    mono = ParagraphStyle("mono", parent=body, fontName="Courier", fontSize=7.6, leading=10)
    cell = ParagraphStyle("cella", parent=body, fontSize=8.4, leading=11)
    cell_head = ParagraphStyle("cella_h", parent=cell, fontName="Helvetica-Bold",
                               textColor=colors.white)
    heading = ParagraphStyle("h", parent=styles["Heading2"], fontSize=12, spaceBefore=10)

    frame_style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1b2a4a")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b6c0d2")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f2f4f8")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ])

    story = []
    table_rows: list[list[str]] = []
    in_code = False

    def flush_table() -> None:
        """Converte le righe Markdown accumulate in una vera tabella PDF."""
        if not table_rows:
            return
        header, *rows = table_rows
        data = [[Paragraph(_escape(c), cell_head) for c in header]]
        data += [[Paragraph(_escape(c), cell) for c in row] for row in rows]
        width = 174 * mm
        columns = max(len(r) for r in table_rows)
        first = width * (0.34 if columns == 2 else 1 / columns)
        widths = [first] + [(width - first) / (columns - 1)] * (columns - 1) \
            if columns > 1 else [width]
        table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
        table.setStyle(frame_style)
        story.append(table)
        story.append(Spacer(1, 4 * mm))
        table_rows.clear()

    for raw in markdown.splitlines():
        line = raw.rstrip()
        if line.startswith("```"):
            flush_table()
            in_code = not in_code
            continue
        if in_code:
            story.append(Paragraph(_escape(line) or "&nbsp;", mono))
            continue
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue  # riga separatrice dell'intestazione
            table_rows.append(cells)
            continue
        flush_table()
        if not line:
            story.append(Spacer(1, 3 * mm))
        elif line.startswith("# "):
            story.append(Paragraph(_escape(line[2:]), styles["Title"]))
        elif line.startswith("## "):
            story.append(Paragraph(_escape(line[3:]), heading))
        elif line.startswith("### "):
            story.append(Paragraph(_escape(line[4:]), styles["Heading3"]))
        else:
            story.append(Paragraph(_escape(line), body))
    flush_table()

    document = SimpleDocTemplate(str(destination), pagesize=A4, topMargin=18 * mm,
                                 bottomMargin=18 * mm, leftMargin=18 * mm,
                                 rightMargin=18 * mm, title="Relazione tecnica di acquisizione")
    document.build(story)
    return destination


def _escape(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("`", "").replace("**", ""))
