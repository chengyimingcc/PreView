import csv,json,hashlib
from collections import Counter
from pathlib import Path
root=Path(__file__).resolve().parent
sha=lambda f:hashlib.sha256((root/f).read_bytes()).hexdigest()
def read(name):
    v=json.loads((root/name).read_text())
    assert (v['plan'],v['script'],v['browser'])==(sha('01-预登记.md'),sha('challenge.py'),sha('browser.mjs'))
    items={(x['item'],x['case']):x for x in v['results']}
    assert len(items)==len(v['results']) and all(x['result'] in ['PASS','FAIL'] for x in items.values())
    return items
a,b=read('v4.json'),read('v4.1.json')
assert set(a)<set(b) and len(b)-len(a)==1
rows=[]
for key in sorted(b):
    x=a.get(key,{});y=b[key]
    if x:assert x['expected']==y['expected'],key
    tag={('PASS','PASS'):'均通过',('FAIL','FAIL'):'均失败',('FAIL','PASS'):'已通过',('PASS','FAIL'):'回归',(None,'PASS'):'当前包专检'}[x.get('result'),y['result']]
    serial=lambda v:json.dumps(v,ensure_ascii=False)
    rows.append([*key,serial(y['expected']),x.get('result','—'),y['result'],tag,serial(x.get('actual')),serial(y['actual'])])
with (root/'逐条对照.csv').open('w',encoding='utf-8-sig',newline='') as f:
    c=csv.writer(f)
    c.writerow(['项目','输入或测试场景','预登记预期','v4','v4.1','对照','v4 实测','v4.1 实测'])
    c.writerows(rows)
print(Counter(r[5] for r in rows))
# Manual severity decisions explained in 00-独立挑战报告.md. Changes require re-review.
for which in a,b:
    major=set('A2 B1 B3 B4 C3 E3'.split())
    if which is a: major.add('E2')
    actual={k[0] for k,x in which.items() if x['result']=='FAIL'}
    assert actual==major, '结果改变，须重新判定严重性'
    scores={}
    for k in sorted(set(key[0] for key in which)):
        group=[v['result'] for key,v in which.items() if key[0]==k]
        scores[k]=1 if k in major else 5
    print(scores,sum(scores.values()))
