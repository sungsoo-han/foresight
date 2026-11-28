"""The downloadable report: a short PDF that answers "who will be the next president?" from the latest forecast.

Every sentence is filled from the forecast's own numbers by fixed rules (no AI): the bottom line, party odds, the top
10 with ranges, each party's front-runner with why they could win or lose, what moved, and where the data came from.
Styled like the app: warm paper, Newsreader headlines with a grey tail, Inter for the small print."""
from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path
from typing import Optional

from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, PageTemplate, Paragraph, Spacer, Table,
                                TableStyle)

from .api import schemas as S
from .explain.text import pct_txt
from .paths import PKG_DIR

PAPER = HexColor("#FBFAF7")
INK, INK2, INK3, INK4 = HexColor("#1C1B19"), HexColor("#3A3833"), HexColor("#66625A"), HexColor("#8E897F")
LINE, LINE_STRONG = HexColor("#E3DFD7"), HexColor("#CFCAC0")
DEM, REP, IND, MID = HexColor("#3F5A7A"), HexColor("#94493C"), HexColor("#6D597A"), HexColor("#B9B3A8")
DEM_SOFT, REP_SOFT, IND_SOFT = HexColor("#D9E3EA"), HexColor("#EFDCD7"), HexColor("#E5DFE9")

_fonts_ready = False


def _fonts() -> None:
    global _fonts_ready
    if _fonts_ready:
        return
    d = PKG_DIR / "assets" / "fonts"
    for name, file in (("Serif", "Newsreader-Text.ttf"), ("SerifDisplay", "Newsreader-Display.ttf"),
                       ("SerifItalic", "Newsreader-Italic.ttf"), ("SerifBold", "Newsreader-SemiBold.ttf"),
                       ("Sans", "Inter-Regular.ttf"), ("SansBold", "Inter-SemiBold.ttf")):
        pdfmetrics.registerFont(TTFont(name, str(d / file)))
    from reportlab.pdfbase.pdfmetrics import registerFontFamily
    registerFontFamily("Serif", normal="Serif", bold="SerifBold", italic="SerifItalic", boldItalic="SerifBold")
    registerFontFamily("Sans", normal="Sans", bold="SansBold", italic="Sans", boldItalic="SansBold")
    _fonts_ready = True


def _styles() -> dict[str, ParagraphStyle]:
    base = dict(fontName="Serif", textColor=INK2, alignment=TA_LEFT)
    return {
        "kicker": ParagraphStyle("kicker", fontName="SansBold", fontSize=7.5, leading=10, textColor=INK3, spaceAfter=8,
                                 charSpace=0.6),
        "headline": ParagraphStyle("headline", fontName="SerifDisplay", fontSize=28, leading=31, textColor=INK, spaceAfter=10),
        "lead": ParagraphStyle("lead", **base, fontSize=12.5, leading=18, spaceAfter=10),
        "body": ParagraphStyle("body", **base, fontSize=10.5, leading=15, spaceAfter=6),
        "h2": ParagraphStyle("h2", fontName="SerifDisplay", fontSize=17, leading=21, textColor=INK, spaceBefore=14, spaceAfter=6),
        "label": ParagraphStyle("label", fontName="SansBold", fontSize=7.5, leading=10, textColor=INK3, spaceBefore=6, spaceAfter=4,
                                charSpace=0.5),
        "small": ParagraphStyle("small", fontName="Sans", fontSize=8, leading=11, textColor=INK3),
        "cell": ParagraphStyle("cell", fontName="Sans", fontSize=8.5, leading=11, textColor=INK2),
        "cellname": ParagraphStyle("cellname", fontName="Serif", fontSize=11, leading=13, textColor=INK),
        "bullet": ParagraphStyle("bullet", **base, fontSize=10, leading=14, leftIndent=10, bulletIndent=0, spaceAfter=3),
        "verdict": ParagraphStyle("verdict", fontName="SerifItalic", fontSize=11.5, leading=16, textColor=INK2, spaceAfter=6),
    }


