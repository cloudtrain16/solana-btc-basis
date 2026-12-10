"""Compare hourly Solana cbBTC/USDC pool closes with a BTC/USDC reference."""

import argparse
import bisect
import json
import math
import os
import statistics
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CG = "https://api.coingecko.com/api/v3"
GT = "https://api.geckoterminal.com/api/v2"
CBBTC = "cbbtcf3aa214zXHbiAZQwf4122FBYbraNdFqgw4iMij"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
POOLS = {
    "Orca": ("orca", "HxA6SKW5qA4o12fjVgTpXdq2YnZ5Zv1s7SB4FFomsyLM"),
    "Meteora": ("meteora", "7ubS3GccjhQY99AYNKXjNJqnXjaokEdfdV915xnCb96r"),
    "ZeroFi": ("zerofi", "J2gBtnqvzBkWEeNHKrph5WRckxD1waWhVEjRUrUhGhjc"),
}
HOUR = 3600
HOURS = 168
MAX_REFERENCE_AGE = 300


def fetch(url, params=None, headers=None):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={
        "Accept": "application/json", "User-Agent": "solana-btc-basis/1.0", **(headers or {})
    })
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if attempt == 2 or error.code not in (429, 502, 503, 504):
                raise
            retry = error.headers.get("Retry-After", "")
            if retry.isdigit() and int(retry) > 180:
                raise
            delay = 65 * (attempt + 1) if error.code == 429 else 5 * (attempt + 1)
            time.sleep(int(retry) if retry.isdigit() else delay)


def number(value):
    return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value)


def spot_series(coin, headers):
    data = fetch(f"{CG}/coins/{coin}/market_chart", {"vs_currency": "usd", "days": 7}, headers)
    points = {}
    for timestamp, price in data["prices"]:
        if number(timestamp) and number(price) and price > 0:
            points[int(timestamp) / 1000] = price
    if not points:
        raise ValueError(f"No valid CoinGecko prices for {coin}")
    times = sorted(points)
    return times, [points[t] for t in times]


def check_pool_inventory(data):
    found = {pool["attributes"]["address"]: pool for pool in data}
    for name, (dex, address) in POOLS.items():
        if address not in found:
            raise ValueError(f"Pool missing from the Solana inventory: {name}")
        relation = found[address]["relationships"]
        expected = {"dex": dex, "base_token": f"solana_{CBBTC}", "quote_token": f"solana_{USDC}"}
        if any(relation[key]["data"]["id"] != value for key, value in expected.items()):
            raise ValueError(f"Unexpected DEX or token pair for {name}")


def pool_closes(payload):
    meta = payload["meta"]
    if (meta["base"]["address"], meta["quote"]["address"]) != (CBBTC, USDC):
        raise ValueError("Pool candle metadata does not match the two Solana mints")
    values = {}
    for stamp, _, _, _, close, volume in payload["data"]["attributes"]["ohlcv_list"]:
        if not (number(stamp) and stamp % HOUR == 0 and number(close) and close > 0 and number(volume) and volume > 0):
            continue
        if stamp in values and values[stamp] != close:
            raise ValueError("Conflicting closes for the same pool hour")
        values[stamp] = close
    return values


def asof(series, boundary):
    times, prices = series
    index = bisect.bisect_right(times, boundary) - 1
    if index < 0 or boundary - times[index] > MAX_REFERENCE_AGE:
        return None
    return prices[index]


