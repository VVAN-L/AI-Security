"""Turn the raw pcfg_cracker guesser output into the V4 candidate sequence.

Post-processing, in the order used for the reported scores:
  1. drop the blank line printed by the guesser banner;
  2. keep only passwords with 1 <= len <= 32 and all characters in 32..126;
  3. dedupe, keeping the first occurrence (pcfg_cracker emits ~3-5% repeats);
  4. P0 filter: drop candidates present in taskB/data/train_rockyou.txt or
     taskB/data/train_000webhost.txt.  This uses the assignment protocol
     property train ∩ test = ∅ and is reported as such; it is not a general
     attack improvement.

Usage (repository root):
    python taskC/src/build_v4.py --raw .local/v4/raw_rockyou_120000000.txt \
        --out .local/v2b/merged/V4_rockyou.txt
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--raw', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--data', type=Path, default=ROOT / 'taskB' / 'data')
    ap.add_argument('--no-filter', action='store_true',
                    help='skip the P0 train-vocab filter (ablation V4-nofilter)')
    args = ap.parse_args()

    train = set()
    for site in ['rockyou', '000webhost']:
        train |= set((args.data / f'train_{site}.txt').read_bytes().splitlines())

    args.out.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    blank = invalid = dup = filtered = kept = 0
    with open(args.raw, 'rb') as fi, open(args.out, 'w', encoding='ascii', newline='\n') as fo:
        for line in fi:
            pw = line.rstrip(b'\r\n')
            if not pw:
                blank += 1
                continue
            if len(pw) > 32 or any(b < 32 or b > 126 for b in pw):
                invalid += 1
                continue
            if pw in seen:
                dup += 1
                continue
            seen.add(pw)
            if pw in train and not args.no_filter:
                filtered += 1
                continue
            fo.write(pw.decode('ascii') + '\n')
            kept += 1
    print(f'kept {kept} blank {blank} invalid {invalid} dup {dup} train_filtered {filtered}')


if __name__ == '__main__':
    main()
