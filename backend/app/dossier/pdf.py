"""The dossier as a PDF, in the app's editorial style ("Letër": ink on paper, red only
for risk).

ReportLab lays out the content from content.build. The app's own fonts (Schibsted
Grotesk for headings and labels, Source Serif 4 for reading text, both SIL OFL) are
embedded as subsets, so ë, ç, Ë and Ç print the same on every computer. Every page carries
the page number and the footer "Të dhëna sintetike · Rezultati tregon sinjale rreziku,
jo provë korrupsioni."
"""

import io
from functools import cache
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Group, Line, Rect, String
from reportlab.graphics.shapes import Path as GPath
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Flowable,
    Frame,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

from app.dossier.content import day, moment, num, pct

FONTS = Path(__file__).with_name("fonts")
FONT_FILES = {
    "Sans": "SchibstedGrotesk-Regular.ttf",
    "Sans-SemiBold": "SchibstedGrotesk-SemiBold.ttf",
    "Sans-ExtraBold": "SchibstedGrotesk-ExtraBold.ttf",
    "Serif": "SourceSerif4-Regular.ttf",
    "Serif-SemiBold": "SourceSerif4-SemiBold.ttf",
}

# The app's light-theme tokens (frontend/src/index.css).
INK = colors.HexColor("#1a1a19")
PAPER = colors.HexColor("#f5f2ec")
SURFACE = colors.HexColor("#fffdf8")
SURFACE_2 = colors.HexColor("#ece7dc")
BORDER = colors.HexColor("#d6cfc1")
MUTED = colors.HexColor("#57544c")
TRACK = colors.HexColor("#e4ded2")
CHART_SOFT = colors.HexColor("#928a7b")
RISK = colors.HexColor("#b3261e")
RISK_BG = colors.HexColor("#f8e4df")
RISK_MID = colors.HexColor("#855b12")
RISK_MID_BG = colors.HexColor("#f2e7cf")
RISK_LOW = colors.HexColor("#625e56")
INFO = colors.HexColor("#2f5476")
INFO_BG = colors.HexColor("#e3ebf2")
MAST_MUTED = colors.HexColor("#c9c3b6")

LEVEL_COLOR = {"larte": RISK, "mesem": RISK_MID, "ulet": RISK_LOW}
LEVEL_STEPS = {"ulet": 1, "mesem": 2, "larte": 3}

PAGE_W, PAGE_H = A4
MARGIN_X = 20 * mm
TOP = 24 * mm
BOTTOM = 22 * mm
BAND_H = 34 * mm
FRAME_W = PAGE_W - 2 * MARGIN_X


@cache
def register_fonts() -> None:
    for name, file in FONT_FILES.items():
        pdfmetrics.registerFont(TTFont(name, str(FONTS / file)))
    pdfmetrics.registerFontFamily(
        "Sans", normal="Sans", bold="Sans-SemiBold", italic="Sans", boldItalic="Sans-SemiBold"
    )
    pdfmetrics.registerFontFamily(
        "Serif",
        normal="Serif",
        bold="Serif-SemiBold",
        italic="Serif",
        boldItalic="Serif-SemiBold",
    )


def _styles() -> dict[str, ParagraphStyle]:
    s = {
        "body": ParagraphStyle("body", fontName="Sans", fontSize=9.5, leading=13.5, textColor=INK),
        "read": ParagraphStyle(
            "read", fontName="Serif", fontSize=11, leading=15.5, textColor=INK, spaceAfter=7
        ),
        "lede": ParagraphStyle("lede", fontName="Serif", fontSize=14, leading=20, textColor=INK),
        "title": ParagraphStyle(
            "title", fontName="Sans-ExtraBold", fontSize=30, leading=32, textColor=INK
        ),
        "kicker": ParagraphStyle(
            "kicker", fontName="Sans-SemiBold", fontSize=8.5, leading=12, textColor=MUTED
        ),
        "h2": ParagraphStyle(
            "h2", fontName="Sans-ExtraBold", fontSize=17, leading=20, textColor=INK
        ),
        "h3": ParagraphStyle(
            "h3", fontName="Sans-ExtraBold", fontSize=11.5, leading=15, textColor=INK
        ),
        "desc": ParagraphStyle("desc", fontName="Sans", fontSize=9, leading=12.5, textColor=MUTED),
        "small": ParagraphStyle(
            "small", fontName="Sans", fontSize=8.5, leading=11.5, textColor=MUTED
        ),
        "label": ParagraphStyle(
            "label", fontName="Sans-SemiBold", fontSize=10, leading=13, textColor=INK
        ),
        "num": ParagraphStyle(
            "num", fontName="Sans-SemiBold", fontSize=9.5, leading=13, alignment=TA_RIGHT
        ),
        "quote": ParagraphStyle(
            "quote", fontName="Serif", fontSize=12, leading=16.5, textColor=INK
        ),
        "cell": ParagraphStyle("cell", fontName="Sans", fontSize=9, leading=12, textColor=INK),
        "cellb": ParagraphStyle(
            "cellb", fontName="Sans-SemiBold", fontSize=9, leading=12, textColor=INK
        ),
        "cellm": ParagraphStyle(
            "cellm", fontName="Sans", fontSize=8.5, leading=11.5, textColor=MUTED
        ),
    }
    return s


def _e(text) -> str:
    return escape("" if text is None else str(text))


def _fit(text: str, font: str, size: float, width: float) -> str:
    """The text, shortened with an ellipsis until it fits the width."""
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "…"


# ------------------------------------------------------------------ small flowables


