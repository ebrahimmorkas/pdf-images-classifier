"""Compare two snapshot files from snapshot_results.py:  python tools/compare_snapshots.py before.json after.json"""
import json
import sys

a = json.load(open(sys.argv[1], encoding="utf-8"))
b = json.load(open(sys.argv[2], encoding="utf-8"))
diffs, rows, images = 0, 0, 0
for pdf in a:
    ra, rb = a[pdf], b.get(pdf, [])
    if len(ra) != len(rb):
        print(f"{pdf}: row count differs {len(ra)} vs {len(rb)}")
        diffs += 1
    for x, y in zip(ra, rb):
        rows += 1
        images += len(x["images"])
        for key in ("final", "images", "place"):
            if x[key] != y[key]:
                diffs += 1
                print(f"{pdf} row {x['row']}: {key} {x[key]} -> {y[key]}")
print(f"compared {rows} rows / {images} images: {'IDENTICAL' if diffs == 0 else f'{diffs} DIFFERENCES'}")
