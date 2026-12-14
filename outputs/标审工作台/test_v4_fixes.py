"""Offline regressions from the v4 review. Run with python -B -m unittest test_v4_fixes."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import compare_baseline as comparison
import engine
import eval_harness
import services

ROOT = Path(__file__).resolve().parent


class Contracts(unittest.TestCase):
    def test_subject(self):
        for subject, expected in [('办公家具采购', 10), ('道路养护服务', 20)]:
            with self.subTest(subject=subject):
                check = dict(kind='评分项', text='类似业绩', points=30, status='已响应',
                             response='E1', criteria='每份道路养护服务合同得10分，最高30分')
                parts = [dict(id='E1', text='类似业绩：道路养护服务合同。合同编号：XY-001。'),
                         dict(id='E2', text=f'其他合同：{subject}合同。合同编号：XY-002。')]
                self.assertEqual(engine.compute_selfcheck_estimate(check, parts), expected)
                self.assertEqual(len(check['counted_contracts']), expected // 10)

    def test_fields(self):
        criteria = '2024年7月1日以来签订、合同金额不低于100万元的同类合同每份得10分，最高50分'
        texts = ['签订日期：2024年1月1日，验收日期：2025年1月1日。合同金额：120万元。',
                 '验收日期：2025年1月1日，签订日期：2024年1月1日。合同金额：120万元。',
                 '验收日期：2025年1月1日。合同金额：120万元。',
                 '签订日期：2025年1月1日。履约保证金：120万元。',
                 '签订日期：2025年1月1日。合同金额：120万元。']
        records = [dict(title=str(i), text=f'道路养护服务合同。合同编号：XY-00{i}。{s}')
                   for i, s in enumerate(texts)]
        result = engine.score_contract_evidence(criteria, records, 50, topic='道路养护')
        self.assertEqual((result['low'], result['high']), (10, 30))
        for k, titles in [('counted', ['4']), ('excluded', ['0','1']), ('pending', ['2','3'])]:
            self.assertEqual([x['title'] for x in result[k]], titles)
        for i, item in enumerate(records):
            check = dict(kind='评分项', text='类似业绩', points=50, status='已响应',
                         response='E1', criteria=criteria)
            self.assertEqual(engine.compute_selfcheck_estimate(check, [dict(item, id='E1')]),
                             10 if i == 4 else 0)
            self.assertEqual(check['status'], ['弱响应','弱响应','待确认','待确认','已响应'][i])

    def test_conflicts(self):
        self.assertIsNone(engine._extract_contract_date('签订于2025年1月1日；签订日期2024年1月1日')[0])
        self.assertIsNone(engine._extract_contract_amount('履约保证金金额120万元；合同金额90万元；合同金额120万元'))


class Verification(unittest.TestCase):
    def test_proof(self):
        doc = {'E1': dict(text='预算金额：100万元。'), 'E2': dict(text='投标截止时间：2027年3月10日。'),
               'E3': dict(text='报名截止时间：2027年3月10日。'), 'E4': dict(text='预算金额：200万元。')}
        for text, parts, good in [
            ('本项目预算为9000万元。', None, False),
            ('本项目预算为9000万。', None, False),
            ('投标截止时间11:30 [E2]。', doc, False),
            ('报名截止时间为2027年3月10日 [E3]。', doc, True),
            ('预算为9000万元（来源：项目资料）。', doc, False),
            ('投标截止时间是2027年3月10日11:30 [E2]。', doc, False),
            ('投标截止日是2027年3月10日 [E2]。', doc, True),
            ('投标截止日是2027年3月10日 [E3]。', doc, False),
            ('预算为100万元 [E1][E4]。', doc, False),
            ('预算为100万元 [E1]。', doc, True),
            ('预算为100万元 [E1]，合同金额为100万元。', doc, False),
            ('预算为100万元 [E1]。保证金2万元。', doc, False),
            ('预算为100万元 [E1]。', {}, False),
        ]:
            with self.subTest(text=text, bound=bool(parts)):
                output = engine.verify_anchors(text, valid_ids=set(parts or {}), parts_by_id=parts)
                self.assertEqual(output['ok'], good)
                self.assertEqual(output['status'], '已核验' if good else '待核')


    def test_workflow_and_chat(self):
        # Use only temporary storage and local stubs. No model gateway or live data.
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'BID_DATA':tmp}):
            import app
            skill = dict(title='核验', steps=[dict(type='llm', id='s1', title='生成')])
            actor = dict(id='review')
            job = dict(id='job', title='核验项目', profile='A', result=dict(parts=[dict(id='E1', text='预算100万元')]))
            with patch.object(app, 'rows', return_value=[]), patch.object(app, 'job_for', return_value=job), \
                 patch.object(services, 'model_configured', return_value=True):
                for claim, source, good in [('预算9000万元。', '', False),
                                            ('预算200万元 [E1]。', 'job', False),
                                            ('预算100万元 [E1]。', 'job', True)]:
                    data = dict(text='预算是多少', source=source)
                    with patch.object(services, 'model', return_value=claim), \
                         patch.object(services, 'chat_completion', return_value={'content':claim}):
                        for target in [skill, dict(title='对话')]:
                            reply, _, state = app.execute_skill(actor, target, data)
                            self.assertEqual(state['ok'], good, reply)
                            self.assertEqual('证据回查提示' in reply, not good)

    def test_asset_evidence(self):
        proofs = {'asset1': dict(text='合同金额120万元')}
        for claim, good in [('合同金额120万元 [资产:asset1]', True),
                            ('合同金额100万元 [资产:asset1]', False),
                            ('预算120万元 [资产:asset1]', False),
                            ('合同金额120万元 [资产:asset2]', False)]:
            state = engine.verify_anchors(claim, valid_asset_ids=set(proofs), assets_by_id=proofs)
            self.assertEqual(state['ok'], good)


class WriteRecovery(unittest.TestCase):
    def test_receipts(self):
        for mode in ('paged', 'partial', 'unreadable', 'wrong_text', 'loop'):
            with self.subTest(mode=mode):
                blocks, calls = [], []
                def request(url, body=None, headers=None, timeout=12):
                    if 'tenant_access_token' in url:
                        return '{"code":0,"tenant_access_token":"t"}'
                    if url.endswith('/documents'):
                        return '{"code":0,"data":{"document":{"document_id":"d"}}}'
                    if body is None:
                        second = parse_qs(urlsplit(url).query).get('page_token') == ['p&2']
                        if second and mode == 'unreadable':
                            raise TimeoutError()
                        if not second or mode == 'loop':
                            data = dict(items=blocks[:35], has_more=True, page_token='p&2')
                        else:
                            data = dict(items=blocks[35:], has_more=False)
                        return json.dumps(dict(code=0, data=data))
                    calls.append(len(body['children']))
                    blocks.extend(body['children'][:1] if mode == 'partial' and len(calls) == 2 else body['children'])
                    if len(calls) == 2:
                        if mode == 'wrong_text':
                            blocks[-1] = blocks[0]
                        raise TimeoutError()
                    return '{"code":0}'
                with patch.object(services, 'request', request), patch.object(services, 'cfg', return_value='mock'):
                    result = services.feishu('test', '\n'.join(map(str, range(1, 41))))
                self.assertEqual(calls, [35, 5])
                self.assertEqual(result['status'], '已完成' if mode == 'paged' else '待确认')
                self.assertEqual(result['written'], 40 if mode == 'paged' else 35)


class Evaluation(unittest.TestCase):
    def evaluate(self, cases):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'dataset.json'
            path.write_text(json.dumps(dict(cases=cases)), encoding='utf-8')
            return eval_harness.run_eval(path)

    def test_titles(self):
        case = json.loads((ROOT/'examples/eval_dataset.json').read_text(encoding='utf-8'))['cases'][3]
        a = case['assets'][2]
        case['assets'] = [dict(a, title='合格合同10'), dict(a, title='合格合同99',
                           text=a['text'].replace('GW-C3', 'GW-C9'))]
        for titles, expected in [(['合格合同1','合格合同10'], 0), (['合格合同10']*2, 0),
                                 (['合格合同99','合格合同10'], 1)]:
            case['expected'] = dict(expected_counted_contracts=titles, expected_objective_high=20)
            self.assertEqual(self.evaluate([case])['passed'], expected)

    def test_coverage(self):
        case = dict(id='x', title='x', tender_text='项目编号：SW-2027-05',
                    expected=dict(number='SW-2027-05', must_be_unmatched_in_selfcheck=['类似业绩']))
        report = self.evaluate([case])
        self.assertEqual((report['evaluated'], report['unrated_cases'], report['unrated_assertions']), (0, 1, 1))
        self.assertEqual(report['coverage_rate'], '0.0% (0/1)')

    def test_empty(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'empty.json'
            path.write_text('{"cases":[]}', encoding='utf-8')
            rows = comparison.run_eval_cases(ROOT, path)
            self.assertTrue(rows and not rows[0]['passed'])

    def test_incompatible_baseline(self):
        old = dict(passed=False, detail='EXCEPTION: TypeError: missing argument')
        self.assertEqual(comparison.classify(old, dict(passed=True)), '基线未评')

