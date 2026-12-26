#!/usr/bin/env python3
"""Retro SVG cards that give the GitHub profile README the www.thedubes.com look.

GitHub strips CSS, web fonts and scripts from READMEs but renders SVG images, including
animated ones, so update_projects.py writes these cards every day from projects.json data:

    top      nav line, status bar and the Pac-Man lane (animated; still with reduced motion)
    stats    the STARS / FOLLOWERS / FORKS marquee
    hero     the headline with its blinking cursor
    score    the weekly HI-SCORE board
    ticker   scrolling "now playing" strip of the newest commits (animated)
    h-*      pixel section headings

Each card comes in a dark and a light version (assets/profile/<name>-dark.svg / -light.svg),
which the README swaps with <picture> to follow the viewer's GitHub theme. The fonts are
OFL-licensed subsets of Press Start 2P and VT323 (assets/profile/fonts), embedded as data
URIs because an SVG shown as an image can't load anything from the network.

Colors, fonts and layout mirror index.html; change them there and here together.
"""
import base64
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[2]
FONTS = ROOT / "assets" / "profile" / "fonts"
W = 880

THEMES = {
    "dark": dict(bg="#352879", surface="#2C2166", ink="#E4DFFF", soft="#B3A9F0", faint="#8A80D6",
                 rule="#4D3FA6", accent="#70A4B2", fresh="#B8C76F", idle="#4D3FA6", shadow="#1F1650"),
    "light": dict(bg="#D4CFF7", surface="#EDEBFC", ink="#352879", soft="#4A3C9E", faint="#5B4DA8",
                  rule="#A9A0E0", accent="#4A3C9E", fresh="#3F7030", idle="#BDB6EE", shadow="#A59DE0"),
}

HEADINGS = {
    "leader-board": ("LEADER BOARD", "Newest commit in each pinned project."),
    "most-active": ("Pinned", "My main projects, always up top."),
    "co-op": ("Co-op mode", "Other people's projects I build on."),
    "high-score": ("High score", "1 point per commit, Mon-Sun."),
    "more-projects": ("More projects", "Bars: commits per week, last 12 weeks."),
    "everything-else": ("Everything else", "Older experiments and starting points."),
}


def _font_css():
    out = []
    for family, file in (("P2P", "PressStart2P.woff"), ("VT", "VT323.woff")):
        data = base64.b64encode((FONTS / file).read_bytes()).decode()
        out.append(f"@font-face{{font-family:{family};src:url(data:font/woff;base64,{data}) format('woff')}}")
    return "".join(out)


def pad6(n):
    return f"{max(0, int(n)):06d}"


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def svg(height, t, body, extra_css=""):
    css = (
        _font_css()
        + ".p{font-family:P2P,monospace}.v{font-family:VT,monospace}"
        + extra_css
        + "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" viewBox="0 0 {W} {height}">'
        f"<style>{css}</style>"
        f'<rect width="{W}" height="{height}" fill="{t["bg"]}"/>'
        f"{body}</svg>\n"
    )


def text(x, y, s, size, fill, cls="v", anchor="start", extra=""):
    return (f'<text x="{x}" y="{y}" class="{cls}" font-size="{size}" fill="{fill}"'
            f'{f" text-anchor={chr(34)}{anchor}{chr(34)}" if anchor != "start" else ""}{extra}>{escape(str(s))}</text>')


def panel(x, y, w, h, t, shadow=8):
    return (f'<rect x="{x + shadow}" y="{y + shadow}" width="{w}" height="{h}" fill="{t["shadow"]}"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{t["surface"]}"/>')


