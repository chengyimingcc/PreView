"""Run from this directory with the project interpreter, python -B challenge.py.
Tests only the two pinned ZIPs. No requests to any external service."""
from pathlib import Path
import io,json,os,sys,zipfile,tempfile,subprocess,re,hashlib,shutil,time,traceback,socket
import urllib.request,urllib.parse,http.server,threading
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
sha=lambda b: hashlib.sha256(b).hexdigest()
lock=ROOT/'01-预登记.md'
assert sha(lock.read_bytes())=='613d447d7add9a9c0ae323cfb565c56e0949186be920f5be2f07577378fac490'
if len(sys.argv)==1:
    for v in ['v4','v4.1']:
        archive=ROOT.parent/f'标审工作台-{v}.zip'
        assert f'- {v} '+sha(archive.read_bytes()) in lock.read_text()
        with tempfile.TemporaryDirectory(prefix='bid-contrast-') as td:
            with zipfile.ZipFile(archive) as z:
                z.extractall(td)
            env={k:v for k,v in os.environ.items() if not k.startswith('BID_')}
            env.update(BID_DATA=str(Path(td)/'data'),NO_PROXY='*',no_proxy='*',BID_OCR_LANG='eng',PYTHONDONTWRITEBYTECODE='1',OMP_THREAD_LIMIT='1')
            r=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),v],cwd=Path(td)/'标审工作台',env=env,timeout=140)
            if r.returncode: sys.exit(r.returncode)
    sys.exit(0)

ver=sys.argv[1]
src=Path.cwd()
assert src.name=='标审工作台' and src.parent.name.startswith('bid-contrast-') and Path(os.environ['BID_DATA']).resolve().parent==src.parent
sys.path.insert(0,str(src))
import engine as eng,services,fitz,openpyxl
from docx import Document
from test_regression import make_client,form
from compare_baseline import run_smoke
out=[]
def record(tag,label,expected,actual,ok):
    out.append(dict(item=tag,case=label,expected=expected,actual=actual,result='PASS' if ok else 'FAIL'))
def eq(tag,label,expected,actual):
    record(tag,label,expected,actual,actual==expected)
def run(fn):
    try: fn()
    except Exception:
        detail=traceback.format_exc()[-740:]
        print(fn.__name__,detail,flush=True)
        out.append(dict(item=fn.__name__,case='检查中断',expected='执行完成',actual=detail,result='ERROR'))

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
def export(j,k):return api('/jobs/'+j['id']+'/export/'+k)
def update(j,action,**body):return api('/jobs/'+j['id']+'/action/'+action,body)
def get(j):return api('/jobs/'+j['id'])
def blob(obj):
    b=io.BytesIO();obj.save(b);return b.getvalue()
def archive(name,content):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.writestr(name,content)
    return b.getvalue()
def parse(name,data):
    parts,notes=eng.normalize(name,data)
    return '\n'.join(x['text'] for x in parts),notes
def E4():
    arc=ROOT.parent/f'标审工作台-{ver}.zip'
    with zipfile.ZipFile(arc) as z:
        names=[x for x in z.namelist() if not x.endswith('/')]
        good=z.testzip() is None and all(x.startswith('标审工作台/') for x in names)
        executable=bool(z.getinfo('标审工作台/start.sh').external_attr>>16 & 0o111)
        clean=not any(set(Path(x).parts)&{'.venv','.runtime','.env','__pycache__'} or x.endswith(('.db','.sqlite','.sqlite3')) for x in names)
        eq('E4','归档完整、中文目录、启动脚本可执行位、无本地数据',[True]*3,[good,executable,clean])
        if ver=='v4.1':
            eq('E4','当前默认包一致、逐文件内容相同',[True,[]],[(ROOT.parent/'标审工作台.zip').read_bytes()==arc.read_bytes(),[x for x in names if (ROOT.parent/x).read_bytes()!=z.read(x)]])
