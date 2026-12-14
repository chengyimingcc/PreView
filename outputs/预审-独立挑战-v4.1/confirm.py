"""Second path for A2 and B4. Reuse the isolated ZIP launcher and client, no scoring changes."""
from pathlib import Path
import subprocess,sys,os,json
parent=Path(__file__).resolve().parent
if len(sys.argv)==1:
    for ver in ('v4','v4.1'):
        import tempfile,zipfile,hashlib
        archive=parent.parent/('标审工作台-'+ver+'.zip')
        plan=(parent/'01-预登记.md').read_text()
        assert ('- '+ver+' '+hashlib.sha256(archive.read_bytes()).hexdigest()) in plan
        with tempfile.TemporaryDirectory(prefix='bid-contrast-') as td:
            with zipfile.ZipFile(archive) as z:z.extractall(td)
            env={k:v for k,v in os.environ.items() if not k.startswith('BID_')}
            env.update(BID_DATA=str(Path(td)/'data'),NO_PROXY='*',no_proxy='*',PYTHONDONTWRITEBYTECODE='1')
            subprocess.run([sys.executable,'-B',str(parent/'confirm.py'),ver],cwd=Path(td)/'标审工作台',env=env,check=True,timeout=45)
    sys.exit(0)
import io,socket,time,urllib.request
ver=sys.argv[1]
src=Path.cwd()
assert src.name=='标审工作台' and src.parent.name.startswith('bid-contrast-') and Path(os.environ['BID_DATA']).resolve().parent==src.parent
sys.path.insert(0,str(src))
from docx import Document
from test_regression import make_client,form
def start():
    global proc,base,call,wait
    with socket.socket() as s:
        s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
    base=f'http://127.0.0.1:{port}'
    proc=subprocess.Popen([sys.executable,'-B','-m','uvicorn','app:app','--port',str(port),'--no-access-log','--log-level','error'],stdout=subprocess.DEVNULL)
    for i in range(75):
        try:
            urllib.request.urlopen(base,timeout=1).close()
            call,wait=make_client(base)
            return
        except OSError:time.sleep(.1)
    raise RuntimeError('startup')
def stop():
    proc.terminate()
    try: proc.wait(timeout=6)
    except subprocess.TimeoutExpired:proc.kill();proc.wait()
def api(path,body=None):
    status,x=call(path,body)
    if status!=200:raise ValueError(path,status,str(x)[:160])
    return x
def submit(txt,kind='strategy',title='独立对照',**opt):
    j=api('/jobs',form(dict(type=kind,title=title,intel='false',**opt),[('files','独立材料 (07).txt',txt.encode())]))
    j=wait(j['id'])
    if j['status']!='已完成':raise RuntimeError(str(j.get('error')))
    return j
def blob(obj):
    b=io.BytesIO();obj.save(b);return b.getvalue()
checks=[]
try:
    start()
    for mode,headers in [('常规',['评分项','分值（分）','评分标准']),('调整列顺序',['序号','分值（分）','评分项','评分标准'])]:
        d=Document();d.add_paragraph('第三章 评标标准')
        t=d.add_table(rows=0,cols=len(headers))
        rows=[headers]
        for idx,(label,points) in enumerate([('技术方案',55),('类似业绩',25),('报价',20),('合计',100)],1):
            rows.append([label,points,'按响应情况评定'] if len(headers)==3 else [idx,points,label,'按响应情况评定'])
        for vals in rows:
            for cell,v in zip(t.add_row().cells,vals):cell.text=str(v)
        j=api('/jobs',form(dict(type='strategy',title='表格核对',intel='false'),[('files','表格核对.docx',blob(d))]))
        job=wait(j['id'])
        r=job['result']
        checks.append(dict(tag='A2',mode=mode,input=rows,status=job['status'],scores=[(s['text'],s['points']) for s in r['scores']],total=r['strategy'].get('total'),notes=r.get('notes')))
    for i,day in enumerate(('2025-01-01','2024-12-31')):
        text=f'管网运维服务合同 合同编号：SY-09{i} 签订日期：{day}'
        api('/records/assets',dict(title='合同-'+day,verified=True,status='已入库',category='业绩证明',nature='已签合同',text=text,profile='default'))
        job=submit('项目名称：管网运维服务\n第三章 评标标准\n类似业绩40分，签订日期为2024年1月1日至2024年12月31日（含首尾），每份同类合同得8分，最高40分。')
        m=job['result']['matrix'][0]
        checks.append(dict(tag='B4',added=text,expected=i*8,actual=m['low'],high=m['high'],basis=m.get('counted_contracts')))
finally:
    stop()
path=parent/(ver+'-API复验.json')
path.write_text(json.dumps(checks,ensure_ascii=False,indent=2))
print(ver,[(x['tag'],x.get('total',x.get('actual')),x.get('notes')) for x in checks])