def bars(values, x, y_base, width, gap, unit, max_blocks, t, fresh_from=None, today=None, block=5):
    """Character-cell meter like the site: each bar is a stack of blocks with 2px gaps."""
    n = len(values)
    peak = max(1, *values) if values else 1
    bw = (width - gap * (n - 1)) / n
    out = []
    for i, v in enumerate(values):
        blocks = 1 if v == 0 else max(2, round(v / peak * max_blocks))
        color = t["idle"] if v == 0 else (t["fresh"] if (today == i or (fresh_from is not None and i >= fresh_from)) else t["accent"])
        bx = x + i * (bw + gap)
        for j in range(blocks):
            out.append(f'<rect x="{bx:.1f}" y="{y_base - (j + 1) * unit + (unit - block)}" width="{bw:.1f}" height="{block}" fill="{color}"/>')
    return "".join(out)


# ---------- Cards ----------

def card_top(data, t, version=None):
    """Nav line, status bar and the Pac-Man lane."""
    gen = datetime.fromisoformat(data["generated_at"])
    when = f"{gen:%b} {gen.day}, {gen.year}"
    body = [
        text(16, 30, "todddube", 24, t["ink"]),
        text(16 + 9 * 9.6, 30, "/ projects", 24, t["faint"]),
        text(W - 16, 30, "PUBLIC REPOS ONLY", 10, t["faint"], "p", "end"),
        text(16, 62, f"Data updated {when}", 20, t["faint"]),
        text(16 + 26 * 8, 62, f"Source: {data['owner']}/{data['owner']}", 20, t["soft"]),
    ]
    if version:
        body.append(text(W - 16, 62, f"SITE v{version}", 11, t["fresh"], "p", "end"))
    lane_y, lane_h = 84, 56
    cy = lane_y + lane_h / 2
    body.append(f'<line x1="0" y1="{lane_y}" x2="{W}" y2="{lane_y}" stroke="{t["rule"]}" stroke-dasharray="4 4"/>')
    body.append(f'<line x1="0" y1="{lane_y + lane_h}" x2="{W}" y2="{lane_y + lane_h}" stroke="{t["rule"]}" stroke-dasharray="4 4"/>')
    body += [f'<rect x="{x - 2}" y="{cy - 2}" width="4" height="4" fill="{t["soft"]}"/>' for x in range(40, W, 22)]
    r = 16
    ghosts = "".join(
        f'<g transform="translate({(i + 1) * r * 2.6:.0f} {cy})">'
        f'<path d="M{-r} {r}V0A{r} {r} 0 0 1 {r} 0V{r}l-4-5l-4 5l-4-5l-4 5l-4-5l-4 5l-4-5z" fill="#2121DE"/>'
        f'<rect x="{-r * .6:.1f}" y="{-r * .4:.1f}" width="{r * .45:.1f}" height="{r * .5:.1f}" fill="#fff"/>'
        f'<rect x="{r * .15:.1f}" y="{-r * .4:.1f}" width="{r * .45:.1f}" height="{r * .5:.1f}" fill="#fff"/></g>'
        for i in range(3)
    )
    # The cover trails Pac-Man and hides the dots he has eaten; the scared ghosts flee ahead
    body.append(
        f'<g class="run">'
        f'<rect x="-{W + 200}" y="{lane_y + 2}" width="{W + 200}" height="{lane_h - 4}" fill="{t["bg"]}"/>'
        f"{ghosts}"
        f'<circle cx="0" cy="{cy}" r="{r}" fill="#FFE000"/>'
        f'<path class="chomp" d="M0 {cy}L{r + 1} {cy - r * .75:.1f}V{cy + r * .75:.1f}Z" fill="{t["bg"]}"/>'
        f"</g>"
    )
    css = (
        "@keyframes run{0%{transform:translateX(-160px)}55%{transform:translateX(1100px)}55.1%,100%{transform:translateX(-160px)}}"
        ".run{animation:run 11s linear infinite;transform:translateX(-160px)}"
        "@keyframes chomp{50%{opacity:0}}.chomp{animation:chomp .28s steps(1) infinite}"
        "@media (prefers-reduced-motion:reduce){.run{transform:translateX(420px)}}"
    )
    return svg(lane_y + lane_h + 4, t, "".join(body), css)


