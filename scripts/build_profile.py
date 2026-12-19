#!/usr/bin/env python3
"""Build the graphics of the GitHub profile README into assets/.

    pip install -r scripts/requirements.txt
    GITHUB_TOKEN=... python scripts/build_profile.py

Every graphic is a self-contained SVG in one "hardware terminal" style. Letters are drawn as paths from the
fonts in scripts/fonts/ (each glyph defined once per file and reused), so every browser shows the same text.
Live numbers come from the GitHub API and are cached in scripts/live.json: with no token the build reuses
the cache, so it also works offline. Wide banners have a second layout for narrow screens, chosen by a media
query inside the SVG (it sees the width the image is shown at).
"""

import io
import json
import math
import os
import sys
import urllib.request
from datetime import date, datetime, timezone
from html import escape
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONTS = ROOT / "scripts" / "fonts"
CACHE = ROOT / "scripts" / "live.json"

LOGIN = "VarunMusham"
NAME = "Musham Varun"
TAGLINE = ("I model chips in software,", "and speed up software on chips.")
BUTTONS = ["LINKEDIN", "WEBSITE", "EMAIL", "INSTAGRAM"]  # where they point is set in README.md

BG, BAR, GRID, LINE = "#05070f", "#0a1326", "#13233d", "#1d3a5e"
WHITE, SOFT, DIM, STEEL = "#e8f7ff", "#9fc3d9", "#5f7f9b", "#3b5a78"
CYAN, MAGENTA, AMBER, MINT, BLUE = "#22e8ff", "#ff2bd6", "#ffb547", "#4dffb0", "#6c8cff"
PALETTE = [CYAN, MAGENTA, AMBER, MINT, BLUE, "#b48cff"]

WORDS = ["builder", "tinkerer", "modeller", "accelerator-wrangler"]  # the second word of "engineer / ..." cycles through these
PILLS = [("ENGINEER", CYAN, True), ("FPGA", MAGENTA, False), ("ML ACCELERATORS", AMBER, False),
         ("ENCRYPTED COMPUTING", MINT, False), ("CHIP MODELLING", BLUE, False)]

FACTS = [  # one a day, picked by the date
    "A 6-input LUT stores 64 bits: one answer for every combination of its inputs.",
    "Setup time: data must be stable before the clock edge, not just at it.",
    "Metastability never fully goes away. Synchronizers only make it very rare.",
    "Verilator turns Verilog into C++ and runs it as ordinary compiled code.",
    "Gray code changes one bit per step, which keeps clock-domain crossings safe.",
    "Homomorphic encryption adds and multiplies ciphertexts without ever decrypting them.",
    "Pipelining trades latency for throughput: more stages, faster clock, same work per cycle.",
    "TLM swaps pin wiggling for function calls, so virtual platforms run far faster than RTL.",
    "Amdahl's law: speed up 90% of a program infinitely and the whole gets 10x faster.",
    "A cache miss can cost hundreds of cycles. A hit costs a handful.",
    "Quantizing weights from 32 to 8 bits cuts memory traffic by four.",
    "A DSP slice packs a multiplier and an accumulator, so one MAC fits in a cycle.",
    "Block RAM is dual-ported: read and write in the same cycle, at different addresses.",
    "A particle strike can flip a stored bit. ECC and fault-tolerant design exist for that.",
    "The clock cannot run faster than the slowest register-to-register path.",
    "Latency is time per item, throughput is items per second. They are not the same.",
    "Roofline: a kernel is limited either by compute or by memory bandwidth.",
    "RISC-V is an open instruction set: anyone can build a core without a licence.",
    "A five-stage pipeline overlaps fetch, decode, execute, memory and write-back.",
    "Systolic arrays pass data between neighbours, so each value is fetched once, reused often.",
    "Fixed-point maths is why many edge accelerators skip floating point altogether.",
    "In hardware, an if/else is two circuits and a multiplexer. Both always exist.",
]


# ---------------------------------------------------------------- text drawn as paths, glyphs defined once per file

USED = {}   # glyph id -> path commands, for the file being built
STYLE = []  # css collected while the file is being built


class Face:
    """One weight of a font. Draws text as <use> references to glyph paths."""

    def __init__(self, path, axes, tag):
        static = instancer.instantiateVariableFont(TTFont(FONTS / path), axes)
        data = io.BytesIO()
        static.save(data)
        self.font = TTFont(io.BytesIO(data.getvalue()))
        self.shaper = hb.Font(hb.Face(data.getvalue()))
        self.units = self.font["head"].unitsPerEm
        self.names = self.font.getGlyphOrder()
        self.glyphs = self.font.getGlyphSet()
        self.tag, self.paths = tag, {}

    def shape(self, value):
        buffer = hb.Buffer()
        buffer.add_str(value)
        buffer.guess_segment_properties()
        hb.shape(self.shaper, buffer, {"liga": False, "clig": False, "calt": False})
        return list(zip(buffer.glyph_infos, buffer.glyph_positions))

    def width(self, value, size):
        return sum(position.x_advance for _, position in self.shape(value)) * size / self.units

    def __call__(self, x, y, value, size, fill, anchor="start", attrs=""):
        x -= {"start": 0, "middle": 0.5, "end": 1}[anchor] * self.width(value, size)
        uses, advance = [], 0
        for info, position in self.shape(value):
            key = f"{self.tag}{info.codepoint}"
            if key not in self.paths:
                pen = SVGPathPen(self.glyphs)
                self.glyphs[self.names[info.codepoint]].draw(pen)
                self.paths[key] = pen.getCommands()
            if self.paths[key]:
                USED[key] = self.paths[key]
                lift = f' y="{position.y_offset}"' if position.y_offset else ""
                uses.append(f'<use href="#{key}" x="{advance + position.x_offset}"{lift}/>')
            advance += position.x_advance
        scale = size / self.units
        # A filter must sit outside the flipped, scaled space the glyphs live in, or its region is wrong.
        outer, inner = (attrs, "") if attrs.startswith("filter=") else ("", attrs)
        drawing = (f'<g fill="{fill}" transform="translate({x:.1f} {y:.1f}) scale({scale:.5f} {-scale:.5f})"{" " + inner if inner else ""}>'
                   f'{"".join(uses)}</g>')
        return f"<g {outer}>{drawing}</g>" if outer else drawing


