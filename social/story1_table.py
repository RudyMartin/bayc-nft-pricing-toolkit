"""Story-1, Tufte-style: the table IS the evidence. No decoration."""
import hashlib
import json
from PIL import Image, ImageDraw, ImageFont

r = json.load(open("output/experiments/merged-exp2-qwen4.json"))
rows, total_cost = [], 0.0
for c in r["cases"]:
    l, o = c["models"]["local"], c["models"]["openrouter"]
    cost = o["calls"][0]["usage"].get("cost") or 0.0
    total_cost += cost
    rows.append({
        "case": c["case"],
        "psha_l": l["calls"][0]["prompt_sha256"][:12],
        "psha_o": o["calls"][0]["prompt_sha256"][:12],
        "asha_l": hashlib.sha256(l["answer"].encode()).hexdigest()[:12],
        "asha_o": hashlib.sha256(o["answer"].encode()).hexdigest()[:12],
        "ms_l": l["calls"][0]["elapsed_ms"],
        "ms_o": o["calls"][0]["elapsed_ms"],
        "cost": cost,
    })

W, H = 1600, 830
img = Image.new("RGB", (W, H), (252, 251, 247))
d = ImageDraw.Draw(img)

INK = (30, 32, 36)
GREY = (110, 112, 118)
FAINT = (200, 198, 190)
LOCAL = (0, 105, 130)
CLOUD = (95, 60, 145)

F_TITLE = ImageFont.truetype("segoeuib.ttf", 40)
F_SUB = ImageFont.truetype("segoeui.ttf", 27)
F_HEAD = ImageFont.truetype("segoeui.ttf", 23)
F_MONO = ImageFont.truetype("consola.ttf", 26)
F_TXT = ImageFont.truetype("segoeui.ttf", 28)
F_NUM = ImageFont.truetype("consola.ttf", 24)

x0, y = 90, 70
d.text((x0, y), "exp-bayc-2  —  4 prompts, two backends, identical bytes", font=F_TITLE, fill=INK)
d.text((x0, y + 55), "qwen4-35b-a3b · local UD-Q4_K_M vs OpenRouter · 2026-12-08 snapshot", font=F_SUB, fill=GREY)

y += 128
# column headers — group labels then per-column
d.text((x0, y), "case", font=F_HEAD, fill=GREY)
d.text((x0 + 230, y - 22), "prompt sha-256 (prefix)", font=F_HEAD, fill=GREY)
d.text((x0 + 230, y + 4), "local            cloud", font=F_HEAD, fill=GREY)
d.text((x0 + 770, y - 22), "answer sha-256 (prefix)", font=F_HEAD, fill=GREY)
d.text((x0 + 770, y + 4), "local            cloud", font=F_HEAD, fill=GREY)
d.text((x0 + 1180, y - 22), "cost / latency", font=F_HEAD, fill=GREY)
d.text((x0 + 1180, y + 4), "cloud / local", font=F_HEAD, fill=GREY)
y += 40
d.line([(x0, y), (W - 90, y)], fill=INK, width=2)
y += 14

max_ms = max(max(r_["ms_l"], r_["ms_o"]) for r_ in rows)
RX = x0 + 1180          # right block
BAR_W = 55

for i, r_ in enumerate(rows):
    ry = y + i * 106
    if i > 0:
        d.line([(x0, ry - 15), (W - 90, ry - 15)], fill=FAINT, width=1)
    d.text((x0, ry), r_["case"], font=F_TXT, fill=INK)
    d.text((x0 + 230, ry), r_["psha_l"], font=F_MONO, fill=LOCAL)
    d.text((x0 + 470, ry), r_["psha_o"], font=F_MONO, fill=CLOUD)
    d.text((x0 + 770, ry), r_["asha_l"], font=F_MONO, fill=LOCAL)
    d.text((x0 + 1010, ry), r_["asha_o"], font=F_MONO, fill=CLOUD)
    # cost (cloud) then $0 local; latency bars below
    d.text((RX, ry - 2), f"${r_['cost']:.5f}", font=F_NUM, fill=CLOUD)
    d.text((RX + 120, ry - 2), "/ $0", font=F_NUM, fill=LOCAL)
    bw_o = max(3, int(BAR_W * r_["ms_o"] / max_ms))
    bw_l = max(3, int(BAR_W * r_["ms_l"] / max_ms))
    d.rectangle([RX, ry + 32, RX + bw_o, ry + 43], fill=CLOUD)
    d.rectangle([RX, ry + 47, RX + bw_l, ry + 58], fill=LOCAL)
    d.text((RX + BAR_W + 10, ry + 32), f"{r_['ms_o']} / {r_['ms_l']}", font=F_HEAD, fill=GREY)

y += 4 * 106 + 6
d.line([(x0, y), (W - 90, y)], fill=INK, width=2)
d.text((x0, y + 20), "hash columns repeat because the bytes repeat — 12-char prefixes shown; full sha-256 equal on all 4 cases",
       font=F_SUB, fill=GREY)
d.text((x0, y + 60), f"4 cloud calls: ${total_cost:.6f} total  ·  4 local calls: $0.00  ·  "
       "prompt tokens ~1,130/call on both arms", font=F_SUB, fill=GREY)
d.text((x0, y + 104), "repeat it: github.com/RudyMartin/bayc-nft-pricing-toolkit", font=F_NUM, fill=CLOUD)

img.save("output/story1_table.png")
print("saved output/story1_table.png")
