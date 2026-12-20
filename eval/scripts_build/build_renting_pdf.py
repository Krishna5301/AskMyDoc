"""Builds docs/uk_private_renting_guide.pdf from docs_src_renting.txt (GOV.UK 'Private renting'
guide, retrieved 20 Dec 2026, Open Government Licence v3.0; hyperlinks removed; 7 of 13 sections)."""
from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from xml.sax.saxutils import escape
pdfmetrics.registerFont(TTFont("DV", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("DVB", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"))
ss = getSampleStyleSheet()
body = ParagraphStyle("b", parent=ss["BodyText"], fontName="DV", fontSize=10, leading=14, spaceAfter=5)
bul = ParagraphStyle("u", parent=body, leftIndent=14, bulletIndent=4, spaceAfter=2)
h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontName="DVB", fontSize=16)
h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="DVB", fontSize=13)
h3 = ParagraphStyle("h3", parent=ss["Heading3"], fontName="DVB", fontSize=11)
small = ParagraphStyle("s", parent=body, fontSize=8, leading=10, textColor="#555555")
story = [Paragraph("Private renting — UK guide for tenants (evaluation document)", h1),
         Paragraph("Source: GOV.UK, “Private renting” guide (www.gov.uk/private-renting), sections 1, 2, 4, 5, 6, 7 and 8, retrieved 20 December 2026. Contains public sector information licensed under the Open Government Licence v3.0. Hyperlinks removed.", small), Spacer(1, 8)]
for i, sec in enumerate(open(Path(__file__).resolve().parent / "docs_src_renting.txt", encoding="utf-8").read().split("===")):
    if i:
        story.append(PageBreak())
    for line in sec.strip().splitlines():
        t = escape(line.strip())
        if not t: continue
        if t.startswith("### "): story.append(Paragraph(t[4:], h3))
        elif t.startswith("## "): story.append(Paragraph(t[3:], h2))
        elif t.startswith("# "): story.append(Paragraph(t[2:], h1 if i else h2))
        elif t.startswith("- "): story.append(Paragraph(t[2:], bul, bulletText="•"))
        else: story.append(Paragraph(t, body))
def foot(c, d):
    c.setFont("DV", 8); c.drawString(40, 25, "Source: GOV.UK — Open Government Licence v3.0"); c.drawRightString(555, 25, f"Page {d.page}")
SimpleDocTemplate(str(Path(__file__).resolve().parent.parent / "docs" / "uk_private_renting_guide.pdf"), pagesize=A4, topMargin=45, bottomMargin=45,
                  title="Private renting — UK guide (evaluation)").build(story, onFirstPage=foot, onLaterPages=foot)
print("saved")
