"""Baseline vs Candidate Unified Comparison Runner for 标审工作台.

Runs identical numbered suites (Smoke 27 + Fixed Regression 29 + New R4 Regression 12 + Domain Eval)
against a frozen baseline package (e.g. 标审工作台-v4.1.zip) and a candidate package/directory
under isolated BID_DATA and identical mock endpoints, then emits a structured diff report:
  已修复 / 仍失败 / 新回归 / 未评 / 持续通过 (split by Fixed Suite vs New Suite).

Usage:
    .venv/bin/python compare_baseline.py \
        --baseline ../标审工作台-v4.1.zip \
        --candidate ../标审工作台-v4.2.zip \
        --out /tmp/compare_report.json
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def sha256_file(path: Path) -> str:
    if path.is_dir():
        h = hashlib.sha256()
        for p in sorted(path.rglob('*')):
            if p.is_file() and not any(x in p.parts for x in ('.runtime', '.venv', '__pycache__', '.env')):
                h.update(str(p.relative_to(path)).encode('utf-8'))
                h.update(p.read_bytes())
        return h.hexdigest()
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract_if_zip(src: Path, tmp_parent: Path) -> Path:
    if src.is_dir():
        return src
    dest = tmp_parent / src.stem
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(src, 'r') as zf:
        for info in zf.infolist():
            name = info.filename
            # Handle legacy zips without UTF-8 flag (0x800) gracefully when unpacking baseline
            if not (info.flag_bits & 0x800):
                try:
                    name = name.encode('cp437').decode('utf-8')
                except Exception:
                    pass
            target = dest / name
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(info.filename))
    # Unwrap single top-level folder (e.g. 标审工作台/)
    children = [p for p in dest.iterdir() if p.name != '__MACOSX']
    if len(children) == 1 and children[0].is_dir() and (children[0] / 'app.py').exists():
        return children[0]
    return dest


def run_smoke(target_dir: Path) -> dict:
    port = free_port()
    base = f'http://127.0.0.1:{port}'
    with tempfile.TemporaryDirectory(prefix='cmp-smoke-') as tmp:
        env = {**os.environ, 'BID_DATA': tmp, 'BASE': base, 'NO_PROXY': '*', 'no_proxy': '*'}
        proc = subprocess.Popen(
            [sys.executable, '-m', 'uvicorn', 'app:app', '--host', '127.0.0.1', '--port', str(port), '--no-access-log'],
            cwd=str(target_dir), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(50):
                try:
                    OPENER.open(base + '/', timeout=1).read()
                    break
                except Exception:
                    time.sleep(0.15)
            out = subprocess.run(
                [sys.executable, str(target_dir / 'smoke.py'), base],
                cwd=str(target_dir), env=env, capture_output=True, text=True, timeout=60,
            )
            lines = [l for l in out.stdout.splitlines() if l.strip()]
            passed = out.returncode == 0
            return {'id': 'SMOKE-27', 'suite': 'fixed', 'label': '基础回归 smoke.py (27项)',
                    'passed': passed, 'detail': (lines[-1] if lines else out.stderr[-200:])}
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def run_regression(target_dir: Path, tmp_dir: Path, tag: str) -> list[dict]:
    out_json = tmp_dir / f'reg_{tag}.json'
    env = {**os.environ, 'NO_PROXY': '*', 'no_proxy': '*'}
    subprocess.run(
        [sys.executable, str(ROOT / 'test_regression.py'),
         '--target-dir', str(target_dir), '--continue-on-error', '--json', str(out_json)],
        cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=180,
    )
    if not out_json.exists():
        return [{'id': 'REG-ERR', 'suite': 'fixed', 'label': 'test_regression.py 未产出结果', 'passed': False, 'detail': 'runner failed'}]
    return json.loads(out_json.read_text(encoding='utf-8'))['results']


def run_eval_cases(target_dir: Path, dataset_path: Path) -> list[dict]:
    env = {**os.environ, 'NO_PROXY': '*', 'no_proxy': '*'}
    proc = subprocess.run(
        [sys.executable, str(target_dir / 'eval_harness.py'), str(dataset_path)],
        cwd=str(target_dir), env=env, capture_output=True, text=True, timeout=60,
    )
    fixed_eval_ids = {'eval-qinghe-01', 'eval-neg-compliance-02', 'eval-multilot-docx-03'}
    try:
        rep = json.loads(proc.stdout)
    except Exception:
        return [{'id': 'EVAL-ERR', 'suite': 'fixed', 'label': 'eval_harness.py 执行失败', 'passed': False, 'detail': proc.stderr[-200:]}]
    def failure(reason):
        return [dict(id='EVAL-ERR', suite='fixed', label='领域评测结果不完整',
                     passed=False, detail=reason)]
    details = rep.get('details') or []
    if rep.get('error') or not details:
        return failure(rep.get('error') or '未返回样本结果')
    wanted = [c.get('id') for c in json.loads(dataset_path.read_text(encoding='utf-8')).get('cases', [])]
    got = [d.get('id') for d in details]
    if not all(wanted) or len(set(wanted)) != len(wanted) or sorted(wanted) != sorted(got):
        return failure('评测样本编号缺失、重复或不一致')
    out = []
    for d in details:
        cid = d['id']
        suite = 'fixed' if cid in fixed_eval_ids else 'new'
        status = d.get('status', '通过' if d.get('passed') else '失败')
        out.append({
            'id': 'EV-' + cid,
            'suite': suite,
            'label': f'领域评测 {cid}: {d.get("title", "")}',
            'passed': bool(d.get('passed')),
            'unrated': status == '未评',
            'detail': '; '.join(d.get('issues', [])) or '全部断言通过',
        })
    if all(item['passed'] for item in out) and (
        proc.returncode != 0 or rep.get('unrated_cases') or rep.get('unrated_assertions')
        or rep.get('evaluated') != len(details) or rep.get('passed') != len(details)
    ):
        return failure('评测进程失败或汇总与逐项结果不一致')
    return out


def baseline_unrated(item):
    return not item or item.get('unrated') or str(item.get('detail', '')).startswith('EXCEPTION:')


def classify(base_item: dict | None, cand_item: dict | None) -> str:
    if cand_item and cand_item.get('unrated'):
        return '未评'
    b_ok = bool(base_item and base_item.get('passed'))
    c_ok = bool(cand_item and cand_item.get('passed'))
    if c_ok and baseline_unrated(base_item):
        return '基线未评'
    if not b_ok and c_ok:
        return '已修复'
    if not b_ok and not c_ok:
        return '仍失败'
    if b_ok and not c_ok:
        return '新回归'
    return '持续通过'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline', default=str(ROOT.parent / '标审工作台-v4.1.zip'))
    parser.add_argument('--candidate', default=str(ROOT))
    parser.add_argument('--dataset', default=str(ROOT / 'examples' / 'eval_dataset.json'))
    parser.add_argument('--out', default='')
    args = parser.parse_args()

    base_path = Path(args.baseline).resolve()
    cand_path = Path(args.candidate).resolve()
    ds_path = Path(args.dataset).resolve()
    cases = json.loads(ds_path.read_text(encoding='utf-8')).get('cases')
    if not isinstance(cases, list) or not cases:
        parser.error('领域评测集为空，不能通过版本验收')

    with tempfile.TemporaryDirectory(prefix='bid-compare-') as tmp_s:
        tmp = Path(tmp_s)
        base_dir = extract_if_zip(base_path, tmp / 'base')
        cand_dir = extract_if_zip(cand_path, tmp / 'cand')

        print(f'Running baseline:  {base_path.name} ({sha256_file(base_path)[:16]}...)')
        base_items = [run_smoke(base_dir)] + run_regression(base_dir, tmp, 'base') + run_eval_cases(base_dir, ds_path)

        print(f'Running candidate: {cand_path.name} ({sha256_file(cand_path)[:16]}...)')
        cand_items = [run_smoke(cand_dir)] + run_regression(cand_dir, tmp, 'cand') + run_eval_cases(cand_dir, ds_path)

        base_map = {x['id']: x for x in base_items}
        cand_map = {x['id']: x for x in cand_items}
        all_ids = list(dict.fromkeys([x['id'] for x in cand_items] + [x['id'] for x in base_items]))

        rows = []
        summary = {
            'fixed': {'已修复': 0, '仍失败': 0, '新回归': 0, '未评': 0, '基线未评': 0, '持续通过': 0},
            'new': {'已修复': 0, '仍失败': 0, '新回归': 0, '未评': 0, '基线未评': 0, '持续通过': 0},
        }
        for cid in all_ids:
            bi = base_map.get(cid)
            ci = cand_map.get(cid)
            suite = (ci or bi)['suite']
            cat = classify(bi, ci)
            summary[suite][cat] += 1
            rows.append({
                'id': cid,
                'suite': suite,
                'label': (ci or bi)['label'],
                'baseline': 'PASS' if (bi and bi.get('passed')) else ('UNRATED' if baseline_unrated(bi) else 'FAIL'),
                'candidate': 'PASS' if (ci and ci.get('passed')) else ('UNRATED' if (ci and ci.get('unrated')) else 'FAIL'),
                'status': cat,
                'baseline_detail': (bi or {}).get('detail', ''),
                'candidate_detail': (ci or {}).get('detail', ''),
            })

        report = {
            'baseline': {'path': str(base_path), 'sha256': sha256_file(base_path)},
            'candidate': {'path': str(cand_path), 'sha256': sha256_file(cand_path)},
            'dataset': str(ds_path),
            'summary': summary,
            'rows': rows,
        }
        if args.out:
            Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

        print('\n=== BASELINE vs CANDIDATE SUMMARY ===')
        for sk, label in (('fixed', '固定集 (Fixed)'), ('new', '新增集 (New)')):
            s = summary[sk]
            print(f'{label}: 持续通过={s["持续通过"]} | 已修复={s["已修复"]} | 仍失败={s["仍失败"]} | 新回归={s["新回归"]} | 未评={s["未评"]} | 基线未评={s["基线未评"]}')
        print('\n--- Changed or Failing Items ---')
        for r in rows:
            if r['status'] != '持续通过':
                print(f'[{r["status"]}] {r["id"]} ({r["suite"]}) {r["label"]}: {r["baseline"]} -> {r["candidate"]}')
                if r['status'] in ('仍失败', '新回归', '未评'):
                    print(f'    cand_detail: {r["candidate_detail"]}')

        has_bad = any(summary[k][bad] > 0 for k in ('fixed', 'new') for bad in ('仍失败', '新回归', '未评'))
        sys.exit(0 if not has_bad else 1)


if __name__ == '__main__':
    main()
