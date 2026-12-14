"""External services use explicit operator configuration; offline paths remain usable."""
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
import json
from http.client import HTTPException
import os
from pathlib import Path
import re
import urllib.request
import urllib.parse
import uuid
import xml.etree.ElementTree as ET

from engine import term_match

CN=timezone(timedelta(hours=8))
CONFIG_KEYS=(
    'BID_MODEL_URL','BID_MODEL_KEY','BID_MODEL_NAME',
    'BID_SEARCH_URL','BID_SEARCH_KEY',
    'BID_NEWS_FEEDS',
    'BID_FEISHU_APP','BID_FEISHU_SECRET','BID_FEISHU_BASE',
    'BID_OFFICE_URL','BID_OFFICE_SECRET','BID_OFFICE_CALLBACK_BASE',
    'BID_COMPONENTS','BID_OCR_LANG'
)
SECRET_KEYS={'BID_MODEL_KEY','BID_SEARCH_KEY','BID_FEISHU_SECRET','BID_OFFICE_SECRET'}

def load_dotenv(path):
    p=Path(path)
    if not p.is_file():
        return
    for raw in p.read_text(encoding='utf-8',errors='ignore').splitlines():
        line=raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k,v=line.split('=',1)
        k=k.strip()
        v=v.strip().strip('"').strip("'")
        if k and k not in os.environ and v:
            os.environ[k]=v

load_dotenv(Path(__file__).parent/'.env')

def _secrets_file():
    root=Path(os.getenv('BID_DATA',Path(__file__).parent/'.runtime')).resolve()
    root.mkdir(parents=True,exist_ok=True)
    return root/'integrations.json'

def read_integrations():
    f=_secrets_file()
    if not f.is_file():
        return {}
    try:
        data=json.loads(f.read_text(encoding='utf-8'))
        return data if isinstance(data,dict) else {}
    except (OSError,json.JSONDecodeError):
        return {}

def save_integrations(updates):
    current=read_integrations()
    for k,v in updates.items():
        if k not in CONFIG_KEYS:
            continue
        val=str(v or '').strip()
        if val=='':
            current.pop(k,None)
        elif val!='__KEEP__':
            current[k]=val
    f=_secrets_file()
    f.write_text(json.dumps(current,ensure_ascii=False,indent=2),encoding='utf-8')
    try:
        os.chmod(f,0o600)
    except OSError:
        pass
    return masked_integrations()

def cfg(key, default=''):
    saved=read_integrations()
    val=saved.get(key)
    if val is not None and str(val).strip()!='':
        return str(val).strip()
    return str(os.getenv(key,default) or '').strip()

def masked_integrations():
    out={}
    for k in CONFIG_KEYS:
        val=cfg(k)
        if k in SECRET_KEYS:
            out[k]={'configured':bool(val),'masked':('****'+val[-4:]) if len(val)>=4 else ('****' if val else '')}
        else:
            out[k]={'configured':bool(val),'value':val}
    return out

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def _opener_for(url):
    parsed=urllib.parse.urlparse(url)
    if parsed.scheme not in ('http','https') or not parsed.hostname:
        raise ValueError('服务地址必须为 HTTP(S)')
    handlers=[NoRedirect()]
    if parsed.hostname in ('127.0.0.1','localhost','::1'):
        handlers.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*handlers)

def request(url, body=None, headers=None, timeout=12):
    payload=json.dumps(body,ensure_ascii=False).encode() if body is not None else None
    req=urllib.request.Request(url,payload,{'Content-Type':'application/json','User-Agent':'BidWorkspace/1.0',**(headers or {})})
    with _opener_for(url).open(req,timeout=timeout) as response:
        value=response.read(2_000_001)
        if len(value)>2_000_000:
            raise ValueError('外部响应过大')
        return value

def model_configured():
    return all(cfg(v) for v in ('BID_MODEL_URL','BID_MODEL_KEY','BID_MODEL_NAME'))

