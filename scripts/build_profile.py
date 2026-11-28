#!/usr/bin/env python3
"""Build the graphics of the GitHub profile README into assets/.

    pip install -r scripts/requirements.txt
    python scripts/build_profile.py

The words inside the graphics are set below; the rest of the page is plain text in README.md.
Letters are drawn as paths from scripts/fonts/Archivo.ttf, so every browser shows the same text.
Banners that span the page have a second layout for narrow screens, chosen by a media query
inside the SVG (it sees the width the image is shown at).
"""

import io
import random
from html import escape
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONT = ROOT / "scripts" / "fonts" / "Archivo.ttf"

NAME = "Musham Varun"
ROLE = "Software engineer at Cadence"
TAGLINE = ("I model chips in software,", "and speed up software on chips.")

NAVY, PANEL, LINE, TRACK = "#0a0f24", "#10173a", "#2b3670", "#8e98cc"
WHITE, SOFT, DIM = "#f5f6ff", "#c3caf0", "#8e98cc"
VIOLET, CYAN, AMBER, MINT, BLUE = "#9d8cff", "#35d3e8", "#ffb54a", "#5fe0b0", "#7aa2ff"


class Face:
    """One weight and width of the font, drawing text as SVG paths."""

    def __init__(self, width, weight):
        static = instancer.instantiateVariableFont(TTFont(FONT), {"wdth": width, "wght": weight})
        data = io.BytesIO()
        static.save(data)
        self.font = TTFont(io.BytesIO(data.getvalue()))
        self.shaper = hb.Font(hb.Face(data.getvalue()))
        self.units = self.font["head"].unitsPerEm
        self.names = self.font.getGlyphOrder()
        self.glyphs = self.font.getGlyphSet()

    def shape(self, value):
        buffer = hb.Buffer()
        buffer.add_str(value)
        buffer.guess_segment_properties()
        hb.shape(self.shaper, buffer)
        return list(zip(buffer.glyph_infos, buffer.glyph_positions))

    def width(self, value, size):
        return sum(position.x_advance for _, position in self.shape(value)) * size / self.units

    def __call__(self, x, y, value, size, fill, anchor="start"):
        x -= {"start": 0, "middle": 0.5, "end": 1}[anchor] * self.width(value, size)
        paths, advance = [], 0
        for info, position in self.shape(value):
            pen = SVGPathPen(self.glyphs)
            self.glyphs[self.names[info.codepoint]].draw(pen)
            commands = pen.getCommands()
            if commands:
                paths.append(f'<path transform="translate({advance + position.x_offset} {position.y_offset})" d="{commands}"/>')
            advance += position.x_advance
        scale = size / self.units
        return (f'<g fill="{fill}" transform="translate({x:.1f} {y:.1f}) scale({scale:.5f} {-scale:.5f})">'
                f'{"".join(paths)}</g>')


DISPLAY = Face(118, 760)
BOLD = Face(100, 650)
TEXT = Face(100, 430)


def rect(x, y, w, h, fill, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"{" " + extra if extra else ""}/>'


def svg(width, height, label, body, style="", narrow_below=None):
    if narrow_below:
        style += f".narrow{{display:none}}@media (max-width:{narrow_below}px){{.wide{{display:none}}.narrow{{display:inline}}}}"
    if "animation" in style:
        style += "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
    style = f"<style>{style}</style>" if style else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
            f'role="img" aria-label="{escape(label)}"><title>{escape(label)}</title>{style}{body}</svg>\n')


# ---------------------------------------------------------------- banner: work placed on an FPGA fabric

