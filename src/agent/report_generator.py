

import os
import re
from datetime import datetime

from google import genai
from google.genai import types
from dotenv import load_dotenv

from .tools import (
    get_city_stats,
    get_borough_breakdown,
    get_top_restaurants,
    get_underrated_restaurants,
    load_city_data,
)

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")


# --------------------------------------------------------------------
# 1. Build the raw data block that we feed to Gemini
# --------------------------------------------------------------------
def _clean_cuisine_counts(df, top_n: int = 10) -> dict:
    mask = ~df["cuisine_group"].astype(str).str.lower().isin(["unknown", "nan", ""])
    return df.loc[mask, "cuisine_group"].value_counts().head(top_n).to_dict()


def _build_raw_data(city: str):
    stats = get_city_stats(city)
    boroughs = get_borough_breakdown(city)
    top_restaurants = get_top_restaurants(city, limit=10)
    underrated = get_underrated_restaurants(city, limit=10)

    df = load_city_data(city)
    cuisine_counts = _clean_cuisine_counts(df, top_n=10)

    raw_data = f"""
=== CITY DATA FOR {city.upper()} ===
(generated {datetime.now().strftime('%Y-%m-%d %H:%M')})

STATISTICS:
- Total restaurants: {stats['total_restaurants']}
- Average rating: {stats['avg_rating']}
- Average reviews: {stats['avg_reviews']}
- Independent restaurants: {stats['independent_pct']}%
- Underrated restaurants (hype_residual > 0.2): {stats['underrated_count']}

TOP CUISINES (excluding 'Unknown'):
{chr(10).join(f"- {k}: {v} restaurants" for k, v in cuisine_counts.items()) or "- (none)"}

TOP 10 RESTAURANTS BY RATING:
{chr(10).join(f"- {r['name']} ({r['cuisine']}) — {r['rating']}★, {r['reviews']} reviews, {r['vicinity']}" for r in top_restaurants) or "- (none)"}

TOP 10 UNDERRATED (hidden gems):
{chr(10).join(f"- {r['name']} ({r['cuisine']}) — {r['rating']}★, hype_residual +{r['hype_residual']}, {r['reviews']} reviews" for r in underrated) or "- (none)"}

BOROUGH BREAKDOWN (avg rating):
{chr(10).join(f"- {k}: {v['avg_rating']}★ ({v['count']} restaurants)" for k, v in list(boroughs.items())[:10]) or "- (no borough data)"}
"""
    return raw_data, stats


# --------------------------------------------------------------------
# 2. Ask Gemini for the report as Markdown
# --------------------------------------------------------------------
def _generate_markdown(city: str) -> str:
    raw_data, _ = _build_raw_data(city)

    prompt = f"""You are a professional food data analyst. Write a COMPLETE, well-structured
markdown report about restaurants in {city.title()} based on the data below.

## Hard requirements
- You MUST finish the entire report. Do NOT stop mid-sentence or mid-section.
- Use the actual data. Do not invent restaurants or numbers.
- Use proper markdown: `#` / `##` headings, a table for Key Statistics, bullet lists for insights.

## Required sections (in this order)
1. **Executive Summary** — 2-3 sentences, no bullets.
2. **Key Statistics** — a markdown table with Metric | Value columns.
3. **Top Cuisines** — which cuisines dominate + 2-3 short insight bullets.
4. **Top-Rated Restaurants** — a bulleted list of the 10 top-rated, each with name, cuisine, rating, reviews, and a one-line note.
5. **Hidden Gems (Underrated Restaurants)** — one sentence explaining what `hype_residual` means, then a bulleted list of the top 10 underrated.
6. **Borough Analysis** — which areas have the best food scenes, with a bulleted list.
7. **Recommendations** — 3 to 5 numbered, actionable tips for a food explorer.
8. **Methodology (short)** — one paragraph explaining the `hype_residual` = actual − expected rating model in plain English.

## Tone
Professional but engaging. Specific. Data-driven.

DATA:
{raw_data}
"""

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.5,
            max_output_tokens=8000,   # was 4000 → that's what truncated the report
        ),
    )
    return response.text