class Bar(Flowable):
    """A horizontal bar on a track: the share of one reason in the score."""

    def __init__(self, frac: float, color, width: float = 150, height: float = 8):
        super().__init__()
        self.frac, self.color, self.width, self.height = (
            max(0.0, min(1.0, frac)),
            color,
            width,
            height,
        )

    def wrap(self, *_):
        return self.width, self.height

    def draw(self):
        c = self.canv
        c.setFillColor(TRACK)
        c.rect(0, 0, self.width, self.height, stroke=0, fill=1)
        c.setFillColor(self.color)
        c.rect(0, 0, self.width * self.frac, self.height, stroke=0, fill=1)


class LevelLine(Flowable):
    """The verdict line: three-step meter, "Rrezik i lartë" in the level's colour, and the
    score smaller next to it. The meter's shape says the level without colour too."""

    def __init__(self, level: str, label: str, score_text: str):
        super().__init__()
        self.level, self.label, self.score_text = level, label, score_text
        self.size = 22

    def wrap(self, avail_w, _):
        self.width = avail_w
        return avail_w, self.size + 4

    def draw(self):
        c = self.canv
        color = LEVEL_COLOR[self.level]
        n = LEVEL_STEPS[self.level]
        x = 0
        for i, h in enumerate((9.6, 13.2, 16.8), start=1):
            c.setStrokeColor(color)
            c.setLineWidth(1.6)
            c.setFillColor(color if i <= n else SURFACE)
            c.rect(x, 2, 8, h, stroke=1, fill=1)
            x += 10.5
        x += 8
        c.setFillColor(color)
        c.setFont("Sans-ExtraBold", self.size)
        c.drawString(x, 2.5, self.label)
        x += stringWidth(self.label, "Sans-ExtraBold", self.size) + 12
        c.setFillColor(MUTED)
        c.setFont("Sans", 11)
        c.drawString(x, 3.5, self.score_text)


class SectionHead(Flowable):
    """Thick ink rule, then the section's number and title (the page's SectionHead)."""

    def __init__(self, number: int, title: str, description: str | None, styles):
        super().__init__()
        self.number, self.title, self.description = number, title, description
        self._title = Paragraph(
            f'<font color="#57544c">{number}&nbsp;&nbsp;</font>{_e(title)}', styles["h2"]
        )
        self._desc = Paragraph(_e(description), styles["desc"]) if description else None
        self.toc_text = f"{number}. {title}"

    def wrap(self, avail_w, avail_h):
        self.width = avail_w
        _, th = self._title.wrap(avail_w, avail_h)
        dh = self._desc.wrap(avail_w, avail_h)[1] + 3 if self._desc else 0
        self._th, self._dh = th, dh
        self.height = 2 + 8 + th + dh + 10
        return avail_w, self.height

    def draw(self):
        c = self.canv
        c.setStrokeColor(INK)
        c.setLineWidth(2)
        c.line(0, self.height - 1, self.width, self.height - 1)
        y = self.height - 2 - 8 - self._th
        self._title.drawOn(c, 0, y)
        if self._desc:
            self._desc.drawOn(c, 0, y - self._dh)


class SubHead(Flowable):
    """Thin rule and a small heading, for the parts of a section."""

    def __init__(self, title: str, styles):
        super().__init__()
        self._p = Paragraph(_e(title), styles["h3"])

    def wrap(self, avail_w, avail_h):
        self.width = avail_w
        self._h = self._p.wrap(avail_w, avail_h)[1]
        self.height = 0.75 + 5 + self._h + 5
        return avail_w, self.height

    def draw(self):
        c = self.canv
        c.setStrokeColor(INK)
        c.setLineWidth(0.75)
        c.line(0, self.height, self.width, self.height)
        self._p.drawOn(c, 0, self.height - 5.75 - self._h)


def _style(commands: list) -> TableStyle:
    """A table style whose plain-text cells use the embedded font (ReportLab's default
    would be Helvetica, which is not embedded)."""
    return TableStyle([("FONTNAME", (0, 0), (-1, -1), "Sans"), *commands])


def _callout(flowables, color=RISK, bg=RISK_BG, pad=10):
    """A block with a coloured rule on the left (red only for risk evidence)."""
    t = Table([[flowables]], colWidths=[FRAME_W])
    t.setStyle(
        _style(
            [
                ("BACKGROUND", (0, 0), (-1, -1), bg),
                ("LINEBEFORE", (0, 0), (0, -1), 3, color, "butt"),
                ("LEFTPADDING", (0, 0), (-1, -1), pad + 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), pad),
                ("TOPPADDING", (0, 0), (-1, -1), pad - 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), pad),
            ]
        )
    )
    return t


def _kv_table(rows, styles, label_w=120, width=FRAME_W):
    if not rows:
        return Spacer(0, 0)
    data = [[Paragraph(_e(k), styles["cellm"]), Paragraph(_e(v), styles["cellb"])] for k, v in rows]
    t = Table(data, colWidths=[label_w, width - label_w])
    t.setStyle(
        _style(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ]
        )
    )
    return t


# ------------------------------------------------------------------ the network diagram