def card_stats(m, t):
    cells = [("STARS", m["stars"], m.get("stars_30d")), ("FOLLOWERS", m["followers"], m.get("followers_30d")),
             ("FORKS", m["forks"], None)]
    if m.get("views_14d") is not None:
        cells.append(("VIEWS / 14D", m["views_14d"], None))
    cells.append(("NEW PLAYER?", None, None))
    pw, ph = W - 24, 96
    body = [panel(0, 8, pw, ph, t)]
    cw = pw / len(cells)
    for i, (label, n, delta) in enumerate(cells):
        x = i * cw
        if i:
            body.append(f'<rect x="{x:.1f}" y="8" width="1" height="{ph}" fill="{t["rule"]}"/>')
        body.append(text(x + 18, 38, label, 10, t["faint"], "p"))
        if n is None:
            body.append(f'<rect x="{x + 18:.1f}" y="54" width="{cw - 36:.1f}" height="34" fill="{t["accent"]}"/>')
            body.append(text(x + cw / 2, 77, "Follow on GitHub" if cw > 175 else "Follow", 20, t["bg"], anchor="middle"))
            continue
        body.append(text(x + 18, 80, pad6(n), 20, t["ink"], "p"))
        if delta is not None:
            sign = "±0" if delta == 0 else f"{'+' if delta > 0 else ''}{delta}"
            body.append(text(x + 18, 98, f"{sign} / 30d", 18, t["fresh"] if delta else t["faint"]))
    note = "Star anything you find useful."
    if m.get("most_starred"):
        ms = m["most_starred"]
        note = f"Most starred: {ms['title']} ({plural(ms['stars'], 'star')}). " + note
    body.append(text(0, ph + 44, note, 20, t["faint"]))
    return svg(ph + 54, t, "".join(body))


def _stars(t, n=26, w=W, h=110, seed=7):
    """Twinkling pixel stars: a fixed pseudo-random sprinkle, three twinkle phases."""
    out, x = [], seed
    for i in range(n):
        x = (x * 1103515245 + 12345) % 2147483648
        sx = x % w
        x = (x * 1103515245 + 12345) % 2147483648
        sy = x % h
        size = 2 if i % 3 else 4
        out.append(f'<rect class="tw{i % 3}" x="{sx}" y="{sy}" width="{size}" height="{size}" fill="{t["accent"] if i % 4 == 0 else t["faint"]}"/>')
    return "".join(out)


def _boing(t, cx, base, r=22):
    """The Amiga Boing ball: checkered red and white, rolling while it bounces, with a shadow."""
    band = r / 2
    stripes = "".join(
        f'<rect x="{-r * 2 + i * band * 2:.1f}" y="{-r}" width="{band:.1f}" height="{r * 2}" fill="#E8F0FF"/>'
        for i in range(0, 6)
    )
    return (
        f'<defs><clipPath id="ball"><circle r="{r}"/></clipPath></defs>'
        f'<g class="travel" transform="translate({cx} 0)">'
        f'<ellipse class="shade" cx="0" cy="{base + 4}" rx="{r}" ry="4" fill="{t["shadow"]}"/>'
        f'<g class="bounce"><g transform="translate(0 {base - r})"><g clip-path="url(#ball)">'
        f'<circle r="{r}" fill="#E0212B"/><g class="roll">{stripes}</g></g></g></g></g>'
    )


