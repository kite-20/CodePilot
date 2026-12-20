"""Typed finite edits. Analysis sees only registered original production files."""
import difflib
import json
import re
import subprocess
import tempfile
from pathlib import Path

from cases import FIXTURES,ROOT,digest
from m2.patch import Change,unique
from m3.store import encode

FIELDS=('file','method','start','end','line','kind','type','scope','operation','parameter','before','after')
TYPES={'logic':'BOOLEAN','regroup':'BOOLEAN','guard':'BOOLEAN','arithmetic':'INT',
       'divisor':'INT','offset':'INT','reset':'INT'}


def parse_rows(output,sources):
    nodes=[];seen=set()
    for line in output.splitlines():
        row=dict(zip(FIELDS,line.split('\t'),strict=True))
        if not all(row.values()) or TYPES.get(row['operation'])!=row['type']:
            raise ValueError('missing or wrong type proof')
        for k in ('start','end','line'):row[k]=int(row[k])
        file=row['file'];src=sources[file]
        start,end=row['start'],row['end']
        if (not 0<=start<end<=len(src) or src[start:end]!=row['before'] or row['line']!=src.count('\n',0,start)+1
                or row['before']==row['after'] or not re.fullmatch(r'[a-zA-Z0-9_ .!<>=&|%+*/()?:-]{1,180}',row['after'])
                or re.search(r'\b\w+\s*\(|//|/\*|\*/|\+\+|--',row['after'])):
            raise ValueError('invalid original span or non-pure rendering')
        identity=(file,start,end,row['operation'],row['parameter'])
        if identity in seen:raise ValueError('ambiguous node')
        seen.add(identity)
        row.update(base=digest(src),node_id=digest(encode(row)))
        nodes.append(row)
    return nodes


def discover(case,timeout=25):
    expected=FIXTURES[case.name]
    if case.tests!=frozenset([expected[0]]) or set(expected)!=set(case.sources):raise ValueError('invalid source set')
    sources={f:case.sources[f] for f in expected[1:]}
    # Java SourcePositions count UTF-16 units; this initial editor is deliberately ASCII-only.
    for file,src in sources.items():
        if (not re.fullmatch(r'[A-Za-z]+\.java',file) or not src.isascii() or '\\u' in src or '\r' in src):
            raise ValueError('unsupported file or encoding')
    with tempfile.TemporaryDirectory(dir=ROOT) as wd:
        for file,src in sources.items(): (Path(wd)/file).write_bytes(src.encode())
        result=subprocess.run(['java',str(ROOT/'m42b/Nodes.java'),*sorted(sources)],cwd=wd,timeout=timeout,
                              capture_output=True,encoding='utf-8',errors='replace')
    if result.returncode:raise RuntimeError('node analysis failed: '+result.stderr[:300])
    return parse_rows(result.stdout,sources)


def reachable(nodes,location):
    order={(r['file'].rsplit('/',1)[-1],r['method']):i for i,r in enumerate(location['pool'])}
    return sorted((n for n in nodes if (n['file'],n['method']) in order),
                  key=lambda n:(order[n['file'],n['method']],n['start'],n['end'],n['operation'],n['parameter']))[:12]


def choose(answer,nodes):
    if not isinstance(answer,str) or len(answer)>128:raise ValueError('invalid response length')
    obj=json.loads(answer,object_pairs_hook=unique)
    if not isinstance(obj,dict) or set(obj)!={'choice'} or type(obj['choice']) is not int:
        raise ValueError('one integer choice only')
    i=obj['choice']
    if not 0<=i<=len(nodes):raise ValueError('out of bounds')
    return None if i==0 else nodes[i-1]


def render(case,location,selection,answer,*,timeout=25):
    # Never trust a persisted alternative. Rebuild the typed menu from the original and compare it in full.
    if not selection or not location.get('pool'):raise ValueError('no bound evidence')
    if any(location['visible_source_hashes'].get(f)!=digest(v) for f,v in case.sources.items()):
        raise ValueError('stale snapshot')
    fresh=reachable(discover(case,timeout),location)
    if encode(fresh)!=encode(selection):raise ValueError('stale or mismatched typed menu')
    node=choose(answer,fresh)
    if node is None:raise ValueError('no choice')
    f=node['file'];src=case.sources[f];start,end=node['start'],node['end']
    if f not in FIXTURES[case.name][1:] or f in case.tests or digest(src)!=node['base']:
        raise ValueError('not an original production source')
    updated=src[:start]+node['after']+src[end:]
    path=f'fixtures/{case.name}/{f}'
    diff=''.join(difflib.unified_diff(src.splitlines(True),updated.splitlines(True),'a/'+path,'b/'+path))
    return Change(f,node['base'],updated,diff,node['operation']+':'+node['parameter'])
