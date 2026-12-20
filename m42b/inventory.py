"""Public-only scope inventory. No labels or private source used to select edit sites."""
from benchmark.audit import write
from cases import load_case,digest
from m3.store import encode
from m42.run import inputs
from m42.flow import retrieve
from m42b.batch import HERE,PROTOCOL
from m42b.editor import discover,reachable


def inventory():
    rows=inputs();info={'protocol':digest(encode(PROTOCOL)), 'inventory':{},'located':[]}
    for row in rows:
        name=row['id'];case=load_case(name)
        if row['supported']:
            info['inventory'][name]={'route':'legacy'}
            continue
        nodes=discover(case);loc=retrieve(case);menu=reachable(nodes,loc)
        info['inventory'][name]={'route':'structured' if menu else 'unsupported',
            'all_nodes':nodes,'pool':[c['method'] for c in loc['pool']],
            'located_nodes':[n['node_id'] for n in menu]}
        if menu: info['located'].append(name)
        print(name,len(nodes),len(menu),flush=True)
    return info

if __name__=='__main__':
    path=HERE/'scope.json'
    if path.exists():raise ValueError('do not rewrite frozen scope')
    write(path,inventory())
