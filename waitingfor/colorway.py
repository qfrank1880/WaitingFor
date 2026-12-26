"""Palette of the plum messenger. Build the colour transform once per skin."""
from collections import namedtuple
from functools import lru_cache
from PySide6.QtGui import QImage

Fur = namedtuple("Fur", (
    "tip mid fur root line shine shade rim gleam hollow rose blush edge down soft low seam snow "
    "flare fire red wine contour dark sun light scarlet wisp spark cream silk haze dusk cut ivory peach outline plume"
), defaults=(None,))
ORIGINAL = Fur(
    tip="#452b39", mid="#69404a", fur="#9c6160", root="#593342",
    line="#492b37", shine="#bf8180", shade="#885860", rim="#b97b79",
    gleam="#e6a798", hollow="#813e4a", rose="#dc8984", blush="#ffcfb1",
    edge="#5e3542", down="#fff8e9", soft="#ffe3ce", low="#daa299",
    seam="#b77671", snow="#fff6e7", flare="#ff793f", fire="#f23c28",
    red="#cc1e28", wine="#8a172b", contour="#7b202e", dark="#a31528",
    sun="#ffb058", light="#ff6633", scarlet="#db2427", wisp="#ff4226",
    spark="#ffba77", cream="#fff9e8", silk="#ffe6ce", haze="#e0b1a5",
    dusk="#a76d6a", cut="#b54e3b", ivory="#fff9e9", peach="#f0c5b6",
    outline="#77192a",
)
INK = Fur(
    tip="#231b28", mid="#392934", fur="#56404b", root="#392833",
    line="#201927", shine="#735567", shade="#473648", rim="#6d4e61",
    gleam="#a77a88", hollow="#51293f", rose="#914353", blush="#d69894",
    edge="#382236", down="#fffaf5", soft="#f5e4e3", low="#c296a1",
    seam="#bb8890", snow="#fff8ef", flare="#e55550", fire="#d32939",
    red="#a32237", wine="#421d30", contour="#422130", dark="#731e32",
    sun="#fc9684", light="#e54843", scarlet="#b7263e", wisp="#ce3742",
    spark="#ffb09c", cream="#fff8ee", silk="#f3dfe0", haze="#c697a4",
    dusk="#966377", cut="#b44b51", ivory="#fffdf9", peach="#eacdcc",
    outline="#491f33",
)
CHESTNUT = Fur(
    tip="#401e27", mid="#633134", fur="#86453b", root="#592c2c",
    line="#371d26", shine="#ca7151", shade="#85443b", rim="#b25d41",
    gleam="#f6ab70", hollow="#843139", rose="#e66d58", blush="#ffc792",
    edge="#682733", down="#fff8e4", soft="#ffdfbc", low="#e6a58c",
    seam="#c47d65", snow="#fff4de", flare="#ff8242", fire="#e64024",
    red="#b02921", wine="#66212b", contour="#66212b", dark="#8d2627",
    sun="#ffb767", light="#f75a2b", scarlet="#c22e21", wisp="#f74826",
    spark="#ffd187", cream="#fff8e4", silk="#ffdfbc", haze="#e6a58c",
    dusk="#a55c50", cut="#c65630", ivory="#fff8e4", peach="#f7c8a8",
    outline="#5c2025",
)

# Tail colours are independent of all body and ear materials.
TAILS = {
    "tea": ("发色同调", ("#412c34","#543a42","#704e55","#85626a","#54363c")),
    "umber": ("深焙茶", ("#32232b","#412f37","#553c40","#715048","#37232b")),
    "legacy": ("沿用旧尾色", None),
}


# Channel curves for the layered costume, hair and registered running cels.
# Dark hair uses the first half of the curve. The red channel rises earlier
# in the hakama. Anchor the upper end to preserve skin and paper whites.
NAMES = {"original": "原色 · 21", "ink": "墨茶绯红 · 22", "chestnut": "栗茶朱红 · 22"}
FURS = {"ink": INK, "chestnut": CHESTNUT, "original": ORIGINAL}
STOPS = (0, 32, 64, 96, 128, 160, 192, 216, 240, 255)
CURVES = {
    "ink": (
        (0, 21, 43, 70, 102, 161, 206, 226, 242, 255),
        (0, 23, 43, 72, 110, 151, 190, 216, 240, 255),
        (0, 28, 53, 82, 120, 157, 192, 217, 241, 255),
    ),
    "chestnut": (
        (0, 30, 65, 107, 152, 189, 219, 234, 246, 255),
        (0, 22, 46, 80, 119, 158, 193, 218, 242, 255),
        (0, 19, 40, 67, 100, 141, 182, 210, 235, 255),
    ),
}


@lru_cache(maxsize=2)
def ramps(key):
    def ramp(values):
        return bytes(round(lo+(hi-lo)*i/(b-a))
                     for a,b,lo,hi in zip(STOPS, STOPS[1:], values, values[1:])
                     for i in range(b-a)) + bytes([values[-1]])
    return tuple(map(ramp, CURVES[key]))


@lru_cache(maxsize=128)
def pigment(key, color):
    if key=="original":
        return color
    return "#"+bytes(lut[c] for lut,c in zip(ramps(key),bytes.fromhex(color[1:]))).hex()


def costume(surface, key):
    """Runtime-only skin material, on straight RGBA before Qt premultiplies."""
    if key == "original" or surface.isNull() or not surface.hasAlphaChannel():
        return surface
    surface = surface.convertToFormat(QImage.Format_RGBA8888)
    pixels = surface.bits()
    buf = bytearray(pixels)
    for channel, ramp in enumerate(ramps(key)):
        buf[channel::4] = buf[channel::4].translate(ramp)
    pixels[:] = buf
    return surface
