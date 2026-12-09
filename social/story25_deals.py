"""Story card: the Dec-3 batch flips — row-per-ape, embedded slopes, ETH vs USD."""
import json
import subprocess
from PIL import Image, ImageDraw, ImageFont

out = subprocess.run(["python", "pricing_graph.py", "dec08_snapshot.json", "resales"],
                     capture_output=True, text=True).stdout
rows = [r for r in json.loads(out) if r["bought_day"] == "2026-12-03"]
rows.sort(key=lambda r: r["exit"] - r["entry"], reverse=True)

W, H = 1600, 830
img = Image.new("RGB", (W, H), (252, 251, 247))
d = ImageDraw.Draw(img)

INK = (30, 32, 36)
GREY = (110, 112, 118)
FAINT = (215, 212, 204)
GAIN = (0, 130, 90)
LOSS = (180, 70, 50)
USDL = (160, 60, 130)

F_TITLE = ImageFont.truetype("segoeuib.ttf", 40)
F_SUB = ImageFont.truetype("segoeui.ttf", 27)
F_HEAD = ImageFont.truetype("segoeuib.ttf", 24)
F_TXT = ImageFont.truetype("segoeui.ttf", 27)
F_NUM = ImageFont.truetype("consola.ttf", 25)
F_SMALL = ImageFont.truetype("segoeui.ttf", 22)

x0, y = 90, 60
d.text((x0, y), "The Dec-3 batch: what the flips actually paid", font=F_TITLE, fill=INK)
d.text((x0, y + 55), "10 apes filled by one buyer at 16:16 UTC — 7 resold within 7 days. ETH gain vs. the dollar truth.",
       font=F_SUB, fill=GREY)

# price axis shared across rows
AX0, AX1 = 380, 1030
pmin, pmax = 5.5, 6.7


def px(v):
    return AX0 + (v - pmin) / (pmax - pmin) * (AX1 - AX0)


TOP = 190
ROW = 66

# gridlines + header
for v, lab in ((5.5, "5.5"), (6.0, "6.0"), (6.5, "6.5")):
    xx = px(v)
    d.line([(xx, TOP - 8), (xx, TOP + ROW * 7 + 10)], fill=FAINT, width=1)
    d.text((xx - 14, TOP - 42), lab, font=F_SMALL, fill=GREY)
d.text((AX0 - 150, TOP - 42), "entry → resale, ETH", font=F_HEAD, fill=GREY)
d.text((1080, TOP - 42), "ETH P&L", font=F_HEAD, fill=GREY)
d.text((1260, TOP - 42), "USD P&L", font=F_HEAD, fill=GREY)
d.text((1420, TOP - 42), "held", font=F_HEAD, fill=GREY)
d.line([(x0, TOP - 12), (W - 90, TOP - 12)], fill=INK, width=2)

for i, r in enumerate(rows):
    cy = TOP + i * ROW + ROW // 2
    e, x = r["entry"], r["exit"]
    gain = x - e
    col = GAIN if gain >= 0 else LOSS
    if i:
        d.line([(x0, cy - ROW // 2), (W - 90, cy - ROW // 2)], fill=(235, 233, 226), width=1)
    hold = f"{r['hold_days']*24:.1f} h" if r["hold_days"] < 1 else f"{r['hold_days']:.1f} d"
    d.text((x0, cy - 16), f"#{r['token']}", font=F_TXT, fill=INK)
    # embedded slope
    d.line([(px(e), cy + 10), (px(x), cy - 10)], fill=col, width=4)
    d.ellipse([px(e) - 7, cy + 3, px(e) + 7, cy + 17], fill=col)
    d.ellipse([px(x) - 7, cy - 17, px(x) + 7, cy - 3], fill=col)
    d.text((px(e) - 30, cy + 22), f"{e:.2f}", font=F_SMALL, fill=GREY)
    d.text((px(x) - 30, cy - 42), f"{x:.2f}", font=F_SMALL, fill=INK)
    d.text((1080, cy - 16), f"{'+' if gain>=0 else '−'}{abs(gain):.2f} ETH", font=F_NUM, fill=col)
    usd = r["approx_exit_usd"] - r["approx_entry_usd"]
    d.text((1260, cy - 16), f"{'+' if usd>=0 else '−'}${abs(usd):,.0f}",
           font=F_NUM, fill=USDL if usd < 0 else GREY)
    d.text((1420, cy - 16), hold, font=F_NUM, fill=GREY)

# callout on the 4999 row (ETH up, USD down)
i4999 = next(i for i, r in enumerate(rows) if r["token"] == "4999")
cy49 = TOP + i4999 * ROW + ROW // 2
d.text((1080, cy49 + 16), "ETH fell during the hold →", font=F_SMALL, fill=USDL)

# footer
fy = TOP + ROW * 7 + 30
d.line([(x0, fy), (W - 90, fy)], fill=INK, width=2)
d.text((x0, fy + 18), "best flip: #6452 +0.72 ETH in 2.6 h (+$1,184)  ·  fastest: #3637 +0.62 ETH in 9 min (+$1,018)",
       font=F_SUB, fill=INK)
d.text((x0, fy + 58), "#4999 gained ETH but lost dollars — the USD leg is why holding-period math matters  ·  "
       "3 of 10 never resold in window", font=F_SUB, fill=GREY)
d.text((x0, fy + 100), "github.com/RudyMartin/bayc-nft-pricing-toolkit", font=F_NUM, fill=(95, 60, 145))

img.crop((0, 0, W, fy + 148)).save("output/story25_deals.png")
print("saved output/story25_deals.png")
