"""Small toolkit for building a long-form, interactive HTML report.

A report is a list of sections. Each section holds prose, Plotly figures,
"key findings" call-outs and tables. `Report.render()` returns a single
self-contained HTML page with a sticky table of contents. Plotly.js is
loaded from a CDN, and every figure is embedded as JSON.

All numbers in the prose are written in by the build script from the
data at build time, so the text cannot drift from the figures.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field

import plotly.graph_objects as go
import plotly.io as pio
import plotly.offline as po

PLOTLY_JS = f"https://cdn.jsdelivr.net/npm/plotly.js-dist-min@{po.get_plotlyjs_version()}/plotly.min.js"

PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT, MUTED, GRID = "#191919", "#666666", "#e9e9e6"
SEQ = [[0, "#eef5fe"], [0.2, "#b6d5f8"], [0.4, "#6aabf1"], [0.6, "#2370cd"], [0.8, "#1757ac"], [1, "#0e3d7e"]]
DIV = [[0, "#ec4647"], [0.5, "#efefef"], [1, "#257de0"]]  # red - grey - blue

pio.templates["report"] = go.layout.Template(layout=dict(
    font=dict(family="system-ui, -apple-system, Segoe UI, Roboto, sans-serif", size=12, color=TEXT),
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    colorway=PALETTE, margin=dict(l=60, r=20, t=40, b=50),
    title=dict(font=dict(size=14), x=0, xanchor="left"),
    xaxis=dict(gridcolor=GRID, zeroline=False, linecolor="#cccccc", ticks="outside", tickcolor="#cccccc"),
    yaxis=dict(gridcolor=GRID, zeroline=False, linecolor="#cccccc"),
    legend=dict(bgcolor="rgba(0,0,0,0)"),
    hoverlabel=dict(bgcolor="white", font=dict(color=TEXT)),
))
pio.templates.default = "report"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


@dataclass
class Section:
    title: str
    level: int = 2
    blocks: list = field(default_factory=list)

    def text(self, md: str) -> "Section":
        """Very small markdown subset: paragraphs, **bold**, *italic*, `code`, and '- ' bullet lists."""
        self.blocks.append(("html", _md(md)))
        return self

    def fig(self, figure: go.Figure, caption: str = "", height: int = 420, chart_type: str = "") -> "Section":
        figure.update_layout(height=height)
        self.blocks.append(("fig", figure, caption, chart_type))
        return self

    def findings(self, items: list[str], title: str = "Key findings") -> "Section":
        lis = "".join(f"<li>{_inline(i)}</li>" for i in items)
        self.blocks.append(("html", f'<div class="findings"><div class="findings-title">{html.escape(title)}</div><ul>{lis}</ul></div>'))
        return self

    def note(self, md: str) -> "Section":
        self.blocks.append(("html", f'<div class="note-box">{_md(md)}</div>'))
        return self

    def table(self, df, caption: str = "", sortable: bool = False, max_rows: int | None = None, fmt: dict | None = None) -> "Section":
        fmt = fmt or {}
        d = df if max_rows is None else df.head(max_rows)
        head = "".join(f"<th>{html.escape(str(c))}</th>" for c in d.columns)
        rows = []
        for _, r in d.iterrows():
            cells = []
            for c in d.columns:
                v = r[c]
                if c in fmt:
                    s = fmt[c](v)
                elif isinstance(v, float):
                    s = f"{v:,.1f}"
                elif isinstance(v, int):
                    s = f"{v:,}"
                else:
                    s = str(v)
                num = isinstance(v, (int, float))
                cells.append(f'<td{" class=num" if num else ""} data-v="{html.escape(str(v))}">{html.escape(s)}</td>')
            rows.append("<tr>" + "".join(cells) + "</tr>")
        cls = "data sortable" if sortable else "data"
        cap = f"<caption>{_inline(caption)}</caption>" if caption else ""
        search = '<input class="tsearch" type="search" placeholder="Filter rows…" aria-label="Filter table rows">' if sortable else ""
        self.blocks.append(("html", f'<div class="table-wrap">{search}<table class="{cls}">{cap}<thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'))
        return self

    def stats(self, tiles: list[tuple[str, str, str]]) -> "Section":
        t = "".join(f'<div class="tile"><div class="tile-l">{html.escape(l)}</div><div class="tile-v">{html.escape(v)}</div>'
                    f'<div class="tile-s">{_inline(s)}</div></div>' for l, v, s in tiles)
        self.blocks.append(("html", f'<div class="tiles">{t}</div>'))
        return self

    def raw(self, h: str) -> "Section":
        self.blocks.append(("html", h))
        return self


def _inline(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    s = re.sub(r"\[(.+?)\]\((.+?)\)", r'<a href="\2">\1</a>', s)
    return s


def _md(md: str) -> str:
    """Paragraphs and '- ' bullet lists; a list may follow a lead-in line in the same paragraph."""
    out = []
    for para in [p.strip() for p in md.strip().split("\n\n") if p.strip()]:
        text, items = [], []
        for line in (l.strip() for l in para.split("\n")):
            if line.startswith("- "):
                items.append(line[2:])
            elif items:
                items[-1] += " " + line  # continuation of a bullet
            else:
                text.append(line)
        if text:
            out.append(f"<p>{_inline(' '.join(text))}</p>")
        if items:
            out.append("<ul>" + "".join(f"<li>{_inline(i)}</li>" for i in items) + "</ul>")
    return "".join(out)


def log_axis(title: str, values=(1, 10, 100, 1000, 10000)) -> dict:
    """A log axis with clean, labelled ticks only at powers of ten."""
    return dict(type="log", title=title, tickvals=list(values), ticktext=[f"{v:,}" for v in values])


@dataclass
class Report:
    title: str
    subtitle: str
    author: str
    date: str
    links: list[tuple[str, str]]
    sections: list[Section] = field(default_factory=list)
    footer: str = ""

    def section(self, title: str, level: int = 2) -> Section:
        s = Section(title, level)
        self.sections.append(s)
        return s

    def render(self) -> str:
        toc, body, figs, n = [], [], [], 0
        for s in self.sections:
            sid = slug(s.title)
            toc.append(f'<li class="lvl{s.level}"><a href="#{sid}">{html.escape(s.title)}</a></li>')
            parts = [f'<section id="{sid}" class="lvl{s.level}"><h{s.level}>{html.escape(s.title)}</h{s.level}>']
            for b in s.blocks:
                if b[0] == "html":
                    parts.append(b[1])
                else:
                    _, f, cap, kind = b
                    n += 1
                    fid = f"fig{n}"
                    figs.append((fid, f.to_json()))
                    badge = f'<span class="kind">{html.escape(kind)}</span>' if kind else ""
                    parts.append(f'<figure><div id="{fid}" class="plot" style="height:{f.layout.height}px"></div>'
                                 f'<figcaption><b>Figure {n}.</b> {badge}{_inline(cap)}</figcaption></figure>')
            parts.append("</section>")
            body.append("".join(parts))
        fig_json = "".join(f'<script type="application/json" id="{fid}-data">{js}</script>' for fid, js in figs)
        links = " ".join(f'<a class="btn" href="{u}">{html.escape(t)}</a>' for t, u in self.links)
        return TEMPLATE.format(
            title=html.escape(self.title), subtitle=html.escape(self.subtitle), author=html.escape(self.author),
            date=html.escape(self.date), links=links, toc="".join(toc), body="".join(body),
            figs=fig_json, ids=json.dumps([f for f, _ in figs]), plotly=PLOTLY_JS, footer=self.footer, nfig=n)


TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<script src="{plotly}"></script>
<style>
  :root {{ --text:#191919; --muted:#666; --border:#e4e4e0; --page:#fbfbf9; --accent:#1757ac; --accent2:#008a17; }}
  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; }}
  body {{ margin:0; background:var(--page); color:var(--text); font:15px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }}
  header.hero {{ background:linear-gradient(120deg,#0e3d7e 0%,#1757ac 45%,#00a888 100%); color:#fff; padding:44px 24px 36px; text-align:center; }}
  header.hero h1 {{ margin:0 auto 8px; max-width:960px; font-size:30px; line-height:1.25; }}
  header.hero p {{ margin:4px 0; opacity:.9; }}
  header.hero .btn {{ display:inline-block; margin:14px 6px 0; padding:7px 14px; border-radius:20px; background:rgba(255,255,255,.16);
                      color:#fff; text-decoration:none; border:1px solid rgba(255,255,255,.35); font-size:14px; }}
  header.hero .btn:hover {{ background:rgba(255,255,255,.28); }}
  .layout {{ display:grid; grid-template-columns:260px minmax(0,1fr); gap:32px; max-width:1240px; margin:0 auto; padding:28px 20px 60px; }}
  nav.toc {{ position:sticky; top:16px; align-self:start; max-height:calc(100vh - 32px); overflow:auto; font-size:13px;
             background:#fff; border:1px solid var(--border); border-radius:10px; padding:12px 10px; }}
  nav.toc .toc-title {{ font-weight:600; margin:0 6px 6px; }}
  nav.toc ul {{ list-style:none; margin:0; padding:0; }}
  nav.toc a {{ display:block; color:var(--muted); text-decoration:none; padding:3px 6px; border-radius:6px; border-left:3px solid transparent; }}
  nav.toc li.lvl3 a {{ padding-left:18px; font-size:12.5px; }}
  nav.toc a:hover {{ color:var(--text); background:#f2f2ef; }}
  nav.toc a.active {{ color:var(--accent); border-left-color:var(--accent); background:#eef5fe; font-weight:600; }}
  main section {{ background:#fff; border:1px solid var(--border); border-radius:12px; padding:22px 26px; margin-bottom:18px; scroll-margin-top:12px; }}
  main section.lvl3 {{ margin-left:0; border-left:4px solid #d7e7fb; }}
  main h2 {{ color:var(--accent); font-size:23px; margin:0 0 10px; }}
  main h3 {{ color:var(--accent2); font-size:18px; margin:0 0 8px; }}
  main p {{ margin:8px 0; }}
  figure {{ margin:16px 0 8px; }}
  .plot {{ width:100%; }}
  figcaption {{ font-size:13px; color:var(--muted); margin-top:4px; }}
  .kind {{ display:inline-block; font-size:11px; background:#eef5fe; color:var(--accent); border-radius:10px; padding:0 8px; margin-right:6px; }}
  .findings {{ background:#f2faf6; border-left:4px solid var(--accent2); border-radius:8px; padding:10px 16px; margin:14px 0; }}
  .findings-title {{ font-weight:650; color:var(--accent2); margin-bottom:2px; }}
  .findings ul {{ margin:4px 0; padding-left:20px; }}
  .note-box {{ background:#fff8ec; border-left:4px solid #f2a600; border-radius:8px; padding:8px 16px; margin:12px 0; font-size:14px; }}
  .tiles {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:10px; margin:12px 0; }}
  .tile {{ border:1px solid var(--border); border-radius:10px; padding:10px 12px; background:#fff; }}
  .tile-l {{ font-size:12px; color:var(--muted); }} .tile-v {{ font-size:24px; font-weight:650; }} .tile-s {{ font-size:12px; color:var(--muted); }}
  .table-wrap {{ overflow:auto; max-height:520px; margin:12px 0; }}
  table.data {{ border-collapse:collapse; width:100%; font-size:13px; }}
  table.data caption {{ text-align:left; color:var(--muted); font-size:13px; padding-bottom:6px; }}
  table.data th {{ position:sticky; top:0; background:#f4f4f1; text-align:left; font-weight:600; padding:6px 8px; border-bottom:1px solid var(--border); }}
  table.sortable th {{ cursor:pointer; }} table.sortable th:after {{ content:" ⇅"; color:#aaa; font-size:11px; }}
  table.data td {{ padding:5px 8px; border-bottom:1px solid #f0f0ec; }}
  table.data td.num {{ text-align:right; font-variant-numeric:tabular-nums; }}
  .tsearch {{ font:inherit; padding:5px 9px; border:1px solid var(--border); border-radius:6px; margin-bottom:6px; width:260px; }}
  code {{ background:#f2f2ef; padding:1px 5px; border-radius:4px; font-size:13px; }}
  a {{ color:var(--accent); }}
  footer {{ text-align:center; color:var(--muted); font-size:13px; padding:10px 20px 40px; }}
  @media (max-width:900px) {{ .layout {{ grid-template-columns:1fr; }} nav.toc {{ position:static; max-height:none; }} }}
  @media print {{ nav.toc, header.hero .btn {{ display:none; }} .layout {{ display:block; }} section {{ break-inside:avoid; }} }}
</style></head>
<body>
<header class="hero"><h1>{title}</h1><p>{subtitle}</p><p>{author} · {date} · {nfig} interactive figures</p><div>{links}</div></header>
<div class="layout">
  <nav class="toc" aria-label="Contents"><div class="toc-title">Contents</div><ul>{toc}</ul></nav>
  <main>{body}</main>
</div>
<footer>{footer}</footer>
{figs}
<script>
const IDS = {ids};
const CFG = {{ displaylogo: false, responsive: true }};
// Render figures lazily as they scroll into view, so the page opens quickly
const io = new IntersectionObserver(es => es.forEach(e => {{
  if (!e.isIntersecting) return; io.unobserve(e.target);
  const spec = JSON.parse(document.getElementById(e.target.id + "-data").textContent);
  const frames = spec.frames;
  Plotly.newPlot(e.target, spec.data, spec.layout, CFG).then(gd => {{ if (frames && frames.length) Plotly.addFrames(gd, frames); }});
}}), {{ rootMargin: "400px" }});
IDS.forEach(id => io.observe(document.getElementById(id)));
// Highlight the current section in the contents
const links = [...document.querySelectorAll("nav.toc a")];
const so = new IntersectionObserver(es => es.forEach(e => {{
  if (e.isIntersecting) {{ links.forEach(a => a.classList.toggle("active", a.getAttribute("href") === "#" + e.target.id)); }}
}}), {{ rootMargin: "-20% 0px -70% 0px" }});
document.querySelectorAll("main section").forEach(s => so.observe(s));
// Sortable, filterable tables
document.querySelectorAll("table.sortable").forEach(t => {{
  t.querySelectorAll("th").forEach((th, k) => th.addEventListener("click", () => {{
    const tb = t.tBodies[0], rows = [...tb.rows], asc = th.dataset.asc !== "1";
    t.querySelectorAll("th").forEach(x => delete x.dataset.asc); th.dataset.asc = asc ? "1" : "0";
    rows.sort((a, b) => {{ const x = a.cells[k].dataset.v, y = b.cells[k].dataset.v, nx = parseFloat(x), ny = parseFloat(y);
      const c = (!isNaN(nx) && !isNaN(ny)) ? nx - ny : x.localeCompare(y); return asc ? c : -c; }});
    rows.forEach(r => tb.appendChild(r));
  }}));
  const s = t.parentElement.querySelector(".tsearch");
  if (s) s.addEventListener("input", () => {{ const q = s.value.toLowerCase();
    [...t.tBodies[0].rows].forEach(r => r.style.display = r.textContent.toLowerCase().includes(q) ? "" : "none"); }});
}});
</script>
</body></html>
"""