def hero():
    """Loosely a Zynq floorplan: the processor block holds the name, the work is placed in the fabric around it."""
    width, height = 830, 360
    chooser = random.Random(7)  # the same placement on every build
    regions = [  # (colour, label, areas of the fabric)
        (VIOLET, "Encrypted computing", [(490, 24, 320, 70), (560, 94, 250, 40)]),
        (CYAN, "ML accelerators", [(620, 156, 190, 100), (540, 256, 270, 80)]),
        (AMBER, "Chip modelling", [(24, 254, 250, 80), (274, 284, 110, 50)]),
    ]
    block = (24, 24, 424, 206)

    fabric, placed = [], {}
    for column, x in enumerate(range(14, width - 10, 10)):
        kind = "bram" if column % 13 == 6 else "dsp" if column % 13 == 11 else "slice"
        pitch, size, base = {"slice": (10, 7, "#151d44"), "bram": (30, 27, "#1b2656"), "dsp": (20, 17, "#211f55")}[kind]
        for y in range(14, height - size - 4, pitch):
            bx, by, bw, bh = block
            if bx - 8 < x + 7 and x < bx + bw + 1 and by - 8 < y + size and y < by + bh + 1:
                continue
            fabric.append(rect(x, y, 7, size, base, 'rx="1"'))
            for index, (colour, _, areas) in enumerate(regions):
                inside = any(ax <= x < ax + aw - 4 and ay <= y < ay + ah - 4 for ax, ay, aw, ah in areas)
                if inside and chooser.random() < 0.86:
                    step = index * 4 + chooser.randrange(4)
                    opacity = chooser.choice((0.24, 0.34, 0.48, 0.72))
                    placed.setdefault(step, []).append(rect(x, y, 7, size, colour, f'rx="1" fill-opacity="{opacity}"'))

    body = [f'<clipPath id="frame"><rect width="{width}" height="{height}" rx="14"/></clipPath><g clip-path="url(#frame)">',
            rect(0, 0, width, height, NAVY), *fabric,
            f'<path d="M466 0V{height}M0 242H{width}" stroke="{LINE}" fill="none" opacity=".55"/>']
    body += [f'<g class="place" style="animation-delay:{0.2 + step * 0.13:.2f}s">{"".join(cells)}</g>'
             for step, cells in sorted(placed.items())]

    wide = []
    routes = [(VIOLET, "M448 62H472V50H490"), (CYAN, "M448 170H508V206H620"), (AMBER, "M150 230V254")]
    for index, (colour, path) in enumerate(routes):
        wide.append(f'<path class="route" style="animation-delay:{1.8 + index * 0.25:.2f}s" d="{path}" pathLength="100" '
                    f'fill="none" stroke="{colour}" stroke-width="2.5"/>')
        wide.append(f'<path class="pulse" style="animation-delay:{3 + index * 0.9:.1f}s" d="{path}" pathLength="100" '
                    f'fill="none" stroke="{WHITE}" stroke-width="3.5" stroke-linecap="round" opacity="0"/>')
    wide.append(rect(*block, PANEL, f'rx="8" stroke="{LINE}" stroke-width="1.5"'))
    wide.append(DISPLAY(50, 90, NAME, 39, WHITE))
    wide.append(BOLD(51, 124, ROLE, 18, SOFT))
    wide.append(TEXT(51, 171, TAGLINE[0], 21, WHITE) + TEXT(51, 200, TAGLINE[1], 21, WHITE))
    for colour, label, areas in regions:
        ax, ay, aw, ah = areas[0]
        pill = round(BOLD.width(label, 15) + 40)
        x, y = (ax + 12, ay + ah / 2 - 12) if colour == AMBER else (round(ax + aw - pill - 12), ay + ah / 2 - 15)
        wide.append(rect(x, y, pill, 30, NAVY, f'rx="15" stroke="{colour}" stroke-width="1.5"'))
        wide.append(f'<circle cx="{x + 16}" cy="{y + 15}" r="4.5" fill="{colour}"/>')
        wide.append(BOLD(x + 28, y + 20.5, label, 15, WHITE))

    narrow = [rect(20, 20, 790, 276, PANEL, f'rx="14" stroke="{LINE}" stroke-width="3"'),
              DISPLAY(52, 108, NAME, 72, WHITE), BOLD(54, 160, ROLE, 38, SOFT),
              TEXT(54, 220, TAGLINE[0], 40, WHITE), TEXT(54, 270, TAGLINE[1], 40, WHITE)]

    body += [f'<g class="wide">{"".join(wide)}</g>', f'<g class="narrow">{"".join(narrow)}</g>', "</g>"]
    style = (
        ".place{animation:place .5s ease-out both}@keyframes place{from{opacity:0}}"
        ".route{stroke-dasharray:100;animation:route .7s ease-out both}@keyframes route{from{stroke-dashoffset:100}}"
        ".pulse{stroke-dasharray:.1 220;animation:pulse 5s linear infinite}"
        "@keyframes pulse{0%{opacity:1;stroke-dashoffset:.2}35%{opacity:1;stroke-dashoffset:-100}"
        "36%,100%{opacity:0;stroke-dashoffset:-100}}"
    )
    label = f"{NAME}. {ROLE}. {' '.join(TAGLINE)}"
    return svg(width, height, label, "".join(body), style, narrow_below=520)


