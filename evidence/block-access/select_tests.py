"""select_tests.py ARCHIVE INDEX OUT: every blockchain_test of an Amsterdam network, one JSON line each."""
import tarfile,json,sys,collections
arch,index,out=sys.argv[1:]
want={}
for c in json.load(open(index))['test_cases']:
    if c['format']=='blockchain_test' and 'Amsterdam' in c['fork']: want.setdefault('fixtures/'+c['json_path'],[]).append(c['id'])
total=sum(map(len,want.values())); n=0
with tarfile.open(arch,'r|gz') as t, open(out,'x') as f:
    for m in t:
        if m.name in want:
            d=json.load(t.extractfile(m))
            for i in want.pop(m.name):
                f.write(json.dumps({'id':i,**{k:v for k,v in d[i].items() if k!='_info'}},separators=(',',':'))+'\n'); n+=1
            if not want: break
print(total,n,len(want))
