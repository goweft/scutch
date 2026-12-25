"""Test the built scutch binary from outside.

Usage: python3 tools/test_cli.py [PATH_TO_BINARY]

The expected answers come from Python itself: its strict UTF-8 decoder says which texts are
well-formed, and the list below, written separately from the one in the proof, says which
characters go. This script is NOT proved. Exit code 0 means that every case matched.
"""
import concurrent.futures
import itertools
import os
import random
import subprocess
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
BINARY = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "bazel-bin", "cli", "cli"))
LISTED = [(0x00, 0x08), (0x0B, 0x0C), (0x0E, 0x1F), (0x7F, 0x9F), (0xAD, 0xAD), (0x34F, 0x34F), (0x61C, 0x61C),
          (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F), (0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x206F),
          (0x3164, 0x3164), (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF), (0xFFA0, 0xFFA0), (0xFFF0, 0xFFFB),
          (0x1BCA0, 0x1BCA3), (0x1D173, 0x1D17A), (0xE0000, 0xE0FFF)]
GONE = {c for lo, hi in LISTED for c in range(lo, hi + 1)}
counts, failures = {}, []


def run(data, *args):
    r = subprocess.run([BINARY, *args], input=data, capture_output=True, timeout=120)
    return r.returncode, r.stdout


def model(data):
    """(exit code, output) by Python's own rules."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return 2, b""
    out = "".join(c for c in text if ord(c) not in GONE).encode("utf-8")
    return int(out != data), out


def check_all(group, cases):
    cases = list(cases)
    with concurrent.futures.ThreadPoolExecutor(16) as pool:
        got = list(pool.map(run, cases))
    n = [0, 0, 0]
    for data, g in zip(cases, got):
        want = model(data)
        n[want[0]] += 1
        if g != want:
            failures.append((group, data[:40], "want", want[0], want[1][:40], "got", g[0], g[1][:40]))
    counts[group] = n


def every_character():
    scalars = [c for c in range(0x110000) if not 0xD800 <= c <= 0xDFFF]
    check_all("every character", [
        "".join(map(chr, scalars)).encode("utf-8"),
        "".join("x" + chr(c) + "y\n" for c in scalars).encode("utf-8"),
        "".join(chr(c) * 2 for c in reversed(scalars)).encode("utf-8"),
    ])
    check_all("each listed one", [("a" + chr(c) + "b").encode("utf-8") for c in sorted(GONE) if not 0xE0100 <= c <= 0xE0FFF])
    edges = {c + d for lo, hi in LISTED for c in (lo, hi) for d in (-1, 0, 1)} - set(range(0xD800, 0xE000)) - {-1}
    check_all("edges of the list", [chr(c).encode("utf-8") for c in sorted(edges)])


def malformed():
    marks = [0x00, 0x09, 0x41, 0x7F, 0x80, 0x8B, 0x8F, 0x90, 0x9F, 0xA0, 0xBF, 0xC0, 0xC1, 0xC2, 0xDF, 0xE0, 0xE1, 0xE2,
             0xEC, 0xED, 0xEE, 0xEF, 0xF0, 0xF1, 0xF3, 0xF4, 0xF5, 0xFF]
    check_all("every byte", [bytes([b]) for b in range(256)])
    check_all("every two bytes", [bytes(p) for p in itertools.product(range(256), repeat=2)][::3])
    check_all("short sequences", [bytes(p) for n in (2, 3) for p in itertools.product(marks, repeat=n)])
    rng = random.Random(20261224)
    check_all("random sequences", [bytes(rng.choice(marks) for _ in range(rng.randint(4, 7))) for _ in range(20000)])
    # Listed characters written with more bytes than needed: all must be refused, none passed on.
    long_forms = []
    for c in (0x00, 0x1B, 0x7F, 0xAD, 0x200B, 0x202E, 0xFEFF):
        long_forms.append(bytes([0xC0 | c >> 6, 0x80 | c & 63]) if c < 0x80 else b"")
        long_forms.append(bytes([0xE0, 0x80 | c >> 6, 0x80 | c & 63]) if c < 0x800 else b"")
        long_forms.append(bytes([0xF0, 0x80 | c >> 12, 0x80 | c >> 6 & 63, 0x80 | c & 63]))
    check_all("overlong forms", [b"ok " + f + b" ok" for f in long_forms if f])


def random_text():
    rng = random.Random(7)
    plain = "abc xyz\t\n\r\u00e9\u00df\u4e2d\u6587\u0645\u0631\u062d\u05e9\U0001F600\U0001F468\u2764"
    listed = sorted(GONE)

    def text():
        return "".join(chr(rng.choice(listed)) if rng.random() < 0.3 else rng.choice(plain) for _ in range(rng.randint(0, 60)))

    cases = [text().encode("utf-8") for _ in range(4000)]
    check_all("random text", cases)
    # Cleaning the cleaned text again changes nothing, and finds nothing.
    again = [model(c)[1] for c in cases[:1500]]
    for data, got in zip(again, concurrent.futures.ThreadPoolExecutor(16).map(run, again)):
        if got != (0, data):
            failures.append(("twice", data[:40], got))
    counts["cleaned twice"] = [len(again), 0, 0]
    # One changed, added or dropped byte.
    hurt = []
    for data in cases[:6000]:
        if data:
            b = bytearray(data)
            at = rng.randrange(len(b))
            b[at:at + rng.randint(0, 1)] = bytes(rng.choice([0x80, 0xBF, 0xC0, 0xE2, 0xF3, 0xFF, 0x41]) for _ in range(rng.randint(0, 1)))
            hurt.append(bytes(b))
    check_all("one byte hurt", hurt)


def usage():
    n = 0
    for args, data, want in [
        (["check"], "a\u200bb".encode(), (1, b"")), (["check"], b"ab", (0, b"")), (["check"], b"\xff", (2, b"")),
        ([], b"", (0, b"")), (["nope"], b"ab", (2, b"")), (["version"], b"", (0, b"scutch 0.1.0\n")),
        (["version", "x"], b"", (2, b"")), (["version"], b"\xff", (0, b"scutch 0.1.0\n")), (["check", "x"], b"ab", (2, b"")), ([""], b"ab", (2, b"")),
        ([], b"a" * 67108864, (0, b"a" * 67108864)), ([], b"a" * 67108865, (2, b"")),
        ([], b"\xe2\x80\x8b" * 1000000, (1, b"")), ([], b"\x80" * 3000000, (2, b"")),
    ]:
        n += 1
        got = run(data, *args)
        if got != want:
            failures.append(("usage", args, data[:20], "want", want[0], len(want[1]), "got", got[0], len(got[1])))
    counts["usage and size"] = [n, 0, 0]


def report_kinds():
    """Not a test: how the list compares with Unicode's own kinds of invisible character."""
    kept = [c for c in range(0x110000) if unicodedata.category(chr(c)) in ("Cc", "Cf") and c not in GONE]
    print(f"note: Python {unicodedata.unidata_version} knows {len(kept)} control or format characters that scutch keeps:")
    print("      " + " ".join(f"{c:04X}" for c in kept[:60]) + (" ..." if len(kept) > 60 else ""))


every_character()
malformed()
random_text()
usage()
for group, (same, cleaned, refused) in counts.items():
    print(f"{group:18} {same + cleaned + refused:6} cases: {same:6} unchanged, {cleaned:6} cleaned, {refused:6} refused")
print("total", sum(map(sum, counts.values())))
report_kinds()
for f in failures[:10]:
    print("FAIL", *f)
print("ALL-MATCH" if not failures else f"{len(failures)} FAILURES")
sys.exit(bool(failures))
