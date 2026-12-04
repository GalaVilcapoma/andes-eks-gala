"""Render the AP7 Markdown report with ReportLab (including local evidence images).

Run: python docs/generar_pdf.py
Requires: reportlab
"""
from html import escape
from pathlib import Path
import re

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    BaseDocTemplate, Frame, Image, PageTemplate, Paragraph, Preformatted,
    Spacer, Table, TableStyle, PageBreak, KeepTogether,
)

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "informe-AP7-Gala-Anthony.md"
OUTPUT = ROOT / "informe-AP7-Gala-Anthony.pdf"
PAGE_W, PAGE_H = letter
MARGIN = 0.48 * inch

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=22, leading=27, alignment=TA_CENTER, spaceAfter=14))
styles.add(ParagraphStyle(name="Subtitle", parent=styles["Normal"], fontSize=13, leading=17, alignment=TA_CENTER, spaceAfter=8))
styles.add(ParagraphStyle(name="H1x", parent=styles["Heading1"], fontSize=15, leading=18, spaceBefore=9, spaceAfter=5, keepWithNext=True))
styles.add(ParagraphStyle(name="H2x", parent=styles["Heading2"], fontSize=11, leading=13, spaceBefore=7, spaceAfter=4, keepWithNext=True))
styles.add(ParagraphStyle(name="Bodyx", parent=styles["BodyText"], fontSize=8.2, leading=10, spaceAfter=4))
styles.add(ParagraphStyle(name="Bulletx", parent=styles["BodyText"], fontSize=8, leading=9.5, leftIndent=12, firstLineIndent=-8, spaceAfter=2))
styles.add(ParagraphStyle(name="Captionx", parent=styles["BodyText"], fontSize=7.6, leading=9, spaceAfter=3))
styles.add(ParagraphStyle(name="Tablex", parent=styles["BodyText"], fontSize=7, leading=8))
styles.add(ParagraphStyle(name="CoverMeta", parent=styles["Normal"], fontSize=10, leading=14, alignment=TA_CENTER, spaceAfter=7))

def inline(text):
    text = escape(text, quote=False)
    text = re.sub(r"`([^`]+)`", r"<font name='Courier'>\1</font>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*", r"<i>\1</i>", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"<link href='\2' color='#1558a6'>\1</link>", text)
    text = re.sub(r"&lt;br\s*/?&gt;", "<br/>", text, flags=re.IGNORECASE)
    return text

def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(colors.grey)
    canvas.drawCentredString(PAGE_W / 2, 0.25 * inch, str(doc.page))
    canvas.restoreState()

doc = BaseDocTemplate(str(OUTPUT), pagesize=letter, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=0.42*inch, bottomMargin=0.48*inch, title="S09 AP7 - Despliegue Kubernetes en AWS", author="Anthony Cesar Gala Vilcapoma")
doc.addPageTemplates([PageTemplate(id="main", frames=[Frame(MARGIN, 0.42*inch, PAGE_W-2*MARGIN, PAGE_H-0.9*inch, id="normal")], onPage=footer)])
lines = SOURCE.read_text(encoding="utf-8").splitlines()
# The cover is laid out explicitly above; omit the raw LaTeX cover source.
lines = lines[next(i for i, line in enumerate(lines) if line.startswith("# Alcance")):]
story = []
story.extend([Spacer(1, 1.0*inch), Paragraph("S09 | AP7", styles["ReportTitle"]), Paragraph("Despliegue de Infraestructura Kubernetes en AWS", styles["Subtitle"]), Paragraph("Andes Market", styles["Subtitle"]), Spacer(1, 0.45*inch), Paragraph("Curso: Kubernetes y DevOps", styles["CoverMeta"]), Paragraph("Estudiante: Anthony Cesar Gala Vilcapoma", styles["CoverMeta"]), Paragraph("Repositorio: GalaVilcapoma/andes-eks-gala", styles["CoverMeta"]), Paragraph("Diciembre 2026", styles["CoverMeta"]), PageBreak()])
i = 0
in_code = False
code = []
while i < len(lines):
    line = lines[i]
    if re.match(r"^\s*```", line):
        if in_code:
            story.append(Preformatted("\n".join(code), ParagraphStyle("code", fontName="Courier", fontSize=6.4, leading=7.6, leftIndent=5, rightIndent=4, borderColor=colors.HexColor("#d5dbe3"), borderWidth=0.4, borderPadding=4, backColor=colors.HexColor("#f5f7fa"), spaceBefore=2, spaceAfter=5)))
            code, in_code = [], False
        else:
            in_code = True
        i += 1
        continue
    if in_code:
        code.append(line)
        i += 1
        continue
    if not line.strip() or line.strip() in ("\\newpage", "\\thispagestyle{empty}") or line.startswith("\\vspace") or line == "\\end{center}" or line == "\\begin{center}":
        i += 1
        continue
    if line.startswith("% "):
        i += 1
        continue
    image_match = re.match(r"!\[([^]]*)\]\(([^)]+)\)", line)
    if image_match:
        img = (ROOT / image_match.group(2)).resolve()
        if img.exists():
            pic = Image(str(img))
            scale = min((PAGE_W-2*MARGIN)/pic.imageWidth, 2.2*inch/pic.imageHeight, 1)
            pic.drawWidth, pic.drawHeight = pic.imageWidth*scale, pic.imageHeight*scale
            pic.hAlign = "CENTER"
            story.append(KeepTogether([pic, Paragraph(inline(image_match.group(1)), styles["Captionx"])]))
        i += 1
        continue
    if line.startswith("|"):
        rows = []
        while i < len(lines) and lines[i].startswith("|"):
            vals = [v.strip() for v in lines[i].strip().strip("|").split("|")]
            if not all(re.fullmatch(r"[: -]+", v or " ") for v in vals):
                rows.append(vals)
            i += 1
        if rows:
            n = max(map(len, rows))
            data = [[Paragraph(inline(v), styles["Tablex"]) for v in row + [""]*(n-len(row))] for row in rows]
            t = Table(data, repeatRows=1, colWidths=[(PAGE_W-2*MARGIN)/n]*n, hAlign="LEFT")
            t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#e8eef6")),("TEXTCOLOR",(0,0),(-1,0),colors.HexColor("#142b48")),("GRID",(0,0),(-1,-1),0.3,colors.HexColor("#bdc7d3")),("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),4),("RIGHTPADDING",(0,0),(-1,-1),4),("TOPPADDING",(0,0),(-1,-1),3),("BOTTOMPADDING",(0,0),(-1,-1),3)]))
            story.append(t); story.append(Spacer(1,5))
        continue
    heading = re.match(r"^(#{1,3})\s+(.*)$", line)
    if heading:
        level = len(heading.group(1)); style = styles["H1x"] if level == 1 else styles["H2x"]
        story.append(Paragraph(inline(heading.group(2)), style)); i += 1; continue
    if line.startswith("- "):
        story.append(Paragraph("• " + inline(line[2:]), styles["Bulletx"])); i += 1; continue
    if re.match(r"^\d+\. ", line):
        story.append(Paragraph(inline(line), styles["Bulletx"])); i += 1; continue
    if line.strip() == "---":
        story.append(Spacer(1,5)); i += 1; continue
    story.append(Paragraph(inline(line), styles["Bodyx"]))
    i += 1
doc.build(story)
if doc.page > 12:
    OUTPUT.unlink(missing_ok=True)
    raise SystemExit(f"El PDF tendría {doc.page} páginas; el máximo permitido es 12.")
print(OUTPUT)
print(f"Páginas: {doc.page}")
