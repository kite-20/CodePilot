"""Task-level stages; rates contain their own denominators. No successful-run filtering."""
from collections import Counter


def rate(num, den):
    return {'numerator': num, 'denominator': den, 'value': num/den if den else None}


def hit(name, candidates, gold):
    for i, c in enumerate(candidates[:3], 1):
        if (c['file'], c['method']) == (f"fixtures/{name}/{gold['file']}", gold['method']):
            return i
    return None


def stages(task):
    attempts = task.get('attempts', [])
    steps = [a['verification']['steps'] for a in attempts if 'verification' in a]
    compiled = [s for s in steps if s['compile']['exit'] == 0]
    public = [s for s in compiled if s.get('original', {}).get('passed') is True]
    rejected = [s for s in public if s.get('regression', {}).get('passed') is False]
    success = bool(task.get('accepted'))
    if success and not any(s.get('regression', {}).get('passed') is True for s in public):
        raise ValueError('missing acceptance evidence')
    return {'valid': any('diff' in a for a in attempts), 'compiled': bool(compiled),
            'public': bool(public), 'full': success, 'public_candidates': len(public),
            'false_accepts': len(rejected), 'edits': sum('raw' in a for a in attempts),
            'duplicates': int(task.get('reason') == 'repeated_patch'),
            'timeout': task.get('reason') == 'timeout' or task.get('error') == 'timeout' or task.get('budget') == 'seconds',
            'environment': task.get('reason') in ('model_unavailable','environment_error'),
            'elapsed_ms': task.get('elapsed_ms', 0), **task.get('usage', {})}


def group(rows):
    n = len(rows)
    ranks = [r['rank'] for r in rows]
    metrics = {'tasks': n, 'coverage': rate(sum(r['supported'] for r in rows), n),
               'top1': rate(ranks.count(1), n), 'top3': rate(sum(i is not None for i in ranks), n),
               'mrr': rate(sum(1/i for i in ranks if i), n),
               'rank_histogram': dict(Counter(str(i or 'miss') for i in ranks))}
    for arm in ('offline_rules', 'qwen2:1.5b'):
        data = [r[arm] for r in rows]
        def total(k):
            values = [d.get(k, 0) for d in data]
            return None if None in values else sum(values)
        def cost(k):
            return rate(total(k),total('full')) if total(k) is not None else {
                'numerator':None, 'denominator':total('full'), 'value':None}
        metrics[arm] = {
            **{k:rate(total(k),n) for k in ('valid','compiled','public','full','timeout','environment')},
            **{k:total(k) for k in ('calls','input_tokens','output_tokens','unknown_calls','charged_tokens','elapsed_ms')},
            'executed_tasks': sum(d['state'] != 'unsupported' for d in data),
            'mean_elapsed_ms':rate(total('elapsed_ms'),sum(d['state'] != 'unsupported' for d in data)),
            'false_accept_risk': rate(total('false_accepts'),total('public_candidates')),
            'repeated_patch': rate(total('duplicates'),total('edits')),
            'per_success':{k:cost(k) for k in ('calls','input_tokens','output_tokens','elapsed_ms')},
            'reasons':dict(Counter(d['reason'] for d in data))}
    return metrics


def summarize(rows):
    slices = {'all':rows, 'new':[r for r in rows if r['split']!='history']}
    for key in ('dev','frozen','history','L1','L2','L3'):
        slices[key]=[r for r in rows if key in (r['level'],r['split'])]
    return {key:{'all':group(part),'supported':group([r for r in part if r['supported']])}
            for key,part in slices.items()}