def card_hero(t):
    css = (
        "@keyframes blink{50%{opacity:0}}.blink{animation:blink 1.1s steps(1) infinite}"
        "@keyframes tw{0%,100%{opacity:1}50%{opacity:.15}}"
        ".tw0{animation:tw 2.4s steps(2) infinite}.tw1{animation:tw 3.1s steps(2) .8s infinite}.tw2{animation:tw 1.7s steps(2) .3s infinite}"
        "@keyframes bounce{0%,100%{transform:translateY(0);animation-timing-function:cubic-bezier(.3,0,.8,.5)}"
        "50%{transform:translateY(-52px);animation-timing-function:cubic-bezier(.2,.5,.7,1)}}"
        ".bounce{animation:bounce 1s infinite}"
        "@keyframes roll{to{transform:translateX(22px)}}.roll{animation:roll .9s linear infinite}"
        "@keyframes travel{0%,100%{transform:translateX(560px)}50%{transform:translateX(820px)}}"
        ".travel{animation:travel 6s ease-in-out infinite}"
        "@keyframes shade{0%,100%{transform:scaleX(1);opacity:1}50%{transform:scaleX(.6);opacity:.5}}"
        ".shade{animation:shade 1s infinite;transform-box:fill-box;transform-origin:center}"
    )
    size = 32
    body = [
        _stars(t),
        text(0, 44, "Things I'm building,", size, t["ink"], "p"),
        text(0, 44 + size * 1.35, "in the open.", size, t["ink"], "p"),
        f'<rect class="blink" x="{12 * size + 3}" y="{44 + size * 1.35 - size * .78:.1f}" width="{size * .5:.0f}" height="{size * .78:.1f}" fill="{t["accent"]}"/>',
        _boing(t, 0, 100),
    ]
    return svg(110, t, "".join(body), css)


def _ascii(s, n):
    s = s.encode("ascii", "ignore").decode().strip()
    return s if len(s) <= n else s[: n - 3].rstrip() + "..."


