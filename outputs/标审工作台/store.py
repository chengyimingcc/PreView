"""SQLite persistence with transaction-scoped updates and a chained audit trail."""
from contextlib import contextmanager
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import uuid

from engine import BUILTIN_RISKS, CATEGORIES, RULE_NAMES

ROOT = Path(os.getenv('BID_DATA', Path(__file__).parent / '.runtime')).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
FILES = ROOT / 'files'
FILES.mkdir(exist_ok=True)

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')

def uid():
    return uuid.uuid4().hex[:14]

def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',',':'))

@contextmanager
def db(write=False):
    connection=sqlite3.connect(ROOT/'workspace.sqlite3',timeout=15)
    connection.execute('PRAGMA foreign_keys=ON')
    try:
        if write:
            connection.execute('BEGIN IMMEDIATE')
        yield connection
        if write:
            connection.commit()
    finally:
        connection.close()

def init():
    with db() as c:
        c.executescript('''
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS records (collection TEXT, id TEXT, body TEXT NOT NULL, PRIMARY KEY(collection,id));
        CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, body TEXT NOT NULL, digest TEXT NOT NULL);
        ''')
    with db(True) as c:
        if read('meta','boot',c):
            return
        for code,title,layer,zones,pattern in RULE_NAMES:
            put('rules',{'id':code+'-001','title':title,'layer':layer,'zones':zones,'pattern':pattern,
                'severity':'高' if layer=='L1' else '中','enabled':True,'source':'内置规则',
                'basis':'按采购场景复核规则的正式依据','remedy':'复核条件的必要性、依据与允许的例外。','versions':[]},c)
        for i,(title,category,level,role,pattern,remedy) in enumerate(BUILTIN_RISKS,1):
            put('risks',{'id':f'base-{i:02}','title':title,'category':category,'severity':level,'role':role,
                'pattern':pattern,'remedy':remedy,'scope':'通用','source':'内置台账'},c)
        for name in CATEGORIES:
            put('folders',{'id':uid(),'title':name},c)
        for key,title,parent in [('group','企业集团',''),('bid','投标中心','group'),('biz','商务部','bid'),('digital','数字化部','group')]:
            put('departments',{'id':key,'title':title,'parent':parent},c)
        for key,title,department,role in [('root','系统管理员','数字化部','超级管理员'),
                ('manager','投标经理','投标中心','管理员'),('member','商务编制员','商务部','成员')]:
            put('members',{'id':key,'title':title,'department':department,'role':role,'status':'在职'},c)
        put('profiles',{'id':'default','title':'演示企业档案','text':'可上传本公司经核验的证明资料。','status':'启用'},c)
        for i,(title,action) in enumerate([('投标问答助手','question'),('废标条款检查','reject'),('资料问答','library'),
                ('风险识别','risk'),('招标文件分析','strategy'),('标书查漏补缺','selfcheck'),('合规审查','compliance')],1):
            put('skills',{'id':f'skill-{i}','title':title,'action':action,'status':'已发布','version':1,
                'text':'系统内置业务技能','versions':[]},c)
        for i,title in enumerate(['废标条款整理','资料问答','风险应对建议'],1):
            put('prompts',{'id':f'prompt-{i}','title':title,'text':'使用可回查的材料回答，无法核实时说明原因。',
                           'version':1,'versions':[]},c)
        put('meta',{'id':'boot','created':now()},c)

def read(collection,key,c=None):
    if not c:
        with db() as conn:
            return read(collection,key,conn)
    row=c.execute('SELECT body FROM records WHERE collection=? AND id=?',(collection,key)).fetchone()
    return json.loads(row[0]) if row else None

def rows(collection,c=None):
    if not c:
        with db() as conn:
            return rows(collection,conn)
    return [json.loads(r[0]) for r in c.execute('SELECT body FROM records WHERE collection=? ORDER BY rowid DESC',(collection,))]

def put(collection,item,c=None):
    if not c:
        with db(True) as conn:
            return put(collection,item,conn)
    c.execute('INSERT INTO records VALUES(?,?,?) ON CONFLICT(collection,id) DO UPDATE SET body=excluded.body',
              (collection,item['id'],dump(item)))
    return item

def remove(collection,key,c):
    c.execute('DELETE FROM records WHERE collection=? AND id=?',(collection,key))

def event(actor,action,target,detail='',c=None):
    if not c:
        with db(True) as conn:
            return event(actor,action,target,detail,conn)
    previous=c.execute('SELECT digest FROM audit ORDER BY id DESC LIMIT 1').fetchone()
    body={'time':now(),'actor':actor['title'],'role':actor['role'],'action':action,'target':target,
          'detail':detail,'previous':previous[0] if previous else ''}
    data=dump(body)
    c.execute('INSERT INTO audit(body,digest) VALUES(?,?)',(data,hashlib.sha256(data.encode()).hexdigest()))

def trail():
    items=[]
    prior=''
    valid=True
    with db() as conn:
        for body,digest in conn.execute('SELECT body,digest FROM audit ORDER BY id'):
            item=json.loads(body)
            valid &= hashlib.sha256(body.encode()).hexdigest()==digest and item['previous']==prior
            prior=digest
            items.append(item)
    return {'valid':bool(valid),'count':len(items),'rows':list(reversed(items[-300:]))}
