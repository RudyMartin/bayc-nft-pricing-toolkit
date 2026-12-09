"""Story-2 card: BAYC #6452 — what was knowable at 17:00 UTC."""
from PIL import Image, ImageDraw, ImageFont

W, H = 1600, 800
img = Image.new("RGB", (W, H), (252, 251, 247))
d = ImageDraw.Draw(img)

INK = (30, 32, 36)
GREY = (110, 112, 118)
FAINT = (215, 212, 204)
KNOW = (0, 105, 130)      # teal — evidence
FUTURE = (150, 140, 160)  # muted violet — not yet knowable
DECIDE = (190, 60, 40)    # red — the decision instant

F_TITLE = ImageFont.truetype("segoeuib.ttf", 40)
F_SUB = ImageFont.truetype("segoeui.ttf", 27)
F_HEAD = ImageFont.truetype("segoeuib.ttf", 26)
F_TXT = ImageFont.truetype("segoeui.ttf", 27)
F_SMALL = ImageFont.truetype("segoeui.ttf", 23)

x0, y = 90, 70
d.text((x0, y), "Could you have known? — BAYC #6452, Dec 3 2026", font=F_TITLE, fill=INK)
d.text((x0, y + 55), "a bid reviewed at 17:00 UTC · the resale hasn't happened yet — it cannot be evidence", font=F_SUB, fill=GREY)

# timeline geometry: 15:00 -> 21:00 UTC
T0, T1 = 15 * 60, 21 * 60          # minutes
LX0, LX1 = 130, W - 130            # axis pixel range
AY = 430                            # axis y


def tx(minutes):
    return LX0 + (LX1 - LX0) * (minutes - T0) / (T1 - T0)


# known region (up to 17:00): light teal wash above axis; future: hatched grey
d.rectangle([LX0, AY - 190, tx(17 * 60), AY - 10], fill=(228, 238, 240))
d.rectangle([tx(17 * 60), AY - 190, LX1, AY - 10], fill=(240, 237, 243))

# axis
d.line([(LX0, AY), (LX1, AY)], fill=INK, width=3)
for hh in range(15, 22):
    x = tx(hh * 60)
    d.line([(x, AY - 8), (x, AY + 8)], fill=INK, width=2)
    lbl = f"{hh}:00"
    d.text((x - d.textlength(lbl, font=F_SMALL) / 2, AY + 18), lbl, font=F_SMALL, fill=GREY)

# region labels
d.text((LX0 + 10, AY - 182), "KNOWABLE — trades the tape could have shown you", font=F_SMALL, fill=KNOW)
lbl = "FUTURE — not yet evidence"
d.text((LX1 - 10 - d.textlength(lbl, font=F_SMALL), AY - 182), lbl, font=F_SMALL, fill=FUTURE)


def event(x, dy, color, title, detail):
    """Marker on axis at x, label block above at dy."""
    d.ellipse([x - 9, AY - 9, x + 9, AY + 9], fill=color)
    d.line([(x, AY - 9), (x, AY + dy + 46)], fill=color, width=2)
    ty = AY + dy
    d.text((x - 140, ty), title, font=F_HEAD, fill=color)
    d.text((x - 140, ty + 36), detail, font=F_SMALL, fill=GREY)


# 16:16 fill — knowable
event(tx(16 * 60 + 16), -140, KNOW, "16:16 — batch fill", "5.73 ETH · counts IF your feed captured it")
# 18:55 resale — future
event(tx(18 * 60 + 55), -140, FUTURE, "18:55 — resale", "6.45 ETH · outside the evidence at 17:00")

# 17:00 decision line
xd = tx(17 * 60)
d.line([(xd, AY - 200), (xd, AY + 60)], fill=DECIDE, width=3)
d.ellipse([xd - 7, AY - 7, xd + 7, AY + 7], fill=DECIDE)
d.text((xd - 105, AY - 245), "17:00 — your bid", font=F_HEAD, fill=DECIDE)

# below-axis annotations
d.text((LX0, AY + 90), "a bitemporal graph tracks two clocks:", font=F_TXT, fill=INK)
d.text((LX0, AY + 132), "when the trade happened  ·  when the data became available to you", font=F_TXT, fill=GREY)

# footer rule + takeaway
fy = AY + 210
d.line([(x0, fy), (W - 90, fy)], fill=INK, width=2)
d.text((x0, fy + 20), "most backtests quietly use the 6.45 resale — that's hindsight bias, shipped as a feature",
       font=F_SUB, fill=GREY)
d.text((x0, fy + 64), "github.com/RudyMartin/bayc-nft-pricing-toolkit",
       font=ImageFont.truetype("consola.ttf", 24), fill=CLOUD if (CLOUD := (95, 60, 145)) else GREY)

img.save("output/story2_timeline.png")
print("saved output/story2_timeline.png")