def diagram(d: dict, width: float = FRAME_W) -> Drawing:
    """The buyer on the left, the tender's companies on the right.

    Grey lines are bids, the thick ink line the winning bid. Red marks risk signals only:
    a solid red bracket for possible bid rotation, dashed red brackets for companies with
    a shared owner. A rotation partner that did not bid here has a dashed box.
    """
    max_rows = 14
    companies = d["companies"]
    hidden = 0
    if len(companies) > max_rows:
        keep = [c for c in companies if c["winner"] or not c["bid"]]
        rest = [c for c in companies if c not in keep]
        companies = keep + rest[: max_rows - len(keep)]
        hidden = len(d["companies"]) - len(companies)
        companies.sort(key=lambda c: d["companies"].index(c))
    row_h, box_h = 21, 15
    n = len(companies) + (1 if hidden else 0)
    body_h = max(n * row_h, 64)
    legend_h = 26
    h = body_h + legend_h + 14
    dr = Drawing(width, h, initialFontName="Sans", initialFontSize=8)
    top = h - 14  # space for the column titles

    # room on the right for the risk brackets and their labels
    n_brackets = (1 if d["rotation"] else 0) + len(d["shared_owner"])
    label_w = max(
        [stringWidth(t, "Sans-SemiBold", 7.5) for t in ("rotacion", "pronar i përbashkët")]
    )
    reserve = (8 + 10 * n_brackets + 4 + label_w) if n_brackets else 0
    inst_w, inst_x = 140, 0
    comp_x = 205
    comp_w = min(220, width - comp_x - reserve)
    bracket_x = comp_x + comp_w

    dr.add(
        String(inst_x, top + 3, "BLERËSI", fontName="Sans-SemiBold", fontSize=7, fillColor=MUTED)
    )
    dr.add(
        String(comp_x, top + 3, "KOMPANITË", fontName="Sans-SemiBold", fontSize=7, fillColor=MUTED)
    )

    ys = {}
    for i, c in enumerate(companies):
        ys[c["id"]] = top - (i + 0.5) * row_h
    inst_cy = top - body_h / 2

    # buyer: an ink block with its name in paper colour (up to two lines)
    words = (d["institution"] or "—").split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if stringWidth(trial, "Sans-SemiBold", 8.5) <= inst_w - 16 or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    if len(lines) > 2:
        lines = [lines[0], _fit(" ".join(lines[1:]), "Sans-SemiBold", 8.5, inst_w - 16)]
    ih = 14 + 11 * len(lines)
    dr.add(Rect(inst_x, inst_cy - ih / 2, inst_w, ih, fillColor=INK, strokeColor=None, rx=2, ry=2))
    for k, line in enumerate(lines):
        dr.add(
            String(
                inst_x + 8,
                inst_cy + ih / 2 - 15 - 11 * k,
                _fit(line, "Sans-SemiBold", 8.5, inst_w - 16),
                fontName="Sans-SemiBold",
                fontSize=8.5,
                fillColor=PAPER,
            )
        )

    # bids: curves from the buyer to each company that bid
    for c in companies:
        if not c["bid"]:
            continue
        y = ys[c["id"]]
        p = GPath(
            strokeColor=INK if c["winner"] else CHART_SOFT,
            strokeWidth=1.8 if c["winner"] else 0.7,
            fillColor=None,
        )
        x0, x1 = inst_x + inst_w, comp_x
        p.moveTo(x0, inst_cy)
        p.curveTo(x0 + 50, inst_cy, x1 - 50, y, x1, y)
        dr.add(p)

    # companies
    for c in companies:
        y = ys[c["id"]]
        box = Rect(
            comp_x,
            y - box_h / 2,
            comp_w,
            box_h,
            fillColor=SURFACE,
            strokeColor=INK if c["winner"] else (RISK if not c["bid"] else BORDER),
            strokeWidth=1.4 if c["winner"] else 0.8,
            rx=2,
            ry=2,
        )
        if not c["bid"]:
            box.strokeDashArray = [2.5, 2]
        dr.add(box)
        tag = "fitues" if c["winner"] else ("nuk ofertoi këtu" if not c["bid"] else "")
        tag_w = stringWidth(tag, "Sans", 7) + 6 if tag else 0
        font = "Sans-SemiBold" if c["winner"] else "Sans"
        dr.add(
            String(
                comp_x + 6,
                y - 3,
                _fit(c["name"], font, 8, comp_w - 12 - tag_w),
                fontName=font,
                fontSize=8,
                fillColor=INK,
            )
        )
        if tag:
            dr.add(
                String(
                    comp_x + comp_w - 5,
                    y - 2.8,
                    tag,
                    fontName="Sans",
                    fontSize=7,
                    fillColor=RISK if not c["bid"] else MUTED,
                    textAnchor="end",
                )
            )
    if hidden:
        y = top - (len(companies) + 0.5) * row_h
        dr.add(
            String(
                comp_x + 6,
                y - 3,
                f"+ {hidden} kompani të tjera ofertuan",
                fontName="Sans",
                fontSize=8,
                fillColor=MUTED,
            )
        )

    # risk signals: brackets on the right of the company column
    def bracket(a: int, b: int, offset: float, dashed: bool, label: str):
        if a not in ys or b not in ys:
            return
        y0, y1 = sorted((ys[a], ys[b]))
        x = bracket_x + offset
        g = Group()
        p = GPath(strokeColor=RISK, strokeWidth=1.4, fillColor=None)
        if dashed:
            p.strokeDashArray = [3, 2]
        p.moveTo(bracket_x + 2, y0)
        p.lineTo(x, y0)
        p.lineTo(x, y1)
        p.lineTo(bracket_x + 2, y1)
        g.add(p)
        g.add(
            String(
                x + 4,
                (y0 + y1) / 2 - 3,
                label,
                fontName="Sans-SemiBold",
                fontSize=7.5,
                fillColor=RISK,
            )
        )
        dr.add(g)

    offset = 8
    if d["rotation"]:
        bracket(*d["rotation"], offset, False, "rotacion")
        offset += 10
    for a, b in d["shared_owner"]:
        bracket(a, b, offset, True, "pronar i përbashkët")
        offset += 10

    # legend: only what the diagram shows
    ly = 8
    items = []
    if any(c["bid"] and not c["winner"] for c in companies):
        items.append((CHART_SOFT, 0.7, None, "ofertë"))
    if any(c["winner"] for c in companies):
        items.append((INK, 1.8, None, "oferta fituese"))
    if d["rotation"]:
        items.append((RISK, 1.4, None, "rotacion i mundshëm"))
    if d["shared_owner"]:
        items.append((RISK, 1.4, [3, 2], "pronar i përbashkët"))
    x = 0
    for col, w, dash, text in items:
        ln = Line(x, ly + 3, x + 18, ly + 3, strokeColor=col, strokeWidth=w)
        if dash:
            ln.strokeDashArray = dash
        dr.add(ln)
        dr.add(String(x + 23, ly, text, fontName="Sans", fontSize=7.5, fillColor=MUTED))
        x += 23 + stringWidth(text, "Sans", 7.5) + 18
    return dr


