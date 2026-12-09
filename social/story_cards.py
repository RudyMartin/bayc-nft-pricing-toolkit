"""Story cards: tweet-1 hook + tweet-3 T1-T4 composite. Same paper style."""
from PIL import Image, ImageDraw, ImageFont

PAPER = (252, 251, 247)
INK = (30, 32, 36)
GREY = (110, 112, 118)
TEAL = (0, 105, 130)
VIOLET = (95, 60, 145)

F_TITLE = ImageFont.truetype("segoeuib.ttf", 44)
F_SUB = ImageFont.truetype("segoeui.ttf", 27)
F_LABEL = ImageFont.truetype("segoeuib.ttf", 26)
F_MONO = ImageFont.truetype("consola.ttf", 24)

# ---------- card 1: hook ----------
W, H = 1600, 1400
img = Image.new("RGB", (W, H), PAPER)
d = ImageDraw.Draw(img)
x0, y = 90, 60
d.text((x0, y), "Every number has a receipt.", font=F_TITLE, fill=INK)
d.text((x0, y + 62), "a BAYC pricing model on 90 days of real tape — sales, listings, ETH/USD exposure",
       font=F_SUB, fill=GREY)
d.text((x0, y + 104), "Python graph · bitemporal evidence · snapshot dated 2026-12-08",
       font=F_SUB, fill=GREY)

chart = Image.open("charts/BAYC_30_Day_Trading.png").convert("RGB")
cw = W - 2 * x0
ch = int(chart.height * cw / chart.width)
chart = chart.resize((cw, ch))
cy = y + 170
img.paste(chart, (x0, cy))
d.rectangle([x0, cy, x0 + cw, cy + ch], outline=(200, 198, 190), width=1)

fy = cy + ch + 30
d.line([(x0, fy), (W - 90, fy)], fill=INK, width=2)
d.text((x0, fy + 20), "no vibes — each answer links to an actual sale or an observed listing",
       font=F_SUB, fill=GREY)
d.text((x0, fy + 62), "github.com/RudyMartin/bayc-nft-pricing-toolkit", font=F_MONO, fill=VIOLET)
img.crop((0, 0, W, fy + 110)).save("output/story0_hook.png")

# ---------- card 2: T1-T4 composite ----------
panels = [
    ("charts/BAYC_T1_Bin_Builders.png", "T1 · Bin Builders — theme comps"),
    ("charts/BAYC_T2_Gem_Hunters.png", "T2 · Gem Hunters — rare-trait premiums"),
    ("charts/BAYC_T3_Lot_Scouts.png", "T3 · Lot Scouts — batch-fill selection"),
    ("charts/BAYC_T4_Value_Predictors.png", "T4 · Value Predictors — fair-value bands"),
]
PW, PH = 700, 330          # per-panel size
M, LH = 40, 56             # margin, label strip
W2 = M * 3 + PW * 2
H2 = 210 + LH * 4 + PH * 2 + M * 3 - 40

img2 = Image.new("RGB", (W2, H2), PAPER)
d2 = ImageDraw.Draw(img2)
d2.text((x0, 50), "Four trader lenses, one tape", font=F_TITLE, fill=INK)
d2.text((x0, 112), "the same 90-day snapshot, read four ways", font=F_SUB, fill=GREY)
d2.line([(x0, 168), (W2 - 90, 168)], fill=INK, width=2)

top = 190
for i, (path, label) in enumerate(panels):
    px = M + (i % 2) * (PW + M)
    py = top + (i // 2) * (PH + LH + M)
    d2.text((px, py), label, font=F_LABEL, fill=TEAL if i % 2 == 0 else VIOLET)
    p = Image.open(path).convert("RGB")
    pw = PW
    ph = int(p.height * pw / p.width)
    if ph > PH:
        ph = PH
        pw = int(p.width * ph / p.height)
    p = p.resize((pw, ph))
    img2.paste(p, (px, py + LH - 16))
    d2.rectangle([px, py + LH - 16, px + pw, py + LH - 16 + ph], outline=(200, 198, 190), width=1)

fy2 = H2 - 95
d2.line([(x0, fy2), (W2 - 90, fy2)], fill=INK, width=2)
d2.text((x0, fy2 + 20), "github.com/RudyMartin/bayc-nft-pricing-toolkit", font=F_MONO, fill=VIOLET)
img2.save("output/story3_panels.png")
print("saved story0_hook.png and story3_panels.png", img.size, img2.size)
