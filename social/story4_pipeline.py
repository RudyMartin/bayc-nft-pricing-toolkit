"""Story-4 card: the pipeline — LLM routes, Python prices. Real bid-60 example."""
from PIL import Image, ImageDraw, ImageFont

W, H = 1600, 760
img = Image.new("RGB", (W, H), (252, 251, 247))
d = ImageDraw.Draw(img)

INK = (30, 32, 36)
GREY = (110, 112, 118)
FAINT = (200, 198, 190)
TEAL = (0, 105, 130)
VIOLET = (95, 60, 145)
GREEN = (0, 130, 90)

F_TITLE = ImageFont.truetype("segoeuib.ttf", 40)
F_SUB = ImageFont.truetype("segoeui.ttf", 27)
F_STAGE = ImageFont.truetype("segoeuib.ttf", 30)
F_TXT = ImageFont.truetype("segoeui.ttf", 26)
F_MONO = ImageFont.truetype("consola.ttf", 24)
F_SMALL = ImageFont.truetype("segoeui.ttf", 22)

x0, y = 90, 60
d.text((x0, y), "The LLM routes. Python prices.", font=F_TITLE, fill=INK)
d.text((x0, y + 55), "the model never sees a number — it picks the query; the graph does the math",
       font=F_SUB, fill=GREY)

# three stages
TY = 210
BW, BH = 400, 250
GAP = 100

stages = [
    ("trader asks", VIOLET,
     ['"For token 4113, what\'s the', 'most I should pay with a', 'two-month holding period?"'],
     None),
    ("LLM routes", TEAL,
     ['maps the question to a', 'deterministic query:'],
     "max_bid(#4113, 60d)"),
    ("graph prices", GREEN,
     ['bitemporal tape lookup,', 'comps + downside math,', 'no generation involved'],
     None),
]

for i, (title, col, body, mono) in enumerate(stages):
    bx = x0 + i * (BW + GAP)
    d.rounded_rectangle([bx, TY, bx + BW, TY + BH], 10, outline=col, width=2,
                        fill=(255, 255, 252))
    d.text((bx + 24, TY + 20), title, font=F_STAGE, fill=col)
    by = TY + 78
    for line in body:
        d.text((bx + 24, by), line, font=F_TXT, fill=INK)
        by += 40
    if mono:
        d.rounded_rectangle([bx + 24, by + 8, bx + BW - 24, by + 56], 8,
                            fill=(240, 246, 246), outline=FAINT)
        d.text((bx + 40, by + 20), mono, font=F_MONO, fill=TEAL)
    if i < 2:
        ax = bx + BW + 12
        ay = TY + BH // 2
        d.line([(ax, ay), (ax + GAP - 24, ay)], fill=INK, width=3)
        d.polygon([(ax + GAP - 24, ay - 9), (ax + GAP - 24, ay + 9), (ax + GAP - 8, ay)], fill=INK)

# answer strip
AY = TY + BH + 60
d.line([(x0, AY), (W - 90, AY)], fill=INK, width=2)
d.text((x0, AY + 22), "answer (computed, not written):", font=F_TXT, fill=GREY)
d.text((x0 + 460, AY + 16), "60-day max bid: 5.10 WETH at the low comp · 5.49 at the test listing",
       font=F_MONO, fill=INK)
d.text((x0, AY + 64), "reproducible — the same question always routes to the same math", font=F_SUB, fill=GREY)
d.text((x0, AY + 108), "github.com/RudyMartin/bayc-nft-pricing-toolkit", font=F_MONO, fill=VIOLET)

img.crop((0, 0, W, AY + 155)).save("output/story4_pipeline.png")
print("saved output/story4_pipeline.png")
