"""Independent zero-call first-candidate audit. Not a replacement for any frozen cell."""
import time
from datetime import datetime,timezone
from cases import load_case,digest
from m2.judge import Judge
from m42.flow import retrieve
from m42b.editor import reachable,discover,render
from m43.run import RESULTS,register,version,write


def audit():
    tasks=register();folder=RESULTS/datetime.now(timezone.utc).strftime('first43-%Y%m%dT%H%M%SZ')
    folder.mkdir();print(folder.name,flush=True)
    results={}
    for name,meta in tasks.items():
        if meta['group']!='new_multi':continue
        deadline=time.monotonic()+150;case=load_case(name);loc=retrieve(case)
        menu=reachable(discover(case),loc)
        if [n['node_id'] for n in menu]!=meta['node_ids']:raise ValueError('menu changed')
        change=render(case,loc,menu,'{"choice":1}')
        try:
            judge=Judge(name,deadline);original=judge.verify()
        except (TimeoutError,RuntimeError) as error:
            write(folder/'timeout.json',dict(fixture=name,stage='isolation or original',error=str(error),candidate_ran=False))
            raise
        if original['steps']['original']['output']!=case.failure:raise ValueError('baseline drift')
        result=judge.verify(change)
        if result['hashes']!={**original['hashes'],change.filename:digest(change.updated)}:raise ValueError('source drift')
        record=dict(mode='supplemental_direct_first',strategy=version(),fixture=name,model_calls=0,
                    node_id=menu[0]['node_id'],diff=change.diff,proof=judge.proof,baseline=original,result=result)
        write(folder/f'{name}.json',record);results[name]=result['status'];print(name,results[name],flush=True)
    write(folder/'summary.json',results)

if __name__=='__main__':audit()
