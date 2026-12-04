"""PDF report for TerraWatch AI (built with reportlab)."""
import datetime
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

TIER = {"high": "High confidence", "medium": "To verify", "low": "Vegetation loss only"}
DISCLAIMER = ("These results are potential land changes found by comparing satellite images. They are "
              "not proof of illegal development. Clouds, crop cycles and harvest timing can look like "
              "change, and the settings were only checked around Villianur, Puducherry. Every "
              "candidate must be verified on the ground or with high-resolution imagery before any action.")


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_pdf(p, verification=None):
    """p: dict with patches, scenes, warnings, source, box, before_years, after_years, mode."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.6 * cm, bottomMargin=1.6 * cm,
                            title="TerraWatch AI report", author="TerraWatch AI")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontSize=20, textColor=colors.HexColor("#1f6f4a"), alignment=0)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12.5, spaceBefore=12, spaceAfter=4,
                        textColor=colors.HexColor("#1d2a22"))
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.5, leading=13)
    small = ParagraphStyle("s", parent=body, fontSize=8.5, leading=11, textColor=colors.HexColor("#444444"))
    cell = ParagraphStyle("c", parent=body, fontSize=8.5, leading=10.5)

    patches = [x for x in (p.get("patches") or []) if "lat" in x and "lon" in x]
    counts = {"high": 0, "medium": 0, "low": 0}
    for x in patches:
        counts[x.get("tier", "medium")] = counts.get(x.get("tier", "medium"), 0) + 1

    el = [Paragraph("TerraWatch AI - Land Change Report", h1),
          Paragraph(f"Generated {datetime.date.today():%d %B %Y}. Source: {_esc(p.get('source') or 'analysis')}.", small)]

    el.append(Paragraph("Area and periods", h2))
    box = p.get("box")
    rows = []
    if box and len(box) == 4:
        rows.append(["Area (west, south, east, north)", ", ".join(f"{v:.4f}" for v in box)])
    if p.get("before_years"):
        rows.append(["Before period", ", ".join(map(str, p["before_years"]))])
    if p.get("after_years"):
        rows.append(["After period", ", ".join(map(str, p["after_years"]))])
    if p.get("mode"):
        rows.append(["Mode", "Full (all seasons, two methods)" if p["mode"] == "full" else "Quick (January-March scenes)"])
    sc = p.get("scenes")
    if sc:
        rows.append(["Before scenes", ", ".join(s["date"] for s in sc.get("before", [])) or "-"])
        rows.append(["After scenes", ", ".join(s["date"] for s in sc.get("after", [])) or "-"])
    if rows:
        t = Table([[Paragraph(_esc(a), cell), Paragraph(_esc(b), cell)] for a, b in rows], colWidths=[5.2 * cm, 11.2 * cm])
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cccccc")),
                               ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f4f1")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        el.append(t)
    else:
        el.append(Paragraph("Villianur study area (pre-computed demo).", body))

    el.append(Paragraph("Summary", h2))
    el.append(Paragraph(
        f"<b>{len(patches)}</b> candidates: <b>{counts['high']}</b> high confidence (found by both methods), "
        f"<b>{counts['medium']}</b> to verify (found by one method), <b>{counts['low']}</b> vegetation loss only "
        "(low confidence, often farming).", body))
    for w in (p.get("warnings") or [])[:3]:
        el.append(Paragraph("Note: " + _esc(w), small))

    el.append(Paragraph("Candidates to review first", h2))
    el.append(Paragraph("Ordered by review priority (0-100): confidence level, size, vegetation loss and "
                        "bare/built-up signal. Low-confidence patches are left out of this list.", small))
    order = sorted([x for x in patches if x.get("tier") != "low"],
                   key=lambda x: (-(x.get("priority") or 0), -x.get("area_ha", 0)))[:20]
    if order:
        data = [["#", "Confidence", "Priority", "Area (ha)", "Latitude", "Longitude", "Check"]]
        for i, x in enumerate(order, 1):
            link = f'<link href="https://earth.google.com/web/search/{x["lat"]},{x["lon"]}" color="blue">Google Earth</link>'
            data.append([str(i), TIER.get(x.get("tier"), x.get("tier")),
                         str(x.get("priority", "-")), f"{x.get('area_ha', 0):.2f}",
                         f"{x['lat']:.5f}", f"{x['lon']:.5f}", Paragraph(link, cell)])
        t = Table(data, repeatRows=1, colWidths=[0.9 * cm, 3.3 * cm, 1.7 * cm, 2 * cm, 2.6 * cm, 2.6 * cm, 3.3 * cm])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f6f4a")),
                               ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                               ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                               ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cccccc")),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f8f6")]),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        el.append(t)
    else:
        el.append(Paragraph("No high-confidence or to-verify candidates in this result.", body))

    if verification:
        el.append(Paragraph("Human verification so far", h2))
        data = [["Confidence", "Accepted", "Rejected", "Unsure", "Checked"]]
        for tier in ("high", "medium", "low"):
            v = verification.get(tier)
            if v:
                data.append([TIER[tier], v["accept"], v["reject"], v["unsure"], v["accept"] + v["reject"] + v["unsure"]])
        if len(data) > 1:
            t = Table(data, colWidths=[4.5 * cm, 2.6 * cm, 2.6 * cm, 2.6 * cm, 2.6 * cm])
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cccccc")),
                                   ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f4f1"))]))
            el.append(t)

    el.append(Paragraph("Method in brief", h2))
    el.append(Paragraph(
        "Sentinel-2 images (10 m pixels) are fetched for the chosen area, cloudy pixels are removed, and "
        "vegetation (NDVI) and built-up/bare-soil (NDBI) indices are compared between the before and after "
        "periods. Two methods are used: a spring-to-spring comparison and a comparison of each period's "
        "greenest moment across all seasons. A patch found by both methods is high confidence.", body))
    el.append(Paragraph("Limitations", h2))
    el.append(Paragraph(_esc(DISCLAIMER), body))
    doc.build(el)
    return buf.getvalue()