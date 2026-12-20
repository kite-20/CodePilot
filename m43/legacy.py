"""Reproduce the old order bug without sending a request or reading an experiment."""
import json
from datetime import datetime,timezone
from benchmark.audit import write
from cases import digest,load_case
from m3.store import encode
from m42.flow import retrieve
from m42.run import inputs,RESULTS
from m42b.packing import pack
from m2.ollama import prompt


def reproduce(folder):
    result={}
    for r in inputs():
        if not r['supported']:continue
        c=load_case(r['id']); graph=retrieve(c)
        fresh=prompt(pack(c,graph)[0],())
        saved=prompt(pack(c,json.loads(encode(graph)))[0],())
        result[c.name]=dict(before=digest(fresh),after=digest(saved),same=fresh.encode()==saved.encode())
        write(folder/'old.json',result)
    print('legacy mismatches:',[k for k,r in result.items() if not r['same']])


if __name__=='__main__':
    folder=RESULTS/datetime.now(timezone.utc).strftime('gate43-%Y%m%dT%H%M%SZ')
    folder.mkdir();print(folder.name,flush=True);reproduce(folder)
