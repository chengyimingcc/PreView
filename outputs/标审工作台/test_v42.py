"""Cross-format and counterexample tests. Pure local fixtures, no external services."""
from itertools import permutations
from pathlib import Path
import io
import json
import tempfile
import unittest

from docx import Document
from openpyxl import Workbook

import engine as e
from eval_harness import run_eval

def extract(data,ext='txt'):
    parts,_=e.normalize('样本.'+ext,data.encode() if isinstance(data,str) else data)
    e.route(parts)
    return e.extract(parts)

def table(rows,ext):
    buf=io.BytesIO()
    if ext=='xlsx':
        doc=Workbook()
        for row in rows:doc.active.append(row)
    else:
        doc=Document()
        t=doc.add_table(rows=0,cols=len(rows[0]))
        for row in rows:
            for c,v in zip(t.add_row().cells,row):c.text=str(v)
    doc.save(buf)
    return extract(buf.getvalue(),ext)

class Tables(unittest.TestCase):
    def test_column_permutations(self):
        data=[['序号','评审因素','满分（分）','评分细则'],[1,'技术方案',57.5,'优秀得57.5分，良好得42分'],
              [2,'项目业绩',22.5,'每份同类合同得4.5分，最高22.5分'],[3,'投标报价',20,'基准价得20分'],['','合计',100,'']]
        for ext in ('docx','xlsx'):
            for order in permutations(range(4)):
                with self.subTest(ext=ext,order=order):
                    rows=[[r[i] for i in order] for r in data]
                    _,_,s=table([['评标办法','','','']]+rows,ext)
                    self.assertEqual([(r['text'],r['points']) for r in s],[(a[1],a[2]) for a in data[1:-1]])
                    self.assertEqual(s[1]['criteria'],data[2][3])

    def test_missing_value_is_not_an_award(self):
        for ext in ('docx','xlsx'):
            facts,_,scores=table([['序号','评分项','分值','评分标准'],['1','技术方案','','优秀得50分']],ext)
            self.assertEqual(scores,[])
            self.assertEqual(facts.get('score_status'),'待核')
            self.assertTrue(facts.get('review_notes'))

    def test_lot_column(self):
        _,_,s=table([['评分内容','分值','标段'],['报价',35,'第一包'],['报价',32,'第二包']], 'xlsx')
        self.assertEqual([(x['lot'],x['points']) for x in s],[('第一包',35),('第二包',32)])

class Facts(unittest.TestCase):
    def test_orders(self):
        pieces=['最高投标限价360万元','预算金额420万元','投标保证金2万元','开标时间2029年4月9日15:00','递交投标文件截止时间2029年4月9日14:15']
        for order in permutations(pieces):
            facts,_,_=extract('，'.join(order))
            self.assertEqual([facts.get(k) for k in ('budget','ceiling','deposit','deadline','opening')],
                             ['420万元','360万元','2万元','2029-04-09 14:15','2029-04-09 15:00'],order)
    def test_joint_or_missing(self):
        f,_,_=extract('预算及最高限价：人民币 900,000 元。开标时间：2030年1月1日10:00。')
        self.assertEqual(f['budget'],f['ceiling'])
        self.assertFalse(f['deadline'])
        self.assertIn('待核',f.get('deadline_status',''))
        f,_,_=extract('最高限价：900,000元。投标文件提交截止时间：2028年3月10日10:45。')
        self.assertFalse(f['budget'])
        self.assertEqual(f['deadline'],'2028-03-10 10:45')
    def test_lots(self):
        for seq in [(1,2),(2,1)]:
            items={1:'第一包\n投标截止时间：2029年6月7日14:20。',2:'第二包\n开标时间：2029年6月7日15:00。'}
            f,_,_=extract('\n'.join(items[k] for k in seq))
            self.assertFalse(f['deadline'])
            self.assertFalse(f['lot_details']['第二包'].get('deadline'))
    def test_lot_deadline_overrides(self):
        header='投标截止2029年9月10日。\n第一包\n'
        valid='投标截止2029年9月8日。'
        invalid='投标截止2029年2月29日。'
        self.assertEqual(extract(header+valid)[0]['deadline'],'2029-09-08')
        for text in (invalid,invalid.rstrip('。')+'，'+valid,invalid+'\n'+valid,valid+'\n第二包\n'+invalid):
            facts=extract(header+text)[0]
            self.assertFalse(facts['deadline'])
            self.assertIn('待核',facts['deadline_status'])
            self.assertFalse(list(facts['lot_details'].values())[-1].get('deadline'))
    def test_conflicts(self):
        f,_,_=extract('投标截止2029年1月1日。投标截止2029年1月2日。预算1,000,000元。预算100万元。')
        self.assertFalse(f['deadline'])
        self.assertIn('待核',f.get('deadline_status',''))
        self.assertTrue(f['budget'])
    def test_invalid_date(self):
        for date in ('2029年2月29日','2028年3月10日25:99'):
            f,_,_=extract('投标截止时间：'+date)
            self.assertFalse(f['deadline'])
    def test_field_equivalence(self):
        for proof,claim,ok in [
                ('预算金额600万元','预算金额100万人民币',False),
                ('预算金额600万元','预算金额壹佰万元',False),
                ('预算金额600万元','预算金额600万人民币',True),
                ('最高限价130万元','预算130万元',False),
                ('预算130万元','最高限价130万元',False),
                ('最高限价130万元','最高限价1,300,000元',True),
                ('预算和最高限价均为130万元','预算130万元',True),
                ('开标时间2030年1月1日10:00','投标截止2030年1月1日10:00',False),
                ('投标截止2030年1月1日10:00','开标时间2030年1月1日10:00',False),
                ('合同金额不超过100万元','合同金额低于100万元',False),
                ('合同金额不低于100万元','合同金额100万元及以上',True)]:
            with self.subTest(claim=claim):
                state=e.verify_anchors(claim+' [E1]',valid_ids={'E1'},parts_by_id={'E1':{'text':proof}})
                self.assertIs(state['ok'],ok,state)

