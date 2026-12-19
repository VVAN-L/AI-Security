"""V4 pipeline: train pcfg_cracker rulesets on taskB/data and generate guesses.

The upstream code is NOT vendored in this repository. Fetch it first:

    git clone https://github.com/lakiw/pcfg_cracker .local/pcfg_cracker

Then apply our only change (needed when stdout/stdin are redirected, i.e. the
non-interactive runs used for the formal experiment):

    git apply taskC/src/patches/pcfg_cracker_keypress_eof.patch

Commands (run from the repository root):

    python taskC/src/v4_pipeline.py train --site rockyou
    python taskC/src/v4_pipeline.py train --site 000webhost
    python taskC/src/v4_pipeline.py guess --site rockyou --limit 120000000 \
        --out .local/v4/raw_rockyou_120000000.txt

`train` writes a ruleset to .local/pcfg_cracker/Rules/<rule-name>/ (default
`our_<site>`).  `guess` writes the raw guess stream (guesser banner goes to
stdout, so the first line of the output is blank; build_v4.py drops it).

Released upstream defaults are used: coverage=0.6, ngram depth 4, alphabet 100,
guesser mode true_prob_order without --skip_brute (OMEN enabled).  coverage was
verified on an internal 90/10 holdout of the training data
(docs/v4_results.md section 4): 0.6 was best at both 1e6 and 1e7.
"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'taskB' / 'data'


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--pcfg-dir', default=str(ROOT / '.local/pcfg_cracker'))
    common.add_argument('--site', required=True, choices=['rockyou', '000webhost'])
    common.add_argument('--rule-name', default=None)

    t = sub.add_parser('train', parents=[common])
    t.add_argument('--coverage', default='0.6')
    t.add_argument('--ngram', default='4')
    t.add_argument('--alphabet', default='100')

    g = sub.add_parser('guess', parents=[common])
    g.add_argument('--limit', type=int, default=120_000_000)
    g.add_argument('--out', required=True)
    g.add_argument('--session', default=None)

    args = ap.parse_args()
    pcfg = Path(args.pcfg_dir)
    rule = args.rule_name or f'our_{args.site}'
    py = sys.executable

    if args.cmd == 'train':
        cmd = [py, 'trainer.py', '-t', str(DATA / f'train_{args.site}.txt'), '-r', rule,
               '--encoding', 'ascii', '-c', args.coverage, '-n', args.ngram, '-a', args.alphabet]
    else:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        sess = args.session or f'sess_{rule}'
        (pcfg / f'{sess}.sav').unlink(missing_ok=True)
        cmd = [py, 'pcfg_guesser.py', '-r', rule, '-n', str(args.limit), '-s', sess]

    print('cwd:', pcfg)
    print('run:', ' '.join(cmd))
    if args.cmd == 'guess':
        with open(args.out, 'wb') as fo:
            subprocess.run(cmd, cwd=pcfg, stdout=fo, check=True)
    else:
        subprocess.run(cmd, cwd=pcfg, check=True)


if __name__ == '__main__':
    main()
