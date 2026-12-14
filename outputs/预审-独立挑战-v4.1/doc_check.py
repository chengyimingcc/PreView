"""Confirm legacy DOC in both the live converter path and an isolated PATH without it."""
import shutil,subprocess,sys,os,zipfile,tempfile,json,hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
plan=(root/'01-预登记.md').read_text()
with tempfile.TemporaryDirectory(prefix='bid-doc-check-') as tmp:
    p=Path(tmp)
    original=p/'原始文件.txt'
    original.write_text('项目编号：SZ-906-K\n正文 12\n末行-DA782',encoding='utf-8')
    doc=p/'材料 (一).doc'
    subprocess.run(['textutil','-convert','doc','-format','txt','-encoding','UTF-8','-output',str(doc),str(original)],timeout=15,check=True)
    assert doc.read_bytes().startswith(bytes.fromhex('d0cf11e0a1b11ae1'))
    out={}
    code="""import engine,json,sys,os
from pathlib import Path
from unittest.mock import patch
data=Path(sys.argv[1]).read_bytes()
res={}
for key,path in [('installed',os.environ['PATH']),('absent','')]:
    with patch.dict(os.environ,PATH=path):
        try:
            parts,notes=engine.normalize('材料 (一).doc',data)
            res[key]=dict(text=' '.join(x['text'] for x in parts),notes=notes)
        except Exception as e:res[key]=dict(error=str(e)[:240])
print(json.dumps(res,ensure_ascii=False))
"""
    for v in ('v4','v4.1'):
        z=root.parent/f'标审工作台-{v}.zip'
        assert ('- '+v+' '+hashlib.sha256(z.read_bytes()).hexdigest()) in plan
        with zipfile.ZipFile(z) as arc:arc.extractall(p/v)
        env={k:x for k,x in os.environ.items() if not k.startswith('BID_')}
        r=subprocess.run([sys.executable,'-B','-c',code,str(doc)],env=env,cwd=p/v/'标审工作台',text=True,capture_output=True,timeout=55,check=True)
        out[v]=json.loads(r.stdout)
        print(v,out[v])
(root/'DOC复验.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))