# ------------------------------------------------------------------ pages


class _NumberedCanvas(rl_canvas.Canvas):
    """Draws "Faqja X nga Y" and the footer once the page count is known."""

    footer = ""

    def __init__(self, *args, **kwargs):
        # The embedded font from the start, so the PDF never names a non-embedded one.
        kwargs["initialFontName"] = "Sans"
        super().__init__(*args, **kwargs)
        self._pages: list[dict] = []

    def showPage(self):
        self._pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._pages)
        for state in self._pages:
            self.__dict__.update(state)
            self._footer(total)
            super().showPage()
        super().save()

    def _footer(self, total: int):
        y = BOTTOM - 10 * mm
        self.setStrokeColor(BORDER)
        self.setLineWidth(0.5)
        self.line(MARGIN_X, y + 11, PAGE_W - MARGIN_X, y + 11)
        self.setFillColor(MUTED)
        self.setFont("Sans", 7.5)
        self.drawString(MARGIN_X, y, self.footer)
        self.setFont("Sans-SemiBold", 7.5)
        self.drawRightString(PAGE_W - MARGIN_X, y, f"Faqja {self._pageNumber} nga {total}")


class _Doc(BaseDocTemplate):
    def __init__(self, buf, content: dict):
        self.content = content
        t = content["tender"]
        super().__init__(
            buf,
            pagesize=A4,
            leftMargin=MARGIN_X,
            rightMargin=MARGIN_X,
            topMargin=TOP,
            bottomMargin=BOTTOM,
            title=f"Dosja e tenderit {t['key']}: {t['title']}",
            author="Hëna",
            subject="Tregues rreziku për një tender (të dhëna sintetike). " + content["disclaimer"],
            creator="Hëna",
            lang="sq",
        )
        cover = Frame(
            MARGIN_X,
            BOTTOM,
            FRAME_W,
            PAGE_H - BAND_H - 12 * mm - BOTTOM,
            id="cover",
            leftPadding=0,
            rightPadding=0,
            topPadding=0,
            bottomPadding=0,
        )
        body = Frame(
            MARGIN_X,
            BOTTOM,
            FRAME_W,
            PAGE_H - TOP - BOTTOM,
            id="body",
            leftPadding=0,
            rightPadding=0,
            topPadding=0,
            bottomPadding=0,
        )
        self.addPageTemplates(
            [
                PageTemplate(id="cover", frames=[cover], onPage=self._cover_page),
                PageTemplate(id="body", frames=[body], onPage=self._body_page),
            ]
        )

    def afterFlowable(self, flowable):
        text = getattr(flowable, "toc_text", None)
        if text:
            self.notify("TOCEntry", (0, text, self.page))

    def _cover_page(self, c, _doc):
        c.saveState()
        c.setFillColor(INK)
        c.rect(0, PAGE_H - BAND_H, PAGE_W, BAND_H, stroke=0, fill=1)
        # the mark: a half-lit moon, as in the app's masthead
        cx, cy, r = MARGIN_X + 11, PAGE_H - BAND_H / 2, 11
        c.setStrokeColor(PAPER)
        c.setFillColor(PAPER)
        c.setLineWidth(1.4)
        c.circle(cx, cy, r, stroke=1, fill=0)
        p = c.beginPath()
        p.moveTo(cx, cy + r)
        p.arcTo(cx - r, cy - r, cx + r, cy + r, startAng=90, extent=-180)
        p.arcTo(cx - r * 0.54, cy - r, cx + r * 0.54, cy + r, startAng=-90, extent=180)
        p.close()
        c.drawPath(p, stroke=0, fill=1)
        c.setFont("Sans-ExtraBold", 21)
        c.drawString(MARGIN_X + 30, cy - 7.5, "Hëna")
        c.setFillColor(MAST_MUTED)
        c.setFont("Sans", 8.5)
        c.drawString(
            MARGIN_X + 30 + stringWidth("Hëna", "Sans-ExtraBold", 21) + 12,
            cy - 6,
            "Tregues rreziku në prokurimet publike të shëndetësisë",
        )
        c.setFillColor(PAPER)
        c.setFont("Sans-SemiBold", 9)
        c.drawRightString(PAGE_W - MARGIN_X, cy - 3.5, "DOSJA E TENDERIT")
        c.restoreState()

    def _body_page(self, c, _doc):
        c.saveState()
        t = self.content["tender"]
        y = PAGE_H - TOP + 9 * mm
        c.setFillColor(INK)
        c.setFont("Sans-ExtraBold", 9)
        c.drawString(MARGIN_X, y, "Hëna")
        c.setFillColor(MUTED)
        c.setFont("Sans", 8)
        c.drawString(MARGIN_X + 26, y, "Dosja e tenderit")
        c.setFont("Sans-SemiBold", 8)
        c.drawRightString(
            PAGE_W - MARGIN_X, y, _fit(f"{t['key']} · {t['title']}", "Sans-SemiBold", 8, 300)
        )
        c.setStrokeColor(INK)
        c.setLineWidth(0.75)
        c.line(MARGIN_X, y - 5, PAGE_W - MARGIN_X, y - 5)
        c.restoreState()