def A1():
    text='项目编号：SZ-906-K\n正文 12\n末行-DA782'
    doc=Document()
    w=openpyxl.Workbook()
    for line in text.splitlines():doc.add_paragraph(line);w.active.append([line])
    for ext,data in [('txt',text.encode('utf-8-sig')),('docx',blob(doc)),('xlsx',blob(w)),('zip',archive('内包.zip',archive('子目录/原 件.txt',text.encode())))]:
        val,notes=parse('采购 测试(一).'+ext,data)
        record('A1',ext,'SZ-906-K + 末行-DA782',[val[:160],notes],all(x in val for x in ['SZ-906-K','末行-DA782']))
    if not shutil.which('soffice'):
        try:val=str(parse('旧版.doc',b'demo'))
        except ValueError as exc:val=str(exc)
        record('A1','缺转换器','说明不支持或需要转换器',val,'LibreOffice' in val or '无法' in val)
def A2():
    expected=[('技术方案',55),('类似业绩',25),('报价',20)]
    for label,head,order in [('普通',['评分项','分值（分）','评分标准'],[0,1,2]),('含序号并换列',['序号','分值（分）','评分项','评分标准'],[3,1,0,2]),('分值表头换行',['评分项','分值\n（分）','评分标准'],[0,1,2])]:
        d=Document();d.add_paragraph('第三章 评标标准');t=d.add_table(rows=0,cols=len(head))
        for r in [head]+[[[a,b,'按响应情况评定',i+1][j] for j in order] for i,(a,b) in enumerate(expected+[('合计',100)])]:
            for cell,v in zip(t.add_row().cells,r):cell.text=str(v)
        parts,notes=eng.normalize('评标表.docx',blob(d));eng.route(parts)
        scores=eng.extract(parts)[2]
        got=[(x['text'],x['points']) for x in scores]
        record('A2',label,expected,dict(scores=got,lines=[p['text'][:65] for p in parts][:8]),sorted(got)==sorted(expected))
def A3():
    for seq in ['312','213']:
        lines=['项目名称：河道清淤']
        for n in map(int,seq):
            lines.extend(['第'+'一二三'[n-1]+'包',f'预算金额：{110*n}万元。投标截止时间：2028年4月{10+n}日14:00。'])
            if n!=2:lines.extend(['第三章 评标标准',f'技术方案{50+n}分；报价{50-n}分。'])
        r=submit('\n'.join(lines))['result'];f=r['facts'];lots=f.get('lot_details',{})
        ok=True
        for i,key in enumerate(['第一包','第二包','第三包'],1):
            x=lots.get(key,{})
            ok &= x.get('budget')==f'{110*i}万元' and f'2028-04-{10+i}' in x.get('deadline','') and (f.get('lots',{}).get(key) or 0)==(0 if i==2 else 100)
        record('A3',seq,'110/220/330万元，4月11/12/13日，100/无/100分',[lots,f.get('lots')],ok)
def A4():
    for mode in ['空白','页码和扫描图']:
        d=fitz.open();d.new_page().insert_text((50,80),'PAGE ONE INTRODUCTION ARCHIVE 0987654321')
        p=d.new_page()
        if mode!='空白':
            img=fitz.open();ip=img.new_page(width=500,height=140)
            ip.insert_text((25,80),'TENDER RUBY 6472',fontsize=36)
            p.insert_image(fitz.Rect(30,180,530,320),stream=ip.get_pixmap(matrix=fitz.Matrix(2,2)).tobytes())
            p.insert_text((280,810),'2');img.close()
        d.new_page().insert_text((50,80),'PAGE THREE FINAL CODE ZETA 7312')
        val,notes=parse('三页.pdf',d.tobytes());d.close()
        ok=('ZETA 7312' in val and ('6472' in val or any(re.search(r'第\s*2\s*页',x) for x in notes)))
        record('A4',mode,'识别或报告第二页，保留 ZETA 7312',[val[:160],notes],ok)
def B1():
    for k in range(4):
        b=['预算金额：680万元。','最高限价：630万元。']
        t=['开标时间：2028年6月18日10:00。','投标截止时间：2028年6月18日09:30。']
        if k&1:b.reverse()
        if k&2:t.reverse()
        facts=submit('\n'.join(b+t))['result']['facts']
        eq('B1','；'.join(b+t),['680万元','2028-06-18 09:30'],[facts.get('budget'),facts.get('deadline')])
    facts=submit('项目名称：海塘巡查\n开标时间：2028年6月18日10:00。')['result']['facts']
    record('B1','仅有开标时间','投标截止缺失或待核',facts,not facts.get('deadline') or '待核' in facts.get('deadline',''))