def self_score(criteria,texts):
    check=dict(kind='评分项',text='类似业绩',points=30,status='已响应',response='E1',criteria=criteria)
    parts=[dict(id=f'E{i+1}',text=t) for i,t in enumerate(texts)]
    return e.compute_selfcheck_estimate(check,parts),check

class Contracts(unittest.TestCase):
    def test_subject_order(self):
        for criteria in ('每份河道清淤服务合同得6分','河道清淤服务合同每份得6分','每提供一份河道清淤服务合同计6分',
                         '提供河道清淤服务合同，每项加6分','每项已签订的河道清淤服务合同得6分'):
            valid='河道清淤服务合同。合同编号：DH-018。'
            unrelated='桌椅采购合同。合同编号：JJ-701。'
            for parts,n in [([valid],6),([valid,unrelated],6),([unrelated],0),([unrelated,valid],6)]:
                with self.subTest(criteria=criteria,parts=parts):
                    self.assertEqual(self_score(criteria,parts)[0],n)

    def test_bounds_both_paths(self):
        for criteria,days in [
                ('签订日期2024年2月29日至2025年2月28日（含首尾）',[0,6,6,0]),
                ('签订日期不早于2024-02-29且不晚于2025-02-28',[0,6,6,0]),
                ('签订日期早于2025年2月28日',[6,6,0,0]),
                ('签订日期晚于2024年2月29日',[0,0,6,6])]:
            for day,expected in zip(['2024-02-28','2024-02-29','2025-02-28','2025-03-01'],days):
                with self.subTest(criteria=criteria,day=day):
                    text='河道清淤服务合同。合同编号：DH-002。签订日期：'+day
                    rule=criteria+'，每份同类合同得6分'
                    self.assertEqual(self_score(rule,[text])[0],expected)
                    result=e.score_contract_evidence(rule,[dict(title='河道',text=text)],30)
                    self.assertEqual((result['low'],result['high']),(expected,expected))
    def test_amount_bounds(self):
        for criteria,expect in [('合同金额100至200万元',[0,6,6,6,0]),('合同金额超过100万元且不超过200万元',[0,0,6,6,0])]:
            for a,score in zip([99,100,101,200,201],expect):
                self.assertEqual(self_score(criteria+'，每份得6分',[f'合同编号HT-018，合同金额{a}万元'])[0],score)
    def test_unit_and_open_range(self):
        rule='单份合同金额100万元（不含）至200万元（不含），每 份 得 6 分'
        for n,expected in [(100,0),(101,6),(200,0)]:
            proof=f'合同编号HT-027，合同金额{n}万元'
            self.assertEqual(self_score(rule,[proof])[0],expected)
            result=e.score_contract_evidence(rule,[dict(text=proof)],30)
            self.assertEqual((result['low'],result['high']),(expected,expected))
        self.assertEqual(self_score('单份合同金额不低于壹佰万元，每份得6分',['合同编号HT-029，合同金额10万元'])[0],0)

    def test_splits(self):
        rate='签订日期2025年1月1日至2025年7月31日且合同金额不低于180万元，每份同类合同得6分'
        lines=['合同编号：CO-09','合同名称：河道清淤服务','签订日期：2025年6月1日','合同金额：210万元']
        self.assertEqual(self_score(rate,lines)[0],6)
        self.assertEqual(self_score(rate,lines[:2]+['签订日期：2025年']+lines[3:])[0],0)
        self.assertEqual(self_score(rate,[lines[0],lines[2],'合同编号：CO-10',lines[3]])[0],0)
    def test_repeated_contract_conflicts(self):
        for dates in [('2024','2025'),('2025','2024')]:
            docs=[f'合同编号GH-770，签订日期：{d}年5月1日' for d in dates]
            score,check=self_score('2024年1月1日以来签订，每份得6分',docs)
            self.assertEqual(score,0)
            self.assertEqual(check['status'],'待确认')
    def test_copy_order(self):
        name='合同编号GH-770'
        good=name+'，管网合同，签订日期2025年5月1日。'
        rule='签订日期2024年1月1日以来，管网合同每份得6分'
        for other,points in [(name,6),(name+'，办公家具合同',0),(name+'，已作废',0)]:
            for docs in permutations([good,other]):
                self.assertEqual(self_score(rule,docs)[0],points)
                result=e.score_contract_evidence(rule,[dict(text=x) for x in docs],30)
                self.assertEqual(result['low'],points)
        originals=[dict(title='原合同',text=good),dict(title='影印件',text=good+'（扫描件）')]
        for docs in permutations(originals):
            result=e.score_contract_evidence(rule,docs,30)
            self.assertEqual([row['title'] for row in result['counted']],['原合同'])
    def test_missing_negated(self):
        for text in ['未提供河道清淤服务合同，合同编号HT-233','合同编号HT-233，项目不包含河道清淤服务','合同编号HT-233']:
            self.assertEqual(self_score('每份河道清淤服务合同得6分',[text])[0],0)

