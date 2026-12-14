"""Eval Harness for 标审工作台 (v4):
- Verifies input/target applicability (missing bid_text -> 未评, never silently skipped)
- Distinguishes extraction failure vs explicit expected_objective_items: 0
- Tracks per-assertion results (low/high bounds, counted contracts, excluded reasons,
  strict quote verification, per-lot stats, tail-marker coverage & truncation_notes)
- Reports dataset_version, package_sha256, coverage_rate, unrated counts,
  false_positive_rate_negatives, false_positive_share_of_alerts (zero-denom -> 未评)
- Exits non-zero if empty dataset, any assertion failed, or any key assertion unrated.

Usage:
    .venv/bin/python eval_harness.py [examples/eval_dataset.json]
"""
from __future__ import annotations
from collections import Counter
import hashlib
import io
import json
import re
from pathlib import Path
import sys
import time

from docx import Document

import engine as eng
from bid_fields import lot_value_matches

ANNOTATION_KEYS = {
    'number', 'deadline_contains', 'score_total', 'expected_score_rows', 'expected_lot_totals',
    'expected_lot_details', 'must_find_rules', 'must_not_find_rules',
    'must_find_mandatory_substrings', 'must_be_unmatched_in_selfcheck',
    'max_objective_score', 'expected_objective_low', 'expected_objective_high',
    'expected_objective_items', 'expected_counted_contracts', 'expected_excluded_reasons',
    'must_include_tail_markers',
}


def _has_annotations(exp: dict) -> bool:
    for k in ANNOTATION_KEYS:
        if k not in exp:
            continue
        v = exp[k]
        if isinstance(v, (list, dict)):
            if len(v) > 0:
                return True
        elif v is not None and v != '':
            return True
    return False


def _build_docx_bytes(blocks):
    doc = Document()
    for blk in blocks:
        if blk['type'] == 'p':
            doc.add_paragraph(blk['text'])
        elif blk['type'] == 'tbl':
            rows = blk['rows']
            t = doc.add_table(rows=len(rows), cols=len(rows[0]))
            for i, row in enumerate(rows):
                for j, val in enumerate(row):
                    t.cell(i, j).text = str(val)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _source_digest(root: Path) -> str:
    h = hashlib.sha256()
    for name in ('app.py', 'engine.py', 'services.py', 'eval_harness.py', 'bid_fields.py', 'contract_rules.py'):
        p = root / name
        if p.exists():
            h.update(name.encode('utf-8'))
            h.update(p.read_bytes())
    return h.hexdigest()[:16]


