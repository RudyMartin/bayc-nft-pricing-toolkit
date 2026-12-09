# BAYC Pricing Toolkit

[![License: CC0-1.0](https://img.shields.io/badge/License-CC0--1.0-lightgrey.svg)](https://creativecommons.org/publicdomain/zero/1.0/)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![X: @realrudymartin](https://img.shields.io/badge/X-%40realrudymartin-000000?logo=x)](https://x.com/realrudymartin)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-rudymartin-0A66C2?logo=linkedin)](https://www.linkedin.com/in/rudymartin/)
[![Website](https://img.shields.io/badge/Website-nextshiftconsulting.com-1e3a8a)](https://nextshiftconsulting.com/?utm_source=github&utm_medium=readme&utm_campaign=bayc-toolkit)

A Python research toolkit for Bored Ape Yacht Club sales, listing comps and ETH/USD exposure. The included research snapshot is dated Dec. 8, 2026. It covers 90 days of sales and an observed subset of OpenSea listings.

This is a research tool, not financial advice. The snapshot is dated, its listing coverage is partial, and prices are estimates. Verify current market data before acting.

## Solutions

| Trader question | Use |
|---|---|
| What have comparable apes actually sold for? | [Theme, trait and fair-value comps](#chart-previews) |
| How much can I bid if ETH falls before I sell? | [USD holding scenarios and downside bid caps](#downside-bid-caps) |
| Could I have known this comp when I placed the bid? | [Replay a trade without hindsight](#replay-a-trade-without-hindsight) |
| How do I refresh with live OpenSea data? | [Instant 7-day key or full developer key](#static-mode-and-on-demand-refresh) |

### Replay a trade without hindsight

**Problem:** A backtest can overstate how good a bid was by using a resale that happened later, or a trade the data feed had yet to capture. The bitemporal graph checks both the time the trade happened and the time it became available in the captured data.

**Example:** BAYC #6452 filled at **5.73 ETH at 16:16 UTC** on December 3, 2026, and resold at **6.45 ETH at 18:55 UTC**. Say you're reviewing a bid you could have placed at **17:00 UTC**.

| Evidence | What counts at 17:00 UTC |
|---|---|
| 5.73 ETH batch fill | A possible comp, if your data feed had captured it by 17:00. |
| 6.45 ETH resale | A later outcome, outside the evidence for that bid. |
| A listing seen in a snapshot | An observed ask at capture time. You still need order history to verify that it was executable at 17:00. |

The bundled tape records both trades after the fact. It can show the sequence, but it cannot prove the earlier fill was visible to a trader at 17:00. Use a refresh archive captured by your decision time to test what you could actually have known. [Run the replay](#bitemporal-graph-replay) · [Verify the batch fill](https://etherscan.io/tx/0x59350892ecd4820a4866df54f6d3a58c3c6441f1b2016ca04db31908dc4cc108)

| Research view | Output |
|---|---|
| 30-day BAYC trading | [Floor, sales and volume](charts/BAYC_30_Day_Trading.png) |
| T1 Bin Builders | [Theme comps](charts/BAYC_T1_Bin_Builders.png) |
| T2 Gem Hunters | [Rare trait premiums and listing screen](charts/BAYC_T2_Gem_Hunters.png) |
| T3 Lot Scouts | [Batch trades and item selection](charts/BAYC_T3_Lot_Scouts.png) |
| T4 Value Predictors | [Fair-value ranges and ask premiums](charts/BAYC_T4_Value_Predictors.png) |
| USD holding periods | [30/60/90/180-day scenarios](charts/eth_usd_hold_scenarios.png) · [Maximum bids by ape and horizon](charts/downside_bid_caps.csv) |
| Dec. 3 order backfill | [Seaport order matches and OpenSea API coverage](research/bayc-2026-12-03-order-backfill.md) |


## Chart previews

![Daily BAYC floor, actual sale prices, and ETH volume](charts/BAYC_30_Day_Trading.png)

![BAYC downside, flat, and upside ETH scenarios and USD profit by holding period](charts/eth_usd_hold_scenarios.png)

<details>
<summary>See the four strategy charts</summary>

### T1 · Bin Builders

![BAYC themed bins and completed sale premiums](charts/BAYC_T1_Bin_Builders.png)

### T2 · Gem Hunters

![BAYC rare trait premiums, asking prices, and resale targets](charts/BAYC_T2_Gem_Hunters.png)

### T3 · Lot Scouts

![BAYC batch sale comparisons and item-specific bid decisions](charts/BAYC_T3_Lot_Scouts.png)

### T4 · Value Predictors

![BAYC asking prices above and below comp-based fair value](charts/BAYC_T4_Value_Predictors.png)

</details>

## Quick start

Run with Python 3.10 or newer. Reports use the standard library. Install matplotlib if you want PNG charts.

```bash
python bayc.py dec08_snapshot.json watchlist.json
python -m pip install matplotlib
python bayc.py dec08_snapshot.json watchlist.json --charts
```

The CLI writes `output/report.json` and `output/downside_bid_caps.csv`. With `--charts`, it also writes six PNGs, including `eth_usd_hold_scenarios.png`. The included snapshot ends Dec. 8, 2026. Its last day is partial. The program reads local inputs and makes no trades.

## Calculations

- **Market.** UTC daily listed floor, individual priced fills, daily median, summed volume, seller counts, transaction counts and accepted bids. Volume follows the provider's volume flags. The strategy calculations follow its stricter price flags.
- **T1 Bin Builders.** Theme rules match one or more traits. The last qualifying sale per ape in each period contributes to the median and the median premium over the same day's collection median. Set the theme map and split date in the config to change the screen.
- **T2 Gem Hunters.** The rarity cutoff defaults to 250 apes. Each trait receives the latest sale per ape, sale count, median price, median same-day premium and observed single-ape asks. Apes with several traits contribute to several groups.
- **T3 Lot Scouts.** A batch is a transaction with multiple token IDs. The report compares its median with other same-day sales. First observed resales by the original buyer wallet within seven days feed the after-fee spread. Unobserved exits have null outcomes. Listing inventory lists each wallet's cheapest observed single-ape asks separately from multi-item orders. An inventory group does not imply a bundled listing.
- **T4 Value Predictors.** Prices from past sales are multiplied by today's listed floor divided by their sale-day floor. The default model combines distinct other apes sharing the configured trait and up to three own-token sales with twice the weight. At least five recent trait comps restrict the comparison to the last 30 days. The default range uses the first and third quartiles. The watchlist preserves the earlier hand-reviewed ranges and test listings as explicit overrides. Remove `range` and `test_listing` to see the computed range and midpoint-based listing instead. Ask color uses the range, while the numeric spread uses its midpoint.
- **FX and carry.** ETH/USD scenarios compound a chosen 30-day rate over the holding period. At exit, NFT proceeds after fees are converted to USD. The hurdle compounds at an annual USD rate. Edit the entry, exit, fee, total assumed gas paid upfront, rates and hurdle to stress-test an ape. The scenario rates are assumptions and carry no assigned probabilities.

```bash
python bayc.py dec08_snapshot.json watchlist.json --fx-token 4113 \
  --entry 6.10 --exit 6.99 --fee 0.02 --gas 0.01 --hurdle 0.05 \
  --monthly -0.10 0 0.10 --out scenario
```

## Downside bid caps

The CSV and JSON calculate each watchlist ape's maximum entry at 30, 60, 90 and 180 days using both the test listing and the low end of the fair-value range. Caps use the separate `--downside` stress rate. The chart uses `--downside`, a flat path and `--upside`, and shows nominal USD P&L at the test listing. Chart break-even days exclude the opportunity-cost hurdle. Caps include it.

`max bid in ETH = exit ETH × (1 − fee) × (1 + downside)^(days/30) ÷ (1 + hurdle)^(days/365) − upfront gas in ETH`

For the sample under `charts/`, run the toolkit with `--charts --gas 0.01 --downside -0.10 --hurdle 0.05`. The optional `best_offer` values in the watchlist are dated observations, and `historical_entry` models a past fill. Missing offers are left blank. A cap above a visible offer leaves possible bidding room but says nothing about seller acceptance.

## Updating inputs

The normalized snapshot JSON uses these fields:

| Field | Content |
|---|---|
| as_of, partial_last_day | ISO date and boolean |
| current_floor | Current collection floor in ETH |
| floor, eth_usd | Maps from ISO UTC dates to the listed floor or USD per ETH |
| trades | NFTFox fills with tradeId, time (UTC Unix seconds), txHash, tokenId, unitPrice, buyer, seller, tradeType, ohlcExcluded, volumeExcluded |
| listings | Records with token, seller, price (ETH), items (the number of NFTs offered) and status |
| traits | Token ID to trait-name/value map for relevant tokens |
| trait_supply | Trait name to trait value to collection count |

Token IDs are strings. Fills use ETH-equivalent unit prices and one ape per row. The input should contain only this BAYC Ethereum contract. Provide the as-of ETH/USD price, a positive current floor, and at least one floor observation per sale day used for T4. Verify listing coverage before drawing market-wide conclusions. The included snapshot contains 100 observed OpenSea orders, not every listing. Use `python bayc.py --help` for all options.

## Static mode and on-demand refresh

The pricing chat starts in **Static** mode by default. It uses the bundled snapshot and makes no network requests. Type `/status` for data coverage. Use `/refresh` to fetch and archive newer inputs, and `/static` to return to the original snapshot. You can also start in refresh mode:

```bash
python pricing_chat.py dec08_snapshot.json watchlist.json --mode refresh
```

Coinbase ETH/USD can refresh without an OpenSea key. For OpenSea, provision `OPENSEA_API_KEY` in swarm_auth before running the command. The application reads the key through swarm_auth only and does not include it in archives. It queries the collection floor, first page of best listings, up to five pages of sales in the last 48 hours, and the best item offer for each watchlist token. This is an on-demand snapshot. It does not subscribe to the Stream API or reconstruct missing pre-fill events.

Two self-serve ways to get a key:

```bash
curl -X POST https://api.opensea.io/api/v2/auth/keys
```

This mints a free-tier key instantly with no signup; it expires after 7 days. For higher rate limits, create a full developer key at [OpenSea developer settings](https://opensea.io/settings/developer).

Every refresh reply labels the coverage of each source. Unavailable OpenSea offers are excluded from bid screening. Unavailable listings, floor, sales, or FX retain their dated baseline and are labeled. The toolkit keeps the original traits and reviewed pricing assumptions. Incoming sales are restricted to single BAYC tokens settled in ETH/WETH, and their trade side stays unknown unless already verified in the original tape.

Refresh archives are written to `output/snapshots/` by default. To replay one offline with its captured watchlist and data coverage:

```bash
python pricing_chat.py output/snapshots/<archive-filename>.json
```

Sources: [OpenSea collection events](https://docs.opensea.io/reference/list_events_by_collection), [OpenSea item best offer](https://docs.opensea.io/reference/get_best_offer_nft), [Coinbase Exchange ticker](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-ticker).

## Run the checks

Run the standard-library regression suite from the repository root:

```bash
python -m unittest discover -s tests -v
```

The suite checks the published snapshot counts, historical comp cutoffs, same-wallet batch resale matching, the chat bid screen, and CLI output. To check chart generation, install matplotlib and run the chart command above.

## Code provenance and alternatives

The Python analytics, chat interface and SQLite graph were written for this toolkit. They import no code from the related BAYC repositories below. The bundled snapshot uses trait data from Apebase and combines it with dated floor, sale, listing and FX records from the sources listed below.

| Audience | Option | When to use it |
|---|---|---|
| Developer | [Apebase](https://github.com/skogard/apebase) | Read BAYC metadata from a file and join traits by token ID. This supplied trait data for the included snapshot. |
| Developer | [Dabit's BAYC subgraph](https://github.com/dabit3/bored-ape-yacht-club-api-and-subgraph) | Explore a GraphQL schema for trait search and token ownership. Confirm deployment availability before relying on the legacy explorer link. |
| Developer | [Verified BAYC contract on Etherscan](https://etherscan.io/address/0xBC4CA0EdA7647A8aB7C2061c2E118A18a936f13D#code) | Inspect deployed contract source and verify transactions. |
| Trader | [OpenSea BAYC](https://opensea.io/collection/boredapeyachtclub) | Check current asks, offers and item pages before acting. The toolkit works from a local snapshot. |
| Trader | [NFTFox BAYC](https://nftfox.com/c/eth/boredapeyachtclub) | Inspect completed trades and market history independently of current asks. |
| Trader | [NFTHUD BAYC](https://www.nfthud.io/collections/boredapeyachtclub) | Compare listed-floor history and collection-level activity. |

## Snapshot sources

- [NFTFox BAYC on-chain market and standard-filter trade data](https://nftfox.com/c/eth/boredapeyachtclub)
- [NFTHUD BAYC floor snapshots](https://www.nfthud.io/collections/boredapeyachtclub)
- [OpenSea BAYC listing observations](https://opensea.io/collection/boredapeyachtclub)
- [Apebase trait metadata](https://github.com/skogard/apebase)
- [Coinbase Exchange ETH-USD daily candles](https://api.exchange.coinbase.com/products/ETH-USD/candles?granularity=86400&start=2026-06-10T00%3A00%3A00Z&end=2026-12-08T00%3A00%3A00Z)

## BAYC contract and related projects

The deployed Ethereum BAYC contract's verified source is on [Etherscan](https://etherscan.io/address/0xBC4CA0EdA7647A8aB7C2061c2E118A18a936f13D#code). The BAYC toolkit is an independent market-research project. The links are references.

| Project | Scope |
|---|---|
| [skogard/apebase](https://github.com/skogard/apebase) | Community metadata and trait index used for the snapshot |
| [dabit3/bored-ape-yacht-club-api-and-subgraph](https://github.com/dabit3/bored-ape-yacht-club-api-and-subgraph) | Community Graph Protocol indexing example |
| [nathancooperjones/thisboredapedoesnotexist](https://github.com/nathancooperjones/thisboredapedoesnotexist) | Community generative-art research code and notebooks |
| [fiveoutofnine/on-mint-generation](https://github.com/fiveoutofnine/on-mint-generation) | Community example of trait generation at mint time |
| [0xkarmacoma/bayc-invariant-testing](https://github.com/0xkarmacoma/bayc-invariant-testing) | Defensive contract invariant tests |
| [yuga-labs/ape-portal-public](https://github.com/yuga-labs/ape-portal-public) | Yuga Labs' ApeChain portal UI, a separate project from the original BAYC contract |

See also the [BAYC contract walkthrough](https://betterprogramming.pub/bored-ape-yacht-club-smart-contract-breakdown-6c254c774394), [Ordinals reference](https://ordinals.com/content/6a415863875f212082dc78d96d27565e97fbc6f1f16a11a5e6dc9850cf6e8d00i0), and [coverage of the minting authority change](https://forklog.com/en/yuga-labs-eliminates-unlimited-bayc-nft-minting/).

## Pricing chat and temporal graph

Run the local chat assistant with standard Python. It recognizes common pricing questions and reads the dated snapshot. It does not call a language model, make live-price claims, or place orders.

```bash
python pricing_chat.py dec08_snapshot.json watchlist.json
python pricing_chat.py dec08_snapshot.json watchlist.json --ask "What's my max bid on #4113 at 60 days?"
python pricing_chat.py dec08_snapshot.json watchlist.json --ask "Show me Diamond Stud comps through 2026-12-03"
python pricing_chat.py dec08_snapshot.json watchlist.json --ask "Did #6452 resell within seven days of a batch?"
python pricing_chat.py dec08_snapshot.json watchlist.json --ask "Which apes are worth bidding on at 30 days?"
```

### Start on Windows, macOS, or Linux

From the repository root, run these Python commands on any OS:

```bash
python config.py
python pricing_chat.py dec08_snapshot.json watchlist.json
python -m experiments.run_bayc exp-bayc-1 --baseline-only
```

Use `python3` if that is how Python is installed on your system, or `py -3` on
Windows. The chat and experiment runner load [`config.py`](config.py) at startup.
Running it directly displays the resolved model settings and the names of the
optional credentials. The graph-only commands above work without credentials.

For local inference, set `LOCAL_MODEL` in `config.py` to the exact ID advertised
by your server. To keep your edits outside tracked files, optionally copy
[`.env.example`](.env.example) to the ignored `.env` file:

| Shell | Command |
|---|---|
| Windows PowerShell | `Copy-Item .env.example .env` |
| Windows Command Prompt | `copy .env.example .env` |
| macOS or Linux | `cp .env.example .env` |

Precedence is CLI flags, an explicitly selected settings file, then `config.py` defaults.
Use `--env-file .env` to load your copy on any OS. Startup does not read shell
environment variables or automatically load a file from the current directory.
API keys are resolved through `swarm_auth` and their values aren't printed or
read from either settings file.

**Why explicit startup settings?** Terminals, IDEs, and launchers can inherit
environment variables from other tools. Ignoring inherited model settings
prevents an unrelated value from silently changing the benchmark model or
redirecting the local backend. Requiring `--env-file` also makes opening the
project in a different working directory insufficient to select a different
settings file. The loader accepts only the three named model settings, and
credentials are requested separately through `swarm_auth`. These choices make
the selected configuration easier to reproduce and review. They do not
authenticate a model server, so only configure endpoints you trust.

The default chat runs the graph and pricing queries locally. To handle unmatched phrasing with a model, choose one optional backend:

- **Local A3B:** Set `LOCAL_MODEL` to the model ID reported by your server and run with `--local-llm`. `LOCAL_LLM_BASE_URL` defaults to `http://127.0.0.1:8080/v1`. Provision `LOCAL_LLM_API_KEY` in swarm_auth only if your server requires one.
- **OpenRouter:** Run with `--llm` and configure `OPENROUTER_API_KEY` through swarm_auth. The default is `qwen/qwen3.6-35b-a3b`; override it with `OPENROUTER_MODEL`. A missing key leaves the deterministic chat active.

```bash
python pricing_chat.py dec08_snapshot.json watchlist.json --local-llm
python pricing_chat.py dec08_snapshot.json watchlist.json --llm
```

The optional model routes unfamiliar questions into existing tools and can explain returned facts. Python still computes prices and enforces query cutoffs. Use the graph CLI for intraday event-time and knowledge-time replay. See [Experiments](experiments/README.md) for independent model settings and the reproducible **exp-bayc-1** (graph versus OpenRouter) and **exp-bayc-2** (local versus OpenRouter) runs. The [graph vs. Qwen report](research/graph-vs-qwen.md) records the verified baseline.

The graph joins the same inputs in an in-memory SQLite database. Its `edges` view exposes links between apes, traits, sales, transactions and wallets. Historical comp and resale queries apply an inclusive UTC date cutoff to sales. Trait labels come from the snapshot. USD estimates for individual fills use the previous UTC close, which avoids using a close that was unavailable at the trade time. Pricing and bid answers use the dated watchlist rather than replaying its estimates at historical dates.

```bash
python pricing_graph.py dec08_snapshot.json --through 2026-12-03 comps "Diamond Stud"
python pricing_graph.py dec08_snapshot.json resales --trait "Diamond Stud"
python pricing_graph.py dec08_snapshot.json graph 6452
```

### Example token graph

```mermaid
flowchart TD
    A["BAYC #6452"]
    A --> T["Background · Blue / Earring · Silver Stud / Eyes · Bored / Fur · Black / Hat · Seaman's Hat / Mouth · Bored"]
    A --> S0["Dec 03 16:16 UTC · 5.730 ETH · 10-ape batch"]
    S0 --> S1["Dec 03 18:55 UTC · 6.450 ETH"]
```

## Bitemporal graph replay

Use two UTC cutoffs to distinguish market time from knowledge time. `--valid-at`
is the latest sale time to include. `--known-at` is the latest capture time
the replay can read. Both accept full ISO timestamps with a timezone. Repeat
`--archive` to include saved refresh snapshots.

```bash
python pricing_graph.py dec08_snapshot.json --valid-at 2026-12-03T17:00:00Z --known-at 2026-12-09T00:00:00Z edges 6452
```

This shows the 16:16 UTC batch fill for #6452 but excludes its 18:55 UTC resale.
Set `--known-at` to December 3 and neither sale is visible from the bundled data.
The original bundle lacks an exact capture time, so the replay conservatively
assigns it the end of its labeled UTC date. This is a benchmark convention, not
evidence that the sale was known to the toolkit on December 3.

- Sale edges expose the event time (`valid_at`), first captured time (`known_at`),
  and current version's capture time (`version_known_at`). Corrections with the
  same trade ID only take effect after the correcting capture.
- `listings TOKEN` shows the latest eligible listing observation. A failed refresh
  does not replace that observation. Orders returned from the first page are a
  partial view, and an omitted order does not imply cancellation or expiry.
- Trait metadata remains descriptive context from the eligible base snapshot.
  USD conversions are omitted from bitemporal results until FX capture
  provenance is modeled. Running the original queries without the two time
  switches keeps their existing behavior.