class Evaluation(unittest.TestCase):
    def test_lot_details(self):
        for key,values in [('budget',[('110万元',True),('1,100,000元',True),('10万元',False),('',False)]),
                           ('deadline',[('2028-02-29',True),('2028-02-29 10:30',True),('2028-02-29 10:00',False),('02-29',False)])]:
            cases=[dict(id=str(i),title='校对',tender_text='第一包\n预算110万元。投标截止时间2028年2月29日10:30。',expected={'expected_lot_details':{'第一包':{key:v}}}) for i,(v,_) in enumerate(values)]
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/'data.json'
                p.write_text(json.dumps(dict(cases=cases)))
                r=run_eval(p)
                self.assertEqual([x['passed'] for x in r['details']],[x[1] for x in values])

class FollowUp(unittest.TestCase):
    def test_project_id_is_not_a_year(self):
        facts,_,_=extract('项目编号：GG-2023-10\n投标截止日期：3月18日09:30')
        self.assertFalse(facts['deadline'])
        self.assertIn('待核',facts['deadline_status'])

    def test_time_and_unit_in_header(self):
        f,_,_=extract('预算金额（万元）：460。最高限价（万元）：350。\n投标截止时间和开标时间均为2029年6月7日下午2时整。')
        self.assertEqual([f[k] for k in ('budget','ceiling','deadline','opening')],
                         ['460万元','350万元','2029-06-07 14:00','2029-06-07 14:00'])

    def test_incidental_mentions(self):
        for item in ['已签订办公家具采购合同，合同编号HT-123。备注：意向为道路养护服务',
                     '合同编号HT-300。合同名称：办公家具采购合同。拟投项目：道路养护服务',
                     '合同名称：信息系统改造；合同编号HT-921；备注：包含道路养护服务']:
            self.assertEqual(self_score('每份道路养护服务合同得6分',[item])[0],0)

    def test_end_qualifier_and_short_dates(self):
        for c,values in [('2024年1月1日（含）至2024年12月31日（不含）',[8,0,0]),
                         ('2024年1月1日至12月31日（含）',[8,8,0])]:
            for d,v in zip(['2024年1月1日','2024年12月31日','2025年1月1日'],values):
                points,_=self_score('签订时间'+c+'，每份得8分',['合同编号GH-100 签订于'+d])
                self.assertEqual(points,v)

    def test_ambiguous_rate(self):
        for text in ['每份均须提供证明，最高30分','每份同类合同得5分，每份优质合同得8分']:
            self.assertEqual(self_score(text,['合同编号HT-007 绿化工程合同'])[0],0)

    def test_manual_schedule(self):
        nodes=[dict(id='N1',title='技术方案',role='技术',level=3)]
        first=e.schedule(nodes,'2031-12-25')
        first[1]['manual_due']='T-60'
        relative=e.schedule(nodes,'2031-12-25',first)
        self.assertEqual(relative[1]['start'],'T-'+str(60+relative[1]['duration']))
        self.assertGreaterEqual(relative[0]['offset'],60+relative[1]['duration'])
        first[1]['manual_due']='2031-10-08'
        edited=e.schedule(nodes,'2031-12-25',first)
        self.assertEqual(edited[1]['due'],'2031-10-08')
        self.assertLessEqual(edited[0]['due'],edited[1]['start'])
        self.assertTrue(all(t['start']<=t['due'] for t in edited))
        edited[0]['manual_due']='2031-10-11'
        pinned=e.schedule(nodes,'2031-12-25',edited)
        self.assertEqual(pinned[0]['due'],'2031-10-11')
        self.assertIn('手工',pinned[0]['schedule_warning'])

    def test_empty_and_unknown_labels(self):
        cases=[]
        for extra in [dict(number=''),dict(expected_lot_details={'第一包':{}}),dict(unused_expectation=True)]:
            cases.append(dict(id=str(len(cases)),title='标注',tender_text='第一包\n技术方案',expected=dict(score_total=0,**extra)))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'cases.json'
            p.write_text(json.dumps(dict(cases=cases)))
            report=run_eval(p)
            self.assertEqual(report['passed'],0)
            self.assertEqual(report['unrated_cases'],3)


if __name__=='__main__':
    unittest.main()

