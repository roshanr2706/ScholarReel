import unittest
from worker.engine import validate_visual
from worker.flowgraph import check_flow, layout


def flow(layout_name, nodes, edges, tiers=None):
    return {"layout": layout_name,
            "nodes": [{"id": n, "label": n.title(), **({"tier": tiers[n]} if tiers and n in tiers else {})} for n in nodes],
            "edges": [{"from": a, "to": b} for a, b in edges]}


CHAIN = flow("chain", ["a", "b", "c"], [("a", "b"), ("b", "c")])
CYCLE = flow("cycle", ["a", "b", "c"], [("a", "b"), ("b", "c"), ("c", "a")])
BRANCH = flow("branch", ["r", "a", "b", "c"], [("r", "a"), ("r", "b"), ("a", "c")])
TIERS = flow("tiers", ["grass", "rabbit", "fox"], [("grass", "rabbit"), ("rabbit", "fox")], {"grass": 0, "rabbit": 1, "fox": 2})


class FlowCheckTests(unittest.TestCase):
    def test_valid_layouts(self):
        for params in (CHAIN, CYCLE, BRANCH, TIERS):
            check_flow(params)

    def test_shared_errors(self):
        with self.assertRaisesRegex(ValueError, "flow: duplicate node id 'a'"):
            check_flow(flow("chain", ["a", "a"], [("a", "a")]))
        with self.assertRaisesRegex(ValueError, "flow: edge 1 uses unknown node 'z'"):
            check_flow(flow("chain", ["a", "b"], [("a", "b"), ("b", "z")]))
        with self.assertRaisesRegex(ValueError, "flow: edge 0 loops back to itself"):
            check_flow(flow("tiers", ["a", "b"], [("a", "a")], {"a": 0, "b": 1}))

    def test_chain_rules(self):
        with self.assertRaisesRegex(ValueError, "flow: a chain must be one path through every node"):
            check_flow(flow("chain", ["a", "b", "c"], [("a", "b"), ("a", "c")]))
        with self.assertRaisesRegex(ValueError, "one path"):
            check_flow(flow("chain", ["a", "b", "c"], [("a", "b")]))
        with self.assertRaisesRegex(ValueError, "one path"):
            check_flow(flow("chain", ["a", "b", "c"], [("a", "b"), ("b", "c"), ("c", "a")]))

    def test_cycle_rules(self):
        with self.assertRaisesRegex(ValueError, "flow: a cycle must be one loop through every node"):
            check_flow(flow("cycle", ["a", "b", "c"], [("a", "b"), ("b", "c")]))
        with self.assertRaisesRegex(ValueError, "one loop"):
            check_flow(flow("cycle", ["a", "b", "c", "d"], [("a", "b"), ("b", "a"), ("c", "d"), ("d", "c")]))

    def test_branch_rules(self):
        with self.assertRaisesRegex(ValueError, "flow: a branch needs one root and one parent for every other node"):
            check_flow(flow("branch", ["r", "a", "b"], [("r", "a")]))
        with self.assertRaisesRegex(ValueError, "one root"):
            check_flow(flow("branch", ["r", "a", "b"], [("r", "a"), ("r", "b"), ("a", "b")]))

    def test_tiers_need_tiers(self):
        with self.assertRaisesRegex(ValueError, "flow: node 'fox' needs a tier"):
            check_flow(flow("tiers", ["grass", "fox"], [("grass", "fox")], {"grass": 0}))

    def test_runs_through_validate_visual(self):
        validate_visual({"primitive": "flow", "params": CHAIN})
        with self.assertRaisesRegex(ValueError, "one path"):
            validate_visual({"primitive": "flow", "params": flow("chain", ["a", "b", "c"], [("a", "b")])})


class LayoutTests(unittest.TestCase):
    def test_layout_fits_box(self):
        ids = [f"n{i}" for i in range(8)]
        cases = [flow("chain", ids, list(zip(ids, ids[1:]))),
                 flow("cycle", ids, list(zip(ids, ids[1:] + ids[:1]))),
                 flow("branch", ids, [("n0", n) for n in ids[1:]]),
                 flow("tiers", ids, [("n0", "n1")], {n: i % 4 for i, n in enumerate(ids)})]
        for params in cases:
            with self.subTest(params["layout"]):
                spots = layout(params)
                self.assertEqual(set(spots), set(ids))
                self.assertEqual(len(set(spots.values())), 8)
                for x, y in spots.values():
                    self.assertTrue(-3.4 <= x <= 3.4 and -2.6 <= y <= 2.6, (x, y))

    def test_orientation(self):
        chain = layout(CHAIN)
        self.assertGreater(chain["a"][1], chain["b"][1])
        self.assertGreater(chain["b"][1], chain["c"][1])
        cycle = layout(CYCLE)
        self.assertAlmostEqual(cycle["a"][0], 0)
        self.assertGreater(cycle["b"][0], 0)  # clockwise from the top
        branch = layout(BRANCH)
        self.assertGreater(branch["r"][1], branch["a"][1])
        self.assertGreater(branch["a"][1], branch["c"][1])
        tiers = layout(TIERS)
        self.assertLess(tiers["grass"][1], tiers["rabbit"][1])
        self.assertLess(tiers["rabbit"][1], tiers["fox"][1])


class DagTierTests(unittest.TestCase):
    def test_merges_get_levels_with_sources_on_top(self):
        from worker.flowgraph import dag_tiers
        # Live runs: two stages forwarding into Decode; VPN and offset both feeding the physical address.
        forward = flow("branch", ["e", "m", "d"], [("e", "d"), ("m", "d")])
        self.assertEqual(dag_tiers(forward), {"e": 1, "m": 1, "d": 0})
        address = flow("chain", ["va", "vpn", "off", "pte", "pa"],
                       [("va", "vpn"), ("vpn", "pte"), ("pte", "pa"), ("off", "pa")])
        tiers = dag_tiers(address)
        self.assertEqual((tiers["va"], tiers["vpn"], tiers["pte"], tiers["pa"]), (3, 2, 1, 0))
        self.assertLess(tiers["off"], tiers["va"])

    def test_no_levels_for_loops_strays_or_deep_graphs(self):
        from worker.flowgraph import dag_tiers
        self.assertIsNone(dag_tiers(flow("chain", ["a", "b", "c"], [("a", "b"), ("b", "c"), ("c", "a")])))
        self.assertIsNone(dag_tiers(flow("chain", ["a", "b", "c"], [("a", "b")])))
        self.assertIsNone(dag_tiers(flow("chain", list("abcde"), [("a", "b"), ("b", "c"), ("c", "d"), ("d", "e"),
                                                                    ("a", "e")])))


if __name__ == "__main__":
    unittest.main()