def _p(v: Optional[float]) -> str:
    t = pct_txt(v)
    return "n/a" if t is None else ("under 1%" if t == "<1" else f"{t}%")


def _range(r: S.Range) -> str:
    lo, hi = pct_txt(r.lo), pct_txt(r.hi)
    return f"{lo}–{hi}%"


def _tail(lead: str, tail: str) -> str:
    """Headline with its faded grey tail on a new line, as in the app."""
    return f'{lead}<br/><font color="#8E897F">{tail}</font>'


def _date_words(iso: str) -> str:
    try:
        d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return iso
    if d.tzinfo is not None:
        d = d.astimezone()          # timestamps are stored in UTC; show the reader's local date
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def _bottom_line(f: S.Forecast) -> str:
    """The direct answer, with its certainty stated plainly."""
    if not f.board:
        return "There aren't enough numbers in yet to name a likely winner."
    top = f.board[0]
    p = top.p_pres.median
    second = f.board[1] if len(f.board) > 1 else None
    one_in = round(1 / p) if p > 0 else None
    if p >= 0.5:
        call = f"<b>{top.name}</b> is the favorite to be the next president, winning in {_p(p)} of simulated elections."
    elif p >= 0.3:
        call = f"<b>{top.name}</b> is the most likely next president, though far from certain: about {_p(p)}, or roughly 1 in {one_in}."
    else:
        call = (f"<b>{top.name}</b> has the highest chance of any single candidate, though no one is a favorite yet: {top.short} wins "
                f"about 1 in {one_in} simulated elections, and someone else wins the other {one_in - 1}.")
    if second:
        gap = top.p_pres.median - second.p_pres.median
        close = "a close second" if gap < 0.05 else "second"
        call += f" {second.name} is {close} at {_p(second.p_pres.median)}."
    pD, pR = f.party.D.median, f.party.R.median
    lead_party = "Democrats" if pD >= pR else "Republicans"
    call += (f" By party, {lead_party} hold the edge: Democrats {_p(pD)}, Republicans {_p(pR)}"
             f"{f', and a third-party candidate {_p(f.party.third_party)}' if f.party.third_party else ''}.")
    return call


def _party_bar(f: S.Forecast, width: float) -> Drawing:
    pD, pR = f.party.D.median, f.party.R.median
    third = max(0.0, 1 - pD - pR)
    h = 34
    d = Drawing(width, h)
    x = 0.0
    for share, col in ((pD, DEM), (third, MID), (pR, REP)):
        w = width * share
        if w > 0:
            d.add(Rect(x, 14, w, 10, fillColor=col, strokeColor=None))
        x += w
    d.add(String(0, 0, f"Democrats {_p(pD)}", fontName="Sans", fontSize=8, fillColor=DEM))
    d.add(String(width, 0, f"Republicans {_p(pR)}", fontName="Sans", fontSize=8, fillColor=REP, textAnchor="end"))
    d.add(Line(width / 2, 10, width / 2, 28, strokeColor=INK4, strokeWidth=0.5, strokeDashArray=[1.5, 1.5]))
    return d


def _range_bar(r: S.Range, party: str, width: float = 1.35 * inch, scale: Optional[float] = None) -> Drawing:
    scale = scale or 0.5
    d = Drawing(width, 12)
    d.add(Rect(0, 5.5, width, 1, fillColor=LINE, strokeColor=None))
    col = DEM if party == "D" else REP if party == "R" else IND if party == "I" else INK3
    soft = DEM_SOFT if party == "D" else REP_SOFT if party == "R" else IND_SOFT if party == "I" else LINE
    lo, hi, med = (min(1.0, v / scale) * width for v in (r.lo, r.hi, r.median))
    d.add(Rect(lo, 3, max(1.5, hi - lo), 6, fillColor=soft, strokeColor=None))
    d.add(Circle(med, 6, 2.6, fillColor=col, strokeColor=None))
    return d


def _move_txt(delta: Optional[float]) -> str:
    if delta is None:
        return "n/a"
    if abs(delta) < 0.0005:
        return "0.0"
    return f"{'+' if delta > 0 else '−'}{abs(delta) * 100:.1f}"


