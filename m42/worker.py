"""M4.2: bind a frozen arm to M3. No second proposal/validation/retry loop."""
import time
from m3.policy import Stale
from m3.worker import Worker
from m42.context import projection
from m42.flow import baseline,retrieve


class ArmWorker(Worker):
    def __init__(self, store, arm, version, current, **kwargs):
        super().__init__(store,**kwargs)
        self.arm=arm
        self.version=version
        self.current=current

    def check_version(self):
        super().check_version()
        if (self.t['arm']!=self.arm or self.t['strategy']!=self.version or self.current()!=self.version):
            raise Stale('M4.2 retrieval or protocol changed')

    def step(self):
        if self.t['state']!='LOCATING':
            return super().step()
        mode=baseline if self.arm=='A' else retrieve
        start=time.monotonic()
        try:
            result=mode(self.case,timeout=min(25,self.allowance()))
        except RuntimeError as exc:
            return self.stop('environment_error',error=str(exc)[:300])
        result['elapsed_ms']=round((time.monotonic()-start)*1000)
        self.t['location']=result
        if not result['candidates']:
            return self.stop('insufficient_evidence')
        self.move('LOCATED','location_saved')

    def projected(self):
        t=self.t
        previous=tuple(a['raw'] for a in t['attempts'][:-1] if 'raw' in a)
        return projection(self.case,t['location'],self.arm,previous,t.get('feedback',''))

    def request(self):
        return self.projected()[0]

    def propose(self):
        _,log=self.projected()
        self.t['attempts'][-1]['selection']=log
        if 'stop' in log:
            return self.stop(log['stop'])
        return super().propose()

    def before_send(self,call,version):
        if call['prompt_sha256']!=self.t['attempts'][-1]['selection']['prompt_sha256']:
            raise Stale('projection mismatch')
        super().before_send(call,version)


def create_arm(store,name,arm,version,limits,model):
    # Create through the M3 policy with an arm-specific snapshot and isolated ledger.
    from m3.policy import create
    class Bound:
        def create(self, data):
            return store.create(dict(data,arm=arm,strategy=version))
    return create(Bound(),name,model,limits)
