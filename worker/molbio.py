"""DNA, RNA and protein sequences, and gel bands. Pure Python: no Manim."""
import math

_BASES = "UCAG"
_AMINO = "FFLLSSSSYY**CC*WLLLLPPPPHHQQRRRRIIIMTTTTNNKKSSRRVVVVAAAADDEEGGGG"
CODONS = {a + b + c: _AMINO[16 * i + 4 * j + k] for i, a in enumerate(_BASES) for j, b in enumerate(_BASES)
          for k, c in enumerate(_BASES)}
THREE = {"A": "Ala", "R": "Arg", "N": "Asn", "D": "Asp", "C": "Cys", "Q": "Gln", "E": "Glu", "G": "Gly", "H": "His",
         "I": "Ile", "L": "Leu", "K": "Lys", "M": "Met", "F": "Phe", "P": "Pro", "S": "Ser", "T": "Thr", "W": "Trp",
         "Y": "Tyr", "V": "Val", "*": "Stop"}
ALPHABETS = {"dna": "ACGT", "rna": "ACGU", "protein": "".join(k for k in THREE if k != "*")}
PAIRS = {"A": "T", "T": "A", "G": "C", "C": "G"}


def complement(dna):
    return "".join(PAIRS[b] for b in dna)


def transcribe(dna, strand="coding"):
    """mRNA 5'→3' from a coding strand (same bases, T→U) or a template strand (its complement)."""
    coding = dna if strand == "coding" else complement(dna)
    return coding.replace("T", "U")


def to_rna(seq, kind, strand="coding"):
    return transcribe(seq, strand) if kind == "dna" else seq


def codons(rna):
    return [rna[i:i + 3] for i in range(0, len(rna) - 2, 3)]


def translate(rna):
    """Three-letter amino acids codon by codon from the first base, ending at (and including) a stop codon."""
    out = []
    for codon in codons(rna):
        out.append(THREE[CODONS[codon]])
        if out[-1] == "Stop":
            break
    return out


def mutate(seq, kind, position, base=None):
    i = position - 1
    if kind == "substitution":
        return seq[:i] + base + seq[i + 1:]
    if kind == "insertion":
        return seq[:i] + base + seq[i:]
    return seq[:i] + seq[i + 1:]


def classify(original_rna, mutant_rna, kind):
    if kind != "substitution":
        return "frameshift"
    before, after = translate(original_rna), translate(mutant_rna)
    if before == after:
        return "silent"
    changed = next((a for a, b in zip(after, before) if a != b), None)
    return "nonsense" if changed == "Stop" else "missense"


def check_sequence(params):
    kind, residues, op = params["kind"], params["residues"], params.get("op", "none")
    alphabet = ALPHABETS[kind]
    for i, letter in enumerate(residues):
        if letter not in alphabet:
            raise ValueError(f"sequence: '{letter}' at position {i + 1} isn't a{'n' if kind == 'rna' else ''} "
                             f"{'amino acid' if kind == 'protein' else kind.upper() + ' base'}")
    if kind == "protein" and op != "none":
        raise ValueError("sequence: proteins only show (op none)")
    if op == "complement" and kind != "dna":
        raise ValueError("sequence: complement needs DNA")
    if op == "transcribe" and kind != "dna":
        raise ValueError("sequence: transcribe needs DNA")
    if op in ("translate", "mutate") and len(residues) < 3:
        raise ValueError("sequence: translating needs at least one codon (3 bases)")
    if op == "mutate":
        m = params.get("mutation")
        if not m:
            raise ValueError("sequence: mutate needs mutation")
        limit = len(residues) + (1 if m["kind"] == "insertion" else 0)
        if not 1 <= m["position"] <= limit:
            raise ValueError(f"sequence: mutation position {m['position']} is past the end")
        if m["kind"] != "deletion":
            if m.get("base") not in alphabet:
                raise ValueError(f"sequence: a {m['kind']} needs a base from {alphabet}")
            if m["kind"] == "substitution" and residues[m["position"] - 1] == m["base"]:
                raise ValueError(f"sequence: position {m['position']} is already {m['base']}")
    elif "mutation" in params:
        raise ValueError("sequence: mutation needs op mutate")


def mutation_result(params):
    """(original mRNA, mutant mRNA, class) for op mutate."""
    m, kind, strand = params["mutation"], params["kind"], params.get("strand", "coding")
    mutant = mutate(params["residues"], m["kind"], m["position"], m.get("base"))
    a, b = to_rna(params["residues"], kind, strand), to_rna(mutant, kind, strand)
    return a, b, classify(a, b, m["kind"])


# Gel electrophoresis: bands migrate linearly in log10(size); the largest ladder band sits by the wells.

def band_y(size, ladder):
    top, bottom = math.log10(max(ladder)), math.log10(min(ladder))
    return (top - math.log10(size)) / (top - bottom)


def check_gel(params):
    ladder = params["ladder"]
    if len(set(ladder)) < 2:
        raise ValueError("gel: the ladder needs at least two different sizes")
    low, high = min(ladder), max(ladder)
    for lane in params["lanes"]:
        for size in lane["bands"]:
            if not low <= size <= high:
                raise ValueError(f"gel: lane '{lane['label']}' has a {size:g} bp band, outside the ladder "
                                 f"({low:g}–{high:g} bp)")
