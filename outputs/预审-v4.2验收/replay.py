"""Re-run the unchanged v4.1 challenge on a candidate in an isolated workspace.
No baseline files, default ZIP, or project data are rewritten by this script.
"""
from pathlib import Path
import hashlib, tempfile, subprocess, sys, os, zipfile, shutil, json, collections
root=Path(__file__).resolve().parent
src=root.parent/'标审工作台'
old=root.parent/'预审-独立挑战-v4.1'
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def run():
    mode=sys.argv[1] if len(sys.argv)>1 else 'stage'
    archive=root/'candidate.zip' if mode=='stage' else root.parent/'标审工作台-v4.2.zip'
    if mode=='stage':
        with zipfile.ZipFile(root.parent/'标审工作台-v4.1.zip') as z:
            files=z.namelist()+['标审工作台/'+x for x in ('contract_rules.py','bid_fields.py','test_v42.py')]
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for name in files:
                if (root.parent/name).exists():z.write(root.parent/name,name)
    lock=old/'01-预登记.md'
    assert digest(lock)=='613d447d7add9a9c0ae323cfb565c56e0949186be920f5be2f07577378fac490'
    raw=json.loads((old/'v4.1.json').read_text())
    assert digest(old/'challenge.py')==raw['script'] and digest(old/'browser.mjs')==raw['browser']
    with tempfile.TemporaryDirectory(prefix='bid-contrast-') as td:
        td=Path(td).resolve()
        driver=td/'tools';driver.mkdir()
        os.symlink(src,td/'标审工作台')
        os.symlink(archive if mode=='stage' else root.parent/'标审工作台.zip',td/'标审工作台.zip')
        for name in ['01-预登记.md','challenge.py','browser.mjs']:
            shutil.copyfile(old/name,driver/name)
        tmp=td/'bid-contrast-candidate'
        with zipfile.ZipFile(archive) as z:
            assert z.testzip() is None
            z.extractall(tmp)
        env={k:v for k,v in os.environ.items() if not k.startswith('BID_')}
        env.update(BID_DATA=str(tmp/'data'),NO_PROXY='*',no_proxy='*',BID_OCR_LANG='eng',PYTHONDONTWRITEBYTECODE='1',OMP_THREAD_LIMIT='1')
        os.symlink(archive,td/'标审工作台-v4.1.zip')
        # The v4.1 argument activates current-archive byte comparison, it does not select the executable.
        r=subprocess.run([sys.executable,'-B',str(driver/'challenge.py'),'v4.1'],cwd=tmp/'标审工作台',env=env,text=True,capture_output=True,timeout=120)
        if r.returncode:raise RuntimeError(r.stderr[-600:]+r.stdout[-500:])
        result=json.loads((driver/'v4.1.json').read_text())
        result.update(archive='v4.2',archive_sha256=digest(archive))
        baseline={(x['item'],x['case']):x for x in raw['results']}
        snapshot={(x['item'],x['case']):x for x in result['results']}
        (root/'挑战实测.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
        print(digest(archive),collections.Counter(x['result'] for x in result['results']))
        for x in result['results']:
            if x['result']!='PASS':print(x['item'],x['case'],str(x['actual'])[:320])
        assert len(baseline)==len(snapshot)==len(result['results'])==94 and set(baseline)==set(snapshot)
        assert all(x['expected']==baseline[k]['expected'] for k,x in snapshot.items())
        assert all(x['result']=='PASS' for x in result['results'])
        for helper in ('confirm.py','doc_check.py'):
            # Only replace target/version pinning in the launchers, never inputs or assertions.
            text=(old/helper).read_text()
            if helper=='confirm.py':
                text=text[:text.index('if len(sys.argv)')]+text[text.index('import io,socket,time,urllib.request'):]
                (driver/helper).write_text(text)
                env.update(BID_DATA=str(tmp/'fresh'))
                subprocess.run([sys.executable,'-B',str(driver/helper),'v4.2'],cwd=tmp/'标审工作台',env=env,timeout=35,check=True)
                j=json.loads((driver/'v4.2-API复验.json').read_text())
                assert [x['total'] for x in j[:2]]==[100,100] and [x['actual'] for x in j[2:]]==[0,8]
                shutil.copyfile(driver/'v4.2-API复验.json',root/'API复验.json')
            else:
                os.symlink(archive,td/'标审工作台-v4.2.zip')
                (driver/'01-预登记.md').write_text(lock.read_text()+'\n- v4.2 '+digest(archive))
                (driver/helper).write_text(text.replace("('v4','v4.1')","('v4.2',)"))
                subprocess.run([sys.executable,'-B',str(driver/helper)],env=env,timeout=65,check=True)
                shutil.copyfile(driver/'DOC复验.json',root/'DOC复验.json')
if __name__=='__main__':run()
