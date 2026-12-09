# Dec. 3, 2026 BAYC order backfill

## Result

All **10 BAYC fills** in the 16:16:11 UTC batch matched distinct Seaport order hashes. The transaction settled **57.34 WETH** in gross bids. These are verified **settlement-side matches**. The OpenSea pre-fill listing and offer history remains unavailable to this run because the API required an API key.

All ten settled orders were bids on the buyer side. In each event, the buyer offered WETH and BAYC appeared in consideration. There were **zero sell-side listing fills in this batch**. This says nothing about other listings that were active at the time, or whether an accepted bid originated as an item, trait, or collection offer.

| BAYC token | Gross WETH | Seaport order hash |
|---|---:|---|
| #1588 | 5.71 | `0xfff2dbe6aa6c1182009885a012731de36b52ffb442ea32d724bcf5328d65099d` |
| #4475 | 5.75 | `0x95be8065c6b74a82c994408efbeb263996f8a5447e65bdc4a45ff31520ef8825` |
| #7830 | 5.73 | `0x8afaa99264b1c57d13ff0324ee69968bade5bfc00746b61d061ddc874ffbb31a` |
| #6452 | 5.73 | `0x683369eb6b9b97eeffeb6acf3b75d6418148d778d8c3cfa7f8ef3e3a7be10fcc` |
| #5485 | 5.7 | `0xff55a65b1654baf219c59fbddf665018aa698497f6e1f72e44a279b727395d82` |
| #814 | 5.72 | `0x12b23c1c3c015a5c5b64632347e121afd8e0fbcb992bfae29595f68153638d4c` |
| #4999 | 5.72 | `0x30ae98d44e79dc6e5832c175b8d97ea7d1ad714b049e55920df199a163131eeb` |
| #2255 | 5.64 | `0xdaf5f8cdba93a5a713a226de6d9d81b7558a622455889c1358c76768b8ab8c17` |
| #3637 | 5.63 | `0xe69d26791a67db610d4be61ea5b346a3f198cf25c57ff6698325c4b15f771a64` |
| #7075 | 6.01 | `0x53d9c290cf1602a6f1684d3910ad98749c242942978eb53b0f3b0e22fb8abba6` |

## Coverage and verification

I queried the OpenSea collection-events endpoint for December 3 UTC with **listing**, **offer**, **trait_offer**, **collection_offer**, and **sale** filters. Each returned HTTP 401 with the same missing API key error. A token-specific offer-event query for #1588 and the order-by-hash lookup also returned 401. No pre-fill records were retrieved. This is an authentication limit, not evidence that historical orders were absent.

I joined the NFTFox snapshot by transaction and token ID to Blockscout's decoded Seaport logs, then checked each hash and offerer against the raw Ethereum receipt returned by PublicNode. All ten unique token IDs and gross WETH amounts matched the bundled trade tape. The structured evidence includes the order hashes, wallets, log indexes and request status codes.

With authorized API access, page each order-event type using the same UTC bounds, join by chain, protocol address and full order hash, and require an order-event timestamp strictly earlier than the fill before counting it as pre-fill evidence. Check order status or captured lifecycle events separately before treating an observed order as executable at a benchmark decision time.

## Sources

- [Structured order matches and API probe results](bayc-2026-12-03-order-matches.json)
- [OpenSea collection-events API](https://docs.opensea.io/reference/list_events_by_collection)
- [Seaport OrderFulfilled event](https://docs.opensea.io/docs/seaport-events-and-errors)
- [Etherscan batch transaction](https://etherscan.io/tx/0x59350892ecd4820a4866df54f6d3a58c3c6441f1b2016ca04db31908dc4cc108)
- [Blockscout decoded logs](https://eth.blockscout.com/api/v2/transactions/0x59350892ecd4820a4866df54f6d3a58c3c6441f1b2016ca04db31908dc4cc108/logs)
