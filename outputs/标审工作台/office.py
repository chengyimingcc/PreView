"""ONLYOFFICE adapter. Document reads and callbacks use separate signed scopes."""
import base64
import hashlib
import hmac
import json
import os
import time
import urllib.parse
import urllib.request

from services import NoRedirect, cfg
from engine import MAX_BYTES

def setting():
    return {key:cfg('BID_OFFICE_'+key) for key in ('URL','SECRET','CALLBACK_BASE')}

def configured():
    return all(setting().values())

def token(payload):
    secret=setting()['SECRET']
    if not secret:
        raise ValueError('文档服务未配置')
    encode=lambda data:base64.urlsafe_b64encode(data).rstrip(b'=').decode()
    header=encode(b'{"alg":"HS256","typ":"JWT"}')
    body=encode(json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode())
    data=header+'.'+body
    return data+'.'+encode(hmac.new(secret.encode(),data.encode(),hashlib.sha256).digest())

def verify(value, purpose, job, file):
    try:
        _,body,_=value.split('.')
        payload=json.loads(base64.urlsafe_b64decode(body+'='*(-len(body)%4)))
        expected=token(payload)
        return (hmac.compare_digest(value,expected) and payload['purpose']==purpose and payload['job']==job
                and payload['file']==file and payload['expires']>time.time())
    except (ValueError,KeyError,TypeError):
        return False

def initialize(job,file,title,actor,revision):
    env=setting()
    file_key=hashlib.sha256((job+file+revision).encode()).hexdigest()[:45]
    endpoint=env['CALLBACK_BASE'].rstrip('/')+'/api/office/'+job+'/'+file
    expires=int(time.time())+12*60*60
    sign=lambda purpose:token({'purpose':purpose,'job':job,'file':file,'expires':expires})
    config={'documentType':'word','type':'desktop','height':'640px','width':'100%',
            'document':{'key':file_key,'title':title,'fileType':'docx','url':endpoint+'/content?t='+sign('content')},
            'editorConfig':{'mode':'edit','lang':'zh-CN','user':{'id':actor['id'],'name':actor['title']},
                            'callbackUrl':endpoint+'/save?t='+sign('save'),'customization':{'forcesave':True}}}
    return {'script':env['URL'].rstrip('/')+'/web-apps/apps/api/documents/api.js',
            'config':{**config,'token':token(config)}}

def download_saved(url):
    target=urllib.parse.urlsplit(url)
    allowed=urllib.parse.urlsplit(setting()['URL'])
    if (target.scheme,target.netloc)!=(allowed.scheme,allowed.netloc):
        raise ValueError('回存文件地址不属于已配置文档服务器')
    with urllib.request.build_opener(NoRedirect()).open(url,timeout=20) as response:
        raw=response.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES or not raw.startswith(b'PK'):
        raise ValueError('回存内容格式或大小不合规')
    return raw
