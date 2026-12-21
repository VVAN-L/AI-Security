"""V4 ablations: each changes exactly one thing relative to V4.

  V4-nofilter    build_v4.py --no-filter        (no P0 train-vocab filter)
  V4-omen-off    trainer --coverage 1.0         (no M / OMEN base structure)
  V4-nomultiword multiword_detector disabled    (no training-time word splitting)

For each ablation the pipeline is: train (if needed) -> generate 1.2e8 guesses ->
same build_v4 post-processing -> `.local/v2b/merged/V4-<ablation>_<site>.txt`.

Prerequisite: pcfg_cracker already at `.local/pcfg_cracker` (see v4_pipeline.py).

Usage (repository root):
    python taskC/src/v4_ablation.py --ablation nofilter --site rockyou
    python taskC/src/v4_ablation.py --ablation omen-off --site rockyou
    python taskC/src/v4_ablation.py --ablation nomultiword --site rockyou
"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIPELINE = ROOT / 'taskC' / 'src' / 'v4_pipeline.py'
BUILD = ROOT / 'taskC' / 'src' / 'build_v4.py'
DETECTOR = 'lib_trainer/detection_rules/multiword_detector.py'
MARK = '        # [V4 ablation: no-multiword] disable word splitting\n        return None\n'


def run(cmd):
    print('>>', ' '.join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True)


def disable_multiword(pcfg):
    path = pcfg / DETECTOR
    original = path.read_text(encoding='utf-8')
    if MARK not in original:
        i = original.index('def _identify_multi(self, alpha_string):')
        j = original.index('"""', i)
        k = original.index('"""', j + 3)
        eol = original.index('\n', k) + 1
        path.write_text(original[:eol] + MARK + original[eol:], encoding='utf-8')

    def restore():
        path.write_text(original, encoding='utf-8')

    return restore


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--ablation', required=True, choices=['nofilter', 'omen-off', 'nomultiword'])
    ap.add_argument('--site', required=True, choices=['rockyou', '000webhost'])
    ap.add_argument('--pcfg-dir', default=str(ROOT / '.local/pcfg_cracker'))
    ap.add_argument('--limit', type=int, default=120_000_000)
    args = ap.parse_args()

    pcfg = Path(args.pcfg_dir)
    raw = ROOT / '.local' / 'v4' / 'abl' / f'raw_{args.ablation}_{args.site}.txt'
    out = ROOT / '.local' / 'v2b' / 'merged' / f'V4-{args.ablation}_{args.site}.txt'
    raw.parent.mkdir(parents=True, exist_ok=True)
    py = sys.executable

    if args.ablation == 'nofilter':
        # reuse the same 1.2e8 raw guesses as V4; only skip the P0 filter
        raw = ROOT / '.local' / 'v4' / f'raw_{args.site}_120000000.txt'
        run([py, str(BUILD), '--raw', str(raw), '--out', str(out), '--no-filter'])
        return

    rule = f'abl_{args.ablation.replace("-", "")}_{args.site}'
    restore = disable_multiword(pcfg) if args.ablation == 'nomultiword' else None
    try:
        if args.ablation == 'omen-off':
            run([py, str(PIPELINE), 'train', '--site', args.site, '--rule-name', rule,
                 '--coverage', '1.0'])
        else:
            run([py, str(PIPELINE), 'train', '--site', args.site, '--rule-name', rule])
        run([py, str(PIPELINE), 'guess', '--site', args.site, '--rule-name', rule,
             '--limit', str(args.limit), '--out', str(raw)])
    finally:
        if restore:
            restore()
    run([py, str(BUILD), '--raw', str(raw), '--out', str(out)])


if __name__ == '__main__':
    main()
