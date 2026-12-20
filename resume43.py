"""Stable v3 CLI for the M4.2B E / S cohort. Old clocks and historical modules are not rewritten."""
import argparse
import json
import sys
from cases import ROOT
from m3.policy import Limits
from m3.store import Store
from m42.worker import create_arm
from m42.run import inputs,read
from m42b.batch import HERE
from m43.gate import version,MODEL
from m43.stable import StablePacked,StableMenu
from task import status,summary


def main():
    rows=inputs();scopes=read(HERE/'scope.json')['inventory']
    parser=argparse.ArgumentParser(description=__doc__)
    actions=parser.add_subparsers(dest='action',required=True)
    for name in ('run','resume','status','report'):
        p=actions.add_parser(name)
        if name=='run':p.add_argument('fixture',choices=sorted(r['id'] for r in rows if scopes[r['id']]['route']!='unsupported'))
        else:p.add_argument('task_id')
        if name in ('run','resume'):p.add_argument('--pause-after',choices=['LOCATED','PROPOSED','FEEDBACK','VERIFIED'])
    args=parser.parse_args();store=Store(ROOT/'.codepilot'/'stable43')
    if args.action=='run':
        route=scopes[args.fixture]['route']
        tid=create_arm(store,args.fixture,route,version(),Limits(seconds=300),MODEL)
    else:tid=args.task_id
    if args.action=='status':result=status(store,tid)
    elif args.action=='report':result=store.read(tid,events=True)
    else:
        print('task_id:',tid,file=sys.stderr,flush=True)
        t=store.read(tid);arm=t['arm']
        if arm!=scopes[t['fixture']]['route']:raise ValueError('wrong route')
        cls=StablePacked if arm=='legacy' else StableMenu
        def pause(state):
            if state==args.pause_after:raise KeyboardInterrupt
        result=summary(cls(store,arm,version(),version,on_checkpoint=pause).run(tid))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if args.action in ('run','resume') and not result['accepted']:return 3 if result['state']=='INTERRUPTED' else 1
    return 0

if __name__=='__main__':sys.exit(main())