# ---------------------------------------------------------------- results: run time drawn to scale

def results():
    width, height = 830, 268
    rows = [  # (colour, title, short title, detail, speed-up)
        (VIOLET, "Fully homomorphic encryption", "Encryption (FHE)", "Pipelined accelerator on a PYNQ-Z2 FPGA", 70),
        (CYAN, "Machine learning", "Machine learning", "Verilog accelerator built around parallel data flow", 500),
    ]
    wide, narrow = [], []
    for index, (colour, title, short, detail, speed) in enumerate(rows):
        top = 26 + index * 120
        # The software bar is one unit of run time; the FPGA bar is 1/speed of it.
        bar = 470
        wide.append(BOLD(28, top + 20, title, 18, WHITE) + TEXT(28, top + 43, detail, 13.5, DIM))
        wide.append(TEXT(28, top + 74, "software", 13, DIM) + TEXT(28, top + 98, "FPGA", 13, colour))
        wide.append(rect(100, top + 64, bar, 12, TRACK, 'rx="2" class="run"'))
        wide.append(rect(100, top + 88, round(max(bar / speed, 1.5), 2), 12, colour))
        wide.append(DISPLAY(802, top + 70, f"{speed}×", 56, colour, "end"))
        wide.append(TEXT(802, top + 96, "faster than software", 13.5, SOFT, "end"))

        top = index * 134
        bar = 360
        narrow.append(BOLD(28, top + 48, short, 36, WHITE))
        narrow.append(TEXT(28, top + 86, "software", 26, DIM) + TEXT(28, top + 117, "FPGA", 26, colour))
        narrow.append(rect(160, top + 69, bar, 20, TRACK, 'rx="3" class="run"'))
        narrow.append(rect(160, top + 100, round(max(bar / speed, 2.5), 2), 20, colour))
        narrow.append(DISPLAY(808, top + 103, f"{speed}×", 80, colour, "end"))

    body = (rect(0, 0, width, height, NAVY, 'rx="14"')
            + f'<g class="wide">{"".join(wide)}{rect(28, 134, width - 56, 1, LINE)}</g>'
            + f'<g class="narrow">{"".join(narrow)}{rect(28, 133, width - 56, 2, LINE)}</g>')
    # A short race, then a long hold on the full bar so the comparison reads correctly.
    style = (".run{transform-box:fill-box;transform-origin:left;animation:run 10s linear infinite}"
             "@keyframes run{from{transform:scaleX(0)}35%,100%{transform:scaleX(1)}}")
    label = "Run time on an FPGA compared with software: " + "; ".join(
        f"{title.lower()} {speed} times faster" for _, title, _, _, speed in rows)
    return svg(width, height, label, body, style, narrow_below=520)


# ---------------------------------------------------------------- open-source projects

def card(title, subtitle, body, label):
    width, height = 412, 232
    head = rect(0, 0, width, height, NAVY, 'rx="14"') + BOLD(22, 36, title, 18, WHITE) + TEXT(22, 59, subtitle, 13.5, DIM)
    return svg(width, height, label, head + body)


def vsoc():
    steps = [("Your pynq script, unchanged", WHITE), ("DPI-C bridge and DDR model", AMBER),
             ("Vivado design running in xsim", CYAN)]
    body = []
    for index, (name, colour) in enumerate(steps):
        y = 80 + index * 49
        body.append(rect(22, y, 368, 34, PANEL, f'rx="6" stroke="{colour}" stroke-opacity=".65"'))
        body.append(BOLD(206, y + 22, name, 14, colour, "middle"))
        if index < 2:
            body.append(f'<path d="M206 {y + 34}v15" stroke="{SOFT}" stroke-width="2" stroke-dasharray="4 3"/>')
    return card("VSoC Platform", "A virtual PYNQ-Z2 for when the board is away", "".join(body),
                "VSoC Platform: an unchanged pynq script runs through a DPI-C bridge against a Vivado design in xsim")


