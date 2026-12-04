"""Production runs Python 3.11 (Debian bookworm). Newer f-strings (PEP 701, 3.12) parse here but crash every job there:
a backslash inside the braces, or the f-string's own quote reused inside them. ast.parse(feature_version=(3, 11)) does
not catch either, so walk the tokens."""
import sys
import tokenize
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def violations(path):
    found, stack = [], []  # stack: [quote of this f-string, brace depth inside it]
    with path.open("rb") as handle:
        for token in tokenize.tokenize(handle.readline):
            kind = tokenize.tok_name.get(token.type, "")
            if kind == "FSTRING_START":
                stack.append([token.string.lstrip("rRbBfF")[:1], 0])
            elif kind == "FSTRING_END" and stack:
                stack.pop()
            elif stack and stack[-1][1] > 0 or (stack and token.string in "{}" and kind == "OP"):
                if token.type == tokenize.OP and token.string == "{":
                    stack[-1][1] += 1
                elif token.type == tokenize.OP and token.string == "}":
                    stack[-1][1] -= 1
                elif stack[-1][1] > 0 and "\\" in token.string:
                    found.append(f"{path.relative_to(ROOT)}:{token.start[0]}: backslash inside f-string braces")
                elif stack[-1][1] > 0 and token.type == tokenize.STRING and token.string.lstrip("rRbBuU")[:1] == stack[-1][0]:
                    found.append(f"{path.relative_to(ROOT)}:{token.start[0]}: f-string quote reused inside its braces")
    return found


@unittest.skipIf(sys.version_info < (3, 12), "3.11 itself rejects these at import")
class Python311Tests(unittest.TestCase):
    def test_no_312_only_fstrings(self):
        files = sorted((ROOT / "worker").rglob("*.py")) + sorted((ROOT / "scripts").glob("*.py"))
        self.assertEqual([v for path in files for v in violations(path)], [])

    def test_the_check_catches_both(self):
        import tempfile
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            bad = Path(folder) / "bad.py"
            bad.write_text('import re\nx = f"{re.sub(r\'\\d\', \'\', \'a\')}"\ny = f"{dict(a=1)["a"]}"\n', encoding="utf-8")
            self.assertEqual(len(violations(bad)), 2)


if __name__ == "__main__":
    unittest.main()
