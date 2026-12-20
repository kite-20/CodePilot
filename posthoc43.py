"""Optional post-run comparison only. No imports from this file in any worker or model path."""
import argparse
import json
from pathlib import Path
from benchmark.audit import write
from m43.run import RESULTS,folder_for,read


def compare(folder,mentor,gate):
    def supplied(name):return json.loads((mentor/name).read_text(encoding='utf-8-sig'))
    prior=supplied('首项对照.json')['trials']
    original=read(RESULTS/gate/'old.json')
    old=supplied('恢复提示差异.json')['archive_E']
    changes={k:bool(original[k]['before']==v['original'] and original[k]['after']==v['reloaded']) for k,v in old.items()}
    result={}
    for k,v in prior.items():
        if not k.isalpha():raise ValueError('bad task id')
        t=read(folder/(k+'.0.first.json'))
        result[k]=dict(node_equal=t['attempts'][0]['node_id']==v['first']['node_id'],
                       checks_equal=t['attempts'][0]['verification']['steps']==v['result']['steps'],
                       mentor_first=v['result']['status']=='passed',mentor_historical_model=v['original_model_accepted'],
                       current_first=t['accepted'])
    return {'posthoc_only':True,'old_hashes_match':changes,'old_first_comparison':result}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run');p.add_argument('mentor',type=Path)
    opts=p.parse_args();folder=folder_for(opts.run)
    data=compare(folder,opts.mentor,'gate43-20261219T134908Z');path=folder/'mentor-posthoc.json'
    if path.exists():assert read(path)==data
    else:write(path,data)
    print(json.dumps(data,ensure_ascii=False))