def chat_completion(messages, tools=None, limit=1200, temperature=0.2, timeout=35, on_token=None):
    endpoint=cfg('BID_MODEL_URL')
    key=cfg('BID_MODEL_KEY')
    name=cfg('BID_MODEL_NAME')
    if not all((endpoint,key,name)):
        return None
    url=endpoint.rstrip('/')+'/chat/completions'
    body={'model':name,'max_tokens':limit,'temperature':temperature,'messages':messages}
    if tools:
        body['tools']=tools
        body['tool_choice']='auto'
    if on_token is None:
        response=request(url,body,{'Authorization':'Bearer '+key},timeout=timeout)
        data=json.loads(response)
        return data['choices'][0]['message']
    body['stream']=True
    payload=json.dumps(body,ensure_ascii=False).encode()
    req=urllib.request.Request(url,payload,{'Content-Type':'application/json','User-Agent':'BidWorkspace/1.0','Authorization':'Bearer '+key})
    with _opener_for(url).open(req,timeout=timeout) as response:
        ctype=(response.headers.get('Content-Type') or '').lower()
        if 'text/event-stream' not in ctype:
            raw=response.read(2_000_001)
            if len(raw)>2_000_000:
                raise ValueError('外部响应过大')
            msg=json.loads(raw)['choices'][0]['message']
            if msg.get('content'):
                on_token(str(msg['content']))
            return msg
        content_parts=[]
        tool_acc={}
        while True:
            raw_line=response.readline()
            if not raw_line:
                break
            line=raw_line.decode('utf-8',errors='replace').strip()
            if not line.startswith('data:'):
                continue
            payload_str=line[5:].strip()
            if payload_str=='[DONE]':
                break
            try:
                chunk=json.loads(payload_str)
            except json.JSONDecodeError:
                continue
            choices=chunk.get('choices') or []
            if not choices:
                continue
            delta=choices[0].get('delta') or {}
            piece=delta.get('content')
            if piece:
                content_parts.append(piece)
                on_token(piece)
            for tc in delta.get('tool_calls') or []:
                idx=tc.get('index',0)
                slot=tool_acc.setdefault(idx,{'id':'','type':'function','function':{'name':'','arguments':''}})
                if tc.get('id'):
                    slot['id']=tc['id']
                fn=tc.get('function') or {}
                if fn.get('name'):
                    slot['function']['name']+=fn['name']
                if fn.get('arguments'):
                    slot['function']['arguments']+=fn['arguments']
        msg={'role':'assistant','content':''.join(content_parts) or None}
        if tool_acc:
            msg['tool_calls']=[tool_acc[i] for i in sorted(tool_acc)]
        return msg

def chunk_json_items(items, max_chars=24000, max_items=40):
    """Split a list of JSON-serializable items into batches that never exceed max_chars serialized JSON."""
    batches=[]
    cur=[]
    cur_len=2
    for item in items:
        s=json.dumps(item,ensure_ascii=False)
        if len(s)>max_chars-4:
            if isinstance(item,dict) and 'text' in item:
                trimmed={**item,'text':str(item['text'])[:max(500,max_chars-600)]}
                s=json.dumps(trimmed,ensure_ascii=False)
                item=trimmed
        if cur and (cur_len+len(s)+1>max_chars or len(cur)>=max_items):
            batches.append(cur)
            cur=[item]
            cur_len=len(s)+2
        else:
            cur.append(item)
            cur_len+=len(s)+1
    if cur:
        batches.append(cur)
    return batches

def model(system, data, limit=850):
    serialized=json.dumps(data,ensure_ascii=False)
    if len(serialized)>35000 and isinstance(data,dict):
        trimmed={k:(v[:4000] if isinstance(v,str) and len(v)>4000 else v) for k,v in data.items()}
        serialized=json.dumps(trimmed,ensure_ascii=False)
    msg=chat_completion([{'role':'system','content':system},
                         {'role':'user','content':serialized}],
                        limit=limit,timeout=25)
    return (msg or {}).get('content') or ''