def card_ticker(feed, t):
    """A scrolling "now playing" strip: each project's newest commit, looping."""
    size, adv = 20, 20 * 0.4
    items = [f"{_ascii(c['title'], 24)}: {_ascii(c['message'], 56)}" for c in feed] or ["Nothing committed lately"]
    line = "   //   ".join(items) + "   //   "
    span = len(line) * adv
    reps = int(W // span) + 2
    body = [
        panel(0, 4, W - 8, 32, t, 4),
        f'<clipPath id="tk"><rect x="150" y="4" width="{W - 8 - 150}" height="32"/></clipPath>',
        text(14, 27, "NOW PLAYING", 10, t["fresh"], "p"),
        f'<g clip-path="url(#tk)"><g class="tick">'
        + "".join(text(160 + i * span, 27, line, size, t["soft"], extra=' xml:space="preserve"') for i in range(reps))
        + "</g></g>",
    ]
    css = (f"@keyframes tick{{to{{transform:translateX(-{span:.0f}px)}}}}"
           f".tick{{animation:tick {max(20, len(line) * 0.28):.0f}s linear infinite}}")
    return svg(44, t, "".join(body), css)


def card_score(w, t):
    css = "@keyframes blink{50%{opacity:0}}.blink{animation:blink 1.1s steps(1) infinite}"
    pw = W - 24
    is_hi = bool(w.get("hi_score")) and w["hi_score"]["start"] == w["start"] and w["score"] > 0
    hi = w["hi_score"]["score"] if w.get("hi_score") else 0
    b = [panel(0, 8, pw, 316, t)]
    b.append(f'<text x="24" y="46" class="p" font-size="11" fill="{t["faint"]}"><tspan fill="{t["accent"]}">1UP</tspan> · {escape(w["label"])}</text>')
    b.append(text(24, 92, pad6(w["score"]), 40, t["ink"], "p"))
    if is_hi:
        b.append(text(pw - 24, 46, "NEW HI-SCORE", 11, t["fresh"], "p blink", "end"))
    else:
        b.append(text(pw - 24, 46, f"HI-SCORE · {w['hi_score']['label']}" if w.get("hi_score") else "HI-SCORE", 11, t["faint"], "p", "end"))
    b.append(text(pw - 24, 92, pad6(hi), 40, t["fresh"], "p", "end"))
    # Days of this week
    b.append(bars(w["days"], 24, 196, 280, 8, 7, 8, t, today=w["today_index"]))
    for i, d in enumerate("MTWTFSS"):
        cx = 24 + i * (280 + 8) / 7 + (280 - 48) / 14
        b.append(text(f"{cx:.1f}", 214, d, 10, t["ink"] if i == w["today_index"] else t["faint"], "p", "middle"))
    stats = [("PROJECTS", w["projects"]), ("ACTIVE DAYS", f"{w['active_days']}/7"),
             ("STREAK", plural(w["streak"], "day")), ("WITH CLAUDE", "-" if w.get("claude_pct") is None else f"{w['claude_pct']}%")]
    for i, (label, v) in enumerate(stats):
        x = 340 + i * 128
        b.append(text(x, 150, label, 9, t["faint"], "p"))
        b.append(text(x, 188, v, 34, t["ink"]))
    b.append(bars([x["score"] for x in w["trend"]], 24, 252, pw - 48, 3, 7, 4, t, fresh_from=len(w["trend"]) - 1))
    b.append(text(24, 274, f"Weekly score, last {len(w['trend'])} weeks", 18, t["faint"]))
    lw = w["last_week"]
    last = (f"Last week ({lw['label']}): {plural(lw['score'], 'commit')} across {plural(lw['projects'], 'project')}"
            + (f", {lw['claude_pct']}% Claude-assisted" if lw.get("claude_pct") is not None else "")
            + (f". Top project: {lw['top_project']['title']}." if lw.get("top_project") else ".")) if lw["score"] else f"Last week ({lw['label']}): quiet."
    fit = int((pw - 48) / (19 * 0.4))
    b.append(text(24, 306, last if len(last) <= fit else last[: fit - 3].rstrip() + "...", 19, t["soft"]))
    return svg(334, t, "".join(b), css)


def card_heading(title, note, t):
    return svg(44, t, text(0, 32, title, 22, t["ink"], "p") + text(W, 32, note, 19, t["faint"], anchor="end"))


def build_cards(data, version=None):
    """{filename: svg text} for every card in both themes."""
    out = {}
    for name, t in THEMES.items():
        out[f"top-{name}.svg"] = card_top(data, t, version)
        out[f"hero-{name}.svg"] = card_hero(t)
        out[f"ticker-{name}.svg"] = card_ticker(data.get("activity", []), t)
        if data.get("metrics"):
            out[f"stats-{name}.svg"] = card_stats(data["metrics"], t)
        if data.get("week"):
            out[f"score-{name}.svg"] = card_score(data["week"], t)
        for key, (title, note) in HEADINGS.items():
            out[f"h-{key}-{name}.svg"] = card_heading(title, note, t)
    return out


def write_cards(data, out_dir, version=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for fname, content in build_cards(data, version).items():
        (out_dir / fname).write_text(content)


# ---------- README snippets ----------

RAW = "https://raw.githubusercontent.com/{owner}/{owner}/main/assets/profile/{name}-{theme}.svg"


def picture(owner, name, alt, href=None):
    """A <picture> that follows the viewer's GitHub theme, optionally linked."""
    src = {th: RAW.format(owner=owner, name=name, theme=th) for th in ("dark", "light")}
    tag = (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{src["dark"]}">'
           f'<source media="(prefers-color-scheme: light)" srcset="{src["light"]}">'
           f'<img alt="{escape(alt, {chr(34): "&quot;"})}" src="{src["dark"]}" width="100%"></picture>')
    return f'<a href="{href}">{tag}</a>' if href else tag


def stats_alt(m):
    parts = [plural(m["stars"], "star"), plural(m["followers"], "follower"), plural(m["forks"], "fork")]
    if m.get("views_14d") is not None:
        parts.append(f"{m['views_14d']} repo views in 14 days")
    return "GitHub stats: " + ", ".join(parts)


def score_alt(w):
    hi = w["hi_score"]["score"] if w.get("hi_score") else 0
    return (f"High score board: {w['label']} score {w['score']} commits, hi-score {hi}; "
            f"{plural(w['projects'], 'project')}, {w['active_days']} of 7 active days, streak {plural(w['streak'], 'day')}")