def build_pdf(f: S.Forecast, party_leaders: list[tuple[S.BoardRow, str, list[str], list[str]]]) -> bytes:
    """party_leaders: (row, verdict, why-win bullets, why-lose bullets) for each party's front-runner."""
    _fonts()
    st = _styles()
    buf = io.BytesIO()
    W, H = LETTER
    margin = 0.85 * inch
    generated = datetime.now()

    def page(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(PAPER)
        canvas.rect(0, 0, W, H, stroke=0, fill=1)
        canvas.setFont("Sans", 7.5)
        canvas.setFillColor(INK4)
        canvas.drawString(margin, 0.5 * inch, f"{f.app_name} {f.cycle_year} · Forecast as of {_date_words(f.as_of_date)}")
        canvas.drawRightString(W - margin, 0.5 * inch, f"Page {doc.page}")
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(0.5)
        canvas.line(margin, 0.62 * inch, W - margin, 0.62 * inch)
        canvas.restoreState()

    doc = BaseDocTemplate(buf, pagesize=LETTER, leftMargin=margin, rightMargin=margin, topMargin=0.8 * inch,
                          bottomMargin=0.85 * inch, title=f"{f.app_name} {f.cycle_year}: who wins the White House",
                          author=f.app_name, subject="Presidential forecast report")
    frame = Frame(margin, 0.85 * inch, W - 2 * margin, H - 0.8 * inch - 0.85 * inch, id="f", leftPadding=0, rightPadding=0,
                  topPadding=0, bottomPadding=0)
    doc.addPageTemplates([PageTemplate(id="p", frames=[frame], onPage=page)])
    cw = W - 2 * margin
    s: list = []

    s.append(Paragraph(f"{f.app_name.upper()} · WHO WINS THE WHITE HOUSE IN {f.cycle_year} · AS OF {_date_words(f.as_of_date).upper()}",
                       st["kicker"]))
    s.append(Paragraph(_tail(f.headline_lead, f.headline_tail), st["headline"]))
    s.append(Paragraph(_bottom_line(f), st["lead"]))
    s.append(Spacer(1, 4))
    s.append(Paragraph("WHICH PARTY WINS", st["label"]))
    s.append(_party_bar(f, cw))
    s.append(Spacer(1, 10))

    # ── the top 10 ──
    s.append(Paragraph("The top ten", st["h2"]))
    s.append(Paragraph("Chance to win the presidency: the dot marks the middle estimate, and the band shows the likely range (the middle "
                       "80% of 1,000 simulated elections). Change is measured in percentage points since the reference date.", st["small"]))
    s.append(Spacer(1, 6))
    scale = max(0.1, min(1.0, max((r.p_pres.hi for r in f.board), default=0.3) * 1.1))
    rows = [[Paragraph("", st["cell"]), Paragraph("<font name='SansBold'>Candidate</font>", st["cell"]),
             Paragraph("<font name='SansBold'>Chance</font>", st["cell"]), "",
             Paragraph("<font name='SansBold'>Wins nomination</font>", st["cell"]),
             Paragraph("<font name='SansBold'>Change</font>", st["cell"])]]
    for r in f.board[:10]:
        col = "#3F5A7A" if r.party == "D" else "#94493C" if r.party == "R" else "#6D597A" if r.party == "I" else "#66625A"
        rows.append([
            Paragraph(f"{r.rank}", st["cell"]),
            Paragraph(f"{r.name}<br/><font name='Sans' size='7.5' color='{col}'>{r.party_name}</font>", st["cellname"]),
            Paragraph(f"<font name='SansBold'>{_p(r.p_pres.median)}</font><br/><font size='7.5' color='#8E897F'>{_range(r.p_pres)}</font>",
                      st["cell"]),
            _range_bar(r.p_pres, r.party, scale=scale),
            Paragraph(_p(r.p_nom), st["cell"]),
            Paragraph(_move_txt(r.since), st["cell"]),
        ])
    se = f.someone_else
    rows.append([Paragraph("", st["cell"]), Paragraph("Someone else", st["cellname"]),
                 Paragraph(f"<font name='SansBold'>{_p(se.median)}</font><br/><font size='7.5' color='#8E897F'>{_range(se)}</font>",
                           st["cell"]), _range_bar(se, "", scale=max(scale, se.hi * 1.05)), Paragraph("", st["cell"]), Paragraph("", st["cell"])])
    t = Table(rows, colWidths=[0.3 * inch, 2.05 * inch, 0.9 * inch, 1.5 * inch, 1.05 * inch, cw - 5.8 * inch])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, LINE_STRONG),
        ("LINEBELOW", (0, 1), (-1, -2), 0.4, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TEXTCOLOR", (0, -1), (-1, -1), INK3),
    ]))
    s.append(t)

    # ── each party's front-runner ──
    s.append(Paragraph("The front-runners", st["h2"]))
    for row, verdict, win, lose in party_leaders:
        nom_part = f", {_p(row.p_nom)} to win the nomination" if row.p_nom is not None else ""
        block = [Paragraph(f"{row.name} <font color='#8E897F' size='11'>· {row.party_name}, {_p(row.p_pres.median)} to win the "
                           f"presidency{nom_part}</font>", ParagraphStyle("n", parent=st["h2"], fontSize=14,
                                                                                                         spaceBefore=8, spaceAfter=4)),
                 Paragraph(verdict, st["verdict"])]
        if win:
            block.append(Paragraph("WHY THEY COULD WIN", st["label"]))
            block += [Paragraph(x, st["bullet"], bulletText="+") for x in win]
        if lose:
            block.append(Paragraph("WHY THEY COULD LOSE", st["label"]))
            block += [Paragraph(x, st["bullet"], bulletText="−") for x in lose]
        s.append(KeepTogether(block))

    # ── what moved ──
    if f.moves:
        s.append(Paragraph("What moved", st["h2"]))
        if f.move_note:
            s.append(Paragraph(f.move_note, st["small"]))
        for m in f.moves[:6]:
            s.append(Paragraph(f"<b>{m.name}</b> {_move_txt(m.delta)} pts: {m.text}", st["bullet"], bulletText="·"))

    # ── method and data ──
    s.append(Paragraph("How this forecast works", st["h2"]))
    s.append(Paragraph(
        "Each candidate's chance to win the presidency is their chance of winning the party nomination multiplied by the "
        "chance their party wins the general election with them as nominee. Nomination odds blend national primary polls, "
        f"betting markets (capped at {f.market_cap * 100:.0f}%), endorsements, own-party favorability, and early-state polls. "
        "The general-election forecast blends presidential approval, economic data, national party mood, and head-to-head "
        "polls. The model runs 1,000 simulated elections, and the ranges above show the middle 80% of those outcomes.", st["body"]))
    src = [x for x in f.sources if x.last_success]
    if src:
        s.append(Paragraph("DATA IN THIS REPORT", st["label"]))
        s.append(Paragraph(" · ".join(f"{x.label} ({_date_words(x.last_success)})" for x in src), st["small"]))
    s.append(Spacer(1, 10))
    s.append(Paragraph(f"Prepared by {f.app_name} on {generated.strftime('%B')} {generated.day}, {generated.year}. "
                       "These numbers are a probabilistic estimate built from public data and fixed rules, "
                       "not a guarantee of the outcome.", st["small"]))

    doc.build(s)
    return buf.getvalue()


def filename(f: S.Forecast) -> str:
    return f"{f.app_name}-{f.cycle_year}-report-{f.as_of_date[:10]}.pdf"


def save_to_downloads(pdf: bytes, name: str) -> Path:
    d = Path.home() / "Downloads"
    d.mkdir(exist_ok=True)
    p = d / name
    stem, n = p.stem, 2
    while p.exists():
        p = d / f"{stem} ({n}).pdf"
        n += 1
    p.write_bytes(pdf)
    return p