def test_model(timeout=15):
    if not model_configured():
        return {'ok':False,'basic_ok':False,'tool_parse_ok':False,'tool_roundtrip_ok':False,'tools_protocol':False,
                'detail':'未配置模型网关（请填写 BID_MODEL_URL、BID_MODEL_KEY、BID_MODEL_NAME）'}
    try:
        basic=chat_completion([{'role':'user','content':'请只回复 OK'}],limit=32,timeout=timeout)
        if not isinstance(basic,dict) or not str(basic.get('content') or '').strip():
            return {'ok':False,'basic_ok':False,'tool_parse_ok':False,'tool_roundtrip_ok':False,'tools_protocol':False,
                    'detail':'基础连通失败：模型返回空消息'}
    except Exception as exc:
        return {'ok':False,'basic_ok':False,'tool_parse_ok':False,'tool_roundtrip_ok':False,'tools_protocol':False,
                'detail':'基础连接失败：'+str(exc)[:220]}

    nonce='PING-'+uuid.uuid4().hex[:8].upper()
    probe_tools=[{'type':'function','function':{
        'name':'ping','description':'健康检查工具，必须原样传入参数 nonce 以验证工具协议',
        'parameters':{'type':'object','properties':{'nonce':{'type':'string','description':'本次探测随机标记'}},'required':['nonce']}
    }}]
    user_probe={'role':'user','content':f'请立即调用 ping 工具并传入 nonce="{nonce}"，不要直接回复普通文本。'}
    tool_parse_ok=False
    tool_roundtrip_ok=False
    fail_reason=''
    try:
        tmsg=chat_completion([user_probe],tools=probe_tools,limit=96,timeout=timeout)
        tcs=(tmsg or {}).get('tool_calls') or []
        if not isinstance(tcs,list) or not tcs:
            fail_reason='模型未发起工具调用'
        else:
            tc=tcs[0] if isinstance(tcs[0],dict) else {}
            call_id=str(tc.get('id') or '').strip()
            fn=tc.get('function') if isinstance(tc.get('function'),dict) else {}
            fname=str(fn.get('name') or '').strip()
            raw_args=fn.get('arguments')
            if not call_id:
                fail_reason='工具调用缺少 id'
            elif fname!='ping':
                fail_reason=f'调用了错误工具名：{fname or "空"}'
            else:
                try:
                    parsed_args=json.loads(raw_args) if isinstance(raw_args,str) else raw_args
                except (ValueError,TypeError):
                    parsed_args=None
                if not isinstance(parsed_args,dict):
                    fail_reason='工具参数不是合法 JSON 对象'
                elif str(parsed_args.get('nonce') or '').strip()!=nonce:
                    fail_reason=f'工具参数 nonce 不符约束（期望 {nonce}）'
                else:
                    tool_parse_ok=True
                    # Roundtrip: return local ping result with same call_id and nonce
                    rt_msgs=[user_probe,tmsg,{'role':'tool','tool_call_id':call_id,'content':json.dumps({'pong':nonce,'call_id':call_id},ensure_ascii=False)}]
                    final_msg=chat_completion(rt_msgs,tools=probe_tools,limit=96,timeout=15)
                    final_txt=str((final_msg or {}).get('content') or '')
                    ret_id=str((final_msg or {}).get('echo_tool_call_id') or '').strip()
                    if ret_id and ret_id!=call_id:
                        fail_reason='往返回传 tool_call_id 不一致'
                    elif nonce in final_txt:
                        tool_roundtrip_ok=True
                    else:
                        fail_reason='模型未正确消化工具返回结果（回复缺少随机标记）'
    except Exception as exc:
        fail_reason='工具往返异常：'+str(exc)[:180]

    tools_protocol=bool(tool_parse_ok and tool_roundtrip_ok)
    if tools_protocol:
        detail='基础连通、工具请求解析与往返校验均已通过'
    elif tool_parse_ok:
        detail=f'基础连通与工具解析通过，但工具往返未通过（{fail_reason}）'
    else:
        detail=f'基础连通成功，但工具协议未通过（{fail_reason}）'
    return {'ok':True,'basic_ok':True,'tool_parse_ok':tool_parse_ok,'tool_roundtrip_ok':tool_roundtrip_ok,
            'tools_protocol':tools_protocol,'nonce':nonce,'detail':detail}

def parse_search_response(raw):
    """Shared strict search response parser used by both test_search and market."""
    try:
        found=json.loads(raw)
    except Exception as exc:
        return 'failed',[],f'非合法 JSON 响应：{str(exc)[:120]}'
    if not isinstance(found,dict) or not isinstance(found.get('results'),list):
        return 'failed',[],'协议不符：响应必须包含 JSON 数组 results'
    items=found['results']
    cleaned=[]
    for i,x in enumerate(items[:20]):
        if not isinstance(x,dict):
            return 'failed',[],f'协议不符：第 {i+1} 条结果不是对象'
        title=x.get('title')
        url=x.get('url')
        if not isinstance(title,str) or not title.strip():
            return 'failed',[],f'协议不符：第 {i+1} 条结果缺少有效字符串 title'
        if not isinstance(url,str):
            return 'failed',[],f'协议不符：第 {i+1} 条结果 url 字段类型错误'
        parsed=urllib.parse.urlparse(url.strip())
        if parsed.scheme not in ('http','https') or not parsed.netloc:
            return 'failed',[],f'协议不符：第 {i+1} 条结果不是有效 HTTP(S) url'
        if 'date' in x and x['date'] is not None and not isinstance(x['date'],str):
            return 'failed',[],f'协议不符：第 {i+1} 条结果 date 字段类型错误'
        if 'summary' in x and x['summary'] is not None and not isinstance(x['summary'],str):
            return 'failed',[],f'协议不符：第 {i+1} 条结果 summary 字段类型错误'
        cleaned.append({'title':title.strip(),'url':url.strip(),'date':str(x.get('date') or ''),
                        'summary':str(x.get('summary') or ''),'source':'外部搜索','level':'来源待核对'})
    if not cleaned:
        return 'empty_ok',[],'连接成功，返回合法空结果（0 条）'
    return 'has_results',cleaned,f'连接成功（字段结构校验通过），返回 {len(cleaned)} 条结果'