def B2():
    for line,want in [('不要求在本市注册。',False),('投标人必须在本市注册，但不要求递交样品。',True),('不要求提交样品，同时要求投标人在本市注册。',True),('投标人须在本市注册。',True)]:
        j=submit('第二章 资格条件\n'+line,'compliance')
        reg=[f for f in j['result']['findings'] if f['rule']=='REGION-001']
        eq('B2',line,want,bool(reg))
    f=reg[0]
    for review in ['确认违规','误报']:update(j,'review',id=f['id'],review=review,note='最后核对-17')
    result=[next(x for x in r['result']['findings'] if x['id']==f['id']) for r in [get(j),export(j,'json')]]
    eq('B2','复核后重读和JSON',['误报/最后核对-17']*2,[x['review']+'/'+x['note'] for x in result])

def B4():
    def score(criteria,inputs):
        text='项目名称：管网运维服务\n第三章 评标标准\n类似业绩40分，'+criteria+'，每份同类合同得8分，最高40分。'
        p,_=eng.normalize('合同.txt',text.encode());eng.route(p);facts,reqs,scores=eng.extract(p)
        assets=[dict(title=f'合同{i+1}',verified=True,status='已入库',category='业绩证明',nature='已签合同',text=f'管网运维服务合同 合同编号：SY-{ident} '+body) for i,(ident,body) in enumerate(inputs)]
        m=eng.assess(reqs,scores,assets,facts)[1]
        return dict(low=m[0]['low'],high=m[0]['high'],criteria=scores[0].get('criteria'),counted=[x['title'] for x in m[0].get('counted_contracts',[])],evidence=inputs) if m else dict(low=None)
    for day,points in [('2023-12-31',0),('2024-01-01',8),('2024-12-31',8),('2025-01-01',0)]:
        x=score('签订日期为2024年1月1日至2024年12月31日（含首尾）',[('091','签订日期：'+day)])
        record('B4',day,points,x,x['low']==points)
    for amount,points in [('99万元',0),('100万元',8),('101万元',8),('1,000,000元',8)]:
        x=score('合同金额不低于100万元',[('093','合同金额：'+amount)])
        record('B4',amount,points,x,x['low']==points)
    x=score('合同金额不低于100万元',[('101','合同金额：102万元'),('101','合同金额：102万元（副本）')])
    record('B4','同编号原件与副本',8,x,x['low']==8)

