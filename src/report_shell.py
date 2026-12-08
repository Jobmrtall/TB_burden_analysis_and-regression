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
TEXT, MUTED, GRID = "#1d232b", "#4a5360", "#ebe6dc"
SEQ = [[0, "#eef5fe"], [0.2, "#b6d5f8"], [0.4, "#6aabf1"], [0.6, "#2370cd"], [0.8, "#1757ac"], [1, "#0e3d7e"]]
DIV = [[0, "#ec4647"], [0.5, "#efefef"], [1, "#257de0"]]  # red - grey - blue

pio.templates["report"] = go.layout.Template(layout=dict(
    font=dict(family="system-ui, -apple-system, Segoe UI, Roboto, sans-serif", size=12, color=TEXT),
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    colorway=PALETTE, margin=dict(l=60, r=20, t=40, b=50),
    title=dict(font=dict(size=14), x=0, xanchor="left"),
    xaxis=dict(gridcolor=GRID, zeroline=False, linecolor="#cfc8bb", ticks="outside", tickcolor="#cfc8bb"),
    yaxis=dict(gridcolor=GRID, zeroline=False, linecolor="#cfc8bb"),
    legend=dict(bgcolor="rgba(0,0,0,0)"),
    hoverlabel=dict(bgcolor="#fffdf9", bordercolor="#ddd8cf", font=dict(color=TEXT)),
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

    def findings(self, items: list[str], title: str = "Takeaways") -> "Section":
        lis = "".join(f"<li>{_inline(i)}</li>" for i in items)
        self.blocks.append(("html", f'<aside class="takeaways"><div class="tk-head">{html.escape(title)}</div><ol>{lis}</ol></aside>'))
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
        major = minor = 0
        for s in self.sections:
            sid = slug(s.title)
            if s.level == 2:
                major += 1; minor = 0
                num = f"{major:02d}"
            else:
                minor += 1
                num = f"{major}.{minor}"
            toc.append(f'<li class="lvl{s.level}"><a href="#{sid}"><span class="tn">{num}</span>{html.escape(s.title)}</a></li>')
            parts = [f'<section id="{sid}" class="lvl{s.level}"><h{s.level}><span class="sn">{num}</span>{html.escape(s.title)}</h{s.level}>']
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
                                 f'<figcaption><span class="fn">Fig. {n}</span>{badge}<span class="ct">{_inline(cap)}</span></figcaption></figure>')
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
  :root {{ --ink:#1d232b; --ink2:#4a5360; --rule:#ddd8cf; --paper:#f7f5f0; --card:#fffdf9; --clay:#b5532a; --clay-soft:#f6e7df; --slate:#2f4858; }}
  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; }}
  body {{ margin:0; background:var(--paper); color:var(--ink); font:15.5px/1.65 "Source Sans 3","Segoe UI",system-ui,-apple-system,Roboto,sans-serif; }}
  h1, h2, .tile-v, .sn {{ font-family: Georgia,"Iowan Old Style","Palatino Linotype",Charter,serif; }}
  .masthead {{ background:var(--card); border-top:6px solid var(--slate); border-bottom:1px solid var(--rule); }}
  .masthead-in {{ max-width:1220px; margin:0 auto; padding:30px 24px 24px; display:grid; grid-template-columns:minmax(0,1fr) auto; gap:20px; align-items:end; }}
  .eyebrow {{ font-size:12px; letter-spacing:.16em; text-transform:uppercase; color:var(--clay); font-weight:700; }}
  .masthead h1 {{ margin:6px 0 8px; font-size:34px; line-height:1.18; font-weight:600; color:var(--ink); max-width:860px; }}
  .masthead .sub {{ margin:0; color:var(--ink2); font-size:16px; }}
  .masthead .meta {{ margin-top:10px; font-size:13px; color:var(--ink2); }}
  .masthead .meta span + span:before {{ content:"|"; margin:0 9px; color:var(--rule); }}
  .actions {{ display:flex; flex-direction:column; gap:8px; }}
  .actions .btn {{ display:block; text-align:center; padding:7px 16px; border:1.5px solid var(--slate); color:var(--slate); border-radius:4px;
                   text-decoration:none; font-size:13px; font-weight:600; background:transparent; }}
  .actions .btn:first-child {{ background:var(--slate); color:#fff; }}
  .actions .btn:hover {{ filter:brightness(1.15); }}
  .layout {{ display:grid; grid-template-columns:minmax(0,1fr) 250px; gap:36px; max-width:1220px; margin:0 auto; padding:28px 24px 60px; }}
  nav.toc {{ order:2; position:sticky; top:18px; align-self:start; max-height:calc(100vh - 36px); overflow:auto; font-size:13px; padding-left:14px; border-left:1px solid var(--rule); }}
  nav.toc .toc-title {{ font-size:11px; letter-spacing:.14em; text-transform:uppercase; color:var(--ink2); font-weight:700; margin-bottom:8px; }}
  nav.toc ul {{ list-style:none; margin:0; padding:0; }}
  nav.toc a {{ display:flex; gap:8px; color:var(--ink2); text-decoration:none; padding:3px 0; line-height:1.35; }}
  nav.toc .tn {{ color:#a29a8d; font-variant-numeric:tabular-nums; min-width:24px; }}
  nav.toc li.lvl3 a {{ padding-left:14px; font-size:12.5px; }}
  nav.toc a:hover {{ color:var(--ink); }}
  nav.toc a.active {{ color:var(--clay); font-weight:700; }} nav.toc a.active .tn {{ color:var(--clay); }}
  main {{ order:1; min-width:0; }}
  main section {{ padding:6px 0 26px; margin-bottom:22px; border-bottom:1px solid var(--rule); scroll-margin-top:14px; }}
  main section.lvl3 {{ border-bottom:1px dashed var(--rule); padding-left:0; }}
  main h2 {{ font-size:27px; font-weight:600; margin:10px 0 12px; display:flex; align-items:baseline; gap:12px; color:var(--ink); }}
  main h2 .sn {{ font-size:18px; color:var(--clay); font-weight:700; }}
  main h3 {{ font-size:18px; margin:6px 0 8px; color:var(--slate); display:flex; gap:10px; align-items:baseline; }}
  main h3 .sn {{ font-size:14px; color:var(--clay); font-family:inherit; }}
  main p {{ margin:8px 0; max-width:78ch; }}
  main ul {{ max-width:78ch; }}
  figure {{ margin:18px 0 10px; background:var(--card); border:1px solid var(--rule); border-radius:6px; padding:10px 12px 8px; }}
  .plot {{ width:100%; }}
  figcaption {{ font-size:13px; color:var(--ink2); margin-top:6px; padding-top:6px; border-top:1px solid #eee9e0; display:flex; gap:8px; align-items:baseline; flex-wrap:wrap; }}
  .fn {{ font-weight:700; color:var(--clay); white-space:nowrap; }}
  .kind {{ font-size:11px; border:1px solid var(--rule); color:var(--slate); border-radius:3px; padding:0 6px; text-transform:lowercase; white-space:nowrap; }}
  .ct {{ flex:1 1 300px; }}
  .takeaways {{ background:var(--card); border:1px solid var(--rule); border-top:3px solid var(--clay); border-radius:4px; padding:12px 18px 8px; margin:16px 0; }}
  .tk-head {{ font-size:11px; letter-spacing:.14em; text-transform:uppercase; color:var(--clay); font-weight:700; }}
  .takeaways ol {{ margin:6px 0; padding-left:22px; }}
  .takeaways li {{ margin:3px 0; }} .takeaways li::marker {{ color:var(--clay); font-weight:700; }}
  .note-box {{ border:1px dashed #b9b2a6; border-radius:4px; padding:8px 14px; margin:12px 0; font-size:14px; color:var(--ink2); background:transparent; }}
  .note-box p {{ margin:4px 0; }} .note-box p:first-child:before {{ content:"Note — "; font-weight:700; color:var(--slate); }}
  .tiles {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(165px,1fr)); gap:0; margin:14px 0; border:1px solid var(--rule); border-radius:6px; background:var(--card); }}
  .tile {{ padding:12px 14px; border-right:1px solid var(--rule); }} .tile:last-child {{ border-right:0; }}
  .tile-l {{ font-size:11px; letter-spacing:.08em; text-transform:uppercase; color:var(--ink2); }}
  .tile-v {{ font-size:28px; font-weight:600; color:var(--slate); line-height:1.25; margin-top:2px; }} .tile-s {{ font-size:12.5px; color:var(--ink2); }}
  .table-wrap {{ overflow:auto; max-height:520px; margin:14px 0; background:var(--card); border:1px solid var(--rule); border-radius:6px; }}
  table.data {{ border-collapse:collapse; width:100%; font-size:13px; }}
  table.data caption {{ text-align:left; color:var(--ink2); font-size:13px; padding:8px 10px; caption-side:top; }}
  table.data th {{ position:sticky; top:0; background:var(--slate); color:#fff; text-align:left; font-weight:600; padding:7px 9px; }}
  table.sortable th {{ cursor:pointer; }} table.sortable th:after {{ content:" ↕"; opacity:.6; font-size:11px; }}
  table.data td {{ padding:5px 9px; border-bottom:1px solid #efe9df; }}
  table.data tr:nth-child(even) td {{ background:#faf7f1; }}
  table.data td.num {{ text-align:right; font-variant-numeric:tabular-nums; }}
  .tsearch {{ font:inherit; padding:6px 10px; border:1px solid var(--rule); border-radius:4px; margin:10px 10px 0; width:260px; background:#fff; }}
  code {{ background:#efeae1; padding:1px 5px; border-radius:3px; font-size:13px; }}
  a {{ color:var(--clay); }}
  footer {{ max-width:1220px; margin:0 auto; color:var(--ink2); font-size:13px; padding:0 24px 40px; }}
  @media (max-width:960px) {{ .layout, .masthead-in {{ grid-template-columns:1fr; }} nav.toc {{ order:0; position:static; max-height:none; border-left:0; padding-left:0; }}
                              .actions {{ flex-direction:row; flex-wrap:wrap; }} }}
  @media print {{ nav.toc, .actions {{ display:none; }} .layout {{ display:block; }} figure {{ break-inside:avoid; }} }}
</style></head>
<body>
<header class="masthead"><div class="masthead-in">
  <div><div class="eyebrow">Data analysis report</div><h1>{title}</h1><p class="sub">{subtitle}</p>
    <div class="meta"><span>{author}</span><span>{date}</span><span>{nfig} interactive figures</span></div></div>
  <div class="actions">{links}</div>
</div></header>
<div class="layout">
  <main>{body}</main>
  <nav class="toc" aria-label="Contents"><div class="toc-title">In this report</div><ul>{toc}</ul></nav>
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
