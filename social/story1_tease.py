"""Story-1 tease card: pose the question, don't answer it."""
from PIL import Image, ImageDraw, ImageFont

W, H = 1600, 800
img = Image.new("RGB", (W, H), (252, 251, 247))
d = ImageDraw.Draw(img)

INK = (30, 32, 36)
GREY = (110, 112, 118)
TEAL = (0, 105, 130)
VIOLET = (95, 60, 145)
RED = (190, 60, 40)

F_TITLE = ImageFont.truetype("segoeuib.ttf", 96)
F_BIG = ImageFont.truetype("segoeuib.ttf", 72)
F_SUB = ImageFont.truetype("segoeui.ttf", 32)
F_TXT = ImageFont.truetype("segoeui.ttf", 30)
F_MONO = ImageFont.truetype("consola.ttf", 26)
F_SMALL = ImageFont.truetype("segoeui.ttf", 24)

x0, y = 90, 70

# the prices
d.text((x0, y), "5.73 ETH", font=F_TITLE, fill=TEAL)
d.text((x0 + 490, y + 10), "→", font=F_BIG, fill=GREY)
d.text((x0 + 640, y), "6.45 ETH", font=F_TITLE, fill=VIOLET)
d.text((x0, y + 120), "the same ape · the same afternoon · 2 h 39 m apart", font=F_SUB, fill=INK)

# timeline strip: 16:16 · 17:00 · 18:55
TY = 430
T0, T1 = 16 * 60, 19 * 60 + 30   # minutes
LX0, LX1 = 200, W - 200


def tx(m):
    return LX0 + (LX1 - LX0) * (m - T0) / (T1 - T0)


d.line([(LX0, TY), (LX1, TY)], fill=INK, width=3)

marks = [
    (16 * 60 + 16, TEAL, "16:16", "fill — 5.73 ETH"),
    (17 * 60, RED, "17:00", "your bid reviewed"),
    (18 * 60 + 55, VIOLET, "18:55", "resale — 6.45 ETH"),
]
for m, col, tt, lab in marks:
    x = tx(m)
    d.ellipse([x - 10, TY - 10, x + 10, TY + 10], fill=col)
    tw = d.textlength(tt, font=F_TXT)
    d.text((x - tw / 2, TY + 26), tt, font=F_TXT, fill=col)
    lw = d.textlength(lab, font=F_SMALL)
    d.text((x - lw / 2, TY + 62), lab, font=F_SMALL, fill=GREY)

# the question mark hovering at 17:00
qx = tx(17 * 60)
d.line([(qx, TY - 220), (qx, TY - 14)], fill=RED, width=3)
qfont = ImageFont.truetype("segoeuib.ttf", 130)
qw = d.textlength("?", font=qfont)
d.text((qx - qw / 2, TY - 350), "?", font=qfont, fill=RED)

# question line + footer
q = "which of those numbers were you allowed to use?"
QF = ImageFont.truetype("segoeuib.ttf", 54)
d.text(((W - d.textlength(q, font=QF)) / 2, TY + 140), q, font=QF, fill=INK)
repo = "github.com/RudyMartin/bayc-nft-pricing-toolkit"
d.text(((W - d.textlength(repo, font=F_MONO)) / 2, TY + 235), repo, font=F_MONO, fill=VIOLET)

img.crop((0, 0, W, TY + 290)).save("output/story1_tease.png")
print("saved output/story1_tease.png")