DISPLAY = Face("Archivo.ttf", {"wdth": 118, "wght": 760}, "d")
BOLD = Face("Archivo.ttf", {"wdth": 100, "wght": 650}, "b")
TEXT = Face("Archivo.ttf", {"wdth": 100, "wght": 430}, "t")
MONO = Face("JetBrainsMono.ttf", {"wght": 420}, "m")
MONOB = Face("JetBrainsMono.ttf", {"wght": 760}, "n")


def rect(x, y, w, h, fill, extra=""):
    return f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="{fill}"{" " + extra if extra else ""}/>'


def seq(x, y, parts, size, face=MONO):
    """Consecutive pieces of text in different colours. Returns the drawing and its width."""
    out, cursor = [], x
    for text, colour in parts:
        out.append(face(cursor, y, text, size, colour))
        cursor += face.width(text, size)
    return "".join(out), cursor - x


_ids = iter(range(1, 10**6))


def reveal(x, y, w, h, start, end, cycle, steps):
    """A cover that uncovers what is under it from left to right, in steps, once every cycle."""
    k = next(_ids)
    a, b = start / cycle * 100, end / cycle * 100
    STYLE.append(f".c{k}{{transform-box:fill-box;transform-origin:right;transform:scaleX(0);animation:k{k} {cycle}s steps({max(steps, 1)},end) infinite}}"
                 f"@keyframes k{k}{{0%,{a:.2f}%{{transform:scaleX(1)}}{b:.2f}%,100%{{transform:scaleX(0)}}}}")
    return rect(x - 1, y, w + 2, h, "url(#bg)", f'class="c{k}"')


def appear(start, end, cycle, low=0.12):
    """A class that fades an element in between start and end seconds of each cycle."""
    k = next(_ids)
    a, b = start / cycle * 100, end / cycle * 100
    STYLE.append(f".a{k}{{animation:f{k} {cycle}s linear infinite}}@keyframes f{k}{{0%,{a:.2f}%{{opacity:{low}}}{b:.2f}%,100%{{opacity:1}}}}")
    return f"a{k}"


def typed(x, y, parts, size, start, dur, cycle):
    drawing, width = seq(x, y, parts, size)
    chars = sum(len(text) for text, _ in parts)
    return drawing + reveal(x, y - size * 0.95, width, size * 1.35, start, start + dur, cycle, chars)


def odometer(x, base, text, size, colour, cycle):
    """Digits that roll up to their value, then hold."""
    cell, row = size * 0.6, size * 1.25
    out = []
    for position, char in enumerate(text):
        left = x + position * cell
        if not char.isdigit():
            out.append(MONOB(left, base, char, size, colour))
            continue
        digit = int(char)
        k = f"od{digit}_{int(size)}_{cycle}"
        if f"@keyframes {k}" not in "".join(STYLE):
            STYLE.append(f".{k}{{animation:{k} {cycle}s cubic-bezier(.2,.7,.2,1) infinite}}"
                         f"@keyframes {k}{{0%,3%{{transform:translateY(0)}}16%,100%{{transform:translateY({-digit * row:g}px)}}}}")
        strip = "".join(MONOB(0, size * 0.82 + n * row, str(n), size, colour) for n in range(10))
        out.append(f'<svg x="{left:.1f}" y="{base - size * 0.82:.1f}" width="{cell:.1f}" height="{row:g}" overflow="hidden">'
                   f'<g class="{k}" style="transform:translateY({-digit * row:g}px)">{strip}</g></svg>')
    return "".join(out)


# ---------------------------------------------------------------- shared look: window, scanlines, glow

def chrome(width, height, title, accent=CYAN):
    """A terminal window: dotted background, title bar, traffic-light dots."""
    return (rect(0, 0, width, height, "url(#bg)") + rect(0, 0, width, 28, BAR) + rect(0, 28, width, 1.5, accent, 'fill-opacity=".55"')
            + "".join(f'<circle cx="{18 + i * 16}" cy="14" r="4.2" fill="{c}"/>' for i, c in enumerate((MAGENTA, AMBER, CYAN)))
            + MONO(74, 18.5, title, 12, DIM))


def svg(width, height, label, body, style="", narrow_below=None):
    css = "".join(STYLE) + style
    STYLE.clear()
    if narrow_below:
        css += f".narrow{{display:none}}@media (max-width:{narrow_below}px){{.wide{{display:none}}.narrow{{display:inline}}}}"
    css += ".blink{animation:blink 1.1s steps(1) infinite}@keyframes blink{50%{opacity:0}}"
    css += "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
    glyphs = "".join(f'<path id="{key}" d="{path}"/>' for key, path in USED.items())
    USED.clear()
    full = f'x="0" y="0" width="{width}" height="{height}" filterUnits="userSpaceOnUse"'
    defs = (f'<pattern id="bg" width="22" height="22" patternUnits="userSpaceOnUse"><rect width="22" height="22" fill="{BG}"/>'
            f'<circle cx="2" cy="2" r=".9" fill="{GRID}"/></pattern>'
            '<pattern id="scan" width="4" height="3" patternUnits="userSpaceOnUse"><rect width="4" height="1" fill="#000" fill-opacity=".32"/></pattern>'
            '<radialGradient id="vig" cx="50%" cy="50%" r="78%"><stop offset=".62" stop-color="#000" stop-opacity="0"/>'
            '<stop offset="1" stop-color="#000" stop-opacity=".6"/></radialGradient>'
            f'<filter id="glow" {full}><feGaussianBlur stdDeviation="2.6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
            f'<filter id="halo" {full}><feGaussianBlur stdDeviation="6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
            f'<clipPath id="frame"><rect width="{width}" height="{height}" rx="12"/></clipPath>{glyphs}')
    overlay = rect(0, 0, width, height, "url(#scan)") + rect(0, 0, width, height, "url(#vig)")
    border = f'<rect x=".75" y=".75" width="{width - 1.5:g}" height="{height - 1.5:g}" rx="11.5" fill="none" stroke="{LINE}" stroke-width="1.5"/>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
            f'role="img" aria-label="{escape(label)}"><title>{escape(label)}</title><style>{css}</style><defs>{defs}</defs>'
            f'<g clip-path="url(#frame)">{body}{overlay}</g>{border}</svg>\n')