# ------------------------------------------------------------------ sections


def _cover(content: dict, s) -> list:
    t, v = content["tender"], content["versions"]
    out: list = [
        Paragraph(_e(t["kicker"]).upper(), s["kicker"]),
        Spacer(0, 6),
        Paragraph(_e(t["title"]), s["title"]),
        Spacer(0, 12),
    ]
    if t["lede"]:
        out += [Paragraph(_e(t["lede"]), s["lede"]), Spacer(0, 18)]
    rows = [
        ("Kodi i tenderit", t["key"]),
        ("Gjeneruar më", moment(content["generated_at"])),
        ("Modeli i rrezikut", v["risk"] or "pa llogaritur"),
        ("Rrjeti i kompanive", v["graph"] or "pa llogaritur"),
    ]
    if v["documents"]:
        rows.append(("Analiza e dokumentit", v["documents"]))
    out += [_kv_table(rows, s, label_w=130), Spacer(0, 22)]
    toc = TableOfContents(
        dotsMinLevel=0,
        tableStyle=_style(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        ),
    )
    toc.levelStyles = [
        ParagraphStyle(
            "toc0", fontName="Sans", fontSize=10, leading=15, textColor=INK, leftIndent=0
        )
    ]
    out += [Paragraph("PËRMBAJTJA", s["kicker"]), Spacer(0, 4), toc, Spacer(0, 20)]
    out.append(
        _callout(
            [
                Paragraph("<b>Si ta lexoni këtë dosje</b>", s["body"]),
                Spacer(0, 3),
                Paragraph(
                    "Hëna rendit tenderët e shëndetësisë sipas sinjaleve të rrezikut dhe "
                    "shpjegon secilin sinjal. Niveli tregon sa më shumë sinjale ka ky tender "
                    "krahasuar me tenderët e të njëjtit nënsektor. Një sinjal rreziku është arsye "
                    "për ta lexuar tenderin me kujdes, jo provë korrupsioni. Të gjitha të dhënat "
                    "janë sintetike: institucionet, kompanitë, NIPT-et dhe tenderët janë fiktivë.",
                    s["body"],
                ),
            ],
            color=INK,
            bg=SURFACE_2,
        )
    )
    return out


def _verdict(content: dict, s) -> list:
    v = content["verdict"]
    head = SectionHead(1, "Verdikti", "Niveli i rrezikut me fjalë të thjeshta.", s)
    if v is None:
        return [head, Paragraph("Modeli i rrezikut nuk është llogaritur ende.", s["read"])]
    inner = [
        Paragraph("VERDIKTI", s["kicker"]),
        Spacer(0, 6),
        LevelLine(v["level"], v["label"], v["score_text"]),
        Spacer(0, 8),
        Paragraph(_e(v["share"]), ParagraphStyle("vs", parent=s["body"], fontSize=11, leading=15)),
        Spacer(0, 4),
        Paragraph(_e(v["meaning"]), s["read"]),
        Paragraph(f"{_e(v['fired'])} {_e(content['disclaimer'])}", s["small"]),
    ]
    box = Table([[inner]], colWidths=[FRAME_W])
    box.setStyle(
        _style(
            [
                ("BACKGROUND", (0, 0), (-1, -1), PAPER),
                ("LINEABOVE", (0, 0), (-1, 0), 5, LEVEL_COLOR[v["level"]], "butt"),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (-1, -1), 12),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
            ]
        )
    )
    return [KeepTogether([head, box])]


