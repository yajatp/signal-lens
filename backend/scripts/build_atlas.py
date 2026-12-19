"""From backend/: python -m scripts.build_atlas [--check] [--output FILE]"""
import argparse
import json
from pathlib import Path

from app.coverage.atlas import build_atlas


def main():
    parser=argparse.ArgumentParser(description="Build a deterministic, fully synthetic Signal Lens field atlas.")
    parser.add_argument("--output",type=Path,default=Path(__file__).resolve().parents[2]/"web/data/atlas.json")
    parser.add_argument("--check",action="store_true",help="Verify artifact bytes; do not write.")
    args=parser.parse_args()
    atlas=build_atlas()
    result=(json.dumps(atlas,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n").encode("utf-8")
    if args.check:
        if not args.output.is_file() or args.output.read_bytes()!=result:
            parser.exit(1,"Atlas differs; rebuild with python -m scripts.build_atlas\n")
    else:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_bytes(result)
    print(f"{'Verified' if args.check else 'Built'} {args.output.name}: {len(atlas['samples'])} synthetic points, {len(atlas['routes'])} routes.")


if __name__=="__main__":
    main()