# ---------------------------------------------------------------- live data from GitHub, cached in scripts/live.json

QUERY = """query($login:String!){user(login:$login){createdAt followers{totalCount}
repositories(privacy:PUBLIC,ownerAffiliations:OWNER,isFork:false,first:100,orderBy:{field:PUSHED_AT,direction:DESC}){
totalCount nodes{name stargazerCount languages(first:8,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}
defaultBranchRef{target{... on Commit{messageHeadline committedDate}}}}}
contributionsCollection{totalPullRequestContributions contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}"""


def fetch(token):
    request = urllib.request.Request(
        "https://api.github.com/graphql", data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "User-Agent": "profile-readme-builder"})
    with urllib.request.urlopen(request, timeout=30) as response:
        reply = json.load(response)
    if reply.get("errors"):
        raise RuntimeError(reply["errors"])
    user = reply["data"]["user"]
    calendar = user["contributionsCollection"]["contributionCalendar"]
    repos = user["repositories"]["nodes"]
    languages = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            languages[edge["node"]["name"]] = languages.get(edge["node"]["name"], 0) + edge["size"]
    feed = sorted(({"repo": r["name"], "date": r["defaultBranchRef"]["target"]["committedDate"][:10],
                    "msg": r["defaultBranchRef"]["target"]["messageHeadline"]}
                   for r in repos if r["defaultBranchRef"] and r["name"] != LOGIN),
                  key=lambda item: item["date"], reverse=True)[:6]
    return {
        "created": user["createdAt"][:10], "followers": user["followers"]["totalCount"],
        "repos": user["repositories"]["totalCount"], "stars": sum(r["stargazerCount"] for r in repos),
        "contributions": calendar["totalContributions"], "prs": user["contributionsCollection"]["totalPullRequestContributions"],
        "days": [[d["date"], d["contributionCount"]] for week in calendar["weeks"] for d in week["contributionDays"]],
        "languages": sorted(languages.items(), key=lambda item: -item[1])[:6], "feed": feed,
    }