def _reasons(content: dict, s) -> list:
    head = SectionHead(2, "Pse?", "Sa i shton rezultatit secila arsye.", s)
    reasons = content["reasons"]
    if not reasons:
        return [head, Paragraph("Pa arsye të ruajtura.", s["read"])]
    top = max(r["contribution"] for r in reasons) or 1
    rows = []
    for r in reasons:
        text = f"<b>{_e(r['label'])}</b>"
        if r["display"]:
            text += f'<font color="#57544c"> · {_e(r["display"])}</font>'
        text += f'<br/><font size="7.5" color="#57544c">{_e(r["kind"])}</font>'
        rows.append(
            [
                Paragraph(text, s["cell"]),
                Bar(r["contribution"] / top, RISK if r["is_flag"] else CHART_SOFT),
                Paragraph(pct(r["share"]) if r["share"] is not None else "—", s["num"]),
            ]
        )
    t = Table(rows, colWidths=[FRAME_W - 150 - 50 - 12, 150 + 12, 50])
    t.setStyle(
        _style(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LINEABOVE", (0, 0), (-1, 0), 0.5, BORDER),
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("LEFTPADDING", (1, 0), (1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    note = Paragraph(
        "Gjatësia e shiritit: sa i shton rezultatit secila arsye. Të kuqe: treguesit e rrezikut; "
        "gri: modeli i anomalive (Isolation Forest), i shpjeguar me vlerat SHAP. Përqindja: "
        "pjesa e arsyes në shumën e arsyeve të treguara.",
        s["small"],
    )
    return [KeepTogether([head, t]), Spacer(0, 5), note]


def _evidence(content: dict, s) -> list:
    ev = content["evidence"]
    fired = ev["fired"]
    desc = f"{len(fired)} nga {content['flag_count']} treguesit u ndezën." + (
        " Për secilin, çfarë tregojnë të dhënat." if fired else ""
    )
    head = SectionHead(3, "Provat", desc, s)
    out: list = []
    if not fired:
        out.append(Paragraph("Asnjë tregues nuk u ndez për këtë tender.", s["read"]))
    # one small table per indicator, so the list can break between indicators
    for i, f in enumerate(fired, start=1):
        cell = [Paragraph(_e(f["label"]), s["label"])]
        if f["evidence"]:
            cell.append(
                Paragraph(
                    _e(f["evidence"]),
                    ParagraphStyle("ev", parent=s["read"], spaceAfter=0, spaceBefore=2),
                )
            )
        cell.append(Paragraph(_e(f["meta"]), s["small"]))
        number = Paragraph(
            str(i), ParagraphStyle("n", fontName="Sans-ExtraBold", fontSize=15, textColor=RISK)
        )
        t = Table([[number, cell]], colWidths=[26, FRAME_W - 26])
        t.setStyle(
            _style(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    *([("LINEABOVE", (0, 0), (-1, 0), 0.5, BORDER)] if i == 1 else []),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.5, BORDER),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        out.append(t)
    if ev["quiet"]:
        out += [
            Spacer(0, 8),
            Paragraph(
                "<b>Nuk u ndezën:</b> " + _e("; ".join(ev["quiet"])) + ".",
                ParagraphStyle("q", parent=s["small"], textColor=MUTED),
            ),
        ]
    return [KeepTogether([head, out[0]]), *out[1:]]


def _network(content: dict, s) -> list:
    n = content["network"]
    head = SectionHead(
        4,
        "Sinjalet e rrjetit",
        "Çfarë tregon rrjeti i kompanive dhe institucioneve: rotacioni, pronarët e "
        "përbashkët, përqendrimi.",
        s,
    )
    if n is None:
        return [head, Paragraph("Rrjeti nuk është llogaritur ende.", s["read"])]
    out: list = [SubHead("Rotacioni i ofertave", s)]
    if n["rotation"]:
        out.append(_callout([Paragraph(_e(n["rotation"]), s["body"])]))
    else:
        out.append(Paragraph("Asnjë rotacion i gjetur.", s["body"]))
    out += [Spacer(0, 10), SubHead("Pronarë të përbashkët", s)]
    if n["shared_owner"]:
        out.append(_callout([Paragraph(_e(x), s["body"]) for x in n["shared_owner"]]))
    else:
        out.append(Paragraph("Asnjë çift ofertuesish me pronar të përbashkët.", s["body"]))
    out += [Spacer(0, 10), SubHead("Përqendrimi i blerësit", s)]
    cells = [
        [Paragraph(_e(k), s["cellm"]) for k, _ in n["concentration"]],
        [
            Paragraph(_e(v), ParagraphStyle("big", fontName="Sans-ExtraBold", fontSize=14))
            for _, v in n["concentration"]
        ],
    ]
    t = Table(cells, colWidths=[FRAME_W / 4] * 4)
    t.setStyle(
        _style(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 1),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    out += [
        t,
        Spacer(0, 6),
        Paragraph(
            "HHI: sa i përqendruar është shpenzimi i institucionit te pak furnitorë (0 i "
            "shpërndarë, 1 një furnitor i vetëm). Furnitorë efektivë: 1 / HHI.",
            s["small"],
        ),
    ]
    if content["diagram"]:
        out += [
            Spacer(0, 12),
            KeepTogether(
                [
                    SubHead("Kompanitë e tenderit", s),
                    diagram(content["diagram"]),
                ]
            ),
        ]
    return [KeepTogether([head, *out[:2]]), *out[2:]]


def _analysis_value(a: dict | None, key: str) -> str:
    if a is None:
        return "pa analizë"
    if key == "item":
        return a["item"] or "—"
    if key == "quantity":
        if a["quantity"] is None:
            return "nuk u gjet"
        return (
            f"{num(a['quantity'], 0 if float(a['quantity']).is_integer() else 2)} {a['unit'] or ''}"
        )
    if key == "unit_price":
        return "—" if a["unit_price"] is None else f"{num(a['unit_price'], 0)} lekë"
    if key == "tailored":
        k = len(a["tailored"])
        return "asnjë" if k == 0 else f"{k}"
    return "—"


def _documents(content: dict, s) -> list:
    d = content["documents"]
    head = SectionHead(
        5,
        "Dokumenti",
        "Çfarë kërkon dokumenti i kritereve: sasia, çmimi për njësi dhe kërkesat e "
        "përshtatura, lexuar nga rregullat dhe nga modeli gjuhësor.",
        s,
    )
    if not d["available"]:
        return [
            head,
            Paragraph(
                "Ky tender nuk ka dokument kriteresh. Dokumente sintetike ka vetëm për 300 "
                "tenderë furnizimi.",
                ParagraphStyle("na", parent=s["read"], textColor=MUTED),
            ),
        ]
    out: list = []
    if d["tailored"]:
        for r in d["tailored"]:
            meta = "Kërkesë që duket e shkruar për një markë"
            if r.get("brand"):
                meta += f" ({r['brand']})"
            meta += " · gjetur nga " + " dhe ".join(r["found_by"])
            if r.get("reason"):
                meta += f" · {r['reason']}"
            out += [
                _callout(
                    [
                        Paragraph(f"«{_e(r['text'])}»", s["quote"]),
                        Spacer(0, 3),
                        Paragraph(_e(meta), s["small"]),
                    ]
                ),
                Spacer(0, 6),
            ]
    else:
        out.append(Paragraph("Asnjë kërkesë e shkruar për një markë të vetme.", s["body"]))
        out.append(Spacer(0, 6))

    llm, rules = d["llm"], d["rules"]
    llm_title = "Modeli gjuhësor (LLM)" + (
        f" · {llm['llm_model']}" if llm and llm["llm_model"] else ""
    )
    rows = [
        [
            Paragraph("", s["cellm"]),
            Paragraph(_e(llm_title), s["cellb"]),
            Paragraph("Rregullat", s["cellb"]),
        ]
    ]
    for label, key in (
        ("Artikulli", "item"),
        ("Sasia", "quantity"),
        ("Çmimi për njësi", "unit_price"),
        ("Kërkesa të përshtatura", "tailored"),
    ):
        rows.append(
            [
                Paragraph(label, s["cellm"]),
                Paragraph(_e(_analysis_value(llm, key)), s["cell"]),
                Paragraph(_e(_analysis_value(rules, key)), s["cell"]),
            ]
        )
    quotes = []
    for a in (llm, rules):
        q = (a or {}).get("quantity_evidence")
        quotes.append(
            Paragraph(f"«{_e(q)}»", ParagraphStyle("qe", parent=s["cellm"], fontName="Serif"))
            if q
            else Paragraph("—", s["cellm"])
        )
    rows.append([Paragraph("Burimi i sasisë", s["cellm"]), *quotes])
    w0 = 100
    t = Table(rows, colWidths=[w0, (FRAME_W - w0) / 2, (FRAME_W - w0) / 2])
    t.setStyle(
        _style(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, 0), 1.2, INK),
                ("LINEBELOW", (0, 1), (-1, -1), 0.5, BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("LEFTPADDING", (1, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ]
        )
    )
    out += [Spacer(0, 4), t, Spacer(0, 4)]
    notes = ["Çmimi për njësi = oferta fituese / sasia."]
    if llm and rules and llm["quantity"] is not None and rules["quantity"] is not None:
        if abs(llm["quantity"] - rules["quantity"]) > 1e-9:
            notes.append("Dy metodat nuk pajtohen për sasinë: lexoni burimin e secilës.")
        else:
            notes.append("Dy metodat gjetën të njëjtën sasi.")
    for a in (llm, rules):
        if a and a.get("fallback_reason"):
            notes.append(f"U përdorën rregullat: {a['fallback_reason']}.")
    notes.append(f"Dokumenti {d['key']} është sintetik; markat dhe modelet janë të trilluara.")
    out.append(Paragraph(_e(" ".join(notes)), s["small"]))
    return [KeepTogether([head, out[0]]), *out[1:]]


def _explain(content: dict, s) -> list:
    x = content["explanation"]
    head = SectionHead(
        6,
        "Ma shpjego",
        "Shpjegimi i tenderit në shqip të thjeshtë.",
        s,
    )
    paras = [Paragraph(_e(p), s["read"]) for p in x["paragraphs"]]
    paras.append(
        Paragraph(f"<b>{_e(content['disclaimer'])}</b>", ParagraphStyle("dc", parent=s["read"]))
    )
    return [
        KeepTogether([head, paras[0]]),
        *paras[1:],
        Paragraph(_e(x["note"]), s["small"]),
    ]


def _facts(content: dict, s) -> list:
    head = SectionHead(7, "Faktet", "Të dhënat e tenderit, siç janë në bazën e të dhënave.", s)
    facts = content["facts"]
    half = (len(facts) + 1) // 2
    left, right = facts[:half], facts[half:] + [("", "")] * (2 * half - len(facts))
    gap = 18
    lw, vw = 88, (FRAME_W - gap) / 2 - 88
    rows = [
        [
            Paragraph(_e(k1), s["cellm"]),
            Paragraph(_e(v1), s["cellb"]),
            "",
            Paragraph(_e(k2), s["cellm"]),
            Paragraph(_e(v2), s["cellb"]),
        ]
        for (k1, v1), (k2, v2) in zip(left, right, strict=True)
    ]
    t = Table(rows, colWidths=[lw, vw, gap, lw, vw])
    t.setStyle(
        _style(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (1, -1), 0.5, BORDER),
                ("LINEBELOW", (3, 0), (4, -1), 0.5, BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ]
        )
    )
    out: list = [KeepTogether([head, t])]
    sub = content["subsector"]
    if sub["classifier"]:
        text = (
            f"Nënsektori sipas rregullave (përdoret nga modeli): {sub['rules'] or '—'}. "
            f"Sipas klasifikuesit TF-IDF: {sub['classifier']} ({pct(sub['confidence'])} siguri)."
        )
        if sub["agree"] is False:
            text += (
                " Klasifikuesi nuk pajtohet; modeli përdor rregullat, që në testin me shabllone "
                "të paparë ishin më të saktë (67% kundrejt 51%)."
            )
        out += [Spacer(0, 5), Paragraph(_e(text), s["small"])]
    bids = content["bids"]
    if bids:
        rows = [
            [
                Paragraph("Nr.", s["cellm"]),
                Paragraph("Kompania", s["cellm"]),
                Paragraph("NIPT", s["cellm"]),
                Paragraph("Oferta", ParagraphStyle("r", parent=s["cellm"], alignment=TA_RIGHT)),
                Paragraph("", s["cellm"]),
            ]
        ]
        for b in bids:
            style = s["cellb"] if b["note"] == "fitues" else s["cell"]
            rows.append(
                [
                    Paragraph(_e(b["rank"]), s["cellm"]),
                    Paragraph(_e(b["name"]), style),
                    Paragraph(_e(b["nipt"]), s["cell"]),
                    Paragraph(
                        _e(b["value"]), ParagraphStyle("rv", parent=style, alignment=TA_RIGHT)
                    ),
                    Paragraph(_e(b["note"]), s["cellm"]),
                ]
            )
        widths = [28, FRAME_W - 28 - 90 - 110 - 70, 90, 110, 70]
        bt = Table(rows, colWidths=widths, repeatRows=1)
        bt.setStyle(
            _style(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, 0), 1.2, INK),
                    ("LINEBELOW", (0, 1), (-1, -1), 0.5, BORDER),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("LEFTPADDING", (4, 0), (4, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ]
            )
        )
        out += [Spacer(0, 14), KeepTogether([SubHead(f"Ofertat ({len(bids)})", s), bt])]
    if content["appeals"]:
        out += [Spacer(0, 14), SubHead(f"Ankesat në KPP ({len(content['appeals'])})", s)]
        out += [Paragraph(_e(a), s["body"]) for a in content["appeals"]]
    return out


def _method(content: dict, s) -> list:
    v = content["versions"]
    head = SectionHead(8, "Metodologjia", "Si u llogarit çdo gjë në këtë dosje, shkurt.", s)
    paras = [
        (
            "Të dhënat",
            "Të gjitha të dhënat janë sintetike, nga një gjenerator i kalibruar sipas "
            "statistikave të përgjithshme të prokurimeve reale të shëndetësisë në Shqipëri "
            "2013–2025 (Veljanov & Fazekas 2026, Mendeley Data, CC BY-NC-SA 4.0). Asnjë "
            "institucion, kompani apo tender nuk është real.",
        ),
        (
            "Rezultati",
            "Modeli i rrezikut v3 bashkon 11 tregues rreziku të grupuar në familje mekanizmash: "
            "brenda një familjeje si prova të pavarura (noisy-OR), dhe kur dy familje të "
            "pavarura tregojnë të njëjtin tender, prova e dytë vlen dyfish. Një model anomalish "
            "(Isolation Forest) ka peshë 10%. Rezultati 0–100 është gjysma renditja mes të "
            "gjithë tenderëve dhe gjysma renditja brenda nënsektorit. Nivelet: i lartë ≥ 90 "
            "(10% më të rrezikshmit), i mesëm 70–89,9, i ulët < 70. Nivelet janë relative: "
            "rreth 10% e tenderëve janë «i lartë» nga ndërtimi."
            if content.get("model") == "v3"
            else "Modeli i rrezikut v2 bashkon 11 tregues rreziku si prova të pavarura "
            "(noisy-OR) dhe një model anomalish (Isolation Forest) me peshë 10%. Rezultati "
            "0–100 është renditja e tenderit brenda nënsektorit të tij. Nivelet: i lartë ≥ 90 "
            "(10% më të rrezikshmit), i mesëm 70–89,9, i ulët < 70. Nivelet janë relative: "
            "rreth 10% e çdo nënsektori është «i lartë» nga ndërtimi.",
        ),
        (
            "Arsyet dhe provat",
            "Arsyet tregojnë sa i shton rezultatit secili tregues dhe, për modelin e anomalive, "
            "vlerat SHAP. Çdo tregues i ndezur ka fjalinë e provës, të ndërtuar nga vlerat e "
            "ruajtura (vlera e vëzhguar, pragu).",
        ),
        (
            "Rrjeti",
            "Graf institucion–kompani në NetworkX: komunitete (Louvain), përqendrimi i "
            "furnitorëve (HHI), testi i rotacionit dhe kompani me pronar të përbashkët. "
            + (
                "Rotacioni (graf 1.3): një grup i vogël kompanish që fitojnë me radhë te i "
                "njëjti blerës më rregullisht se rastësia. Është i rreptë: në testin e verbër "
                "gjeti 6 nga 26 rastet e mbjella, pa asnjë alarm të rremë."
                if content.get("model") == "v3"
                else "Rotacioni (kompani që fitojnë me radhë te i njëjti blerës dhe nuk "
                "konkurrojnë vërtet) ka një dobësi të njohur: në testin e verbër nuk gjeti "
                "rastet e mbjella."
            ),
        ),
        (
            "Dokumenti",
            "Sasia, njësia dhe kërkesat e përshtatura nxirren nga dokumenti i kritereve nga "
            "një model gjuhësor (përgjigje JSON, çdo vlerë me fjalinë burim) dhe nga rregulla "
            "regex. Të dyja tregohen krah për krah.",
        ),
        (
            "Ma shpjego",
            "Shpjegimi ndërtohet vetëm nga faktet e tenderit. Teksti i modelit gjuhësor "
            "përdoret vetëm nëse kalon kontrollin e kodit (asnjë numër apo emër që nuk është te "
            "faktet); përndryshe përdoret shablloni. Kjo dosje nuk thërret modelin gjuhësor.",
        ),
        (
            "Versionet",
            f"Modeli i rrezikut {v['risk'] or '—'}; rrjeti {v['graph'] or '—'}"
            + (f"; dokumenti {v['documents']}" if v["documents"] else "")
            + (f"; klasifikuesi {v['classifier']}" if v["classifier"] else "")
            + f". Gjeneruar më {day(content['generated_at'])}.",
        ),
    ]
    out = [
        Paragraph(f"<b>{_e(k)}.</b> {_e(t)}", ParagraphStyle("m", parent=s["body"], spaceAfter=6))
        for k, t in paras
    ]
    out.append(Spacer(0, 6))
    out.append(
        _callout(
            [Paragraph(f"<b>{_e(content['disclaimer'])}</b>", s["body"])], color=INK, bg=SURFACE_2
        )
    )
    return [KeepTogether([head, out[0]]), *out[1:]]


def render(content: dict) -> bytes:
    """The dossier PDF (A4) for the content from content.build."""
    register_fonts()
    s = _styles()
    story: list = _cover(content, s)
    story += [NextPageTemplate("body"), PageBreak()]
    for part in (_verdict, _reasons, _evidence, _network, _documents, _explain, _facts, _method):
        story += part(content, s)
        story += [Spacer(0, 22), CondPageBreak(90)]  # a new spacer each time
    buf = io.BytesIO()
    doc = _Doc(buf, content)

    class Canvas(_NumberedCanvas):
        footer = content["footer"]

    doc.multiBuild(story, canvasmaker=Canvas)
    return buf.getvalue()