def run_eval(dataset_path: Path):
    raw_bytes = dataset_path.read_bytes()
    data = json.loads(raw_bytes.decode('utf-8'))
    dataset_version = str(data.get('version') or hashlib.sha256(raw_bytes).hexdigest()[:12])
    pkg_hash = _source_digest(Path(__file__).resolve().parent)
    cases = data.get('cases', [])
    if not cases:
        return {
            'error': '评测集为空，禁止通过',
            'dataset_version': dataset_version,
            'package_sha256': pkg_hash,
            'cases': 0, 'evaluated': 0, 'unrated_cases': 0,
            'unrated_assertions': 0, 'passed': 0,
        }

    ids = [c.get('id') for c in cases]
    if not all(ids) or len(set(ids)) != len(ids):
        return dict(error='样本编号为空或重复', cases=len(cases), evaluated=0, passed=0,
                    unrated_cases=len(cases), dataset_version=dataset_version, package_sha256=pkg_hash)
    builtin_rules = [
        {'id': code + '-001', 'title': title, 'layer': layer, 'zones': zones, 'pattern': pattern,
         'severity': '高' if layer == 'L1' else '中', 'enabled': True, 'basis': '内置规则基准'}
        for code, title, layer, zones, pattern in eng.RULE_NAMES
    ]
    total_must_rules = hit_must_rules = 0
    total_neg_rules = fp_neg_rules = 0
    total_alerts = fp_alerts = 0
    total_must_mand = hit_must_mand = 0
    total_quotes = verified_quotes = 0
    wrong_objective_scores = 0
    negation_checks = negation_passed = 0
    unrated_assertions_total = 0
    unprocessed_notes = []
    all_truncation_notes = []
    details = []
    evaluated = 0

    for case in cases:
        t0 = time.perf_counter()
        exp = case.get('expected') or {}
        if not _has_annotations(exp):
            unrated_assertions_total += 1
            details.append({
                'id': case.get('id', '?'), 'title': case.get('title', ''), 'ms': 0.0,
                'status': '未评', 'passed': False,
                'assertions': [{'name': 'annotations', 'status': '未评', 'detail': '缺少标注预期项，按未评处理'}],
                'issues': ['缺少标注预期项，按未评处理'],
            })
            continue
        if case.get('file_format') == 'docx' and case.get('docx_blocks'):
            raw = _build_docx_bytes(case['docx_blocks'])
            fname = case['id'] + '.docx'
        else:
            raw = case['tender_text'].encode('utf-8')
            fname = case['id'] + '.txt'
        parts, notes = eng.normalize(fname, raw)
        unprocessed_notes.extend(notes)
        sections = eng.route(parts)
        facts, reqs, scores = eng.extract(parts)
        notes.extend(facts.pop('review_notes',[]))
        trunc_notes = list(facts.get('truncation_notes') or [])
        all_truncation_notes.extend(trunc_notes)
        findings = eng.audit(parts, sections, builtin_rules, case.get('rule_set', '政府采购'), facts, scores, reqs)
        _, matrix = eng.assess(reqs, scores, case.get('assets', []), facts)

        assertions = []
        issues = []

        def record(name, status, detail=''):
            nonlocal unrated_assertions_total
            assertions.append({'name': name, 'status': status, 'detail': detail})
            if status == '失败':
                issues.append(f'{name}: {detail}')
            elif status == '未评':
                unrated_assertions_total += 1
                issues.append(f'{name}（未评）: {detail}')

        for unknown in sorted(set(exp) - ANNOTATION_KEYS):
            record(unknown, '未评', '无法识别该预期字段')
        for key, value in exp.items():
            if value is None or (isinstance(value,str) and not value.strip()):
                record(key,'未评','预期值为空')
            elif key in ('expected_lot_details','expected_lot_totals') and not value:
                record(key,'未评','分包标注不能为空')
            elif isinstance(value,list) and any(not isinstance(x,str) or not x.strip() for x in value):
                record(key,'未评','标注列表含空项或非文本值')
        if exp.get('number'):
            ok_v = facts.get('number') == exp['number']
            record('number', '通过' if ok_v else '失败', f"got={facts.get('number')} exp={exp['number']}")
        if exp.get('deadline_contains'):
            expected=exp['deadline_contains']
            actual=facts.get('deadline','')
            if re.fullmatch(r'\d{1,2}:\d{2}',expected):
                ok_v = actual.split(' ')[-1]==expected.zfill(5)
            else:
                ok_v = lot_value_matches('deadline',expected,actual)
            record('deadline', '通过' if ok_v else '失败', f"got={facts.get('deadline')} exp~={exp['deadline_contains']}")
        if exp.get('score_total') is not None:
            got_tot = sum(s['points'] for s in scores)
            record('score_total', '通过' if got_tot == exp['score_total'] else '失败', f'got={got_tot} exp={exp["score_total"]}')
        if exp.get('expected_score_rows') is not None:
            record('score_rows', '通过' if len(scores) == exp['expected_score_rows'] else '失败',
                   f'got={len(scores)} exp={exp["expected_score_rows"]}')
        if exp.get('expected_lot_totals'):
            got_lots = facts.get('lots', {})
            for lot_k, lot_v in exp['expected_lot_totals'].items():
                ok_v = got_lots.get(lot_k) == lot_v
                record(f'lot_total:{lot_k}', '通过' if ok_v else '失败', f'got={got_lots.get(lot_k)} exp={lot_v}')
        if exp.get('expected_lot_details'):
            got_ld = facts.get('lot_details', {})
            for lot_k, exp_info in exp['expected_lot_details'].items():
                actual_info = got_ld.get(lot_k) or {}
                if not isinstance(exp_info,dict) or not exp_info:
                    record(f'lot_detail:{lot_k}', '未评','没有可执行的分包预期')
                    continue
                for fk, fv in exp_info.items():
                    ok_v = lot_value_matches(fk,fv,actual_info.get(fk))
                    record(f'lot_detail:{lot_k}.{fk}', '通过' if ok_v else '失败', f'got={actual_info.get(fk)} exp={fv}')

        # Tail-marker coverage & truncation check
        if exp.get('must_include_tail_markers'):
            joined_parts = '\n'.join(p['text'] for p in parts)
            for marker in exp['must_include_tail_markers']:
                present = marker in joined_parts
                record(f'tail_marker:{marker}', '通过' if present else '失败',
                       '尾段标记已完整覆盖' if present else f'尾段标记缺失（notes={notes + trunc_notes}）')

        # Compliance recall (positives) & per-alert false-positive counts (labeled negatives)
        eff_findings = [f for f in findings if eng.effective_verdict(f) in ('确定违规', '待人工')]
        total_alerts += len(eff_findings)
        found_rules = {f['rule'] for f in eff_findings}
        for r in exp.get('must_find_rules', []):
            total_must_rules += 1
            if r in found_rules:
                hit_must_rules += 1
                record(f'rule_hit:{r}', '通过', '命中')
            else:
                record(f'rule_hit:{r}', '失败', f'漏检规则 {r}')
        for nr in set(exp.get('must_not_find_rules', [])):
            total_neg_rules += 1
            hits_for_nr = [f for f in eff_findings if f['rule'] == nr]
            if hits_for_nr:
                fp_neg_rules += 1
                fp_alerts += len(hits_for_nr)
                record(f'rule_neg:{nr}', '失败', f'负例误报 {nr}（共 {len(hits_for_nr)} 条告警）')
            else:
                record(f'rule_neg:{nr}', '通过', '未误报')

        # Mandatory clause recall
        mand_texts = [q['text'] for q in reqs if q.get('mandatory')]
        for sub in exp.get('must_find_mandatory_substrings', []):
            total_must_mand += 1
            if any(sub in t for t in mand_texts):
                hit_must_mand += 1
                record(f'mandatory:{sub}', '通过', '命中')
            else:
                record(f'mandatory:{sub}', '失败', f'漏检实质性/否决条款 {sub}')

        # Strict quote verification (exact ref + lot boundary)
        for f in findings:
            if f.get('evidence'):
                total_quotes += 1
                vref, _ = eng.verify_quote(parts, f['evidence'], f['match'], strict_ref=True, allowed_lot=f.get('lot'))
                if vref == f['evidence']:
                    verified_quotes += 1
                else:
                    record(f'quote:{f["id"]}', '失败', f'证据定位严格回查失败 ({f["evidence"]})')

        # Objective scoring: applicability + extraction failure vs explicit expected_objective_items=0
        archive_items = [m for m in matrix if m['category'] == '档案']
        obj_keys = ('max_objective_score', 'expected_objective_low', 'expected_objective_high',
                    'expected_counted_contracts', 'expected_excluded_reasons')
        wants_obj = any(k in exp for k in obj_keys)
        if 'expected_objective_items' in exp:
            exp_n = int(exp['expected_objective_items'])
            record('objective_items_count', '通过' if len(archive_items) == exp_n else '失败',
                   f'got={len(archive_items)} exp={exp_n}')
        if wants_obj:
            if not archive_items and exp.get('expected_objective_items') != 0:
                wrong_objective_scores += 1
                record('objective_extraction', '失败', '抽取失败：预期存在业绩/客观评分项，但未抽取到任何档案项（禁止空集合误通过）')
            else:
                obj_low = round(sum(m['low'] for m in archive_items), 2)
                obj_high = round(sum(m['high'] for m in archive_items), 2)
                if 'max_objective_score' in exp:
                    ok_v = obj_high <= exp['max_objective_score']
                    if not ok_v:
                        wrong_objective_scores += 1
                    record('max_objective_score', '通过' if ok_v else '失败', f'got_high={obj_high} max={exp["max_objective_score"]}')
                if 'expected_objective_low' in exp:
                    ok_v = obj_low == exp['expected_objective_low']
                    if not ok_v:
                        wrong_objective_scores += 1
                    record('expected_objective_low', '通过' if ok_v else '失败', f'got_low={obj_low} exp={exp["expected_objective_low"]}')
                if 'expected_objective_high' in exp:
                    ok_v = obj_high == exp['expected_objective_high']
                    if not ok_v:
                        wrong_objective_scores += 1
                    record('expected_objective_high', '通过' if ok_v else '失败', f'got_high={obj_high} exp={exp["expected_objective_high"]}')
                if 'expected_counted_contracts' in exp:
                    counted_titles = [c['title'] for m in archive_items for c in (m.get('counted_contracts') or [])]
                    ok_v = Counter(counted_titles) == Counter(exp['expected_counted_contracts'])
                    record('counted_contracts', '通过' if ok_v else '失败', f'got={counted_titles} exp={exp["expected_counted_contracts"]}')
                if 'expected_excluded_reasons' in exp:
                    excl_reasons = [c.get('reason', '') for m in archive_items for c in (m.get('excluded_contracts') or [])]
                    all_excl_txt = ' | '.join(excl_reasons)
                    for want_r in exp['expected_excluded_reasons']:
                        ok_v = want_r in all_excl_txt
                        record(f'excluded_reason:{want_r}', '通过' if ok_v else '失败', f'got={excl_reasons}')

        # Selfcheck applicability check: expected selfcheck WITHOUT bid_text -> 未评 (not silently skipped!)
        if exp.get('must_be_unmatched_in_selfcheck'):
            if not case.get('bid_text'):
                record('selfcheck_input', '未评', '预期含自查断言但缺少响应文件 bid_text')
            else:
                bparts, _ = eng.normalize('bid.txt', case['bid_text'].encode('utf-8'))
                eng.route(bparts)
                checks = eng.selfcheck({'requirements': reqs, 'scores': scores, 'parts': parts}, bparts)
                for kw in exp['must_be_unmatched_in_selfcheck']:
                    negation_checks += 1
                    matched = [c for c in checks if kw in c['text']]
                    if matched and all(c['status'] == '未响应' for c in matched):
                        negation_passed += 1
                        record(f'selfcheck_unmatched:{kw}', '通过', '准确判为未响应')
                    else:
                        record(f'selfcheck_unmatched:{kw}', '失败',
                               f'got={[(c["text"][:24], c.get("lot"), c["status"]) for c in matched]}')

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        if not assertions:
            record('annotations', '未评', '没有执行有效断言')
        case_unrated = any(a['status'] == '未评' for a in assertions)
        if not case_unrated:
            evaluated += 1
        case_failed = any(a['status'] == '失败' for a in assertions)
        case_status = '失败' if case_failed else '未评' if case_unrated else '通过'
        details.append({
            'id': case['id'], 'title': case['title'], 'ms': elapsed_ms,
            'status': case_status, 'passed': case_status == '通过',
            'assertions': assertions, 'issues': issues,
            'notes': notes, 'truncation_notes': trunc_notes,
        })

    pct = lambda a, b: f'{(a / b * 100):.1f}% ({a}/{b})' if b else '未评'
    return {
        'dataset_version': dataset_version,
        'package_sha256': pkg_hash,
        'cases': len(cases),
        'evaluated': evaluated,
        'unrated': len(cases) - evaluated,
        'unrated_cases': len(cases) - evaluated,
        'unrated_assertions': unrated_assertions_total,
        'coverage_rate': pct(evaluated, len(cases)),
        'passed': sum(d['passed'] for d in details),
        'failed_cases': [d['id'] for d in details if not d['passed']],
        'rule_recall': pct(hit_must_rules, total_must_rules),
        'false_positive_rate_negatives': pct(fp_neg_rules, total_neg_rules),
        'false_positive_share_of_alerts': pct(fp_alerts, total_alerts),
        'mandatory_recall': pct(hit_must_mand, total_must_mand),
        'quote_accuracy': pct(verified_quotes, total_quotes),
        'selfcheck_counterexample_accuracy': pct(negation_passed, negation_checks),
        'wrong_objective_scores': wrong_objective_scores,
        'unprocessed_notes': unprocessed_notes,
        'truncation_notes': all_truncation_notes,
        'details': details,
    }


if __name__ == '__main__':
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / 'examples' / 'eval_dataset.json'
    report = run_eval(target)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    ok = (
        report.get('evaluated', 0) > 0
        and report.get('unrated_cases', 0) == 0
        and report.get('unrated_assertions', 0) == 0
        and report.get('passed') == report.get('cases')
    )
    sys.exit(0 if ok else 1)