def build_rows(now, btc, usdc, pools, hours=HOURS):
    boundary = int(now // HOUR) * HOUR
    rows = []
    for end in range(boundary - (hours - 1) * HOUR, boundary + 1, HOUR):
        btc_usd, usdc_usd = asof(btc, end), asof(usdc, end)
        basis = {}
        if btc_usd is not None and usdc_usd is not None:
            fair = btc_usd / usdc_usd
            for name, candles in pools.items():
                last = candles.get(end - HOUR)
                if last is not None:
                    basis[name] = (last / fair - 1) * 10_000
        rows.append({"end": end, "reference": btc_usd is not None and usdc_usd is not None, "basis": basis})
    return rows


def label(row, threshold):
    values = list(row["basis"].values())
    if not row["reference"] or len(values) < 2:
        return "insufficient"
    up = sum(v >= threshold for v in values)
    down = sum(v <= -threshold for v in values)
    if max(up, down) >= 2:
        return "corroborated"
    return "unconfirmed" if up + down else "inside"


def metrics(rows, threshold):
    counts = dict.fromkeys(("corroborated", "unconfirmed", "inside", "insufficient"), 0)
    for row in rows:
        counts[label(row, threshold)] += 1
    return counts


def refresh():
    key = os.getenv("COINGECKO_DEMO_API_KEY")
    headers = {"x-cg-demo-api-key": key} if key else {}
    now = time.time()
    btc = spot_series("bitcoin", headers)
    usdc = spot_series("usd-coin", headers)
    addresses = ",".join(p[1] for p in POOLS.values())
    inventory = fetch(f"{GT}/networks/solana/pools/multi/{addresses}")
    check_pool_inventory(inventory["data"])
    pools = {}
    for name, (_, address) in POOLS.items():
        # Pace the four calls to GeckoTerminal's shared public endpoint.
        time.sleep(7)
        response = fetch(f"{GT}/networks/solana/pools/{address}/ohlcv/hour", {
            "aggregate": 1, "limit": HOURS + 5, "currency": "token",
            "token": "base", "include_empty_intervals": "false",
        })
        pools[name] = pool_closes(response)
    rows = build_rows(now, btc, usdc, pools)
    if not any(len(r["basis"]) >= 2 for r in rows):
        raise ValueError("No comparable hours. The previous report has been preserved.")
    return {
        "schema": 1, "captured": int(now), "hours": HOURS, "max_reference_age_s": MAX_REFERENCE_AGE,
        "base_mint": CBBTC, "quote_mint": USDC,
        "pools": {n: {"dex": dex, "address": a} for n, (dex, a) in POOLS.items()}, "rows": rows,
    }


def write_atomic(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as handle:
        try:
            handle.write(contents)
            handle.close()
            os.replace(handle.name, path)
        finally:
            Path(handle.name).unlink(missing_ok=True)


def utc(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Fetch a new seven-day snapshot from the public APIs")
    parser.add_argument("--snapshot", type=Path, default=ROOT / "snapshot.json")
    parser.add_argument("--threshold", type=float, default=25.0, help="Positive distance in basis points; 100 bp = 1%%")
    parser.add_argument("--events", action="store_true", help="Print venue values for comparable hours that crossed the threshold")
    args = parser.parse_args()
    if not math.isfinite(args.threshold) or args.threshold <= 0:
        parser.error("--threshold must be finite and positive")
    if args.refresh:
        report = refresh()
        write_atomic(args.snapshot, json.dumps(report, separators=(",", ":"), allow_nan=False) + "\n")
    else:
        report = json.loads(args.snapshot.read_text(encoding="utf-8"))
    rows = report["rows"]
    print(f"Solana cbBTC/USDC · {utc(rows[0]['end'] - HOUR)} to {utc(rows[-1]['end'])}")
    print(f"Threshold ±{args.threshold:g} bp")
    for outcome, count in metrics(rows, args.threshold).items():
        print(f"  {outcome:<14} {count:>3} hours")
    for name in report["pools"]:
        series = [r["basis"][name] for r in rows if name in r["basis"]]
        result = f"median {statistics.median(series):+.2f} bp" if series else "no comparable closes"
        print(f"{name}: {len(series)}/{len(rows)} hours, {result}")
    if args.events:
        venues = list(report["pools"])
        print("\nHour ending (UTC)  " + "".join(f"{n:>10}" for n in venues) + "  Outcome")
        for row in rows:
            outcome = label(row, args.threshold)
            if outcome not in ("unconfirmed", "corroborated"):
                continue
            values = [f"{row['basis'][n]:+.1f}" if n in row["basis"] else "—" for n in venues]
            print(utc(row["end"])[:16] + "   " + "".join(f"{v:>10}" for v in values) + "  " + outcome)
    print("Sources: CoinGecko market data / GeckoTerminal by CoinGecko (Solana pools)")


if __name__ == "__main__":
    main()
