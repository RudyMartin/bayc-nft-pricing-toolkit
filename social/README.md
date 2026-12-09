# Social thread assets

Images and generator scripts for the X/Twitter thread describing this toolkit
(posted Dec. 9, 2026). Every figure is generated from the repo's own data —
the Dec. 3 order-matches, the resale graph, and the experiment reports — so
the cards are reproducible, not hand-drawn.

| Image | Thread slot | Generator |
|---|---|---|
| `story1_tease.png` | Hook — "which numbers were you allowed to use?" | `story1_tease.py` |
| `story2_timeline.png` | Bitemporal replay — knowable vs. future | `story2_timeline.py` |
| `story25_deals.png` | Dec-3 batch flips — ETH P&L vs USD P&L | `story25_deals.py` |
| `story3_panels.png` | Four trader lenses (T1–T4 charts) | `story_cards.py` |
| `story4_pipeline.png` | The LLM routes, Python prices | `story4_pipeline.py` |
| `story1_table.png` | exp-bayc-2 — local/cloud byte parity | `story1_table.py` |
| `story1_card.png` | Alternate neon-styled parity card | `story1_card.py` (in `output/`, gitignored) |

Regenerating: run the matching script from the repo root with
`python social/<script>.py`. They read `dec08_snapshot.json`,
`research/bayc-2026-12-03-order-matches.json`, and the (gitignored)
`output/experiments/*.json` reports via `pricing_graph.py` — so the parity
table only regenerates on a machine that ran the experiment.
