"""Molecules from SMILES via RDKit: validity, size, molar mass and a 2D layout. No Manim.

RDKit is imported lazily, so the rest of the worker (and its tests) runs without it.
"""
import statistics

MAX_HEAVY = 30
MAX_FULL = 12


def _rdkit():
    try:
        from rdkit import Chem, RDLogger
        from rdkit.Chem import Descriptors, rdDepictor
    except ImportError:
        raise ValueError("molecule: RDKit is not installed") from None
    RDLogger.DisableLog("rdApp.*")
    return Chem, Descriptors, rdDepictor


def parse_smiles(smiles):
    Chem, _, _ = _rdkit()
    mol = Chem.MolFromSmiles(smiles) if smiles.strip() else None
    if mol is None or mol.GetNumAtoms() == 0:
        raise ValueError(f"molecule: '{smiles}' isn't valid SMILES")
    return mol


def molar_mass(smiles):
    _, Descriptors, _ = _rdkit()
    return Descriptors.MolWt(parse_smiles(smiles))


def check_molecule(params):
    mol = parse_smiles(params["smiles"])
    heavy = mol.GetNumHeavyAtoms()
    if heavy > MAX_HEAVY:
        raise ValueError(f"molecule: {heavy} heavy atoms; at most {MAX_HEAVY} fit")
    if params.get("style") == "full" and heavy > MAX_FULL:
        raise ValueError(f"molecule: full style fits at most {MAX_FULL} heavy atoms; use skeletal")
    for index in params.get("highlight", []):
        if index >= mol.GetNumAtoms():
            raise ValueError(f"molecule: highlight {index} is outside the {mol.GetNumAtoms()} atoms")
    return {"label": "molar mass", "value": molar_mass(params["smiles"]), "unit": "g/mol", "inputs": []}


def atom_label(symbol, hydrogens, charge, show_carbon):
    """A label in formula grammar ('NH2', 'O^-'), or None for a skeletal carbon."""
    if symbol == "C" and not show_carbon and not charge:
        return None
    label = symbol
    if hydrogens:
        label += "H" if hydrogens == 1 else f"H{hydrogens}"
    if charge:
        label += f"^{abs(charge) if abs(charge) > 1 else ''}{'+' if charge > 0 else '-'}"
    return label


def coordinates(mol):
    """2D coordinates with the median bond 1 unit long, centred on the origin."""
    _, _, rdDepictor = _rdkit()
    rdDepictor.SetPreferCoordGen(True)
    rdDepictor.Compute2DCoords(mol)
    conf = mol.GetConformer()
    points = [(conf.GetAtomPosition(i).x, conf.GetAtomPosition(i).y) for i in range(mol.GetNumAtoms())]
    lengths = [((points[b.GetBeginAtomIdx()][0] - points[b.GetEndAtomIdx()][0]) ** 2
                + (points[b.GetBeginAtomIdx()][1] - points[b.GetEndAtomIdx()][1]) ** 2) ** 0.5 for b in mol.GetBonds()]
    median = statistics.median(lengths) if lengths else 0
    scale = 1 / median if median > 1e-6 else 1.0
    cx = (max(p[0] for p in points) + min(p[0] for p in points)) / 2
    cy = (max(p[1] for p in points) + min(p[1] for p in points)) / 2
    return [((x - cx) * scale, (y - cy) * scale) for x, y in points]


def graph_coordinates(symbols, bonds):
    """2D coordinates for a bond graph given as atoms and (a, b, order), unsanitised (a Lewis structure may not be a
    molecule RDKit would accept), scaled like coordinates()."""
    Chem, _, _ = _rdkit()
    kinds = {1: Chem.BondType.SINGLE, 2: Chem.BondType.DOUBLE, 3: Chem.BondType.TRIPLE}
    mol = Chem.RWMol()
    for symbol in symbols:
        atom = Chem.Atom(symbol)
        atom.SetNoImplicit(True)
        mol.AddAtom(atom)
    for a, b, order in bonds:
        mol.AddBond(a, b, kinds[order])
    mol = mol.GetMol()
    mol.UpdatePropertyCache(strict=False)
    Chem.FastFindRings(mol)
    return coordinates(mol)


def layout(smiles, style="skeletal"):
    """{"atoms": [(symbol, x, y, label or None)], "bonds": [(a, b, order)]}. Aromatic rings are drawn kekulized; full
    style adds every hydrogen as its own atom, after the heavy atoms (so heavy atom indexes match the SMILES)."""
    Chem, _, _ = _rdkit()
    mol = Chem.Mol(parse_smiles(smiles))
    Chem.Kekulize(mol, clearAromaticFlags=True)
    full = style == "full"
    if full:
        mol = Chem.AddHs(mol)
    points = coordinates(mol)
    atoms = []
    for atom, (x, y) in zip(mol.GetAtoms(), points):
        lone = atom.GetDegree() == 0
        hydrogens = 0 if full else atom.GetTotalNumHs()
        label = atom_label(atom.GetSymbol(), hydrogens, atom.GetFormalCharge(), full or lone)
        atoms.append((atom.GetSymbol(), x, y, label))
    bonds = [(b.GetBeginAtomIdx(), b.GetEndAtomIdx(), int(round(b.GetBondTypeAsDouble()))) for b in mol.GetBonds()]
    return {"atoms": atoms, "bonds": bonds}
