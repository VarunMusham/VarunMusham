"""A 5x7 bitmap font drawn as SVG paths, so text looks the same on every device.

Each glyph is five column bytes (bit 0 = top row), covering printable ASCII.
"""

_HEX = (
    "0000000000 00005F0000 0007000700 147F147F14 242A7F2A12 2313086462 "  # space ! " # $ %
    "3649552250 0005030000 001C224100 0041221C00 082A1C2A08 08083E0808 "  # & ' ( ) * +
    "0050300000 0808080808 0060600000 2010080402 3E5149453E 00427F4000 "  # , - . / 0 1
    "4261514946 2141454B31 1814127F10 2745454539 3C4A494930 0171090503 "  # 2 3 4 5 6 7
    "3649494936 064949291E 0036360000 0056360000 0008142241 1414141414 "  # 8 9 : ; < =
    "4122140800 0201510906 324979413E 7E1111117E 7F49494936 3E41414122 "  # > ? @ A B C
    "7F4141221C 7F49494941 7F09090101 3E41415132 7F0808087F 00417F4100 "  # D E F G H I
    "2040413F01 7F08142241 7F40404040 7F0204027F 7F0408107F 3E4141413E "  # J K L M N O
    "7F09090906 3E4151215E 7F09192946 4649494931 01017F0101 3F4040403F "  # P Q R S T U
    "1F2040201F 7F2018207F 6314081463 0304780403 6151494543 00007F4141 "  # V W X Y Z [
    "0204081020 41417F0000 0402010204 4040404040 0001020400 2054545478 "  # \ ] ^ _ ` a
    "7F48444438 3844444420 384444487F 3854545418 087E090102 081454543C "  # b c d e f g
    "7F08040478 00447D4000 2040443D00 007F102844 00417F4000 7C04180478 "  # h i j k l m
    "7C08040478 3844444438 7C14141408 081414187C 7C08040408 4854545420 "  # n o p q r s
    "043F444020 3C4040207C 1C2040201C 3C4030403C 4428102844 0C5050503C "  # t u v w x y
    "4464544C44 0008364100 00007F0000 0041360800 0808080808"  # z { | } ~
)
_GLYPHS = [bytes.fromhex(chunk) for chunk in _HEX.split()]
assert len(_GLYPHS) == 95, "font table must cover ASCII 32..126"


def text_width(text, scale):
    return max(len(text) * 6 - 1, 0) * scale


def pixel_text(x, y, text, scale, fill, anchor="start"):
    """Return one <path> element. (x, y) is the top-left, or top-middle/right with anchor."""
    if anchor == "middle":
        x -= text_width(text, scale) / 2
    elif anchor == "end":
        x -= text_width(text, scale)

    columns = []
    for char in text:
        code = ord(char) - 32
        columns.extend(_GLYPHS[code] if 0 <= code < 95 else _GLYPHS[ord("?") - 32])
        columns.append(0)

    parts = []
    for row in range(8):
        start = None
        for col, bits in enumerate(columns + [0]):
            on = bits >> row & 1
            if on and start is None:
                start = col
            elif not on and start is not None:
                width = (col - start) * scale
                parts.append(
                    f"M{x + start * scale:g} {y + row * scale:g}h{width:g}v{scale:g}h{-width:g}z"
                )
                start = None
    return f'<path fill="{fill}" d="{"".join(parts)}"/>'
