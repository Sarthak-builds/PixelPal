"""Step 1 for the owner: find faces in a photo folder. Usage:
    uv run --group s2 --group s4 python s3_extract.py <photos_dir> <out_dir_outside_repo>
Prints counts only. Saves crops and vectors to <out_dir>."""
import sys
from pathlib import Path

from s3_faces import extract_folder

if __name__ == "__main__":
    photos, out = Path(sys.argv[1]), Path(sys.argv[2])
    counts = extract_folder(photos, out)
    print("S3 extract", counts)
    print("Next: open <out_dir>/crops/unsorted and move each crop into a folder named for the person "
          "(one folder per person, at least 2 crops each, about 200 crops in total).")
