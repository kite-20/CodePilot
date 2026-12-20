"""Read-only publication boundary. No runner, model, Docker or database imports."""
import json
import re

from cases import ROOT, digest

RUN = ROOT / 'experiments' / 'm44-20261219T144743Z-fe84f97f'
INDEX_PIN = '52b13128a0b537179a864b1add514f8deee41331a1f4223f33e0761c241a0a44'
COVERAGE_PIN = '6a4a90af24ee922d96880dee56fe44f05e084f529e038982841e179004400ba5'
HOLDOUT_PIN = 'fc1956a411d86d7114bf2f5371b4afec54d9401098d60fa8e52086285292af5a'
STRATEGY = 'c3727de1e4a4172ed91a230974aed625fdbd275866d2683296934ba252cd93cd'
TITLES = {
    'workshop':'手工坊报名', 'studio':'摄影棚营业时间', 'deposit':'器材押金退还', 'orchard':'果园采摘日期',
    'dispatch':'订单出库', 'festival':'节目单时长', 'couponweek':'优惠券有效期', 'courier':'快递附加费',
    'bookshelf':'电子书上架', 'roast':'咖啡烘焙取样', 'market':'商品分区', 'gallery':'夜展开放时间',
    'payout':'团队收入分配', 'rain':'有效降雨均值', 'streak':'连续训练天数',
}
ARMS = ('A','B','C','D')
MISSING = 'MISSING'


def pinned(path, sha):
    raw = path.read_text(encoding='utf8')
    if digest(raw) != sha:
        raise ValueError('digest mismatch')
    return json.loads(raw)


def outcome(t):
    if t['state'] == 'SUCCEEDED' and t.get('accepted'):
        return 'success'
    if t['state'] == 'UNCERTAIN':
        return 'unknown'
    if t['state'] in ('FAILED','STALE'):
        return 'failed' if any('verification' in a for a in t['attempts']) else 'stopped'
    return 'active'


def project(t, live=False):
    """Whitelist scalar evidence only. In particular no raw call, suite output or judge paths."""
    name = t['fixture']
    if name not in TITLES or t['strategy'] != STRATEGY:
        raise ValueError('unreviewed task')
    loc = t.get('location', {})
    graph, files, nodes = [], {}, []
    for row in loc.get('pool', []):
        for path in row.get('paths', []):
            for e in path['edges']:
                edge = {k:e[k] for k in ('caller','callee','expression','line','public')}
                if edge not in graph:
                    graph.append(edge)
    for n in t.get('menu', []):
        f = n['file']
        if not re.fullmatch('[A-Za-z]+[.]java', f):
            raise ValueError('invalid file')
        if f not in files:
            src = (ROOT/'fixtures'/name/f).read_text(encoding='utf8')
            if digest(src) != n['base'] or n['base'] != loc['visible_source_hashes'][f]:
                raise ValueError('source drift')
            files[f] = src
        nodes.append({k:n[k] for k in ('file','line','start','end','method','before','after','operation','node_id')})
    calls, proposals = [], []
    data = t.get('samples', {})
    for a in t['attempts']:
        if 'call' in a:
            c = a['call']
            calls.append({k:c.get(k) for k in ('role','received','elapsed_ms','input_tokens','output_tokens')})
        if a.get('role') == 'counter':
            data = a.get('data', data)
        if a.get('role') != 'proposal':
            continue
        steps = a.get('verification', {}).get('steps', {})
        probe = a.get('probe', {})
        actual = probe.get('steps', {}).get('probe', {}).get('output','').splitlines()
        observations = []
        if probe.get('status') == 'observed':
            for item, got in zip(data['verified'], actual, strict=True):
                observations.append(dict(args=item['args'], expected=item['expected'], actual=got,
                                         mismatch=any(m['args']==item['args'] for m in probe['mismatches'])))
        number = a.get('canonical_choice')
        if number and nodes[number-1]['node_id'] != a['node_id']:
            raise ValueError('choice drift')
        proposals.append(dict(number=number, position=a.get('choice'), source=a['source'],
                              excluded=a.get('excluded', []), failure=a.get('failure'),
                              patched='updated' in a, observations=observations,
                              compile=steps['compile']['exit']==0 if 'compile' in steps else None,
                              original=steps.get('original', {}).get('passed'),
                              regression=steps.get('regression', {}).get('passed')))
    u = t['usage']
    return dict(name=name, title=TITLES[name], arm='A' if t['arm']=='first' else t['arm'],
                mode='live' if live else 'archive', id=t['task_id'], state=t['state'], status=outcome(t),
                reason=t.get('reason'), problem=t['problem'], failure=t['failure'].splitlines()[0],
                model=t['versions']['provider'] if t['provider']!='offline_rules' else None,
                files=files, graph=graph, nodes=nodes, proposals=proposals, calls=calls,
                valid=len(data.get('verified',[])), rejected=len(data.get('rejected',[])),
                limits=t['limits'], elapsed=t['elapsed_ms'], usage={k:u[k] for k in
                    ('calls','charged_tokens','input_tokens','output_tokens','unknown_calls')},
                events=[dict(state=e['to'],ms=e['elapsed_ms'],event=e['event']) for e in t['events']])


class Archive:
    def __init__(self, folder=RUN):
        snap = folder/'snapshot-65'
        pins = pinned(snap/'digests.json', INDEX_PIN)
        coverage = pinned(snap/'coverage.json', COVERAGE_PIN)
        new = {r['id'] for r in pinned(ROOT/'m44/corpus/public.json', HOLDOUT_PIN)}
        self.details = {}
        rows = []
        for name,title in TITLES.items():
            statuses = {}
            for arm in ARMS:
                key = f"{name}.0.{'first' if arm=='A' else arm}"
                try:
                    t = pinned(folder/(key+'.json'), pins[key])
                    detail = project(t)
                    if (detail['name'],detail['arm'],t['rotation']) != (name,arm,0):
                        raise ValueError('wrong arm')
                except (KeyError, OSError, ValueError, TypeError, IndexError):
                    statuses[arm] = MISSING
                    continue
                statuses[arm] = detail['status']
                self.details[name,arm] = detail
            rows.append(dict(name=name,title=title,new=name in new,status=statuses))
        stats = {}
        for arm in ARMS:
            cells = [self.details[n,arm] for n in TITLES if (n,arm) in self.details]
            stats[arm] = dict(passed=sum(d['status']=='success' for d in cells),
                              new=sum(d['status']=='success' and d['name'] in new for d in cells),
                              missing=len(rows)-len(cells), elapsed=sum(d['elapsed'] for d in cells),
                              **{k:sum(d['usage'][k] for d in cells) for k in ('calls','charged_tokens','unknown_calls')})
        self.index = dict(rows=rows, stats=stats, coverage=coverage, total=len(rows), new=len(new),
                          batch=folder.name, version=STRATEGY[:10])