# --------------------------------------------------------------------
# 3. Simple Markdown → PDF renderer using ReportLab
# --------------------------------------------------------------------
def _markdown_to_pdf(markdown_text: str, output_path: str, title: str = "Report"):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, ListFlowable, ListItem,
    )

    styles = getSampleStyleSheet()

    h1_style = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=20,
                              textColor=colors.HexColor("#1a1a1a"),
                              spaceAfter=12, spaceBefore=12)
    h2_style = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=15,
                              textColor=colors.HexColor("#1a1a1a"),
                              spaceAfter=8, spaceBefore=10)
    h3_style = ParagraphStyle("H3", parent=styles["Heading3"], fontSize=12.5,
                              textColor=colors.HexColor("#333333"),
                              spaceAfter=6, spaceBefore=8)
    body_style = ParagraphStyle("Body", parent=styles["BodyText"],
                                fontSize=10.5, leading=15, spaceAfter=6)

    def esc(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def inline_fmt(s: str) -> str:
        s = esc(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"(?<!\*)\*([^*]+?)\*(?!\*)", r"<i>\1</i>", s)
        s = re.sub(r"`([^`]+?)`", r"<font face='Courier'>\1</font>", s)
        return s

    story = []
    lines = markdown_text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            story.append(Spacer(1, 4))
            i += 1
            continue

        if stripped.startswith("### "):
            story.append(Paragraph(inline_fmt(stripped[4:]), h3_style))
            i += 1
            continue
        if stripped.startswith("## "):
            story.append(Paragraph(inline_fmt(stripped[3:]), h2_style))
            i += 1
            continue
        if stripped.startswith("# "):
            story.append(Paragraph(inline_fmt(stripped[2:]), h1_style))
            i += 1
            continue
        # horizontal rule → spacer
        if stripped in ("---", "***", "___"):
            story.append(Spacer(1, 8))
            i += 1
            continue

        # Table block
        if stripped.startswith("|") and stripped.count("|") >= 2:
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            if len(table_lines) >= 2 and re.match(r"^\|[\s\-:|]+\|$", table_lines[1]):
                header = [c.strip() for c in table_lines[0].strip("|").split("|")]
                rows = [
                    [c.strip() for c in rl.strip("|").split("|")]
                    for rl in table_lines[2:]
                ]
                data = [[Paragraph(inline_fmt(h), body_style) for h in header]]
                for r in rows:
                    data.append([Paragraph(inline_fmt(c), body_style) for c in r])
                t = Table(data, hAlign="LEFT")
                t.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f0f0f0")),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cccccc")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]))
                story.append(t)
                story.append(Spacer(1, 8))
            continue

        # Bullet list
        if stripped.startswith("- ") or stripped.startswith("* "):
            bullets = []
            while i < len(lines):
                l = lines[i].strip()
                if l.startswith("- ") or l.startswith("* "):
                    bullets.append(l[2:])
                    i += 1
                else:
                    break
            items = [
                ListItem(Paragraph(inline_fmt(b), body_style), leftIndent=14)
                for b in bullets
            ]
            story.append(ListFlowable(items, bulletType="bullet", start="•"))
            story.append(Spacer(1, 6))
            continue

        # Numbered list
        m = re.match(r"^\d+\.\s+(.*)", stripped)
        if m:
            items_text = []
            while i < len(lines):
                l = lines[i].strip()
                m2 = re.match(r"^\d+\.\s+(.*)", l)
                if m2:
                    items_text.append(m2.group(1))
                    i += 1
                else:
                    break
            items = [
                ListItem(Paragraph(inline_fmt(t), body_style), leftIndent=14)
                for t in items_text
            ]
            story.append(ListFlowable(items, bulletType="1"))
            story.append(Spacer(1, 6))
            continue

        # Regular paragraph
        story.append(Paragraph(inline_fmt(stripped), body_style))
        i += 1

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title=title,
    )
    doc.build(story)


# --------------------------------------------------------------------
# 4. Public API
# --------------------------------------------------------------------
def generate_city_report(city: str, output_dir: str = "reports", fmt: str = "pdf") -> list[str]:
    """
    Generate a comprehensive report for a city.

    fmt:
      - "pdf"  → only PDF
      - "md"   → only Markdown
      - "both" → both files
    """
    print(f"📊 Generating report for {city.title()}...")

    report_md = _generate_markdown(city)

    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = os.path.join(output_dir, f"{city.lower()}_restaurant_report_{timestamp}")

    outputs: list[str] = []

    if fmt in ("md", "both"):
        md_path = base + ".md"
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(report_md)
        outputs.append(md_path)
        print(f"✅ Markdown report saved to: {md_path}")

    if fmt in ("pdf", "both"):
        pdf_path = base + ".pdf"
        try:
            _markdown_to_pdf(
                report_md, pdf_path, title=f"{city.title()} Restaurant Report"
            )
            outputs.append(pdf_path)
            print(f"✅ PDF report saved to: {pdf_path}")
        except Exception as e:
            print(f"❌ PDF generation failed: {e}")

    return outputs


if __name__ == "__main__":
    import sys
    city = sys.argv[1] if len(sys.argv) > 1 else "amsterdam"
    fmt = sys.argv[2] if len(sys.argv) > 2 else "pdf"  # "pdf" | "md" | "both"
    generate_city_report(city, fmt=fmt)