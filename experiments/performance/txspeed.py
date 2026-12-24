import os,sys,subprocess,hashlib,time,json,statistics,random
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from tests.test_state_exec import ENV,TARGET,account
sender="0x"+"33"*20
def payload(case,code):
    obj={"id":case,"fork":"Osaka","env":ENV,"pre":{sender:account("0x00","0x09896800"),TARGET:account("0x01","0x00","0x"+code)},
         "tx":{"type":0,"sender":sender,"nonce":"0x","gasLimit":"0x0186a0","to":TARGET,"value":"0x","data":"0x",
          "maxFeePerGas":"0x09","maxPriorityFeePerGas":"0x09","accessList":[]}}
    return (json.dumps(obj,separators=(',',':'))+"\n").encode()
cases=[
 ("squares","5f6103e85b808002820191506001900380600457505f5260205ff3",69020,sum(i*i for i in range(1,1001))),
 ("store","602a5f555f545f5260205ff3",43220,42),
 ("empty","",21000,None)]

# End-to-end bevm-tx JSONL wall time on one CPU, including process startup and I/O.
# No decoder, sender recovery, external roots or native backend in this measurement.
os.sched_setaffinity(0,{2})
old,new=sys.argv[1:]
def run(binary,buf):
    start=time.monotonic_ns()
    r=subprocess.run([binary],input=buf,capture_output=True,check=True,timeout=40)
    elapsed=time.monotonic_ns()-start
    assert not r.stderr
    return elapsed,r.stdout
def digest(b):return hashlib.sha256(b).hexdigest()
print('binary hashes',*[digest(Path(bin).read_bytes()) for bin in (old,new)],flush=True)
rng=random.Random(4717)
for name,code,gas,out in cases:
    msg=payload(name,code)
    expected=run(old,msg)[1]
    result=json.loads(expected)
    assert result['status']=='accepted' and result['success'] and result['gasUsed']==gas and result['logs']==[]
    assert result['output']==('0x' if out is None else f'0x{out:064x}')
    assert run(new,msg)[1]==expected
    print(name,digest(msg),digest(expected),flush=True)
    count=128
    while True:
        buf=msg*count
        want=expected*count
        def trial(binary):
            dt,output=run(binary,buf)
            assert output==want
            return dt
        if min(trial(old),trial(new))>=95000000:break
        count*=2
        assert count<=32768
    for kind,b in [('AA',old),('AB',new)]:
        pairs=[]
        for i in range(32):
            if i%2: v,u=trial(b),trial(old)
            else: u,v=trial(old),trial(b)
            pairs.append((u,v))
            print(name,kind,i,count,u,v,flush=True)
        med=statistics.median
        ratios=[u/v for u,v in pairs]
        boots=sorted(med(rng.choices(ratios,k=32)) for _ in range(5000))
        lo,hi=boots[125],boots[4874]
        quality=min(min(pair) for pair in pairs)>=50000000
        if kind=='AA': ok=quality and lo>=.95 and hi<=1.05
        print('RESULT',name,kind,'us',*[round(med(t)/count/1000,3) for t in zip(*pairs)],
              'speed',*[round(x,4) for x in (med(ratios),lo,hi,med(ratios[:16]),med(ratios[16:]))],
              'quality',quality and ok,flush=True)