def load_live():
    token = os.environ.get("PROFILE_TOKEN") or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        try:
            live = fetch(token)
            CACHE.write_text(json.dumps(live, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
            return live
        except Exception as error:  # keep building from the cache
            print(f"live fetch failed, using the cache: {error}", file=sys.stderr)
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8"))
    sys.exit("No token in GITHUB_TOKEN and no scripts/live.json to fall back on.")


def derive(live):
    counts = [count for _, count in live["days"]]
    run = longest = 0
    for count in counts:
        run = run + 1 if count else 0
        longest = max(longest, run)
    index, current = len(counts) - 1, 0
    if counts[index] == 0:
        index -= 1  # today may still be empty
    while index >= 0 and counts[index]:
        current, index = current + 1, index - 1
    first = date.fromisoformat(live["days"][0][0])
    offset = (first.weekday() + 1) % 7  # the calendar starts on Sunday
    cells = [((i + offset) // 7, (i + offset) % 7, d, c) for i, (d, c) in enumerate(live["days"])]
    columns = cells[-1][0] + 1
    weekly = [0] * columns
    for column, _, _, count in cells:
        weekly[column] += count
    peak = max(live["days"], key=lambda item: (item[1], item[0]))
    return {"current": current, "longest": longest, "cells": cells, "columns": columns, "weekly": weekly, "peak": peak}


# ---------------------------------------------------------------- banner: boot log, name, oscilloscope

def slot(start, end, cycle):
    """A class that shows an element only between start and end seconds of each cycle."""
    k = next(_ids)
    a, b = start / cycle * 100, end / cycle * 100
    tail = f"{a:.2f}%,100%{{opacity:1}}" if b >= 99.99 else f"{a:.2f}%,{b:.2f}%{{opacity:1}}{b + 0.01:.2f}%,100%{{opacity:0}}"
    STYLE.append(f".sl{k}{{animation:v{k} {cycle}s linear infinite}}@keyframes v{k}{{0%,{a - 0.01:.2f}%{{opacity:0}}{tail}}}")
    return f"sl{k}"


def pills(items, x, y, h, size, pad, gap, start, cycle):
    """A row of neon pills that light up one after another. Returns the drawing and its width."""
    out, cursor = [], x
    for i, (text, colour, solid) in enumerate(items):
        w = MONOB.width(text, size) + 2 * pad
        style = f'rx="{h / 2:g}"' + ("" if solid else f' fill-opacity=".1" stroke="{colour}" stroke-width="1.5"')
        label = MONOB(cursor + pad, y + h / 2 + size * 0.36, text, size, BG if solid else colour)
        cls = appear(start + i * 0.25, start + i * 0.25 + 0.4, cycle)
        out.append(f'<g class="{cls}">{rect(cursor, y, w, h, colour, style)}{label}</g>')
        cursor += w + gap
    return "".join(out), cursor - gap - x


def hero(live, stats, today):
    width, height, cycle = 830, 448, 16
    uptime = (today - date.fromisoformat(live["created"])).days
    fact = FACTS[today.toordinal() % len(FACTS)]
    glow = 'filter="url(#glow)"'
    body = [chrome(width, height, "varun@fpga: ~/boot.sh")]
    slots = [slot(4.8 + i * 2.8, 4.8 + (i + 1) * 2.8, cycle) for i in range(len(WORDS))]

    ok = lambda text: [("[ ", DIM), ("OK", MINT), (" ] ", DIM), (text, SOFT)]
    log = [[("$ ", MAGENTA), ("./boot --board pynq-z2 --bitstream varun.bit", WHITE)], ok("clock locked at 100 MHz"),
           ok("accelerators online: FHE 70×, ML 500×"), ok(f"uptime day {uptime:,}, synced {today}")]
    wide = [typed(28, 60 + i * 20, parts, 13, 0.4 + i * 0.9, 0.8, cycle) for i, parts in enumerate(log)]

    size = min(58, 490 / DISPLAY.width(NAME, 1))
    wide.append(f'<g class="gl a">{DISPLAY(28 - 2.5, 192, NAME, size, MAGENTA)}</g><g class="gl b">{DISPLAY(28 + 2.5, 192, NAME, size, CYAN)}</g>'
                f'<g class="flick">{DISPLAY(28, 192, NAME, size, WHITE, attrs=glow)}</g>')
    wide.append(TEXT(29, 230, TAGLINE[0], 21, WHITE) + TEXT(29, 257, TAGLINE[1], 21, WHITE))

    # whoami: the role is one word, the rest is what the terminal says about it
    wide.append(typed(28, 296, [("$ ", MAGENTA), ("whoami; id", WHITE)], 13, 3.9, 0.9, cycle))
    lead = BOLD.width("engineer", 24) + BOLD.width(" / ", 24)
    wide.append(f'<g class="{appear(4.8, 5.0, cycle, low=0)}">{BOLD(28, 326, "engineer", 24, CYAN, attrs=glow)}{BOLD(28 + BOLD.width("engineer", 24), 326, " / ", 24, DIM)}</g>')
    for i, word in enumerate(WORDS):
        w = BOLD.width(word, 24)
        wide.append(f'<g class="{slots[i]}" style="opacity:{1 if i == 0 else 0}">{BOLD(28 + lead, 326, word, 24, MAGENTA)}'
                    f'{reveal(28 + lead, 306, w, 28, 4.8 + i * 2.8, 5.7 + i * 2.8, cycle, len(word))}{rect(28 + lead + w + 5, 308, 10, 20, MAGENTA, "class=\"blink\"")}</g>')
    wide.append(typed(28, 348, [("uid=1000(", DIM), ("engineer", CYAN), (") groups=", DIM), ("fpga,hls,tlm,ml-accel,fhe", SOFT)], 12, 5.0, 1.2, cycle))
    drawing, row_width = pills(PILLS, 28, 366, 26, 10.5, 10, 6, 6.2, cycle)
    assert row_width <= 512, row_width
    wide.append(drawing)

    wide.append(rect(548, 44, 1, 350, LINE))
    sx, sy, sw, sh = 568, 46, 240, 192
    grid = "".join(f'<path d="M{sx + i * 30} {sy}v{sh}" stroke="{GRID}"/>' for i in range(1, 8)) + \
           "".join(f'<path d="M{sx} {sy + i * 24}h{sw}" stroke="{GRID}"/>' for i in range(1, 8))
    ticks = "".join(f'<path d="M{sx + sw / 2 - 3} {sy + i * 24}h6" stroke="{STEEL}"/>' for i in range(8))
    high, low = sy + 58, sy + 94
    square = f"M0 {low}" + "".join(f"H{i * 80 + 20}V{high}H{i * 80 + 60}V{low}H{i * 80 + 80}" for i in range(5))
    middle = sy + 144
    sine = f"M0 {middle}" + "".join(f"L{x} {middle - 26 * math.sin(2 * math.pi * x / 120):.1f}" for x in range(3, 372, 3))
    wide.append(f'<clipPath id="scope"><rect x="{sx}" y="{sy}" width="{sw}" height="{sh}"/></clipPath>'
                f'<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="#030a12" stroke="{LINE}" stroke-width="1.5" rx="4"/>{grid}{ticks}'
                f'<g clip-path="url(#scope)" {glow}><g transform="translate({sx} 0)">'
                f'<path class="s1" d="{square}" fill="none" stroke="{CYAN}" stroke-width="2"/>'
                f'<path class="s2" d="{sine}" fill="none" stroke="{MAGENTA}" stroke-width="2"/></g></g>')
    wide.append(MONO(sx, 262, "CH1 clk", 12, CYAN) + MONO(sx + 78, 262, "CH2 data", 12, MAGENTA) + MONO(sx + sw, 262, "50ns/div", 12, DIM, "end"))
    wide.append(MONO(sx, 298, "FHE ACCELERATOR", 11, DIM) + DISPLAY(sx, 340, "70×", 40, MAGENTA, attrs=glow))
    wide.append(MONO(sx + 124, 298, "ML ACCELERATOR", 11, DIM) + DISPLAY(sx + 124, 340, "500×", 40, CYAN, attrs=glow))
    wide.append(MONO(sx, 366, "faster than software", 11.5, SOFT))
    wide.append(rect(0, 412, width, 1, LINE) + seq(28, 436, [("fact> ", AMBER), (fact, SOFT)], 12.5)[0])

    size = min(96, 740 / DISPLAY.width(NAME, 1))
    lead = BOLD.width("engineer", 40) + BOLD.width(" / ", 40)
    narrow = [DISPLAY(40, 128, NAME, size, WHITE, attrs=glow),
              BOLD(42, 192, "engineer", 40, CYAN) + BOLD(42 + BOLD.width("engineer", 40), 192, " / ", 40, DIM)]
    narrow += [f'<g class="{slots[i]}" style="opacity:{1 if i == 0 else 0}">{BOLD(42 + lead, 192, word, 40, MAGENTA)}</g>' for i, word in enumerate(WORDS)]
    narrow += [TEXT(42, 256, TAGLINE[0], 38, WHITE), TEXT(42, 303, TAGLINE[1], 38, WHITE),
               pills(PILLS[:3], 42, 330, 34, 21, 16, 10, 6.2, cycle)[0], pills(PILLS[3:], 42, 374, 34, 21, 16, 10, 6.9, cycle)[0],
               MONO(42, 436, f"● online · day {uptime:,}", 22, MINT)]

    body += [f'<g class="wide">{"".join(wide)}</g>', f'<g class="narrow">{"".join(narrow)}</g>']
    style = (f".flick{{animation:flick {cycle}s steps(1) infinite}}@keyframes flick{{0%,2%{{opacity:0}}3%{{opacity:1}}4%{{opacity:.25}}5%,100%{{opacity:1}}}}"
             ".gl{animation:glitch 7s steps(1) infinite}@keyframes glitch{0%,91%,100%{transform:translate(0,0)}92%{transform:translate(-5px,1px)}"
             "94%{transform:translate(4px,-1px)}96%{transform:translate(-2px,0)}}"
             ".gl.b{animation-delay:.05s}"
             ".s1{animation:s1 2.4s linear infinite}@keyframes s1{to{transform:translateX(-80px)}}"
             ".s2{animation:s2 3.6s linear infinite}@keyframes s2{to{transform:translateX(-120px)}}")
    label = (f"{NAME}. Engineer: {', '.join(WORDS)}. Focus: FPGA, ML accelerators, encrypted computing, chip modelling. "
             f"{' '.join(TAGLINE)} Boot log: FHE accelerator 70 times, ML accelerator 500 times faster than software.")
    return svg(width, height, label, "".join(body), style, narrow_below=520)


# ---------------------------------------------------------------- link buttons

def link_button(text, colour, index):
    width, height = 196, 52
    drawing = (rect(0, 0, width, height, "url(#bg)")
               + rect(5, 5, width - 10, height - 10, "none", f'rx="6" stroke="{colour}" stroke-width="1.5" class="pulse" style="animation-delay:{index * 0.7}s"')
               + MONOB(30, 32, "▸", 15, colour) + MONOB(52, 32, text, 15, WHITE)
               + f'<path d="M5 17V5h12M{width - 5} {height - 17}v12h-12" stroke="{colour}" stroke-width="2.5" fill="none"/>')
    style = ".pulse{animation:pulse 3.2s ease-in-out infinite}@keyframes pulse{0%,100%{stroke-opacity:.45}50%{stroke-opacity:1}}"
    return svg(width, height, text.title(), drawing, style)


# ---------------------------------------------------------------- telemetry: live numbers and language meters

def telemetry(live, stats):
    width, height, cycle = 830, 290, 14
    languages = live["languages"]
    total = sum(size for _, size in languages)
    tiles = [("CONTRIBUTIONS, 12 MONTHS", f"{live['contributions']:,}", CYAN, "commits, PRs, reviews"),
             ("CURRENT STREAK", str(stats["current"]), MAGENTA, "days in a row"),
             ("LONGEST STREAK", str(stats["longest"]), AMBER, "days, last 12 months"),
             ("PUBLIC REPOS", str(live["repos"]), MINT, f"{live['stars']} stars · {live['followers']} followers")]
    body = [chrome(width, height, "telemetry --live --window 12m")]

    wide = []
    for i, (label, value, colour, sub) in enumerate(tiles):
        x, y = 14 + i * 204, 44
        wide.append(rect(x, y, 190, 92, BAR, f'rx="6" fill-opacity=".8" stroke="{colour}" stroke-opacity=".5"'))
        wide.append(MONO(x + 14, y + 22, label, 10.5, DIM) + odometer(x + 14, y + 66, value, 36, colour, cycle) + MONO(x + 14, y + 83, sub, 10.5, SOFT))
    wide.append(MONO(14, 160, "// languages, by code size in public repos", 11.5, DIM))
    for i, (name, size) in enumerate(languages):
        x, y = 14 + (i // 3) * 416, 188 + (i % 3) * 32
        colour, share = PALETTE[i], size / total
        filled = max(1, round(share / (languages[0][1] / total) * 22))
        wide.append(MONO(x, y, name, 13, WHITE))
        wide.append("".join(rect(x + 120 + n * 10, y - 11, 7, 14, colour if n < filled else GRID) for n in range(22)))
        wide.append(reveal(x + 118, y - 14, 226, 20, 0.6 + i * 0.35, 1.8 + i * 0.35, cycle, 22))
        wide.append(MONO(x + 352, y, f"{share * 100:.0f}%", 12.5, SOFT))

    narrow = []
    for i, (label, value, colour, sub) in enumerate(tiles):
        x, y = 14 + (i % 2) * 409, 42 + (i // 2) * 122
        narrow.append(rect(x, y, 393, 112, BAR, f'rx="8" fill-opacity=".8" stroke="{colour}" stroke-opacity=".6" stroke-width="2"'))
        narrow.append(MONO(x + 18, y + 30, label.split(",")[0], 22, DIM) + odometer(x + 18, y + 88, value, 62, colour, cycle))
    body += [f'<g class="wide">{"".join(wide)}</g>', f'<g class="narrow">{"".join(narrow)}</g>']
    label = (f"Live stats: {live['contributions']} contributions in the last 12 months, current streak {stats['current']} days, longest {stats['longest']} days, "
             f"{live['repos']} public repositories. Top languages: {', '.join(name for name, _ in languages)}.")
    return svg(width, height, label, "".join(body), narrow_below=520)


# ---------------------------------------------------------------- the contribution calendar as a logic analyzer

def analyzer(live, stats):
    width, height = 830, 300
    columns, cells, weekly = stats["columns"], stats["cells"], stats["weekly"]
    x0, pitch = 56, (width - 56 - 14) / columns
    cell_w, top, row = pitch - 2.4, 146, 15
    nonzero = sorted(count for *_, count in cells if count)
    cut = [nonzero[int(len(nonzero) * q)] for q in (0.3, 0.6, 0.92)] if nonzero else [1, 2, 3]
    level = lambda count: 0 if count == 0 else 1 + sum(count > c for c in cut)
    ink = {0: (GRID, 1), 1: (CYAN, 0.3), 2: (CYAN, 0.55), 3: (CYAN, 0.95), 4: (MAGENTA, 1)}

    body = [chrome(width, height, f"logic-analyzer --capture {columns}w --trigger max")]
    for r, name in enumerate(["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"]):
        body.append(MONO(14, top + r * row + 10.5, name, 10, DIM))
    bright = []
    for column, r, day, count in cells:
        colour, opacity = ink[level(count)]
        piece = rect(round(x0 + column * pitch, 1), top + r * row, round(cell_w, 1), 12.4, colour, f'rx="1.5" fill-opacity="{opacity}"')
        (bright if level(count) == 4 else body).append(piece)
    body.append(f'<g filter="url(#glow)">{"".join(bright)}</g>')

    biggest = max(weekly) or 1
    wave_top, wave_base = 58, 122
    points = [(x0 + c * pitch, wave_base - (wave_base - wave_top) * w / biggest) for c, w in enumerate(weekly)]
    steps = f"M{points[0][0]:.1f} {wave_base}" + "".join(f"V{y:.1f}H{points[i][0] + pitch:.1f}" for i, (_, y) in enumerate(points))
    body.append(MONO(14, 94, "WK", 10, DIM) + MONO(14, 106, "Σ", 10, DIM))
    body.append(f'<path d="{steps}V{wave_base}Z" fill="{CYAN}" fill-opacity=".1"/>')
    body.append(f'<path class="draw" d="{steps}" pathLength="100" fill="none" stroke="{CYAN}" stroke-width="1.8" filter="url(#glow)"/>')
    body.append(f'<path d="M{x0} {wave_base + 3}H{width - 14}" stroke="{LINE}"/>')

    peak_date, peak_count = stats["peak"]
    peak_cell = next(c for c in cells if c[2] == peak_date)
    px = x0 + peak_cell[0] * pitch + cell_w / 2
    anchor = "end" if px > width * 0.6 else "start"
    body.append(f'<path d="M{px:.1f} 50V{top + 7 * row}" stroke="{AMBER}" stroke-dasharray="3 3"/>')
    body.append(MONOB(px + (-6 if anchor == "end" else 6), 56, f"T {peak_date} · {peak_count}", 11.5, AMBER, anchor))

    last = -9
    for column, r, day, count in cells:
        if day.endswith("-01") and column - last >= 3:
            body.append(MONO(x0 + column * pitch, top + 7 * row + 14, date.fromisoformat(day).strftime("%b"), 10, DIM))
            last = column
    sweep_h = top + 7 * row - 44
    body.append(f'<linearGradient id="trail" x1="0" x2="1"><stop offset="0" stop-color="{MAGENTA}" stop-opacity="0"/><stop offset="1" stop-color="{MAGENTA}" stop-opacity=".22"/></linearGradient>'
                f'<g class="sweep" style="opacity:0"><rect x="{x0 - 70}" y="44" width="70" height="{sweep_h}" fill="url(#trail)"/>'
                f'<rect x="{x0 - 1}" y="44" width="2" height="{sweep_h}" fill="{MAGENTA}" filter="url(#glow)"/></g>')
    readout = f"{len(cells)} samples · {live['contributions']:,} events · peak {peak_count}/day · {stats['current']}d streak"
    body.append(MONO(14, 288, readout, 12, SOFT) + MONO(width - 14, 288, "ARMED", 12, MINT, "end"))
    style = (f".sweep{{animation:sweep 9s linear infinite}}@keyframes sweep{{0%{{transform:translateX(0);opacity:0}}6%{{opacity:1}}88%{{opacity:1}}"
             f"100%{{transform:translateX({width - 14 - x0:.0f}px);opacity:0}}}}"
             ".draw{stroke-dasharray:100;animation:draw 14s ease-out infinite}@keyframes draw{0%{stroke-dashoffset:100}25%,100%{stroke-dashoffset:0}}")
    label = (f"Contribution calendar drawn as a logic analyzer: {live['contributions']} contributions over {columns} weeks, "
             f"peak of {peak_count} on {peak_date}, current streak {stats['current']} days.")
    return svg(width, height, label, "".join(body), style)


# ---------------------------------------------------------------- recent commits as a kernel log

def dmesg(live):
    width, height, cycle = 830, 232, 14
    feed = live["feed"][:6]
    clean = lambda text: text.encode("ascii", "replace").decode().replace("?", " ").strip()
    clip = lambda text, n: text if len(text) <= n else text[: n - 2] + ".."
    body = [chrome(width, height, "dmesg --follow --since latest-commits")]

    wide = []
    for i, item in enumerate(feed):
        y = 60 + i * 25
        parts = [(f"[{item['date']}] ", DIM), (f"{clip(item['repo'], 24):<25}", PALETTE[i % 4]), (clip(clean(item["msg"]), 61), SOFT)]
        wide.append(typed(14, y, parts, 13, 0.4 + i * 0.8, 0.7, cycle))
    end = 60 + len(feed) * 25
    wide.append(MONO(14, end + 4, "$ ", 13, MAGENTA) + rect(32, end - 8, 8, 14, MAGENTA, 'class="blink"'))

    narrow = []
    for i, item in enumerate(feed[:4]):
        y = 72 + i * 42
        parts = [(f"{item['date'][5:]} ", DIM), (f"{clip(item['repo'], 20):<21}", PALETTE[i % 4]), (clip(clean(item["msg"]), 18), SOFT)]
        narrow.append(typed(14, y, parts, 28, 0.4 + i * 0.8, 0.7, cycle))
    body += [f'<g class="wide">{"".join(wide)}</g>', f'<g class="narrow">{"".join(narrow)}</g>']
    label = "Latest public commits: " + "; ".join(f"{item['repo']} on {item['date']}: {clean(item['msg'])}" for item in feed)
    return svg(width, height, label, "".join(body), narrow_below=520)


# ---------------------------------------------------------------- results: run time drawn to scale

def results():
    width, height = 830, 284
    rows = [  # (colour, title, short title, detail, speed-up)
        (MAGENTA, "Fully homomorphic encryption", "Encryption (FHE)", "Pipelined accelerator on a PYNQ-Z2 FPGA", 70),
        (CYAN, "Machine learning", "Machine learning", "Verilog accelerator built around parallel data flow", 500),
    ]
    wide, narrow = [], []
    for index, (colour, title, short, detail, speed) in enumerate(rows):
        top = 40 + index * 120
        # The software bar is one unit of run time; the FPGA bar is 1/speed of it.
        bar = 470
        wide.append(BOLD(28, top + 20, title, 18, WHITE) + MONO(28, top + 41, detail, 12, DIM))
        wide.append(MONO(28, top + 76, "software", 12, DIM) + MONO(28, top + 100, "FPGA", 12, colour))
        wide.append(rect(110, top + 66, bar, 12, STEEL, 'rx="2" class="run"'))
        wide.append(rect(110, top + 90, round(max(bar / speed, 1.5), 2), 12, colour, 'filter="url(#glow)"'))
        wide.append(DISPLAY(802, top + 74, f"{speed}×", 56, colour, "end", 'filter="url(#glow)"'))
        wide.append(MONO(802, top + 100, "faster than software", 12, SOFT, "end"))

        top = 30 + index * 128
        bar = 360
        narrow.append(BOLD(28, top + 48, short, 36, WHITE))
        narrow.append(MONO(28, top + 88, "sw", 26, DIM) + MONO(28, top + 119, "fpga", 26, colour))
        narrow.append(rect(160, top + 69, bar, 20, STEEL, 'rx="3" class="run"'))
        narrow.append(rect(160, top + 100, round(max(bar / speed, 2.5), 2), 20, colour, 'filter="url(#glow)"'))
        narrow.append(DISPLAY(808, top + 103, f"{speed}×", 80, colour, "end", 'filter="url(#glow)"'))

    body = (chrome(width, height, "benchmark --compare software fpga")
            + f'<g class="wide">{"".join(wide)}{rect(28, 156, width - 56, 1, LINE)}</g>'
            + f'<g class="narrow">{"".join(narrow)}{rect(28, 157, width - 56, 2, LINE)}</g>')
    # A short race, then a long hold on the full bar so the comparison reads correctly.
    style = (".run{transform-box:fill-box;transform-origin:left;animation:run 10s linear infinite}"
             "@keyframes run{from{transform:scaleX(0)}35%,100%{transform:scaleX(1)}}")
    label = "Run time on an FPGA compared with software: " + "; ".join(f"{title.lower()} {speed} times faster" for _, title, _, _, speed in rows)
    return svg(width, height, label, body, style, narrow_below=520)


# ---------------------------------------------------------------- open-source projects

def card(window_title, title, subtitle, body, label, style=""):
    width, height = 412, 264
    head = chrome(width, height, window_title) + BOLD(22, 62, title, 18, WHITE) + TEXT(22, 85, subtitle, 13.5, SOFT)
    return svg(width, height, label, head + body, style)


def vsoc():
    steps = [("Your pynq script, unchanged", WHITE), ("DPI-C bridge and DDR model", AMBER), ("Vivado design running in xsim", CYAN)]
    body = []
    for index, (name, colour) in enumerate(steps):
        y = 108 + index * 49
        body.append(rect(22, y, 368, 34, BAR, f'rx="6" stroke="{colour}" stroke-opacity=".7"'))
        body.append(BOLD(206, y + 22, name, 14, colour, "middle"))
        if index < 2:
            body.append(f'<path d="M206 {y + 34}v15" stroke="{STEEL}" stroke-width="2" stroke-dasharray="4 3"/>')
    body.append(f'<circle class="pkt" style="opacity:0" cx="206" cy="125" r="5" fill="{AMBER}" filter="url(#halo)"/>')
    style = (".pkt{animation:pkt 5s ease-in-out infinite}@keyframes pkt{0%,8%{transform:translateY(0);opacity:0}14%{opacity:1}"
             "62%{transform:translateY(98px);opacity:1}72%,100%{transform:translateY(98px);opacity:0}}")
    return card("vsoc-platform --board pynq-z2", "VSoC Platform", "A virtual PYNQ-Z2 for when the board is away", "".join(body),
                "VSoC Platform: an unchanged pynq script runs through a DPI-C bridge against a Vivado design in xsim", style)


def simplerisc():
    stages = [("IF", "fetch", MAGENTA), ("OF", "r2=4 r3=5", BLUE), ("EX", "4 + 5", CYAN), ("MA", "no access", MINT), ("RW", "r1 = 9", AMBER)]
    body = [BOLD(206, 124, "add r1, r2, r3", 17, WHITE, "middle")]
    for index, (stage, value, colour) in enumerate(stages):
        x = 22 + index * 75.5
        body.append(f'<g class="st" style="animation-delay:{index * 0.9}s">' + rect(x, 140, 66, 40, colour, 'rx="6"') + BOLD(x + 33, 166, stage, 17, BG, "middle")
                    + MONO(x + 33, 200, value, 11, SOFT, "middle") + "</g>")
        if index < 4:
            body.append(f'<path d="M{x + 68} 160h6" stroke="{STEEL}" stroke-width="2"/>')
    body.append(MONO(22, 240, "Reworked from an IIT Delhi original", 11.5, DIM))
    style = ".st{animation:st 5.5s linear infinite}@keyframes st{0%{opacity:.22}4%,16%{opacity:1}24%,100%{opacity:.22}}"
    return card("simplerisc --trace add", "SimpleRISC Emulator", "Watch each instruction pass through five stages", "".join(body),
                "SimpleRISC Emulator: each instruction shown through five stages; reworked from an IIT Delhi original", style)


# ---------------------------------------------------------------- current work, as a handshake waveform

def working_on():
    """An AXI-Stream style handshake: each area of work is one data beat, moved when ready rises."""
    width, height, cycle = 830, 206, 12
    beats = [("Edge AI on FPGAs", CYAN), ("Reliable AI hardware", MINT), ("Encrypted computing", MAGENTA), ("Modelling and tools", AMBER)]
    left, step = 92, 89.5
    edge = lambda i: left + i * step

    def level(top, levels, colour):
        path, last = "", None
        for i, high in enumerate(levels):
            y = top if high else top + 16
            path += f"M{edge(i)} {y}" if last is None else f"V{y}"
            path += f"H{edge(i + 1)}"
            last = y
        return f'<path d="{path}" fill="none" stroke="{colour}" stroke-width="2"/>'

    def bus(x, y, w, h, colour, notch):
        middle = y + h / 2
        return (f'<path d="M{x} {middle}L{x + notch} {y}H{x + w - notch}L{x + w} {middle}L{x + w - notch} {y + h}H{x + notch}Z" '
                f'fill="{colour}" fill-opacity=".14" stroke="{colour}" stroke-width="1.5"/>')

    wide = [f'<path d="M{edge(i)} 12V156" stroke="{GRID}" stroke-dasharray="3 4"/>' for i in range(9)]
    for y, name in ((35, "clk"), (65, "valid"), (95, "ready"), (138, "data")):
        wide.append(MONO(14, y, name, 12.5, DIM))
    clock = f"M{left} 38" + "".join(f"V22H{edge(i) + step / 2}V38H{edge(i + 1)}" for i in range(8))
    wide.append(f'<path d="{clock}" fill="none" stroke="{SOFT}" stroke-width="1.5"/>')
    wide.append(level(52, [1] * 8, STEEL) + level(82, [0, 1] * 4, STEEL))
    narrow = []
    for index, (name, colour) in enumerate(beats):
        cls = appear(0.8 + index * 1.4, 1.4 + index * 1.4, cycle)
        x, w = edge(index * 2), step * 2
        wide.append(f'<g class="{cls}">{bus(x, 114, w, 38, colour, 7)}{BOLD(x + w / 2, 138, name, 14, WHITE, "middle")}</g>')
        x, y = 16 + (index % 2) * 402, 14 + (index // 2) * 76
        narrow.append(f'<g class="{cls}">{bus(x, y, 396, 64, colour, 12)}{BOLD(x + 198, y + 42, name, 31, WHITE, "middle")}</g>')

    body = (chrome(width, height, "axi-stream --handshake valid&ready")
            + f'<g class="wide" transform="translate(0 38)">{"".join(wide)}</g><g class="narrow" transform="translate(0 44)">{"".join(narrow)}</g>')
    label = "Working on now: " + ", ".join(name for name, _ in beats)
    return svg(width, height, label, body, narrow_below=520)


# ---------------------------------------------------------------- toolbox as a chip pinout

def toolbox():
    width, height = 830, 336
    left = ["Verilog", "SystemVerilog", "SystemC", "TLM", "Verilator", "Vivado", "Vitis HLS", "STM32", "Arduino"]
    right = ["C", "C++", "Python", "TypeScript", "JavaScript", "Tcl", "Assembly"]
    top, bottom = ["Linux", "Git", "CMake"], ["React", "Node.js", "Supabase"]
    bx, by, bw, bh = 330, 82, 170, 198
    out = [chrome(width, height, "chip --pinout varun-1 --package qfp-22")]
    out.append(rect(bx, by, bw, bh, BAR, f'rx="10" stroke="{LINE}" stroke-width="2"'))
    out += [rect(bx + 14 + i * 9, by + 14 + i * 9, bw - 28 - i * 18, bh - 28 - i * 18, "none", f'rx="4" stroke="{GRID}"') for i in range(4)]
    out.append(f'<circle cx="{bx + 18}" cy="{by + 18}" r="4" fill="{MAGENTA}"/>')
    out.append(MONOB(bx + bw / 2, by + 104, "VARUN-1", 19, WHITE, "middle", 'filter="url(#glow)"'))
    out.append(MONO(bx + bw / 2, by + 126, "REV 2026", 11, DIM, "middle"))

    def pin(x, y, w, h, colour, index):
        return rect(x, y, w, h, colour, f'class="pin" style="animation-delay:{index * 0.23:.2f}s"')

    n = 0
    for i, name in enumerate(left):
        y = by + (bh - 8 * 22) / 2 + i * 22
        out += [pin(bx - 26, y - 2, 26, 4, CYAN, n), MONO(bx - 34, y + 4.5, name, 13, WHITE, "end")]
        n += 1
    for i, name in enumerate(right):
        y = by + (bh - 6 * 28) / 2 + i * 28
        out += [pin(bx + bw, y - 2, 26, 4, MAGENTA, n), MONO(bx + bw + 34, y + 4.5, name, 13, WHITE)]
        n += 1
    for names, y0, label_y, direction in ((top, by, by - 46, -1), (bottom, by + bh, by + bh + 46, 1)):
        for i, name in enumerate(names):
            x = bx + bw / 2 + (i - 1) * 70
            stub_y = y0 - 26 if direction < 0 else y0
            out += [pin(x - 2, stub_y, 4, 26, AMBER, n), MONO(x, label_y + (12 if direction < 0 else 0), name, 13, WHITE, "middle")]
            n += 1
    out.append(MONO(14, 52, "// HARDWARE", 11.5, CYAN) + MONO(width - 14, 52, "// SOFTWARE", 11.5, MAGENTA, "end") + MONO(14, 322, "// TOOLS: top and bottom pins", 11.5, AMBER))
    style = ".pin{animation:pin 4.6s ease-in-out infinite}@keyframes pin{0%,100%{opacity:.45}10%,22%{opacity:1}}"
    label = "Toolbox shown as a chip pinout. Hardware: " + ", ".join(left) + ". Software: " + ", ".join(right) + ". Tools: " + ", ".join(top + bottom) + "."
    return svg(width, height, label, "".join(out), style)


# ---------------------------------------------------------------- footer

def footer(today):
    width, height, cycle = 830, 52, 12
    parts = [("varun@fpga", CYAN), (":~$ ", DIM), (f'echo "last sync {today} UTC, rebuilt by GitHub Actions"', WHITE)]
    text_width = seq(20, 31, parts, 14)[1]
    body = rect(0, 0, width, height, "url(#bg)") + typed(20, 31, parts, 14, 0.5, 2.2, cycle) + rect(20 + text_width + 6, 19, 9, 17, MAGENTA, 'class="blink"')
    return svg(width, height, f"Last synced {today}. Rebuilt automatically by GitHub Actions.", body)


def main():
    today = datetime.now(timezone.utc).date()
    live = load_live()
    stats = derive(live)
    files = {
        "hero.svg": hero(live, stats, today),
        "telemetry.svg": telemetry(live, stats),
        "analyzer.svg": analyzer(live, stats),
        "dmesg.svg": dmesg(live),
        "results.svg": results(),
        "vsoc.svg": vsoc(),
        "simplerisc.svg": simplerisc(),
        "working-on.svg": working_on(),
        "toolbox.svg": toolbox(),
        "footer.svg": footer(today),
    }
    for index, name in enumerate(BUTTONS):
        files[f"link-{name.lower()}.svg"] = link_button(name, PALETTE[index], index)
    ASSETS.mkdir(exist_ok=True)
    for name, content in files.items():
        (ASSETS / name).write_text(content, encoding="utf-8", newline="\n")
        print(f"{name}: {len(content) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
