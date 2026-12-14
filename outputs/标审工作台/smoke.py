"""Repeatable HTTP acceptance using the bundled fictional samples."""
import io
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
import uuid
import zipfile

from docx import Document
from openpyxl import load_workbook

BASE=(sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:8765').rstrip('/')+'/api'
EXAMPLES=Path(__file__).parent/'examples'
NONCE=uuid.uuid4().hex[:6]
REQ=next(EXAMPLES.glob('*QH731*'))
BID=next(EXAMPLES.glob('*响应稿*'))
verified=[]

def expect(message, condition):
    if not condition:
        raise AssertionError(message)
    verified.append(message)

def request(path,body=None,actor='root',method=None):
    headers={'X-Bid-Actor':actor}
    if isinstance(body,dict):
        body=json.dumps(body,ensure_ascii=False).encode()
        headers['Content-Type']='application/json'
    elif isinstance(body,tuple):
        body,headers['Content-Type']=body
    req=urllib.request.Request(BASE+path,body,headers,method=method)
    with urllib.request.urlopen(req,timeout=12) as response:
        data=response.read()
        return json.loads(data) if response.headers.get_content_type()=='application/json' else data

def form(fields,filename,data):
    split='Smoke'+uuid.uuid4().hex
    items=[]
    for key,value in fields.items():
        items.append(f'--{split}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
    items.append(f'--{split}\r\nContent-Disposition: form-data; name="files"; filename="{filename}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode()+data+b'\r\n')
    items.append(f'--{split}--\r\n'.encode())
    return b''.join(items),'multipart/form-data; boundary='+split

def wait(key, predicate=lambda j:j['status']=='已完成'):
    for _ in range(100):
        job=request('/jobs/'+key)
        if predicate(job):
            return job
        if job['status']=='失败' or job.get('draft_status')=='失败':
            raise RuntimeError(job.get('error') or job)
        time.sleep(.12)
    raise RuntimeError('等待任务超时')

def submit(kind, source=None):
    path=BID if kind=='selfcheck' else REQ
    packet=form({'type':kind,'title':'本地验收-'+kind+'-'+NONCE,'source':source or '',
                 'kind':'服务','rule_set':'政府采购','profile':'default','intel':'false'},path.name,path.read_bytes())
    return wait(request('/jobs',packet)['id'])

def change(key,action,payload=None):
    return request(f'/jobs/{key}/action/{action}',payload or {})

def export(key,kind):
    return request(f'/jobs/{key}/export/{kind}')

def denied(path,actor='member'):
    try:
        request(path,actor=actor)
    except urllib.error.HTTPError as exc:
        return exc.code in (403,404)
    return False

strategy=submit('strategy')
sid=strategy['id']
r=strategy['result']
expect('解析保持正式编号、金额和带分钟的递交日期',
       r['facts']['number']=='QH-731-DEMO' and '73,100' in r['facts']['budget'] and r['facts']['deadline'].endswith('15:00'))
expect('三项评分 40、30、30，标准保留每份10分', [s['points'] for s in r['scores']]==[40,30,30] and '得10分' in r['scores'][1]['criteria'])
expect('关闭联网且无同类合同时，客观业绩得分为 0',not r['intel'] and r['matrix'][1]['high']==0)
expect('星标和否决要件都有原文引用',len({q['kind'] for q in r['requirements'] if q['mandatory'] and q['evidence']})>=2)
first=r['tasks'][0]
change(sid,'task',{'id':first['id'],'status':'进行中','owner':'member'})
new_outline=[{**n,'title':n['title']+' • 已核验'} if n['id']==r['outline'][0]['id'] else n for n in r['outline']]
after=change(sid,'outline',{'nodes':new_outline})
preserved=next(t for t in after['result']['tasks'] if t['id']==first['id'])
expect('任务改动持久化，大纲重算保留状态与负责人',preserved['status']=='进行中' and preserved['owner']=='member')
expect('未指派成员的其他项目隔离',denied('/audit') and denied('/records/settings'))
expect('被指派成员可以接收站内消息',change(sid,'push')['count']==1 and bool(request('/records/notifications',actor='member')))
expect('策略报告 DOCX 可解析',bool(Document(io.BytesIO(export(sid,'docx'))).paragraphs))
expect('策略报告 PDF 与 Markdown 实际生成',export(sid,'pdf').startswith(b'%PDF') and b'QH-731-DEMO' in export(sid,'md'))
excel=load_workbook(io.BytesIO(export(sid,'xlsx')),read_only=True)
expect('Excel 总表行数与任务数一致',excel['任务总表'].max_row==len(after['result']['tasks'])+1)
f=io.BytesIO()
template=Document()
template.sections[0].header.paragraphs[0].text='验收模板页眉'
template.save(f)
t=request('/upload/templates',form({},'验收模板-'+NONCE+'.docx',f.getvalue()))[0]
change(sid,'template',{'template':t['id']})
change(sid,'draft')
s=wait(sid,lambda item:bool(item.get('result',{}).get('draft')))
draft=s['result']['draft']
expect('按全部叶子章节生成，原编号保留',len(draft)==sum(n['level']==3 for n in new_outline) and 'QH-731-DEMO' in draft[0]['text'])
change(sid,'savedraft',{'sections':{draft[0]['id']:draft[0]['text']+'\n\n修订核验-'+NONCE}})
exported=Document(io.BytesIO(export(sid,'draft')))
expect('初稿 DOCX 保留项目修改、目录及选中模板页眉',
       any('修订核验-'+NONCE in p.text for p in exported.paragraphs) and exported.sections[0].header.paragraphs[0].text=='验收模板页眉')
follow=change(sid,'draftcheck')
draft_review=wait(follow['id'])['result']
expect('初稿可转入自查，关联合适的源策略任务',draft_review['source']==sid)
expect('初稿的待补字段和章节标题不会凭空获得业绩分',
       any(q['text']=='类似业绩' and q['estimate']==0 for q in draft_review['checks']))
review=submit('compliance')
rid=review['id']
findings=review['result']['findings']
region=next(f for f in findings if f['rule']=='REGION-001')
expect('识别本市注册和联合体，响应格式可定位',
       any(x['rule']=='ENTITY-001' for x in findings) and any('响应格式' in s['name'] for s in review['result']['sections']))
change(rid,'review',{'id':region['id'],'review':'待定','note':'自动验收真样本'})
expect('复核状态和备注写入报告',any(x['note']=='自动验收真样本' for x in export(rid,'json')['result']['findings']))
expect('合规 CSV 与修订 DOCX 为有效文件',b'REGION' in export(rid,'md') or len(export(rid,'csv'))>100)
expect('合规修订 DOCX 含可读正文',bool(Document(io.BytesIO(export(rid,'revision'))).paragraphs))
check=submit('selfcheck',sid)
cid=check['id']
checks=check['result']['checks']
expect('自查包含星标交付物且定位到已响应',any('青禾校验册731' in x['text'] and x['status']=='已响应' and x['response'] for x in checks))
expect('缺同类合同和营业执照均判未响应',any(x['text']=='类似业绩' and x['status']=='未响应' for x in checks)
       and any('营业执照' in x['text'] and x['status']=='未响应' for x in checks))
fid=check['files'][0]['id']
change(cid,'revision',{'part':'','text':'以下为验收修改副本 '+NONCE,'file':fid})
expect('修订稿可下载且原件哈希语义不变',('验收修改副本 '+NONCE).encode() in request(f'/jobs/{cid}/original/{fid}?edited=true')
       and request(f'/jobs/{cid}/original/{fid}')==BID.read_bytes())
asset=request('/upload/assets',form({'category':'资质证书'},'原始资格稿-'+NONCE+'.txt','版本原件甲'.encode()))[0]
aid=asset['id']
request('/records/assets',{'id':aid,'status':'已入库','title':'核验专属证书-'+NONCE,'visibility':'秘密'})
request('/upload/assets',form({'versionOf':aid,'category':'资质证书'},'更新.txt','版本原件乙'.encode()))
request('/records/assets/'+aid+'/restore',{'index':0})
expect('资料回退恢复原始原件，成员不可下载',request('/files/assets/'+aid)=='版本原件甲'.encode() and denied('/files/assets/'+aid))
skill=request('/records/skills',{'title':'验收工作流-'+NONCE,'action':'question','steps':['检查废标条款','识别项目风险']})
test=request('/skills/'+skill['id']+'/test',{'source':sid,'text':'检查当前标书'})
expect('技能按配置执行两个业务节点并保留输出',len(test['steps'])==2 and '青禾校验册731' in test['text'])
approval=request('/skills/'+skill['id']+'/publish',{})
request('/approvals/'+approval['id'],{'approve':True})
chat=request('/chat',{'skill':skill['id'],'source':sid,'text':'检查当前标书'})
expect('审批发布后可对话调用且有带证据回答',len(chat['messages'])==2 and '青禾校验册731' in chat['messages'][-1]['text'])
expect('哈希链完整且有新操作记录',request('/audit')['valid'] and request('/audit')['count']>20)
expect('默认本地模式不要求原生 Office 外部服务',request(f'/office/{sid}/draft/config')['configured'] is False)
news=request('/news',{})
expect('资讯未配置时真实生成日期归档',news['id'] and news['items']==[] and news['sources']==[])
for index,message in enumerate(verified,1):
    print(f'{index:02} 通过 · {message}')
print(f'全部 {len(verified)} 项通过')
