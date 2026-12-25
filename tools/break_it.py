"""Break the library in one place at a time and check that the proof refuses each version.

Usage: python3 tools/break_it.py [HOW_MANY_TO_SKIP]

It always puts src/lib.rt back. Exit code 0 means that every break was refused and that the
restored file passes the full build.
"""
import os
import subprocess
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LIB = os.path.join(ROOT, "src", "lib.rt")
BREAKS = [
    ("128 is not a continuation byte", "    b >= 128 && b <= 191\n", "    b > 128 && b <= 191\n"),
    ("a continuation byte may be a whole character", "        return p[0] < 128;", "        return p[0] < 192;"),
    ("malformed characters are accepted", "        if !shaped(piece) {\n            return (out, false);\n        }\n", ""),
    ("two bytes for a one-byte character", "p[0] >= 194 && p[0] <= 223", "p[0] >= 192 && p[0] <= 223"),
    ("three bytes for a two-byte character", "return b >= 160 && b <= 191;", "return b >= 128 && b <= 191;"),
    ("four bytes for a three-byte character", "return b >= 144 && b <= 191;", "return b >= 128 && b <= 191;"),
    ("halves of UTF-16 pairs are accepted", "    if a == 237 {\n        return b >= 128 && b <= 159;\n    }\n", ""),
    ("characters past the last one are accepted", "return b >= 128 && b <= 143;", "return b >= 128 && b <= 191;"),
    ("245 is accepted as a first byte", "p[0] >= 240 && p[0] <= 244", "p[0] >= 240 && p[0] <= 245"),
    ("the last byte of four is not checked", " && is_cont(p[2]) && is_cont(p[3]);", " && is_cont(p[2]);"),
    ("a five-byte piece is accepted", "    if p.len() == 4 {", "    if p.len() >= 4 {"),
    ("three-byte characters get the wrong number", "% 16) * 4096)", "% 32) * 4096)"),
    ("four-byte characters get the wrong number", "% 8) * 262144)", "% 4) * 262144)"),
    ("tab is removed", "    if c <= 8 {", "    if c <= 9 {"),
    ("escape is kept", "c >= 14 && c <= 31", "c >= 14 && c <= 26"),
    ("the zero-width space is kept", "c >= 8203 && c <= 8205", "c >= 8204 && c <= 8205"),
    ("the last override is kept", "c >= 8234 && c <= 8238", "c >= 8234 && c <= 8237"),
    ("the byte order mark is kept", "    if c == 65279 {\n        return true;", "    if c == 65278 {\n        return true;"),
    ("direction characters are not looked for", "    if bidi(c) {\n        return true;\n    }\n", ""),
    ("characters past 65,535 are not looked for", "    far(c)\n}", "    false\n}"),
    ("the last tag character is kept", "c >= 917504 && c <= 921599", "c >= 917504 && c <= 921598"),
    ("listed characters are kept", "        if !banned(point(piece)) {", "        if true {"),
    ("other characters are dropped", "            out = joined(out, piece);\n", ""),
    ("a kept character is written twice", "        all.push(b);\n", "        all.push(b);\n        all.push(b);\n"),
    ("only the first byte of a character is looked at", "        let piece = rest.split_at(n).0;", "        let piece = rest.split_at(1).0;"),
    ("it stops after the first character", "        rest = rest.split_at(n).1;\n    }", "        rest = rest.split_at(n).1;\n        return (out, true);\n    }"),
    ("a refused text is reported as accepted", "            return (out, false);\n        }\n        if !banned", "            return (out, true);\n        }\n        if !banned"),
]


def build():
    r = subprocess.run(["bazel", "build", "//:scutch"], cwd=ROOT, capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    errors = [line for line in r.stderr.splitlines() if line.startswith("error")]
    return r.returncode, errors[0][:110] if errors else ""


with open(LIB, encoding="utf-8") as f:
    good = f.read()
for name, old, _ in BREAKS:
    assert good.count(old) == 1, (name, good.count(old))
bad = 0
try:
    for name, old, new in BREAKS[int(sys.argv[1]) if len(sys.argv) > 1 else 0:]:
        with open(LIB, "w", encoding="utf-8") as f:
            f.write(good.replace(old, new))
        code, error = build()
        refused = code != 0 and error != ""
        bad += not refused
        print("refused " if refused else "ACCEPTED", "|", name, "|", error, flush=True)
finally:
    with open(LIB, "w", encoding="utf-8") as f:
        f.write(good)
code, error = build()
print("restored:", "passes" if code == 0 else "FAILS " + error)
sys.exit(bool(bad or code))
