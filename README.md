# Solana BTC Basis

When a Solana pool prints a large cbBTC price gap, did another exchange see it during the same hour? This notebook compares three cbBTC/USDC pools with a time-matched global BTC/USDC reference for market-data researchers and wallet analytics teams.

[Open the interactive report](https://cloudtrain16.github.io/solana-btc-basis/) · [Watch the 36-second demo on X](https://x.com/xiaonei2012/status/2131096892335669734) · [Direct video](https://cloudtrain16.github.io/solana-btc-basis/media/demo.mp4) · [Download the derived snapshot](./snapshot.json)

## What the first week showed

During the 168 hours from 3 December 2026 18:00 UTC to 10 December 2026 18:00 UTC, there were six hours in which at least one pool closed 25 basis points (0.25%) away from the reference. Only two hours had a second DEX closing beyond the threshold in the same direction.

The largest gap was the hour ending 5 December at 13:00 UTC. ZeroFi closed **+256.0 bp**, while Orca was **−3.5 bp** and Meteora **−20.3 bp**. All three are observations for the same cbBTC and USDC mints. Each venue’s final swap may have occurred at a different time within that hour.

![Replay of actual CLI output, showing 2 corroborated and 4 unconfirmed hours at a 25 bp threshold](media/overview.gif)

![Replay of the CLI evidence table for all six threshold crossings](media/hourly-evidence.gif)

## Run

Python 3.9 or later is sufficient. There are no package dependencies. The committed snapshot works offline.

```sh
python3 basis.py --events
python3 basis.py --threshold 100 --events
python3 -m unittest -v
```

For the browser view, start the local static server and open http://127.0.0.1:8000. The threshold and table filter are shareable through the URL, for example `?bp=100&view=flagged#hours`.

```sh
python3 -m http.server 8000 --bind 127.0.0.1
```

Refresh the report by running `python3 basis.py --refresh`. This replaces the derived snapshot after a complete retrieval. A refresh produces a new rolling window. To capture another window without changing the bundled evidence use `python3 basis.py --refresh --snapshot another-week.json`. The hosted report is a dated snapshot and displays its fetch time. It does not update on page views.

The public feeds work without a key. An optional CoinGecko Demo key can be exported as `COINGECKO_DEMO_API_KEY` in your shell. [.env.example](.env.example) lists the setting. The script reads the environment and sends the key only to the CoinGecko Demo API hostname. The web page never handles a key.

## How CoinGecko API is used

Two [CoinGecko market charts](https://docs.coingecko.com/reference/coins-id-market-chart) supply the global hourly BTC/USD and USDC/USD observations. The analysis divides these series to obtain USDC per BTC. The on-chain leg uses the public [GeckoTerminal API by CoinGecko](https://api.geckoterminal.com/docs/index.html) for the Solana pool inventory and hourly candles. Only derived basis-point observations are stored in the shared snapshot.

## How Solana is used

The tool checks the DEX identifier and verifies both token mint addresses in the pool inventory and the candle metadata. It observes one fixed pool per venue. Orca and Meteora had 168 eligible hours each in the first report. ZeroFi had 107. These are selected venues and represent only part of the Solana market.

| Asset or pool | Solana address |
|---|---|
| cbBTC mint | `cbbtcf3aa214zXHbiAZQwf4122FBYbraNdFqgw4iMij` |
| USDC mint | `EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v` |
| [Orca](https://www.geckoterminal.com/solana/pools/HxA6SKW5qA4o12fjVgTpXdq2YnZ5Zv1s7SB4FFomsyLM) | `HxA6SKW5qA4o12fjVgTpXdq2YnZ5Zv1s7SB4FFomsyLM` |
| [Meteora](https://www.geckoterminal.com/solana/pools/7ubS3GccjhQY99AYNKXjNJqnXjaokEdfdV915xnCb96r) | `7ubS3GccjhQY99AYNKXjNJqnXjaokEdfdV915xnCb96r` |
| [ZeroFi](https://www.geckoterminal.com/solana/pools/J2gBtnqvzBkWEeNHKrph5WRckxD1waWhVEjRUrUhGhjc) | `J2gBtnqvzBkWEeNHKrph5WRckxD1waWhVEjRUrUhGhjc` |

## Method

1. Use 168 completed UTC hours. Each pool candle is stamped by its **start**. Compare its close to the global reference at the **end** of the same hour.
2. Select the most recent BTC/USD and USDC/USD observations at or before that boundary. Each must be within five minutes. Future observations are excluded.
3. Keep only traded candles with a positive close and volume. A missing hour stays missing. The basis in points is `10,000 × (pool close / (BTC/USD ÷ USDC/USD) − 1)`.
4. Require at least two observed venues and a complete reference to evaluate agreement. Count an hour as corroborated when two venues cross the chosen threshold on the same side. A crossing with no second venue on that side is unconfirmed. Hours with too little evidence are reported separately.

The observations support comparison of historical prints. Measuring executable returns would require simultaneous quotes, order size, fees and slippage. Inferring the cause of an outlier or the solvency of a wrapped asset would require other evidence.

Built in December 2026 for the [Long Tail Analytics, Data & Media track](https://superteam.fun/earn/listing/long-tail-analytics-data-and-media-with-coingecko-data/). Data provided by [CoinGecko API](https://www.coingecko.com/en/api) and [GeckoTerminal by CoinGecko](https://www.geckoterminal.com/).
