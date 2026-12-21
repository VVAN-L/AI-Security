"""Evaluate existing candidate files against taskB. No training or generation."""
import argparse
import bisect
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[2]
SITES = ['rockyou', '000webhost', 'taobao', 'libero']
BUDGETS = [1000000, 10000000, 100000000]
DATA = ROOT/'taskB/data'
OUT = ROOT/'taskC/results/independent'


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):
            h.update(chunk)
    return h.hexdigest()


def valid(pw):
    return 1<=len(pw)<=32 and all(32<=c<=126 for c in pw)


def evaluate(path,targets,budgets):
    remaining={pw:s for s in SITES for pw in targets[s]}
    hits={s:[] for s in SITES}
    h=hashlib.sha256()
    n=invalid=0
    start=time.perf_counter()
    with path.open('rb') as f:
        for n,raw in enumerate(f,1):
            h.update(raw)
            pw=raw.rstrip(b'\r\n')
            if not valid(pw):
                invalid+=1
                continue
            site=remaining.pop(pw,None)
            if site is not None:
                hits[site].append(n)
            if n%1000000==0:
                print(f'{path.name}: {n:,} rows',flush=True)
    rows=[]
    for site in SITES:
        for budget in budgets:
            count=bisect.bisect_right(hits[site],budget)
            rows.append(dict(test_site=site,budget=budget,actual_guesses=min(n,budget),hits=count,
                             success_rate=100*count/len(targets[site]),status='covered' if n>=budget else 'under_budget'))
    return rows,dict(rows=n,invalid=invalid,sha256=h.hexdigest(),seconds=time.perf_counter()-start,first_hit_positions=hits)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--guesses',type=Path,required=True)
    ap.add_argument('--data',type=Path,default=DATA)
    ap.add_argument('--out',type=Path)
    ap.add_argument('--versions',nargs='+',choices=['V0','V1','V2','V3','V4',
                                                    'V4-nofilter','V4-omen-off','V4-nomultiword'],
                    default=['V0','V1','V2'])
    ap.add_argument('--budgets',nargs='+',type=int,default=BUDGETS)
    args=ap.parse_args()
    if any(b<=0 for b in args.budgets):
        ap.error('Budgets must be positive')
    out=args.out or ROOT/'taskC/results'/('taskB_eval_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
    if out.exists():
        ap.error('Choose a new output directory')
    targets={}
    union=set()
    inputs={}
    for site in SITES:
        path=args.data/f'test_{site}.txt'
        records=path.read_bytes().splitlines()
        values=set(records)
        if not values or len(records)!=len(values) or values&union or not all(map(valid,records)):
            raise ValueError('Test files must be valid, nonempty, unique and disjoint')
        targets[site]=values
        union.update(values)
        inputs[path.name]=dict(rows=len(records),sha256=digest(path))
    for site in SITES[:2]:
        path=args.data/f'train_{site}.txt'
        count=0
        with path.open('rb') as f:
            for raw in f:
                pw=raw.rstrip(b'\r\n')
                count+=1
                if not valid(pw) or pw in union:
                    raise ValueError('Invalid training data or training/test overlap')
        if not count:
            raise ValueError('Empty training data')
        inputs[path.name]=dict(rows=count,sha256=digest(path))
    files={(v,s):args.guesses/f'{v}_{s}.txt' for v in dict.fromkeys(args.versions) for s in SITES[:2]}
    cached=[]
    if 'V0' in args.versions and not all(files['V0',s].is_file() for s in SITES[:2]):
        manifest=ROOT/'taskB/results/v0_data_manifest.csv'
        with manifest.open(encoding='utf-8-sig') as f:
            expected={r['file']:r['sha256'] for r in csv.DictReader(f)}
        if any(r['sha256']!=expected.get(name) for name,r in inputs.items()):
            ap.error('Existing V0 scores use different data. Supply both V0 candidate files for rescoring.')
        with (ROOT/'taskB/results/v0_scores.csv').open(encoding='utf-8-sig') as f:
            baseline=list(csv.DictReader(f))
        for train in SITES[:2]:
            for site in SITES:
                for budget in sorted(set(args.budgets)):
                    matches=[r for r in baseline if r['train_site'].lower()==train and r['test_site'].lower()==site and int(r['budget'])==budget and r['status']=='OK']
                    if len(matches)!=1:
                        ap.error('Existing V0 scores do not uniquely cover the requested budgets')
                    r=matches[0]
                    actual=int(r['actual_guesses'])
                    cached.append(dict(test_site=site,budget=budget,actual_guesses=actual,hits=int(r['hits']),
                                       success_rate=float(r['success_rate']),status='covered' if actual>=budget else 'under_budget',
                                       version='V0',train_site=train,guess_file_hash=r['guess_file_hash']))
        files={key:path for key,path in files.items() if key[0]!='V0'}
    missing=[str(p) for p in files.values() if not p.is_file()]
    if missing:
        ap.error('Missing candidate files: '+', '.join(missing))
    out.mkdir(parents=True)
    audit=dict(data=str(args.data.resolve()),inputs=inputs,budgets=sorted(set(args.budgets)),
               evaluator_sha256=digest(Path(__file__)),training_provenance='not_verified',
               note='Candidate files alone do not prove training source or full LoRA training.')
    audit['v0_source']='existing_scores_with_verified_data_hashes' if cached else 'candidate_files_or_not_requested'
    if cached:
        audit['v0_scores_sha256']=digest(ROOT/'taskB/results/v0_scores.csv')
    manifest=ROOT/'taskB/results/v0_data_manifest.csv'
    if manifest.exists():
        with manifest.open(encoding='utf-8-sig') as f:
            expected={r['file']:r['sha256'] for r in csv.DictReader(f)}
        audit['matches_taskB_original_manifest']={name:r['sha256']==expected.get(name) for name,r in inputs.items()}
    (out/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf8')
    all_rows=list(cached)
    for (version,train),path in files.items():
        rows,stats=evaluate(path,targets,audit['budgets'])
        for r in rows:
            r.update(version=version,train_site=train,guess_file_hash=stats['sha256'])
        all_rows.extend(rows)
        (out/f'{version}_{train}_scan.json').write_text(json.dumps(stats,indent=2),encoding='utf8')
        with (out/'scores.csv').open('w',newline='',encoding='utf-8-sig') as f:
            writer=csv.DictWriter(f,fieldnames=list(all_rows[0]))
            writer.writeheader()
            writer.writerows(all_rows)
    summary=[]
    for version in dict.fromkeys(args.versions):
        for budget in audit['budgets']:
            selected=[r for r in all_rows if r['version']==version and r['budget']==budget]
            covered=all(r['status']=='covered' for r in selected)
            summary.append(dict(version=version,budget=budget,scenarios=len(selected),
                                mean_success_rate=sum(r['success_rate'] for r in selected)/8 if covered else None,
                                status='covered' if covered else 'under_budget'))
    (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
    lookup={(r['version'],r['train_site'],r['test_site'],r['budget']):r for r in all_rows}
    comparisons=[]
    for r in all_rows:
        baseline=lookup.get(('V0',r['train_site'],r['test_site'],r['budget']))
        if r['version']=='V0' or baseline is None:
            continue
        covered=r['status']==baseline['status']=='covered'
        comparisons.append(dict(version=r['version'],train_site=r['train_site'],test_site=r['test_site'],budget=r['budget'],
                                delta_hits=r['hits']-baseline['hits'] if covered else '',
                                delta_percentage_points=round(r['success_rate']-baseline['success_rate'],8) if covered else '',
                                status='covered' if covered else 'under_budget'))
    if comparisons:
        with (out/'comparison.csv').open('w',newline='',encoding='utf-8-sig') as f:
            writer=csv.DictWriter(f,fieldnames=list(comparisons[0]))
            writer.writeheader()
            writer.writerows(comparisons)
    (out/'COMPLETE.json').write_text(json.dumps(dict(completed=True,rows=len(all_rows))),encoding='utf8')
    print('Completed: '+str(out.resolve()),flush=True)


if __name__=='__main__':
    main()