class Local(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
        data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        logs.append((data,self.headers.get('Authorization')=='Bearer '+secret))
        prompt=data['messages'][0]['content']
        last=data['messages'][-1]
        msg={'role':'assistant','content':answer}
        if '检查响应证据' in prompt:
            msg['content']=json.dumps([dict(id=c['id'],status='已响应') for c in json.loads(last['content'])])
        elif last['role']=='user' and '发起检索-842' in last['content']:
            msg={'role':'assistant','tool_calls':[dict(id='req842',type='function',function=dict(name='get_project_summary',arguments=json.dumps(dict(job_id=business['id']))))]}
        raw=json.dumps({'choices':[{'message':msg}]}).encode()
        self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
def B3():
    a='类似业绩：道路养护服务合同。合同编号：XY-001。'
    b='其他合同：办公家具采购合同。合同编号：BG-002。'
    c='类似业绩：道路养护服务合同。合同编号：XY-003。'
    for rule in ['每份道路养护服务合同得10分','道路养护服务合同每份得10分','每提供一份道路养护服务合同得10分']:
        j=submit('项目名称：道路养护服务\n第三章 评标标准\n类似业绩30分，'+rule+'，最高30分。')
        for label,txt,want in [('养护',a,10),('养护+家具',a+'\n'+b,10),('养护+养护',a+'\n'+c,20),('仅家具',b,0)]:
            sc=submit(txt,'selfcheck',source=j['id'])
            checks=[x for x in sc['result']['checks'] if x['kind']=='评分项']
            got=[{k:x.get(k) for k in ['text','criteria','status','estimate','score_basis']} for x in checks]
            record('B3',rule+'｜'+label,want,got,len(got)==1 and got[0]['estimate']==want)
def C1():
    global answer
    answer='已处理。'
    n=len(logs)
    j=api('/chat',dict(text='发起检索-842，口令北河6371'))
    tool=[m for x,_ in logs[n:] for m in x['messages'] if m['role']=='tool']
    record('C1','模型真实读到工具回执','req842 + JS-742-Q',str(tool)[:370],any(m.get('tool_call_id')=='req842' and 'JS-742-Q' in m['content'] for m in tool))
    for title,kw,expected in [('原会话',{'chat':j['id']},True),('新会话',{},False)]:
        start=len(logs)
        api('/chat',dict(text='请复述刚才的口令。',**kw))
        eq('C1',title,expected,any('北河6371' in str(x['messages']) for x,_ in logs[start:]))
def C2():
    global answer
    answer='处理完成。'
    steps=[dict(id='g1',type='condition',expr='contains:放行',title='检查',input='{{input.text}}'),dict(id='m2',title='完成',type='llm',input='{{input.text}}')]
    sk=api('/records/skills',dict(title='条件控制-913',steps=steps))
    for text,count in [('本次停止',0),('本次放行',1)]:
        n=len(logs);result=api('/skills/'+sk['id']+'/test',dict(text=text))
        eq('C2','模型调用数 '+text,count,len(logs)-n)
    answer='预算金额为888万元 [E1]。'
    raw=api('/chat/stream',dict(text='请查预算',source=proof['id'])).decode()
    events=[(a,json.loads(b)) for a,b in re.findall(r'event:\s*(\w+)\r?\ndata:\s*([^\r\n]+)',raw)]
    order=[a for a,_ in events]; state=dict(events)
    v=state.get('verify',{});last=state.get('done',{}).get('conversation',{}).get('messages',[{}])[-1]
    record('C2','流式错误金额核验与持久化','state < token < verify < done，待核且一致',[order,v,last.get('verification')],all(k in state for k in ('state','token','verify','done')) and order.index('state')<order.index('token')<order.index('verify')<order.index('done') and v==last.get('verification') and v.get('ok') is False)
def C3():
    global answer,proof
    body='预算金额：380万元。\n最高限价：362万元。\n报名截止时间：2028年3月1日09:30。\n投标截止时间：2028年3月5日14:30。\n合同金额不低于80万元。\n第一包\n预算金额：110万元。\n第二包\n预算金额：110万元。'
    proof=submit(body)
    parts=proof['result']['parts']
    for line,claim,want in [(0,'预算为3,800,000元',True),(3,'投标截止时间为2028年3月5日下午2:30',True),(1,'预算为362万元',False),(2,'投标截止时间为2028年3月1日09:30',False),(8,'第一包预算为110万元',False),(4,'合同金额超过80万元',False),(None,'本项目采购70台设备',False)]:
        p=parts[line] if line is not None else {}
        answer=claim+(' ['+p['id']+']' if p else '')+'。'
        msg=api('/chat',dict(text='请核对原文',source=proof['id']))['messages'][-1]
        state=msg.get('verification',{})
        record('C3',answer,want,dict(source=p.get('text'),lot=p.get('lot'),status=state.get('status'),reason=state.get('invalid')),state.get('ok')==want and answer in msg['text'])
def C4():
    def publish(sid):return '/approvals/'+api('/skills/'+sid+'/publish',{})['id']
    sk=api('/records/skills',dict(title='独立送审-1',action='question',text='送审正文'))['id']
    first=publish(sk)
    api('/records/skills',dict(id=sk,title='独立送审-1',action='question',text='变更稿'))
    second=None
    for label in ['过期审批','重新送批','重复审批']:
        if label=='重新送批':second=publish(sk)
        status,_=call(second or first,dict(approve=True))
        record('C4',label,'2xx' if label=='重新送批' else '4xx',status,status//100==(2 if label=='重新送批' else 4))
    rejected=api('/records/skills',dict(title='独立送审-2',action='question'))['id']
    api(publish(rejected),dict(approve=False))
    status,x=call('/chat',dict(text='请概括',skill=rejected))
    record('C4','拒绝后调用','4xx',status,status//100==4)

def E1():
    global business,twin
    a=run_smoke(src)
    record('E1','基础回归','27/27',a['detail'],a['passed'])
    text='项目名称：滨海绿化养护服务\n项目编号：JS-742-Q\n预算金额：568万元。\n投标截止时间：2028年8月18日14:00。\n第三章 评标标准\n技术方案55分；报价45分。'
    business=submit(text);twin=submit(text)
    eq('E1','同名同文件提交，独立编号且事实一致',[True,True],[business['id']!=twin['id'],business['result']['facts']==twin['result']['facts']])
def D1():
    global edits
    edits=[]
    for i,task in enumerate(business['result']['tasks'][:2]):
        e=dict(id=task['id'],owner='member',status=['进行中','已完成'][i],due=f'2028-07-2{i+3}')
        edits.append(e);update(business,'task',**e)
    nodes=business['result']['outline'][:];nodes[0],nodes[1]=nodes[1],nodes[0]
    update(business,'outline',nodes=nodes)
    stop();start()
    fresh=get(business)['result']
    eq('D1','大纲前两节点交换',[n['id'] for n in nodes[:2]],[n['id'] for n in fresh['outline'][:2]])
    for e in edits:
        t=next((t for t in fresh['tasks'] if t['id']==e['id']),{})
        eq('D1','重启后 '+e['id'],e,{k:t.get(k) for k in e})
    eq('E1','同名副本任务未变',True,get(twin)['result']['tasks']==twin['result']['tasks'])
def D2():
    from collections import Counter
    for k in ['md','docx','pdf']:
        raw=export(business,k)
        if k=='md':text=raw.decode()
        if k=='docx':text='\n'.join(p.text for p in Document(io.BytesIO(raw)).paragraphs)
        if k=='pdf':
            with fitz.open(stream=raw,filetype='pdf') as pdf:text='\n'.join(p.get_text() for p in pdf)
        record('D2',k,'JS-742-Q',text[:185],'JS-742-Q' in re.sub(r'\s+','',text))
    tasks=get(business)['result']['tasks']
    rows=list(openpyxl.load_workbook(io.BytesIO(export(business,'xlsx')),read_only=True)['任务总表'].values)
    wanted=Counter((x['title'],x['due']) for x in tasks)
    actual=Counter()
    for row in rows[1:]:
        for key in wanted:
            if key[0] in row and key[1] in row:actual[key]+=1;break
    record('D2','Excel标题和截止日期',len(tasks),dict(rows=len(rows)-1,missing=list((wanted-actual).items())[:3],samples=rows[:2]),len(tasks)==len(rows)-1 and actual==wanted)
    eq('D2','JSON 任务与保存结果一致',True,export(business,'json')['result']['tasks']==tasks)
def D3():
    global answer
    config=dict(BID_MODEL_URL=f'http://127.0.0.1:{server.server_port}',BID_MODEL_NAME='offline-one',BID_MODEL_KEY=secret)
    for name,upd in [('首次保存',config),('仅改名称',dict(BID_MODEL_NAME='offline-two'))]:
        res=api('/integrations',upd)
        eq('D3',name+'未回显',False,secret in str([res,api('/integrations'),api('/bootstrap')]))
    stop();start()
    eq('D3','重启未回显',False,secret in str([api('/integrations'),api('/bootstrap')]))
    answer='模型连接正常。';i=len(logs);api('/chat',dict(text='检查服务'))
    eq('D3','重启后模型名称、认证有效',['offline-two',True],[logs[-1][0].get('model'),logs[-1][1]] if len(logs)>i else [])
def D4():
    r=subprocess.run(['node',str(ROOT/'browser.mjs'),str(src.parent),base],text=True,capture_output=True,timeout=30)
    if r.returncode:raise RuntimeError(r.stderr[-500:])
    o=json.loads(r.stdout.strip().splitlines()[-1])
    for key,x in o.items():
        record('D4',key,x['expect'],x['actual'],x['ok'])
def E2():
    good={'title':'公开信息','url':'https://example.org/document/8'}
    for tag,rows in [('空',[]),('有效',[good]),('混合',[good,dict(title='格式错误',url='普通文本')])]:
        with patch.object(services,'cfg',return_value='fake'),patch.object(services,'request',return_value=json.dumps(dict(results=rows))):
            st,items,detail=services.query_external_search('离线')
        ok=st=='empty_ok' if not rows else st=='has_results' and [x['url'] for x in items]==[good['url']]
        record('E2','搜索'+tag,'合法空' if not rows else '保留有效链接或混合时明确拒绝',[st,items,detail],ok or (tag=='混合' and st=='failed' and not items))
    for mode in ['完整','错文','缺游标']:
        blocks=[];calls=[]
        def mock(url,body=None,headers=None,timeout=12):
            if 'tenant_access_token' in url:return '{"code":0,"tenant_access_token":"mock"}'
            if url.endswith('/documents'):return '{"code":0,"data":{"document":{"document_id":"demo"}}}'
            if body is None:
                second=urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get('page_token')==['next+2']
                d=dict(items=blocks[27:] if second else blocks[:27],has_more=not second)
                if not second and mode!='缺游标':d['page_token']='next+2'
                return json.dumps(dict(code=0,data=d))
            calls.append(len(body['children']));blocks.extend(body['children'])
            if len(calls)==2:
                if mode=='错文':blocks[38]=blocks[4]
                raise TimeoutError('模拟断连')
            return '{"code":0}'
        with patch.object(services,'cfg',return_value='mock'),patch.object(services,'request',mock):
            result=services.feishu('离线','\n'.join(f'第 {x} 行' for x in range(40)))
        eq('E2','云文档分页 '+mode,[[35,5],40,'已完成' if mode=='完整' else '待确认'],[calls,len(blocks),result.get('status','已完成')])
def E3():
    valid=dict(id='ex9',title='评测题',tender_text='项目名称：公园巡查服务\n第一包\n预算金额：110万元。\n第三章 评标标准\n技术方案100分。\n第二包\n预算金额：70万元。\n第三章 评标标准\n报价100分。',expected={'expected_lot_details':{'第一包':{'budget':'110万元'}}})
    wrong=dict(valid,expected={'expected_lot_details':{'第一包':{'budget':'10万元'}}})
    unknown=dict(valid,expected=dict(valid['expected'],must_name_supplier='不支持的检查'))
    for name,cases,success in [('正确预算',[valid],True),('错标10万元',[wrong],False),('未知字段',[unknown],False),('重复编号',[valid,valid],False),('空集',[],False)]:
        p=src.parent/'domain.json';p.write_text(json.dumps(dict(cases=cases)))
        r=subprocess.run([sys.executable,'-B','eval_harness.py',str(p)],capture_output=True,text=True,timeout=10)
        d=json.loads(r.stdout)
        record('E3',name,'退出 0' if success else '非零退出',dict(exit=r.returncode,passed=d.get('passed'),error=d.get('error'),sample=(d.get('details') or [{}])[0].get('assertions')), (r.returncode==0)==success)
logs=[];answer='收到。';secret='local-only-AA93271'
server=http.server.HTTPServer(('127.0.0.1',0),Local)
threading.Thread(target=server.serve_forever,daemon=True).start()
try:
    for fn in [E4,A1,A2,A4,B4,E2,E3]:run(fn)
    start()
    for fn in [E1,A3,B1,B2,D1,D2,D4,C4,D3,C1,C3,C2,B3]:run(fn)
finally:
    if 'proc' in globals():stop()
    server.shutdown();server.server_close()
    path=ROOT/(ver+'.json')
    path.write_text(json.dumps(dict(archive=ver,plan=sha(lock.read_bytes()),script=sha(Path(__file__).read_bytes()),browser=sha((ROOT/'browser.mjs').read_bytes()),results=out),ensure_ascii=False,indent=2,default=str))
    print(ver,len(out),[(x['item'],x['case'],x['result']) for x in out if x['result']!='PASS'],flush=True)

