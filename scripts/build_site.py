"""Shuffle problems with a fixed seed -> docs/problems.json (run with python -I)."""
import json, random, sys
out = sys.argv[1]
P = json.load(open(f"{out}/problems_raw.json"))
P.sort(key=lambda p: p["id"])          # stable base order
random.Random(20261127).shuffle(P)     # fixed seed: same order for everyone
# Day 1 (2026-11-26, backdated) is a problem that has a PDF solution; the rest keep their order
first = next(p for p in P if p["id"] == "2026-01-rv-4")
P.remove(first); P.insert(0, first)
for p in P: p.pop("w"); p.pop("h")
json.dump({"start": "2026-11-26", "problems": P}, open(f"{out}/problems.json", "w"), separators=(",", ":"))
print(len(P), "problems in rotation")