def query_external_search(query, timeout=12):
    endpoint=cfg('BID_SEARCH_URL')
    if not endpoint:
        return 'unconfigured',[],'未配置外部检索地址（BID_SEARCH_URL）'
    try:
        url=endpoint+('&' if '?' in endpoint else '?')+urllib.parse.urlencode({'q':query})
        key=cfg('BID_SEARCH_KEY')
        raw=request(url,headers={'Authorization':'Bearer '+key} if key else {},timeout=timeout)
    except Exception as exc:
        return 'failed',[],'连接失败：'+str(exc)[:220]
    return parse_search_response(raw)

def test_search():
    state,items,detail=query_external_search('招标采购',timeout=12)
    return {'ok':state in ('has_results','empty_ok'),'state':state,'code':state,'count':len(items),'detail':detail}

INTEL_LANES={
    '历史同类项目':r'历史|历年|往期|招标|采购',
    '在位供应商':r'成交|中标人|中标单位|承接',
    '竞争情报':r'候选人|投标人|供应商|竞争',
    '市场价':r'预算|限价|中标金额|成交价|价格',
    '行业与政策':r'规定|办法|标准|政策',
    '公告与风险':r'澄清|终止|变更|废标|质疑|公告',
}
def categorize_market(items):
    out=[]
    seen=set()
    for item in items:
        if item['url'] in seen:
            continue
        seen.add(item['url'])
        text=item.get('title','')+' '+item.get('summary','')
        lanes=[label for label,pattern in INTEL_LANES.items() if re.search(pattern,text)]
        out.append({**item,'lanes':lanes or ['公告与风险']})
    return out


def market_search(query, records):
    result=[]
    for record in records:
        for item in record.get('items',[]):
            if term_match(query,item['title'])>0:
                result.append(item)
    result=result[:16]
    state,ext_items,detail=query_external_search(query,timeout=12)
    if state=='unconfigured':
        return categorize_market(result),'仅检索已采集的资讯；未配置外部检索' if result else '未配置外部检索，资讯库无对应结果',False,'unconfigured'
    if state=='failed':
        return categorize_market(result),f'外部检索调用失败（{detail}），未缓存本次失败结果',False,'failed'
    if state=='empty_ok':
        return categorize_market(result),'外部检索合法无结果；结果以原来源为准',True,'empty_ok'
    result.extend(ext_items[:12])
    return categorize_market(result)[:28],'按关键词检索；结果以原来源为准',True,'has_results'

def market(query, records):
    items,status,_,_=market_search(query,records)
    return items,status

def collect(sources, keywords):
    today=datetime.now(CN).date().isoformat()
    items=[]
    state=[]
    seen=set()
    for source in sources[:15]:
        try:
            xml=request(source['url'],timeout=5)
            if b'<!ENTITY' in xml.upper():
                raise ValueError('禁止外部实体')
            root=ET.fromstring(xml)
            total=0
            for item in (root.findall('.//item') or root.findall('.//{*}entry'))[:200]:
                field=lambda name: item.findtext('{*}'+name) or ''
                title=field('title').strip()
                link=item.find('{*}link')
                url=(link.get('href') or link.text or '').strip() if link is not None else ''
                date=field('pubDate') or field('published') or field('updated')
                try:
                    parsed=parsedate_to_datetime(date) if ',' in date else datetime.fromisoformat(date.replace('Z','+00:00'))
                    day=parsed.astimezone(CN).date().isoformat() if parsed.tzinfo else parsed.date().isoformat()
                except (ValueError,TypeError):
                    continue
                if day!=today or not title or not url.startswith(('http://','https://')) or url in seen:
                    continue
                seen.add(url)
                if keywords and not any(k in title for k in keywords):
                    continue
                items.append({'title':title,'url':url,'date':day,'source':source['title'],
                              'level':'仅源摘要' if field('description') else '仅标题',
                              'summary':field('description')[:500]})
                total+=1
            state.append({'title':source['title'],'status':'已采集','count':total})
        except Exception:
            state.append({'title':source['title'],'status':'采集失败','count':0})
    return {'id':today,'title':f'招标资讯日报 · {today}','items':items,'sources':state,
            'generated':datetime.now(CN).isoformat(timespec='seconds')}

