"""Expected outcomes computed by calendar and arithmetic only."""
import datetime as dt, json, sys, hashlib, tempfile, zipfile
from pathlib import Path
root=Path(__file__).resolve().parent
def run(base):
    sys.path.insert(0,str(base))
    from test_v42 import self_score
    from engine import score_contract_evidence
    total=0
    fails=[]
    def check(rule,proof,ok):
        nonlocal total
        total+=1
        expected=7 if ok else 0
        got=self_score(rule,[proof])[0]
        other=score_contract_evidence(rule,[dict(title='证明',text=proof)],30)
        actual=(got,other['low'],other['high'])
        if actual!=(expected,)*3:fails.append([rule,proof,expected,actual])
    for delta in range(-1,367):
        day=dt.date(2024,1,1)+dt.timedelta(days=delta)
        check('签订日期2024年1月1日至2024年12月31日，每份同类合同得7分','合同编号HT-083，签订日期'+str(day),day.year==2024)
    for lo,inc1 in [('不低于',True),('超过',False),('≥',True),('>',False)]:
        for hi,inc2 in [('不高于',True),('低于',False),('≤',True),('<',False)]:
            for v in (0,999999,1000000,1000001,1500000,1999999,2000000,2000001):
                ok=(v>1000000 or (inc1 and v==1000000)) and (v<2000000 or (inc2 and v==2000000))
                check(f'合同金额{lo}100万元且{hi}200万元，每份得7分',f'合同编号HT-083，合同金额{v}元',ok)
    topics=['管网运维服务','电梯检修','办公桌椅采购','校园绿化工程']
    for name in topics:
        for actual in topics:
            for clause in ('每提供一份{}合同计7分','{}合同每项得7分','每份{}合同得7分'):
                check(clause.format(name),'合同编号HT-083，合同名称：'+actual+'合同',name==actual)
    report=dict(archive_sha256=sha,total=total,failed=len(fails),failures=fails[:10])
    print(report)
    if sha:(root/'组合复测.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    assert not fails
if __name__=='__main__':
    sha=''
    if len(sys.argv)>1:
        archive=Path(sys.argv[1])
        sha=hashlib.sha256(archive.read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            with zipfile.ZipFile(archive) as z:z.extractall(d)
            run(Path(d)/'标审工作台')
    else:run(root.parent/'标审工作台')

