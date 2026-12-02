"""Validation and layout for the flow primitive. Pure Python: no Manim."""
import math

BOX = (3.4, 2.6)  # node centres stay within ±x, ±y


def _graph(params):
    ids = []
    for node in params["nodes"]:
        if node["id"] in ids:
            raise ValueError(f"flow: duplicate node id '{node['id']}'")
        ids.append(node["id"])
    outs, ins = {n: [] for n in ids}, {n: [] for n in ids}
    for k, edge in enumerate(params["edges"]):
        for end in (edge["from"], edge["to"]):
            if end not in outs:
                raise ValueError(f"flow: edge {k} uses unknown node '{end}'")
        if edge["from"] == edge["to"]:
            raise ValueError(f"flow: edge {k} loops back to itself")
        outs[edge["from"]].append(edge["to"])
        ins[edge["to"]].append(edge["from"])
    return ids, outs, ins


def _walk(start, outs):
    order, node = [], start
    while node is not None and node not in order:
        order.append(node)
        node = outs[node][0] if outs[node] else None
    return order


def _chain_order(ids, outs, ins):
    starts = [n for n in ids if not ins[n]]
    edges = sum(len(outs[n]) for n in ids)
    ok = edges == len(ids) - 1 and len(starts) == 1 and all(len(outs[n]) <= 1 and len(ins[n]) <= 1 for n in ids)
    order = _walk(starts[0], outs) if ok else []
    if len(order) != len(ids):
        raise ValueError("flow: a chain must be one path through every node")
    return order


def _cycle_order(ids, outs, ins):
    ok = all(len(outs[n]) == 1 and len(ins[n]) == 1 for n in ids)
    order = _walk(ids[0], outs) if ok else []
    if len(order) != len(ids):
        raise ValueError("flow: a cycle must be one loop through every node")
    return order


def _branch_levels(ids, outs, ins):
    roots = [n for n in ids if not ins[n]]
    if len(roots) != 1 or any(len(ins[n]) > 1 for n in ids):
        raise ValueError("flow: a branch needs one root and one parent for every other node")
    levels, seen, frontier = [], set(), [roots[0]]
    while frontier:
        levels.append(frontier)
        seen.update(frontier)
        frontier = [child for node in frontier for child in outs[node] if child not in seen]
    if len(seen) != len(ids):
        raise ValueError("flow: a branch needs one root and one parent for every other node")
    return levels


def _tier_levels(params):
    tiers = {}
    for node in params["nodes"]:
        if "tier" not in node:
            raise ValueError(f"flow: node '{node['id']}' needs a tier")
        tiers.setdefault(node["tier"], []).append(node["id"])
    return [tiers[t] for t in sorted(tiers)]


def dag_tiers(params, levels=4):
    """Tiers for a graph a chain or branch can't draw (a node with two parents): each node's tier is its longest path
    to an end node, so ends sit at the bottom and sources above them. None for loops, nodes on no edge, or more than
    `levels` levels."""
    try:
        ids, outs, ins = _graph(params)
    except ValueError:
        return None
    if any(not outs[n] and not ins[n] for n in ids):
        return None
    height, visiting = {}, set()

    def depth(node):
        if node in height:
            return height[node]
        if node in visiting:
            raise ValueError("loop")
        visiting.add(node)
        height[node] = max((depth(child) + 1 for child in outs[node]), default=0)
        visiting.discard(node)
        return height[node]
    try:
        tiers = {n: depth(n) for n in ids}
    except ValueError:
        return None
    return tiers if max(tiers.values()) < levels else None


def check_flow(params):
    ids, outs, ins = _graph(params)
    kind = params["layout"]
    if kind == "chain":
        _chain_order(ids, outs, ins)
    elif kind == "cycle":
        _cycle_order(ids, outs, ins)
    elif kind == "branch":
        _branch_levels(ids, outs, ins)
    else:
        _tier_levels(params)


def _spread(count, half):
    return [0.0] if count == 1 else [-half + 2 * half * i / (count - 1) for i in range(count)]


def _rows(levels, top_down):
    xmax, ymax = BOX
    ys = _spread(len(levels), ymax)
    if top_down:
        ys = ys[::-1]
    spots = {}
    for row, y in zip(levels, ys):
        for node, x in zip(row, _spread(len(row), xmax)):
            spots[node] = (x, y)
    return spots


def layout(params):
    """Node id -> (x, y) centre inside the ±3.4 × ±2.6 box. Raises like check_flow on a bad graph."""
    ids, outs, ins = _graph(params)
    kind = params["layout"]
    xmax, ymax = BOX
    if kind == "chain":
        order = _chain_order(ids, outs, ins)
        return {node: (0.0, y) for node, y in zip(order, _spread(len(order), ymax)[::-1])}
    if kind == "cycle":
        order = _cycle_order(ids, outs, ins)
        rx, ry = xmax - 0.9, ymax - 0.3
        step = 2 * math.pi / len(order)
        return {node: (round(rx * math.sin(i * step), 9), round(ry * math.cos(i * step), 9)) for i, node in enumerate(order)}
    if kind == "branch":
        return _rows(_branch_levels(ids, outs, ins), top_down=True)
    return _rows(_tier_levels(params), top_down=False)
