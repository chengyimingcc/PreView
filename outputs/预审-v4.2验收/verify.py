"""Run locally with the project Python. Optional argument selects a staged release."""
from pathlib import Path
import os,sys,subprocess,tempfile,json,zipfile,hashlib
root=Path(__file__).resolve().parent
src=root.parent/'标审工作台'
archive=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else root.parent/'标审工作台-v4.2.zip'
baseline=root.parent/'标审工作台-v4.1.zip'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(baseline)=='d54035aefd2f258b39324a537949b5220c61d9357e965d2ea2da7a75f3142971'
with tempfile.TemporaryDirectory(prefix='bid-check-') as temp:
    tmp=Path(temp)
    with zipfile.ZipFile(archive) as z:
        assert not z.testzip() and len(set(z.namelist()))==len(z.namelist())
        with zipfile.ZipFile(baseline) as b:
            assert set(z.namelist())==set(b.namelist())|{'标审工作台/'+f for f in ['contract_rules.py','test_v42.py','bid_fields.py']}
            for f in ['test_regression.py','test_v4_fixes.py','smoke.py']:
                assert z.read('标审工作台/'+f)==b.read('标审工作台/'+f)
            ds='标审工作台/examples/eval_dataset.json'
            assert json.loads(b.read(ds))['cases']==json.loads(z.read(ds))['cases'][:5]
        for name in z.namelist():
            assert (root.parent/name).read_bytes()==z.read(name),name
        z.extractall(tmp)
    def run(cwd,*args):
        env={k:v for k,v in os.environ.items() if not k.startswith('BID_')}
        env.update(BID_DATA=str(tmp/'data'),PYTHONDONTWRITEBYTECODE='1',NO_PROXY='*',no_proxy='*',OMP_THREAD_LIMIT='1')
        r=subprocess.run([sys.executable,'-B',*args],cwd=cwd,env=env,capture_output=True,timeout=135,text=True)
        if r.returncode:
            print(r.stdout[-1400:],r.stderr[-600:])
            raise RuntimeError(args)
        return r
    report={'archive_sha256':sha(archive)}
    for i,base in enumerate((src,tmp/'标审工作台')):
        name='源代码' if not i else '解压包'
        unit=run(base,'-m','unittest','-v','test_v4_fixes','test_v42').stderr
        domain=json.loads(run(base,'eval_harness.py').stdout)
        assert 'Ran 37 tests' in unit and domain['passed']==domain['cases']==8
        report[name]=dict(unit=unit.splitlines(),domain=domain)
        print(name,unit.splitlines()[-3:],domain['passed'])
    (root/'单元与领域结果.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(run(root,'matrix.py',archive).stdout)
    dest=root/'两版对照.json'
    print(run(src,'compare_baseline.py','--baseline',baseline,'--candidate',archive,'--out',dest).stdout[-750:])
    result=json.loads(dest.read_text())
    assert result['candidate']['sha256']==sha(archive)
    assert len(result['rows'])==50 and all(r['candidate']=='PASS' for r in result['rows'])

