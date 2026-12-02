"""Cladograms and membrane transport for the tree and membrane_transport primitives. Pure Python: no Manim."""

MAX_LEAVES = 8


# Trees ---------------------------------------------------------------------------------------------------------
# A clade is a leaf name (a string) or a list of 2-4 clades.

def leaves(clade):
    return [clade] if isinstance(clade, str) else [leaf for child in clade for leaf in leaves(child)]


def clades(clade, path=()):
    """(path, frozenset of leaves) for every node, root first."""
    out = [(path, frozenset(leaves(clade)))]
    if not isinstance(clade, str):
        for index, child in enumerate(clade):
            out += clades(child, path + (index,))
    return out


def _names(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def check_tree(params):
    names = leaves(params["tree"])
    if not 2 <= len(names) <= MAX_LEAVES:
        raise ValueError(f"tree: 2–{MAX_LEAVES} leaves fit, got {len(names)}")
    seen = set()
    for name in names:
        if name in seen:
            raise ValueError(f"tree: leaf '{name}' appears twice")
        seen.add(name)
    groups = {members: path for path, members in clades(params["tree"])}
    for trait in params.get("traits", []):
        marked = trait["clade"]
        for name in marked:
            if name not in seen:
                raise ValueError(f"tree: trait '{trait['label']}' names {name}, which isn't a leaf")
        members = frozenset(marked)
        if members == frozenset(names):
            raise ValueError(f"tree: trait '{trait['label']}' marks the whole tree; there's no branch to put it on")
        if members not in groups:
            raise ValueError(f"tree: trait '{trait['label']}' names {_names(marked)}, which aren't one clade")
    return None


def _height(clade):
    return 0 if isinstance(clade, str) else 1 + max(_height(child) for child in clade)


def tree_layout(clade):
    """(nodes: {path: (x, y)}, edges: [(parent path, child path)]). Leaves sit on the right at x = the tree's height,
    evenly spaced top to bottom (y = 0, -1, -2, ...); each node's x is the tree's height minus its own, and its y is
    the middle of its children's."""
    top = _height(clade)
    nodes, edges, counter = {}, [], [0]

    def place(node, path):
        if isinstance(node, str):
            nodes[path] = (float(top), -float(counter[0]))
            counter[0] += 1
            return
        ys = []
        for index, child in enumerate(node):
            place(child, path + (index,))
            edges.append((path, path + (index,)))
            ys.append(nodes[path + (index,)][1])
        nodes[path] = (float(top - _height(node)), (ys[0] + ys[-1]) / 2)

    place(clade, ())
    return nodes, edges


def trait_paths(params):
    """{path of the clade a trait marks: [trait labels]}."""
    groups = {members: path for path, members in clades(params["tree"])}
    out = {}
    for trait in params.get("traits", []):
        out.setdefault(groups[frozenset(trait["clade"])], []).append(trait["label"])
    return out


# Membrane transport --------------------------------------------------------------------------------------------

MODE_NAMES = {"diffusion": "simple diffusion", "facilitated": "facilitated diffusion", "active": "active transport",
              "osmosis": "osmosis"}


def net_direction(mode, outside, inside, direction=None):
    """'in', 'out' or None. Diffusion runs down the gradient; osmosis moves water toward more solute; active transport
    goes where it is pumped."""
    if mode == "active":
        return direction
    if outside == inside:
        return None
    if mode == "osmosis":
        return "out" if outside > inside else "in"
    return "in" if outside > inside else "out"


def check_membrane(params):
    mode, outside, inside = params["mode"], params["outside"], params["inside"]
    direction = params.get("direction")
    levels = f"outside {outside:g}, inside {inside:g}"
    if mode == "active":
        if direction is None:
            raise ValueError("membrane_transport: active transport needs direction")
        if outside != inside and net_direction("diffusion", outside, inside) == direction:
            more = "outside" if outside > inside else "inside"
            verb = "pumping in" if direction == "in" else "pumping out"
            raise ValueError(f"membrane_transport: active transport moves particles against their gradient; with more "
                             f"{more}, {verb} runs down it")
        return None
    net = net_direction(mode, outside, inside)
    if direction is not None and direction != net:
        rule = "osmosis moves water toward more solute" if mode == "osmosis" else \
            f"{'diffusion' if mode == 'diffusion' else 'facilitated diffusion'} runs down the gradient"
        if net is None:
            raise ValueError(f"membrane_transport: {rule}, and both sides are equal ({levels}), so there's no net "
                             "movement")
        moved = "water moves" if mode == "osmosis" else "the net movement is"
        raise ValueError(f"membrane_transport: {rule} ({levels}), so {moved} {net}, not {direction}")
    return None