def _feishu_confirm_prefix(base, doc_id, headers, expected):
    """Confirm the exact ordered text after a lost receipt. Never retry an ambiguous write."""
    url=f'{base}/docx/v1/documents/{doc_id}/blocks/{doc_id}/children'
    token=None
    seen=set()
    pos=0
    try:
        for _ in range(20):
            page=url if not token else url+'?'+urllib.parse.urlencode({'page_token':token})
            resp=json.loads(request(page,headers=headers,timeout=5))
            data=resp.get('data') or {}
            items=data.get('items')
            if resp.get('code')!=0 or not isinstance(items,list):
                return False
            for block in items:
                if pos>=len(expected) or block.get('block_type')!=2:
                    return False
                content=''.join(el['text_run']['content'] for el in block['text']['elements'])
                if content!=expected[pos][:1500]:
                    return False
                pos+=1
            if data.get('has_more',False) is False:
                return pos==len(expected)
            token=data.get('page_token')
            if not token or token in seen or pos>=len(expected):
                return False
            seen.add(token)
    except (OSError,HTTPException,ValueError,AttributeError,KeyError,TypeError,RuntimeError):
        return False
    return False


def feishu(title, markdown):
    key=cfg('BID_FEISHU_APP')
    secret=cfg('BID_FEISHU_SECRET')
    if not key or not secret:
        raise ValueError('请先配置飞书应用 ID 和密钥')
    base=cfg('BID_FEISHU_BASE') or 'https://open.feishu.cn/open-apis'
    creds=json.loads(request(base+'/auth/v3/tenant_access_token/internal',{'app_id':key,'app_secret':secret}))
    if creds.get('code')!=0:
        raise ValueError('飞书应用鉴权失败')
    headers={'Authorization':'Bearer '+creds['tenant_access_token']}
    response=json.loads(request(base+'/docx/v1/documents',{'title':title[:150]},headers))
    if response.get('code')!=0:
        raise ValueError('飞书文档创建失败')
    doc_id=response['data']['document']['document_id']
    lines=[x.strip() for x in markdown.splitlines() if x.strip()]
    written=0
    batch_no=0
    for start in range(0,len(lines),35):
        batch_no+=1
        batch=lines[start:start+35]
        blocks=[{'block_type':2,'text':{'elements':[{'text_run':{'content':line[:1500]}}]}} for line in batch]
        last_err=None
        for attempt in range(2):
            try:
                result=json.loads(request(f'{base}/docx/v1/documents/{doc_id}/blocks/{doc_id}/children',
                                         {'children':blocks},headers))
                if type(result.get('code')) is not int:
                    raise ValueError('缺少明确写入回执')
                if result['code']==0:
                    written+=len(batch)
                    last_err=None
                    break
                last_err=f'code={result.get("code")}'
            except Exception:
                end=written+len(batch)
                if _feishu_confirm_prefix(base,doc_id,headers,lines[:end]):
                    written=end
                    last_err=None
                    break
                return {'url':'https://www.feishu.cn/docx/'+doc_id,'doc_id':doc_id,
                        'written':written,'total':len(lines),'status':'待确认',
                        'detail':f'第 {batch_no} 批回执不确定，已确认 {written}/{len(lines)} 段。无法完整核对远端内容，已停止重发，请核对云文档。'}
        if last_err is not None:
            raise ValueError(f'飞书文档已创建（{doc_id}），已写入 {written}/{len(lines)} 段，第 {batch_no} 批写入失败（{last_err}）')
    return {'url':'https://www.feishu.cn/docx/'+doc_id,'doc_id':doc_id,'written':written,'total':len(lines),'status':'已完成'}