def simplerisc():
    stages = [("IF", "fetch", VIOLET), ("OF", "r2=4 r3=5", BLUE), ("EX", "4 + 5", CYAN),
              ("MA", "no access", MINT), ("RW", "r1 = 9", AMBER)]
    body = [BOLD(206, 96, "add r1, r2, r3", 17, WHITE, "middle")]
    for index, (stage, value, colour) in enumerate(stages):
        x = 22 + index * 75.5
        body.append(rect(x, 112, 66, 40, colour, 'rx="6"') + BOLD(x + 33, 138, stage, 17, NAVY, "middle"))
        body.append(TEXT(x + 33, 172, value, 12.5, SOFT, "middle"))
        if index < 4:
            body.append(f'<path d="M{x + 68} 132h6" stroke="{SOFT}" stroke-width="2"/>')
    body.append(TEXT(22, 210, "Reworked from an IIT Delhi original", 12.5, DIM))
    return card("SimpleRISC Emulator", "Watch each instruction pass through five stages", "".join(body),
                "SimpleRISC Emulator: each instruction shown through five stages; reworked from an IIT Delhi original")


# ---------------------------------------------------------------- current work, as a handshake waveform

def working_on():
    """An AXI-Stream style handshake: each area of work is one data beat, moved when ready rises."""
    width, height = 830, 168
    beats = [("Edge AI on FPGAs", CYAN), ("Reliable AI hardware", MINT),
             ("Encrypted computing", VIOLET), ("Modelling and tools", AMBER)]
    left, cycle = 92, 89.5
    edge = lambda i: left + i * cycle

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
        return (f'<path d="M{x} {middle}L{x + notch} {y}H{x + w - notch}L{x + w} {middle}'
                f'L{x + w - notch} {y + h}H{x + notch}Z" fill="{colour}" fill-opacity=".13" stroke="{colour}" stroke-width="1.5"/>')

    wide = [f'<path d="M{edge(i)} 12V156" stroke="{LINE}" stroke-dasharray="3 4"/>' for i in range(9)]
    for y, name in ((35, "clk"), (65, "valid"), (95, "ready"), (138, "data")):
        wide.append(TEXT(24, y, name, 14, DIM))
    clock = f"M{left} 38" + "".join(f"V22H{edge(i) + cycle / 2}V38H{edge(i + 1)}" for i in range(8))
    wide.append(f'<path d="{clock}" fill="none" stroke="{SOFT}" stroke-width="1.5"/>')
    wide.append(level(52, [1] * 8, TRACK) + level(82, [0, 1] * 4, TRACK))
    narrow = []
    for index, (name, colour) in enumerate(beats):
        x, w = edge(index * 2), cycle * 2
        wide.append(bus(x, 114, w, 38, colour, 7) + BOLD(x + w / 2, 138, name, 14, WHITE, "middle"))
        x, y = 16 + (index % 2) * 402, 14 + (index // 2) * 76
        narrow.append(bus(x, y, 396, 64, colour, 12) + BOLD(x + 198, y + 42, name, 31, WHITE, "middle"))

    body = (rect(0, 0, width, height, NAVY, 'rx="14"')
            + f'<g class="wide">{"".join(wide)}</g><g class="narrow">{"".join(narrow)}</g>')
    label = "Working on now: " + ", ".join(name for name, _ in beats)
    return svg(width, height, label, body, narrow_below=520)


def main():
    files = {
        "hero.svg": hero(),
        "results.svg": results(),
        "vsoc.svg": vsoc(),
        "simplerisc.svg": simplerisc(),
        "working-on.svg": working_on(),
    }
    ASSETS.mkdir(exist_ok=True)
    for name, content in files.items():
        (ASSETS / name).write_text(content, encoding="utf-8", newline="\n")
        print(f"{name}: {len(content) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
