#!/usr/bin/env python3
"""Build the pixel-studio SVGs and the tabs of the GitHub profile README.

Standard library only. Needs GITHUB_TOKEN (the Actions token is enough).
Text and projects come from profile.json; numbers and commits come from GitHub.
Nothing is written unless everything renders, so a failed run keeps the old files.

    GITHUB_TOKEN=$(gh auth token) python scripts/build_studio.py
"""

import base64
import json
import os
import sys
import urllib.request
from datetime import date
from html import escape
from pathlib import Path

from pixelfont import pixel_text, text_width

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
README = ROOT / "README.md"
PROFILE = json.loads((ROOT / "scripts" / "profile.json").read_text(encoding="utf-8"))

WIDTH = 830
TABS_START, TABS_END = "<!-- tabs:start", "<!-- tabs:end -->"
PANEL, BORDER = "#151b23", "#2a313c"
WHITE, BODY, MUTED, GREEN = "#f0f6fc", "#c9d1d9", "#8b949e", "#3fb950"
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"
LEVELS = {
    "NONE": "#222a35",
    "FIRST_QUARTILE": "#0e4429",
    "SECOND_QUARTILE": "#006d32",
    "THIRD_QUARTILE": "#26a641",
    "FOURTH_QUARTILE": "#39d353",
}
# Shelf books: GitHub language name -> (spine label, spine colour)
BOOKS = {
    "C": ("C", "#8b98a9"),
    "C++": ("C++", "#f34b7d"),
    "Python": ("PY", "#4b8bbe"),
    "Verilog": ("V", "#b2b7f8"),
    "SystemVerilog": ("SV", "#9fc08a"),
    "JavaScript": ("JS", "#f1e05a"),
    "TypeScript": ("TS", "#3178c6"),
    "Tcl": ("TCL", "#e4cc98"),
    "Assembly": ("ASM", "#c08a2e"),
}

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        name
        stargazerCount
        languages(first: 6, orderBy: {field: SIZE, direction: DESC}) { nodes { name } }
        defaultBranchRef {
          target { ... on Commit { history(first: 4) { nodes { abbreviatedOid messageHeadline } } } }
        }
      }
    }
  }
}
"""


# ---------------------------------------------------------------- data

def fetch(token):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": PROFILE["login"]}}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-studio"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.load(response)
    if payload.get("errors") or not payload.get("data", {}).get("user"):
        raise RuntimeError(f"GitHub API error: {payload.get('errors', payload)}")
    return payload["data"]["user"]


def summarise(user):
    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = [day for week in calendar["weeks"] for day in week["contributionDays"]]
    counts = [day["contributionCount"] for day in days]

    best = run = 0
    for count in counts:
        run = run + 1 if count else 0
        best = max(best, run)

    # An empty "today" does not break the streak yet.
    tail = counts[:-1] if counts and counts[-1] == 0 else counts
    current = 0
    for count in reversed(tail):
        if not count:
            break
        current += 1

    repos = user["repositories"]["nodes"]
    commits, language_repos = [], {}
    for repo in repos:
        for language in repo["languages"]["nodes"]:
            language_repos[language["name"]] = language_repos.get(language["name"], 0) + 1
        if repo["name"].lower() == PROFILE["login"].lower() or not repo["defaultBranchRef"]:
            continue
        picked = 0
        for commit in repo["defaultBranchRef"]["target"]["history"]["nodes"]:
            message = commit["messageHeadline"]
            if message.lower().startswith(("update readme", "merge ", "initial commit")):
                continue
            commits.append((commit["abbreviatedOid"], repo["name"], message))
            picked += 1
            if picked == 2:
                break

    return {
        "weeks": calendar["weeks"],
        "total": calendar["totalContributions"],
        "current": current,
        "best": best,
        "active": sum(1 for count in counts if count),
        "busiest": max(counts, default=0),
        "stars": sum(repo["stargazerCount"] for repo in repos),
        "repos": user["repositories"]["totalCount"],
        "commits": commits[:7],
        "languages": sorted(
            (name for name in language_repos if name in BOOKS),
            key=lambda name: (-language_repos[name], name),
        )[:7],
    }


# ---------------------------------------------------------------- helpers

def rect(x, y, w, h, fill, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"{" " + extra if extra else ""}/>'


def text(x, y, value, size, fill, family=SANS, weight=400, extra=""):
    return (
        f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" font-weight="{weight}" '
        f'fill="{fill}"{" " + extra if extra else ""}>{escape(value)}</text>'
    )


def svg(width, height, label, body, style=""):
    if style:
        style += "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
        style = f"<style>{style}</style>"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(label)}">'
        f"<title>{escape(label)}</title>{style}{body}</svg>\n"
    )


def panel(width, height):
    return rect(0.5, 0.5, width - 1, height - 1, PANEL, f'rx="12" stroke="{BORDER}"')


def wrap(value, limit):
    lines, line = [], ""
    for word in value.split():
        candidate = f"{line} {word}".strip()
        if len(candidate) > limit and line:
            lines.append(line)
            line = word
        else:
            line = candidate
    return lines + [line]


def ascii_clip(value, limit):
    value = value.replace("—", "-").replace("–", "-")
    value = value.encode("ascii", "ignore").decode()
    return value if len(value) <= limit else value[: limit - 3].rstrip() + "..."


# ---------------------------------------------------------------- the room

def room_window():
    out = [rect(24, 46, 180, 164, "#11131d")]
    out.append('<g clip-path="url(#pane)">')
    out.append(rect(32, 54, 164, 148, "#0b1a3a", 'class="sky"'))
    stars = [(46, 70), (72, 96), (92, 64), (124, 82), (150, 62), (182, 100), (58, 128), (164, 132)]
    out.append('<g class="stars">')
    for index, (x, y) in enumerate(stars):
        out.append(rect(x, y, 4, 4, "#e8eefc", f'class="twinkle" style="animation-delay:-{index * 0.7:.1f}s"'))
    out.append("</g>")
    # crescent moon, then the sun that replaces it during the day
    out.append('<g class="moon">' + "".join(
        rect(x, y, w, h, "#f4f0d8") for x, y, w, h in
        [(162, 68, 8, 6), (158, 74, 8, 18), (162, 92, 8, 6), (170, 96, 10, 6)]) + "</g>")
    out.append('<g class="sun">' + rect(154, 70, 24, 32, "#ffd54a") + rect(150, 74, 32, 24, "#ffd54a") + "</g>")
    out.append('<g class="cloud">' + rect(44, 82, 40, 10, "#ffffff") + rect(54, 74, 22, 8, "#ffffff") + "</g>")
    # Charminar skyline
    dark = "#38416b"
    for x, top in [(66, 128), (88, 142), (132, 142), (154, 128)]:
        out.append(rect(x, top, 8, 202 - top, dark))
        out.append(rect(x - 2, top + 8, 12, 4, dark))
        out.append(rect(x - 2, top + 30, 12, 4, dark))
        out.append(rect(x + 1, top - 6, 6, 6, dark) + rect(x + 3, top - 11, 2, 5, dark))
    out.append(rect(72, 164, 84, 38, dark) + rect(76, 158, 76, 4, dark))
    out.append(rect(102, 180, 24, 22, "#e3a53f", 'class="glow"') + rect(106, 175, 16, 5, "#e3a53f", 'class="glow"'))
    for x in (30, 44, 176, 188):
        out.append(rect(x, 184 + (x % 3) * 4, 12, 20, dark))
    out.append("</g>")
    out.append(rect(110, 54, 8, 148, "#11131d") + rect(32, 124, 164, 8, "#11131d"))
    out.append(rect(14, 208, 200, 12, "#7a5236") + rect(14, 216, 200, 4, "#5c3d29"))
    return "".join(out)


def room_sign():
    name = PROFILE["name"].upper()
    width = text_width(name, 5) + 36
    x = 415 - width / 2
    return (
        rect(x - 5, 21, width + 10, 63, "#14141c")
        + rect(x, 26, width, 53, "#f1e7d3")
        + pixel_text(415, 35, name, 5, "#2b1d16", "middle")
        + pixel_text(415, 96, PROFILE["headline"].upper(), 2, "#7ee787", "middle")
    )


def room_monitor(commits):
    lines = [("$ git log --oneline", "#c9d1d9")]
    for oid, repo, message in commits:
        lines.append((ascii_clip(f"{oid} {repo}", 44), "#e3b341"))
        lines.append((ascii_clip(f"  {message}", 44), "#7ee787"))
    if len(lines) == 1:
        lines.append(("no recent public commits", "#7ee787"))
    step = 18
    block = len(lines) * step
    rows = "".join(
        text(290, 148 + i * step, line, 11, colour, MONO, extra='xml:space="preserve"')
        for i, (line, colour) in enumerate(lines * 2)
    )
    out = (
        rect(272, 122, 336, 174, "#434a5e")
        + rect(280, 130, 320, 156, "#0b1730")
        + f'<g clip-path="url(#screen)"><g class="scroll">{rows}</g></g>'
        + rect(424, 296, 32, 10, "#353b4d")
        + rect(394, 306, 92, 6, "#434a5e")
    )
    style = (
        f".scroll{{animation:scroll {len(lines) * 1.4:.1f}s steps({len(lines)}) infinite}}"
        f"@keyframes scroll{{to{{transform:translateY(-{block}px)}}}}"
    )
    return out, style


def room_shelves(languages):
    out = []
    heights = [66, 58, 70, 54, 64, 60, 68]
    x = 660
    for index, language in enumerate(languages):
        label, colour = BOOKS[language]
        h = heights[index % len(heights)]
        top = 180 - h
        out.append(rect(x, top, 19, h, colour) + rect(x, top + 5, 19, 3, "#00000055", ""))
        cx, cy = x + 9.5, top + h / 2 + 4
        out.append(
            f'<g transform="rotate(-90 {cx} {cy})">'
            + pixel_text(cx, cy - 5, label, 1.5, "#14141c", "middle")
            + "</g>"
        )
        x += 21
    out.append(rect(650, 180, 164, 10, "#7a5236") + rect(650, 190, 164, 4, "#5c3d29"))

    # FPGA board with running LEDs
    out.append(rect(656, 232, 74, 42, "#1f7a4d") + rect(666, 240, 22, 22, "#14171f") + rect(671, 245, 12, 12, "#2c3342"))
    for i in range(5):
        out.append(rect(695 + i * 7, 262, 4, 6, "#ff5d5d", f'class="led" style="animation-delay:{i * 0.2:.1f}s"'))
        out.append(rect(695 + i * 7, 238, 4, 8, "#d9b65a"))
    # oscilloscope with a scrolling clock
    out.append(rect(740, 222, 66, 52, "#59627a") + rect(745, 227, 46, 36, "#06150f"))
    wave = "M721 252" + "h12v-16h12v16" * 5
    out.append(f'<g clip-path="url(#scope)"><path class="wave" d="{wave}" fill="none" stroke="#4dff9a" stroke-width="2"/></g>')
    out.append(rect(795, 230, 7, 7, "#e3b341") + rect(795, 243, 7, 7, "#c9d1d9") + rect(795, 256, 7, 7, "#c9d1d9"))
    out.append(rect(650, 274, 164, 10, "#7a5236") + rect(650, 284, 164, 4, "#5c3d29"))
    return "".join(out)


def room_furniture():
    out = []
    # lamp
    out.append('<path d="M220 244h40l22 68h-84z" fill="#ffd76a" opacity=".12" class="glow"/>')
    out.append(rect(216, 224, 48, 20, "#f2c94c") + rect(237, 244, 6, 64, "#5a6072") + rect(224, 306, 32, 6, "#5a6072"))
    # mug and steam
    out.append(rect(622, 288, 22, 24, "#e6ddca") + rect(644, 293, 8, 4, "#e6ddca") + rect(648, 297, 4, 6, "#e6ddca") + rect(644, 303, 8, 4, "#e6ddca"))
    for i, x in enumerate((627, 637)):
        out.append(rect(x, 274, 3, 9, "#c9d1d9", f'class="steam" style="animation-delay:{i * 1.1:.1f}s"'))
    # desk and chair
    out.append(rect(196, 312, 466, 14, "#7a5236") + rect(196, 326, 466, 10, "#5c3d29"))
    out.append(rect(220, 336, 12, 66, "#5c3d29") + rect(626, 336, 12, 66, "#5c3d29"))
    out.append(rect(414, 310, 52, 6, "#3a4157") + rect(406, 316, 68, 48, "#3a4157") + rect(414, 324, 52, 32, "#2c3245"))
    out.append(rect(398, 362, 84, 10, "#454d66") + rect(434, 372, 12, 20, "#252a38") + rect(408, 390, 64, 6, "#252a38"))
    out += [rect(x, 396, 10, 7, "#151824") for x in (408, 435, 462)]
    # plant
    for x, y, w, h in [(130, 320, 8, 50), (108, 330, 26, 10), (136, 316, 30, 10), (104, 350, 26, 10), (138, 342, 24, 10), (124, 306, 20, 14)]:
        out.append(rect(x, y, w, h, "#2ea043"))
    out.append(rect(108, 360, 54, 8, "#a8603c") + rect(114, 368, 42, 34, "#98542f"))
    # sleeping cat
    out.append('<g class="tail">' + rect(688, 388, 28, 8, "#c98038") + "</g>")
    out.append(rect(712, 378, 52, 24, "#e8a257") + rect(752, 364, 24, 22, "#e8a257") + rect(752, 358, 7, 7, "#c98038") + rect(769, 358, 7, 7, "#c98038"))
    out.append(rect(759, 374, 5, 2, "#4a2d14") + rect(768, 374, 5, 2, "#4a2d14") + rect(720, 386, 30, 4, "#c98038"))
    for i, (x, y, s) in enumerate([(778, 340, 2), (792, 320, 3)]):
        out.append(f'<g class="zzz" style="animation-delay:{i * 1.2:.1f}s">' + pixel_text(x, y, "z", s, "#9aa4b8") + "</g>")
    return "".join(out)


def build_studio(data):
    height = 450
    defs = (
        "<defs>"
        '<clipPath id="room"><rect width="830" height="450" rx="12"/></clipPath>'
        '<clipPath id="pane"><rect x="32" y="54" width="164" height="148"/></clipPath>'
        '<clipPath id="screen"><rect x="280" y="136" width="320" height="144"/></clipPath>'
        '<clipPath id="scope"><rect x="745" y="227" width="46" height="36"/></clipPath>'
        "</defs>"
    )
    wall = [rect(0, 0, WIDTH, height, "#1c2032")]
    wall += [rect(x, 0, 32, 402, "#1f2438") for x in range(32, WIDTH, 64)]

    floor = [rect(0, 402, WIDTH, 48, "#3d2c25"), rect(0, 402, WIDTH, 8, "#5c3d29")]
    for row, y in enumerate((424, 440)):
        floor.append(rect(0, y, WIDTH, 2, "#2d201b"))
        floor += [rect(x, y - 14, 2, 14, "#2d201b") for x in range(70 + row * 90, WIDTH, 180)]

    clock = (
        '<circle cx="732" cy="58" r="31" fill="#14141c"/><circle cx="732" cy="58" r="26" fill="#f1e7d3"/>'
        + rect(730, 40, 4, 20, "#2b1d16", 'class="minute"')
        + rect(730, 46, 4, 14, "#8a3b2a", 'class="hour"')
        + rect(729, 55, 6, 6, "#2b1d16")
    )

    monitor, monitor_style = room_monitor(data["commits"])
    style = monitor_style + (
        # 48 s day and night cycle
        ".sky{animation:sky 48s linear infinite}"
        "@keyframes sky{0%,34%{fill:#0b1a3a}42%{fill:#ef8f62}50%,82%{fill:#79c0ff}90%{fill:#d9705a}100%{fill:#0b1a3a}}"
        ".stars,.moon{animation:night 48s linear infinite}"
        "@keyframes night{0%,34%{opacity:1}44%,90%{opacity:0}100%{opacity:1}}"
        ".sun,.cloud{opacity:0;animation:day 48s linear infinite}"
        "@keyframes day{0%,40%{opacity:0;transform:translateY(40px)}52%,82%{opacity:1;transform:translateY(0)}92%,100%{opacity:0;transform:translateY(40px)}}"
        ".cloud{animation-name:drift}"
        "@keyframes drift{0%,40%{opacity:0;transform:translateX(-30px)}52%{opacity:.95}82%{opacity:.95}92%,100%{opacity:0;transform:translateX(70px)}}"
        ".twinkle{animation:twinkle 3.2s steps(2) infinite}@keyframes twinkle{50%{opacity:.25}}"
        ".glow{animation:glow 5s ease-in-out infinite}@keyframes glow{50%{fill-opacity:.7}}"
        ".led{opacity:.25;animation:led 1s steps(1) infinite}@keyframes led{0%{opacity:1}40%{opacity:.25}}"
        ".wave{animation:wave 1.6s linear infinite}@keyframes wave{to{transform:translateX(24px)}}"
        ".steam{opacity:0;animation:steam 2.4s ease-out infinite}"
        "@keyframes steam{20%{opacity:.7}100%{opacity:0;transform:translateY(-22px)}}"
        ".zzz{animation:zzz 3s ease-in-out infinite}@keyframes zzz{50%{opacity:.2;transform:translateY(-6px)}}"
        ".tail{animation:tail 4s steps(2) infinite}@keyframes tail{50%{transform:translateY(-5px)}}"
        ".minute,.hour{transform-origin:732px 58px;animation:spin 60s linear infinite}"
        ".hour{transform:rotate(120deg);animation:hour 720s linear infinite}"
        "@keyframes spin{to{transform:rotate(360deg)}}"
        "@keyframes hour{from{transform:rotate(120deg)}to{transform:rotate(480deg)}}"
    )

    body = (
        defs
        + '<g clip-path="url(#room)" shape-rendering="crispEdges">'
        + "".join(wall)
        + "".join(floor)
        + room_window()
        + f'<g shape-rendering="geometricPrecision">{room_sign()}{clock}</g>'
        + monitor
        + room_shelves(data["languages"])
        + room_furniture()
        + "</g>"
    )
    label = f"Pixel art studio of {PROFILE['name']}, {PROFILE['headline']}, with recent commits on the monitor"
    return svg(WIDTH, height, label, body, style)


# ---------------------------------------------------------------- panels

def build_avatar():
    # Embedded because an SVG shown through <img> cannot load other files.
    picture = base64.b64encode((ROOT / "scripts" / "avatar.jpeg").read_bytes()).decode()
    body = rect(0, 0, 144, 144, PANEL) + rect(1.5, 1.5, 141, 141, "none", f'stroke="{WHITE}" stroke-width="3"')
    body += f'<image x="8" y="8" width="128" height="128" href="data:image/jpeg;base64,{picture}"/>'
    return svg(144, 144, PROFILE["name"], body)


def build_tab(title, hint):
    """A clickable tab header.

    It has a height but no width or viewBox, so it takes the width the README gives it
    and its text keeps one size on every screen.
    The media queries see the width of the image itself, not of the page.
    """
    label = escape(title.capitalize())
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" height="44" role="img" aria-label="{label}">'
        f"<title>{label}</title>"
        "<style>@media (max-width:560px){.hint{display:none}}"
        "@media (max-width:310px){.title{transform:scale(.8);transform-origin:24px 22px}}</style>"
        + rect(0, 0, "100%", "100%", PANEL, f'rx="12" stroke="{BORDER}" stroke-width="2"')
        + rect(1, 8, 4, 28, GREEN)
        + f'<g class="title">{pixel_text(24, 15, f"> {title}", 2, GREEN)}</g>'
        + text("100%", 27, hint, 13, MUTED, MONO, extra='class="hint" dx="-22" text-anchor="end"')
        + "</svg>\n"
    )


def build_stats(data):
    height = 92
    stats = [
        (f"{data['total']:,}", "CONTRIBUTIONS"),
        (f"{data['best']}D", "BEST STREAK"),
        (f"{data['stars']:,}", "STARS"),
        (f"{data['repos']:,}", "PUBLIC REPOS"),
    ]
    out = [panel(WIDTH, height)]
    for index, (value, name) in enumerate(stats):
        x = 38 + index * 208
        out.append(pixel_text(x, 20, value, 4, WHITE))
        out.append(pixel_text(x, 60, name, 2, MUTED))
    label = ", ".join(f"{name.lower()}: {value}" for value, name in stats)
    return svg(WIDTH, height, label, "".join(out))


def build_header(title):
    height = 48
    start = 8 + text_width(f"> {title}", 3) + 18
    body = pixel_text(8, 14, f"> {title}", 3, GREEN) + (
        f'<path d="M{start} 25H{WIDTH - 6}" stroke="#6e7781" stroke-width="2" stroke-dasharray="6 7"/>'
    )
    return svg(WIDTH, height, title.title(), body)


ICONS = {
    "terminal": ["............", "############", "#..........#", "#.#........#", "#..#.......#", "#...#......#",
                 "#..#.......#", "#.#..++++..#", "#..........#", "#..........#", "############", "............"],
    "lock": ["............", "....####....", "...#....#...", "...#....#...", "...#....#...", "..########..",
             "..########..", "..###++###..", "..###++###..", "..####+###..", "..########..", "............"],
    "network": ["##..........", "##++........", "..++##......", "....##++....", "..++..++....", "##++....++##",
                "##++....++##", "..++..++....", "....##++....", "..++##......", "##++........", "##.........."],
    "chip": ["...+.++.+...", "...+.++.+...", "..########..", "+++######+++", "..##++++##..", "+++#++++#+++",
             "+++#++++#+++", "..##++++##..", "+++######+++", "..########..", "...+.++.+...", "...+.++.+..."],
}


def build_card(project):
    width, height = 412, 180
    colour = project["color"]
    out = [panel(width, height), rect(16, 40, 100, 100, colour, 'rx="8" fill-opacity=".16"')]
    for row, line in enumerate(ICONS[project["icon"]]):
        for col, cell in enumerate(line):
            if cell != ".":
                opacity = "1" if cell == "#" else ".55"
                out.append(rect(24 + col * 7, 48 + row * 7, 7, 7, colour, f'fill-opacity="{opacity}"'))
    out.append(text(132, 42, project["title"], 16, WHITE, MONO, 700))
    lines = wrap(project["description"], 36)
    if len(lines) > 4:
        raise ValueError(f"description too long for card '{project['id']}'")
    for index, line in enumerate(lines):
        out.append(text(132, 69 + index * 19, line, 13, MUTED))
    out.append(text(132, 156, project["badge"], 12, GREEN, MONO, 700))
    out.append(text(396, 156, project["tag"], 11, BODY, MONO, extra='text-anchor="end"'))
    label = f"{project['title']}: {project['description']} ({project['badge']})"
    return svg(width, height, label, "".join(out))


def build_activity(data):
    height = 226
    weeks = data["weeks"][-53:]
    left = (WIDTH - (len(weeks) * 14 - 3)) // 2
    out = [panel(WIDTH, height)]

    previous_month, last_label = None, -3
    for column, week in enumerate(weeks):
        first = date.fromisoformat(week["contributionDays"][0]["date"])
        if first.month != previous_month:
            if column - last_label >= 3 and column < len(weeks) - 2:
                out.append(text(left + column * 14, 32, first.strftime("%b"), 11, MUTED, MONO))
                last_label = column
            previous_month = first.month
        for day in week["contributionDays"]:
            row = (date.fromisoformat(day["date"]).weekday() + 1) % 7  # Sunday on top
            colour = LEVELS[day["contributionLevel"]]
            out.append(rect(left + column * 14, 40 + row * 14, 11, 11, colour, 'rx="2"'))

    figures = [
        ("CURRENT STREAK", f"{data['current']} {'day' if data['current'] == 1 else 'days'}"),
        ("ACTIVE DAYS", f"{data['active']} days"),
        ("BUSIEST DAY", f"{data['busiest']} contributions"),
    ]
    for index, (name, value) in enumerate(figures):
        x = left + index * 260
        out.append(text(x, 167, name, 11, MUTED, MONO, extra='letter-spacing="1.5"'))
        out.append(text(x, 194, value, 21, WHITE, weight=800))
    label = f"{data['total']:,} contributions in the past year; " + ", ".join(
        f"{name.lower()} {value}" for name, value in figures
    )
    return svg(WIDTH, height, label, "".join(out))


BUTTON_ICONS = {
    "linkedin": ["##..........", "##..........", "............", "##..##.###..", "##..########", "##..###..###",
                 "##..##....##", "##..##....##", "##..##....##", "##..##....##"],
    "website": ["...######...", ".##.#..#.##.", ".#..#..#..#.", "############", "#...#..#...#", "############",
                ".#..#..#..#.", ".##.#..#.##.", "...######...", "............"],
    "email": ["############", "##........##", "#.#......#.#", "#..#....#..#", "#...#..#...#", "#....##....#",
              "#..........#", "#..........#", "############", "............"],
    "instagram": [".##########.", "#..........#", "#.......##.#", "#...####...#", "#..#....#..#", "#..#....#..#",
                  "#...####...#", "#..........#", "#..........#", ".##########."],
}


def build_button(contact):
    width, height = 164, 42
    label = contact["label"]
    start = (width - (24 + 10 + text_width(label, 2))) // 2
    out = [panel(width, height)]
    for row, line in enumerate(BUTTON_ICONS[contact["id"]]):
        out += [rect(start + col * 2, 11 + row * 2, 2, 2, GREEN) for col, cell in enumerate(line) if cell == "#"]
    out.append(pixel_text(start + 34, 14, label, 2, WHITE))
    return svg(width, height, label.title(), "".join(out))


# ---------------------------------------------------------------- README tabs

def unlinked(name, attributes):
    """An image that a click does not open: GitHub links bare images to their file, but not ones in an <a>."""
    return f'<a name="studio-{name}"><img {attributes} /></a>'


def tab_sections():
    """(id, title, hint, body) for each tab. The first one starts open."""
    about = "\n\n".join([
        unlinked("avatar", 'src="assets/avatar.svg" width="132" align="right" alt=""'),
        f"**{PROFILE['name']}**",
        " ".join(PROFILE["about"]),
        f"<sub>{escape(PROFILE['meta'])}</sub><br clear=\"all\" />",
    ])
    now = "\n".join(f"- **{item['title']}:** {item['description']}" for item in PROFILE["now"])
    toolbox = "\n\n".join(
        f"**{group['group'].capitalize()}:** " + " ".join(f"`{name}`" for name in group["items"])
        for group in PROFILE["toolbox"]
    )
    picture = unlinked(
        "activity",
        'src="assets/activity.svg" width="830" alt="Contribution activity over the past 12 months with streaks"',
    )
    activity = f'<p align="center">{picture}</p>'
    return [
        ("about", "ABOUT", "who I am", about),
        ("now", "CURRENTLY WORKING ON", "research and builds", now),
        ("toolbox", "TOOLBOX", "languages and tools", toolbox),
        ("activity", "ACTIVITY", "past 12 months", activity),
    ]


def tabs_markdown(sections):
    # Tabs sharing a name close each other. A width below 100% leaves room for the arrow on the same line.
    blocks = []
    for index, (key, title, _, body) in enumerate(sections):
        header = unlinked(
            f"tab-{key}",
            f'src="assets/tab-{key}.svg" width="93%" height="44" align="middle" alt="{title.capitalize()}"',
        )
        blocks.append(
            f'<details name="studio"{" open" if index == 0 else ""}>\n'
            f"<summary>{header}</summary>\n<br />\n\n{body}\n\n</details>"
        )
    return "\n\n".join(blocks)


def update_readme(readme, tabs):
    if readme.count(TABS_START) != 1 or readme.count(TABS_END) != 1:
        raise RuntimeError("README.md needs exactly one pair of tabs markers")
    start = readme.index("\n", readme.index(TABS_START)) + 1
    end = readme.index(TABS_END)
    if end < start:
        raise RuntimeError("README.md tabs markers are in the wrong order")
    return f"{readme[:start]}\n{tabs}\n\n{readme[end:]}"


def main():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN is not set")
    data = summarise(fetch(token))

    files = {
        "studio.svg": build_studio(data),
        "avatar.svg": build_avatar(),
        "stats.svg": build_stats(data),
        "header-projects.svg": build_header("PROJECTS"),
        "activity.svg": build_activity(data),
    }
    files.update({f"card-{p['id']}.svg": build_card(p) for p in PROFILE["projects"]})
    files.update({f"btn-{c['id']}.svg": build_button(c) for c in PROFILE["contacts"]})

    sections = tab_sections()
    for key, title, hint, _ in sections:
        files[f"tab-{key}.svg"] = build_tab(title, hint)
    readme = update_readme(README.read_text(encoding="utf-8"), tabs_markdown(sections))

    ASSETS.mkdir(exist_ok=True)
    for name, content in files.items():
        (ASSETS / name).write_text(content, encoding="utf-8", newline="\n")
    README.write_text(readme, encoding="utf-8", newline="\n")
    print(
        f"wrote {len(files)} files: {data['total']:,} contributions, best streak {data['best']}, "
        f"current {data['current']}, {data['stars']} stars, {data['repos']} public repos, "
        f"{len(data['commits'])} commits on the monitor"
    )


if __name__ == "__main__":
    main()
