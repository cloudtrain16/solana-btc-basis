import copy
import math
import unittest

from basis import CBBTC, HOUR, POOLS, USDC, asof, build_rows, check_pool_inventory, label, metrics, pool_closes


class BasisTests(unittest.TestCase):
    def test_reference_is_backward_only_and_expires_after_five_minutes(self):
        samples = ([0, HOUR + 1], [70.0, 3.0])
        self.assertEqual(asof(samples, 300), 70.0)
        self.assertIsNone(asof(samples, 301))
        self.assertIsNone(asof(samples, -1))
        self.assertIsNone(asof(samples, HOUR))

    def test_boundary_and_quote_conversion(self):
        # 100 USD/BTC and 0.8 USD/USDC imply 125 USDC/BTC, not 100.
        spot = ([HOUR], [100.0])
        stable = ([HOUR], [0.8])
        pools = {"A": {0: 125.0, HOUR: 500.0}, "B": {0: 126.25}}
        rows = build_rows(HOUR + 250, spot, stable, pools, hours=1)
        self.assertAlmostEqual(rows[0]["basis"]["A"], 0)
        self.assertAlmostEqual(rows[0]["basis"]["B"], 100)
        self.assertEqual(rows[0]["end"], HOUR)

    def test_sparse_trades_do_not_fill_forward(self):
        spot = ([HOUR, 2 * HOUR], [100, 100])
        usd = ([HOUR, 2 * HOUR], [1, 1])
        rows = build_rows(2 * HOUR + 1, spot, usd, {"A": {0: 104}, "B": {HOUR: 100}}, hours=2)
        self.assertEqual([sorted(r["basis"]) for r in rows], [["A"], ["B"]])
        self.assertEqual(metrics(rows, 25)["insufficient"], 2)

    def test_two_references_are_required(self):
        rows = build_rows(HOUR, ([HOUR], [100]), ([HOUR - 301], [1]), {"A": {0: 100}}, hours=1)
        self.assertEqual(rows, [{"end": HOUR, "reference": False, "basis": {}}])

    def test_agreement_must_be_on_the_same_side_and_on_two_venues(self):
        cases = [
            ([25, 30, -10], "corroborated"), ([-25, -25], "corroborated"),
            ([35, -35], "unconfirmed"), ([-25, 0], "unconfirmed"),
            ([24.999, -24.999], "inside"), ([1000], "insufficient"), ([], "insufficient"),
        ]
        for values, expected in cases:
            with self.subTest(values=values):
                row = {"reference": True, "basis": dict(enumerate(values))}
                self.assertEqual(label(row, 25), expected)

    def test_missing_and_invalid_pool_candles(self):
        payload = {
            "meta": {"base": {"address": CBBTC}, "quote": {"address": USDC}},
            "data": {"attributes": {"ohlcv_list": [
                [0, 0, 0, 0, 101, 2], [HOUR, 0, 0, 0, 101, 0],
                [2 * HOUR, 0, 0, 0, math.nan, 2], [3 * HOUR + 5, 0, 0, 0, 104, 2]
            ]}},
        }
        self.assertEqual(pool_closes(payload), {0: 101})
        bad = copy.deepcopy(payload)
        bad["meta"]["quote"]["address"] = CBBTC
        with self.assertRaises(ValueError):
            pool_closes(bad)
        payload["data"]["attributes"]["ohlcv_list"].append([0, 0, 0, 0, 200, 2])
        with self.assertRaises(ValueError):
            pool_closes(payload)

    def test_pool_identity_is_the_mint_pair_and_exchange(self):
        inventory = [{
            "attributes": {"address": addr},
            "relationships": {k: {"data": {"id": v}} for k, v in
                              (("dex", dex), ("base_token", "solana_" + CBBTC), ("quote_token", "solana_" + USDC))}
        } for dex, addr in POOLS.values()]
        check_pool_inventory(inventory)
        with self.assertRaises(ValueError):
            check_pool_inventory(inventory[:-1])
        inventory[0]["relationships"]["dex"]["data"]["id"] = "other"
        with self.assertRaises(ValueError):
            check_pool_inventory(inventory)


if __name__ == "__main__":
    unittest.main()
