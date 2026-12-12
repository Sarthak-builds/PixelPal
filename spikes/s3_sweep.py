"""Step 2 for the owner: sweep the cosine threshold on your labelled folders. Usage:
    uv run --group s2 --group s4 python s3_sweep.py <out_dir>
Prints aggregate numbers only: no names, no paths."""
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from s3_faces import ensure_outside_repo, load_labelled
from s3_threshold import choose_threshold, sweep_thresholds

FACES_WARN_BELOW = 150

if __name__ == "__main__":
    out = Path(sys.argv[1])
    ensure_outside_repo(out)
    vectors, labels = load_labelled(out)
    per_person = Counter(labels)
    print(f"S3 faces={len(labels)} people={len(per_person)} "
          f"people_with_1_face={sum(1 for n in per_person.values() if n == 1)} "
          f"largest_person={max(per_person.values(), default=0)}")
    if len(labels) < FACES_WARN_BELOW:
        print(f"S3 WARNING only {len(labels)} labelled faces; about 200 are planned, so rates are rough")
    thresholds = [round(t, 3) for t in np.arange(0.20, 0.801, 0.05)] + [0.363]
    results = sorted(sweep_thresholds(vectors, labels, thresholds), key=lambda r: r.threshold)
    print("S3 threshold false_merge_rate split_rate (pairs: different/same)")
    for r in results:
        print(f"S3 {r.threshold:.3f} {r.false_merge_rate:.4f} {r.split_rate:.4f} "
              f"({r.different_pairs}/{r.same_pairs})")
    for limit in (0.01, 0.001):
        print(f"S3 lowest threshold with false_merge_rate <= {limit}: "
              f"{choose_threshold(results, limit)}")
