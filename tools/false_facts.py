"""State false facts in the spec and check that the build refuses each one.

Usage: python3 tools/false_facts.py

Part 3 of specs/Lib.antt proves two facts about the answer. This shows that the checker
really looks at them: a false fact with the same kind of proof must not pass. It always puts
specs/Lib.antt back. Exit code 0 means that every false fact was refused and that the restored
file passes the build.
"""
import os
import subprocess
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SPEC = os.path.join(ROOT, "specs", "Lib.antt")
with open(SPEC, encoding="utf-8") as f:
    good = f.read()


def block(start, end, new):
    """The spec with the text from `start` up to `end` replaced."""
    a = good.index(start)
    return good[:a] + new + good[good.index(end, a):]


ACCEPTED_T = "pub answer-accepted : (t : List ℕ) → valid t ≡ true → valid (clean t) ≡ true\n"
FREE_T = "pub answer-free : (t : List ℕ) → valid t ≡ true → none-listed (pieces (clean t)) ≡ true\n"
FALSE = [
    ("the answer of any text is accepted, even of a refused one",
     block("pub answer-accepted", "pub answer-free",
           "pub answer-accepted : (t : List ℕ) → valid (clean t) ≡ true\n"
           "answer-accepted t = grind (keep-is (pieces t), kept-free (pieces t))\n\n")),
    ("any pieces put end to end are cut the same way again",
     good[:good.index("pub flat-pieces")]
     + "pub flat-pieces : (qs : List (List ℕ)) → pieces (flat qs) ≡ qs\nflat-pieces [] = refl\n"
     + "flat-pieces (q ∷ qs) = grind (flat-pieces qs)\n\n"
     + ACCEPTED_T + "answer-accepted t h = grind (keep-is (pieces t), flat-pieces (kept (pieces t)))\n\n"
     + FREE_T + "answer-free t h = grind (keep-is (pieces t), flat-pieces (kept (pieces t)), kept-free (pieces t))\n"),
    ("no text has a listed character", good.replace(FREE_T, FREE_T.replace("pieces (clean t)", "pieces t"))),
    ("half of a UTF-16 pair is well-formed",
     good.replace("example-surrogate : valid (237 ∷ 160 ∷ 128 ∷ []) ≡ false", "example-surrogate : valid (237 ∷ 160 ∷ 128 ∷ []) ≡ true")),
    ("a zero-width space is kept",
     good.replace("example-zero-width : clean (97 ∷ 226 ∷ 128 ∷ 139 ∷ 98 ∷ []) ≡ 97 ∷ 98 ∷ []",
                  "example-zero-width : clean (97 ∷ 226 ∷ 128 ∷ 139 ∷ 98 ∷ []) ≡ 97 ∷ 226 ∷ 128 ∷ 139 ∷ 98 ∷ []")),
]


def build():
    r = subprocess.run(["bazel", "build", "//:scutch"], cwd=ROOT, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    errors = [line for line in r.stderr.splitlines() if line.startswith("error")]
    return r.returncode, errors[0][:100] if errors else ""


bad = 0
try:
    for name, spec in FALSE:
        assert spec != good, name
        with open(SPEC, "w", encoding="utf-8") as f:
            f.write(spec)
        code, error = build()
        refused = code != 0 and error != ""
        bad += not refused
        print("refused " if refused else "ACCEPTED", "|", name, "|", error, flush=True)
finally:
    with open(SPEC, "w", encoding="utf-8") as f:
        f.write(good)
code, error = build()
print("restored:", "passes" if code == 0 else "FAILS " + error)
sys.exit(bool(bad or code))
