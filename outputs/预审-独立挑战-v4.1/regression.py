"""Run the previous two suites independently. Unpack copies only."""
import os,sys,subprocess,json,pathlib,tempfile,zipfile,hashlib,shutil
from pathlib import Path
root=Path(__file__).resolve().parent
env={k:v for k,v in os.environ.items() if not k.startswith('BID_')}
env.update(PYTHONDONTWRITEBYTECODE='1',NO_PROXY='*',no_proxy='*')
base,cand=[root.parent/('标审工作台-'+v+'.zip') for v in ('v4','v4.1')]
plan=(root/'01-预登记.md').read_text()
for p in [base,cand]:
    assert hashlib.sha256(p.read_bytes()).hexdigest() in plan
with tempfile.TemporaryDirectory() as td:
    env['BID_DATA']=td
    for i,z in enumerate([base,cand]):
        with zipfile.ZipFile(z) as arc:arc.extractall(Path(td)/str(i))
    a,b=[Path(td)/str(i)/'标审工作台' for i in range(2)]
    result=subprocess.run([sys.executable,'-B','compare_baseline.py','--baseline',str(base),'--candidate',str(cand),'--out',str(root/'固定47.json')],cwd=b,env=env,capture_output=True,text=True,timeout=95)
    print(result.returncode,result.stdout[:375],result.stderr[-170:])
    shutil.copyfile(b/'test_v4_fixes.py',a/'test_v4_fixes.py')
    outputs={}
    for ver,path in [('v4',a),('v4.1',b)]:
        r=subprocess.run([sys.executable,'-B','-m','unittest','-v','test_v4_fixes'],cwd=path,env=env,timeout=15,text=True,capture_output=True)
        print(ver,r.returncode,r.stderr[-99:])
        outputs[ver]=dict(exit=r.returncode,details=r.stderr.replace(td,'<tmp>'))
    (root/'原专项11.json').write_text(json.dumps(outputs,ensure_ascii=False,indent=2))
