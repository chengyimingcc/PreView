"""Self-contained adversarial regression & Mock external services suite (Rounds 1-4).

Covers:
- Fixed Suite (R1-R3 carryover): A1-A6, DOCX tables/continuation, multi-lot basics, local negation,
  misreport sync, unverified Q&A tag, workflow DAG, approval dependency binding, long-doc chunking,
  true SSE streaming, PDF limits, CSV quoting, fault injection.
- New Suite (Round 4):
  * External Service Protocols: 3-stage test_model (7 cases), unified search (6 modes x 2 entrypoints +
    no-cache-on-failure & immediate retry), Feishu batch-2 fail / committed-disconnect reconciliation /
    unknown-state 待确认.
  * Domain Evaluation: missing bid_text -> 未评, extraction failure vs explicit expected_objective_items=0,
    tail marker check, per-alert FP share.
  * Citation Verification: 7 truth-table rows + 4 distractors + streaming state:generating -> verify.
  * Section 4 Fixed Adversarial Groups (G1-G7):
    - G1: 6 date permutations + 2 money permutations + signup-only deadline 待核
    - G2: multi-lot swapped order + no score table + predecessor.due <= successor.start + lot-scoped metrics
    - G3: 1 contract + project no / device model / duplicate scan / 2nd valid contract (10/10/10/20 + basis)
    - G4: exact date (day-1/day/day+1) & Decimal amount (<, ==, >) for 超过 vs 不低于 in assess & selfcheck
    - G5: forced model 已响应 on untagged / lot-1-only / explicit shared-lot evidence
    - G6: continuation tables starting with 商务业绩 / 项目业绩 / 项目团队 + >10001-char single paragraph
    - G7: pure negation / 但 / 且 local negation + misreport sync across summary/list/export

Usage:
    .venv/bin/python test_regression.py [--target-dir DIR] [--json OUT.json] [--continue-on-error]
"""
from __future__ import annotations
import argparse
import http.server
import io
import itertools
import json
import os
from pathlib import Path
import re
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid

from docx import Document
import pymupdf as fitz

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def make_client(base_url: str):
    def call(path, body=None, actor='root', method=None, raw=False):
        headers = {'X-Bid-Actor': actor}
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
            headers['Content-Type'] = 'application/json'
        elif isinstance(body, tuple):
            body, headers['Content-Type'] = body
        req = urllib.request.Request(base_url + '/api' + path, body, headers, method=method)
        try:
            with OPENER.open(req, timeout=30) as r:
                data = r.read()
                if not raw and r.headers.get_content_type() == 'application/json':
                    return r.status, json.loads(data)
                return r.status, data
        except urllib.error.HTTPError as e:
            d = e.read()
            try:
                d = json.loads(d)
            except Exception:
                pass
            return e.code, d

    def wait_job(key):
        for _ in range(180):
            _, j = call('/jobs/' + key)
            if j['status'] in ('已完成', '失败', '已中断'):
                return j
            time.sleep(0.12)
        raise RuntimeError('job timeout')

    return call, wait_job


def form(fields, files):
    b = 'R' + uuid.uuid4().hex
    out = []
    for k, v in fields.items():
        out.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for field, name, data in files:
        out.append(f'--{b}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode() + data + b'\r\n')
    out.append(f'--{b}--\r\n'.encode())
    return b''.join(out), 'multipart/form-data; boundary=' + b


class MockServices:
    def __init__(self):
        self.mode = 'normal'
        self.ping_mode = 'full_pass'  # ok_only | missing_id | bad_json | wrong_tool | mismatch_roundtrip_id | timeout | full_pass
        self.search_mode = 'valid_1'  # valid_1 | empty_list | missing_results | bad_type | invalid_url | timeout
        self.feishu_mode = 'retry_batch1'  # retry_batch1 | fail_forever | fail_batch2 | disconnect_after_write | disconnect_unknown
        self.feishu_block_calls = 0
        self.feishu_written_blocks: list[dict] = []
        self.feishu_doc_seq = 0
        self.model_requests = []
        self.seen_tail_marker = False
        self.seen_selfcheck_criteria = False
        self.force_selfcheck_all_yes = False
        self.port = free_port()
        parent = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send_json(self, obj, code=200):
                raw = json.dumps(obj, ensure_ascii=False).encode()
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                if self.path.startswith('/search'):
                    sm = parent.search_mode
                    if sm == 'valid_1':
                        return self._send_json({'results': [{'title': '历史中标公告', 'url': 'https://example.com/1', 'date': '2026-10-01', 'summary': '成交价80万元'}]})
                    if sm == 'empty_list':
                        return self._send_json({'results': []})
                    if sm == 'missing_results':
                        return self._send_json({'items': []})
                    if sm == 'bad_type':
                        return self._send_json({'results': 'not-a-list'})
                    if sm == 'invalid_url':
                        return self._send_json({'results': [{'title': '非法链接', 'url': 'javascript:alert(1)', 'date': '2026-10-01'}]})
                    if sm == 'timeout':
                        time.sleep(1.2)
                        return self._send_json({'results': []})
                if '/blocks/' in self.path and '/children' in self.path:
                    if parent.feishu_mode == 'disconnect_unknown':
                        self.connection.close()
                        return
                    return self._send_json({'code': 0, 'data': {'items': list(parent.feishu_written_blocks)}})
                self._send_json({'error': 'not found'}, 404)

            def do_POST(self):
                n = int(self.headers.get('Content-Length', 0))
                req = json.loads(self.rfile.read(n).decode('utf-8')) if n else {}
                if self.path.endswith('/tenant_access_token/internal'):
                    return self._send_json({'code': 0, 'tenant_access_token': 'tok-mock'})
                if self.path.endswith('/docx/v1/documents'):
                    parent.feishu_doc_seq += 1
                    parent.feishu_block_calls = 0
                    parent.feishu_written_blocks = []
                    return self._send_json({'code': 0, 'data': {'document': {'document_id': f'doc_mock_{parent.feishu_doc_seq}'}}})
                if '/children' in self.path:
                    parent.feishu_block_calls += 1
                    children = req.get('children') or []
                    fm = parent.feishu_mode
                    if fm == 'fail_forever':
                        return self._send_json({'code': 999})
                    if fm == 'retry_batch1':
                        if parent.feishu_block_calls == 1:
                            return self._send_json({'code': 500})
                        parent.feishu_written_blocks.extend(children)
                        return self._send_json({'code': 0})
                    if fm == 'fail_batch2':
                        if parent.feishu_block_calls == 1:
                            parent.feishu_written_blocks.extend(children)
                            return self._send_json({'code': 0})
                        return self._send_json({'code': 502})
                    if fm == 'disconnect_after_write':
                        # Server COMMITS batch 1, then drops TCP connection before sending HTTP response!
                        parent.feishu_written_blocks.extend(children)
                        if parent.feishu_block_calls == 1:
                            self.connection.close()
                            return
                        return self._send_json({'code': 0})
                    if fm == 'disconnect_unknown':
                        # Server drops connection and GET reconciliation also fails
                        self.connection.close()
                        return
                    parent.feishu_written_blocks.extend(children)
                    return self._send_json({'code': 0})

                parent.model_requests.append(req)
                if parent.mode == 'bad_json':
                    return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': 'NOT JSON AT ALL'}}]})
                if parent.mode == 'http_500':
                    return self._send_json({'error': 'upstream crash'}, 500)

                msgs = req.get('messages', [])
                sys_txt = msgs[0].get('content', '') if msgs else ''
                last = msgs[-1]
                last_txt = str(last.get('content', ''))

                # 1. Basic & 3-stage Ping tool protocol probe
                if last_txt == '请只回复 OK':
                    return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': 'OK'}}]})
                if any('ping 工具' in str(m.get('content', '')) for m in msgs):
                    pm = parent.ping_mode
                    if pm == 'timeout':
                        time.sleep(1.2)
                        return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': 'OK'}}]})
                    if last.get('role') == 'tool':
                        tool_res = json.loads(last_txt)
                        nonce = tool_res.get('pong') or tool_res.get('nonce', '')
                        if pm == 'mismatch_roundtrip_id':
                            return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': f'OK {nonce}', 'echo_tool_call_id': 'wrong_id_999'}}]})
                        return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': f'已完成往返 {nonce}'}}]})
                    m_nonce = re.search(r'(PING-[A-F0-9]+)', last_txt)
                    nonce = m_nonce.group(1) if m_nonce else 'PING-NONE'
                    if pm == 'ok_only':
                        return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': 'OK'}}]})
                    if pm == 'missing_id':
                        return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': None, 'tool_calls': [
                            {'type': 'function', 'function': {'name': 'ping', 'arguments': json.dumps({'nonce': nonce})}}
                        ]}}]})
                    if pm == 'bad_json':
                        return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': None, 'tool_calls': [
                            {'id': 'call_ping', 'type': 'function', 'function': {'name': 'ping', 'arguments': '{not-json'}}
                        ]}}]})
                    if pm == 'wrong_tool':
                        return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': None, 'tool_calls': [
                            {'id': 'call_ping', 'type': 'function', 'function': {'name': 'pong', 'arguments': json.dumps({'nonce': nonce})}}
                        ]}}]})
                    return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': None, 'tool_calls': [
                        {'id': 'call_ping_1', 'type': 'function', 'function': {'name': 'ping', 'arguments': json.dumps({'nonce': nonce})}}
                    ]}}]})

                # 2. Selfcheck adversarial (A1 & G5 forced 已响应)
                if '检查响应证据是否真正满足招标要求' in sys_txt:
                    payload = json.loads(last_txt)
                    if any(item.get('criteria') for item in payload):
                        parent.seen_selfcheck_criteria = True
                    if parent.force_selfcheck_all_yes:
                        verdicts = [{'id': item['id'], 'status': '已响应', 'fix': '强制判已响应'} for item in payload]
                        return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': json.dumps(verdicts, ensure_ascii=False)}}]})
                    if any('类似业绩' in item.get('req', '') for item in payload):
                        perf = next(item for item in payload if '类似业绩' in item.get('req', ''))
                        return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': json.dumps([
                            {'id': perf['id'], 'status': '已响应', 'fix': '已提供XY-001'}
                        ], ensure_ascii=False)}}]})
                    s_id = payload[0]['id']
                    verdicts = [
                        {'id': 'R1', 'status': '已响应', 'fix': '越权尝试'},
                        {'id': 'UNKNOWN-99', 'status': '已响应'},
                        {'id': s_id, 'status': '未响应', 'fix': '核查不满足'},
                        {'id': s_id, 'status': '已响应', 'fix': '重复项应被忽略'},
                    ]
                    return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': json.dumps(verdicts, ensure_ascii=False)}}]})

                # 3. A5 compliance adversarial + Long-doc tail marker check
                if '隐性限制性条款' in sys_txt:
                    parsed_in = json.loads(last_txt)
                    if any('TAIL-MARKER-39' in str(x.get('text', '')) for x in parsed_in):
                        parent.seen_tail_marker = True
                        tail_p = next(x for x in parsed_in if 'TAIL-MARKER-39' in str(x.get('text', '')))
                        return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': json.dumps([
                            {'id': tail_p['id'], 'quote': 'TAIL-MARKER-39', 'title': '末段长文检出', 'reason': '验证长文分批送达'}
                        ], ensure_ascii=False)}}]})
                    out = [
                        {'id': 'E1', 'title': '缺引文反例', 'reason': '模型没给quote'},
                        {'quote': '本行政区域内依法登记设立', 'title': '缺ID反例', 'reason': '模型没给id，严格模式必须拒绝'},
                        {'id': 'E1', 'quote': '本行政区域内依法登记设立', 'title': '跨段伪造ID', 'reason': 'E1不含该句'},
                        {'id': 'E2', 'quote': '本行政区域内依法登记设立', 'title': '隐性地域保护', 'reason': '限定本地登记'},
                    ]
                    return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': json.dumps(out, ensure_ascii=False)}}]})

                # 4. A5 numeric/date fact mismatch test
                if '注册资本测试' in last_txt:
                    return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': '注册资本 9000 万元 [E1]。'}}]})

                # 5. True SSE Streaming test with deliberate delay
                if req.get('stream'):
                    if last.get('role') == 'user' and '流式时序测试' in last_txt:
                        self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.end_headers()
                        tc_chunk = {'choices': [{'delta': {'tool_calls': [{'index': 0, 'id': 'call_att', 'type': 'function', 'function': {'name': 'read_attachment', 'arguments': '{"query":"关键"}'}}]}}]}
                        self.wfile.write(f'data: {json.dumps(tc_chunk)}\n\ndata: [DONE]\n\n'.encode())
                        self.wfile.flush()
                        return
                    if last.get('role') == 'tool':
                        self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.end_headers()
                        parts = ['第一段实时输出，', '引用虚构资产《假证》[fake9999]，', '收尾结束。']
                        for idx, piece in enumerate(parts):
                            if idx > 0:
                                time.sleep(0.35)
                            chunk = {'choices': [{'delta': {'content': piece}}]}
                            self.wfile.write(f'data: {json.dumps(chunk, ensure_ascii=False)}\n\n'.encode())
                            self.wfile.flush()
                        self.wfile.write(b'data: [DONE]\n\n')
                        self.wfile.flush()
                        return

                if 'PROMPT-V1-MARKER' in sys_txt:
                    return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': 'USED-V1'}}]})
                if 'PROMPT-V2-MARKER' in sys_txt:
                    return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': 'USED-V2'}}]})
                return self._send_json({'choices': [{'message': {'role': 'assistant', 'content': '模型回答完成'}}]})

        class ThreadingTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
            allow_reuse_address = True

        self.httpd = ThreadingTCPServer(('127.0.0.1', self.port), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()


def run_suite(target_dir: Path, continue_on_error: bool = False):
    sys.path.insert(0, str(target_dir))
    for mod in ('engine', 'eval_harness', 'services'):
        sys.modules.pop(mod, None)
    import engine as eng
    import eval_harness

    ex_dir = target_dir / 'examples'
    req_file = next(ex_dir.glob('*QH731*'))

    results: list[dict] = []

    def check(cid: str, suite: str, label: str, fn):
        try:
            ok, detail = fn()
            ok = bool(ok)
        except Exception as exc:
            ok, detail = False, f'EXCEPTION: {type(exc).__name__}: {exc}'
        rec = {'id': cid, 'suite': suite, 'label': label, 'passed': ok, 'detail': str(detail)[:240]}
        results.append(rec)
        tag = 'PASS' if ok else 'FAIL'
        print(f'[{tag}] {cid} ({suite}) {label}' + (f' :: {rec["detail"][:120]}' if rec['detail'] else ''))
        if not ok and not continue_on_error:
            raise AssertionError(f'FAIL: {cid} {label} :: {rec["detail"]}')

    mock = MockServices()
    port = free_port()
    base = f'http://127.0.0.1:{port}'
    with tempfile.TemporaryDirectory(prefix='bid-reg-') as tmp:
        env = {**os.environ, 'BID_DATA': tmp, 'NO_PROXY': '*', 'no_proxy': '*'}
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
            call, wait_job = make_client(base)

            # =========================================================================
            # FIXED SUITE (Rounds 1-3 Carryover)
            # =========================================================================
            road_thresh = '项目名称：道路养护服务\n第三章 评标标准\n总分100分。类似业绩30分，要求2024年以后签订、单份金额不低于100万元，每份同类合同得10分，最高30分；养护方案40分；报价30分。'
            pts_r2 = eng.normalize('r.txt', road_thresh.encode())[0]; eng.route(pts_r2); f_r2, rq_r2, sc_r2 = eng.extract(pts_r2)

            def _r2_a2a():
                bad3 = [{'title': f'旧小合同{i}', 'category': '业绩证明', 'nature': '已签合同', 'status': '已入库', 'verified': True,
                         'text': f'合同编号：OLD-0{i} 道路养护服务，于2015年签订，金额5万元'} for i in range(1, 4)]
                _, m1 = eng.assess(rq_r2, sc_r2, bad3, f_r2)
                return m1[0]['low'] == 0 and m1[0]['high'] == 0, m1[0]
            check('F01', 'fixed', 'R2-A2a: 2015年/5万元3份合同估分为 0-0', _r2_a2a)

            def _r2_a2b():
                yr_bad = [{'title': '仅年份不符', 'category': '业绩证明', 'nature': '已签合同', 'status': '已入库', 'verified': True,
                           'text': '合同编号：YR-1 道路养护服务，2015年签订，合同金额200万元'}]
                _, m2 = eng.assess(rq_r2, sc_r2, yr_bad, f_r2)
                return m2[0]['low'] == 0 and m2[0]['high'] == 0, m2[0]
            check('F02', 'fixed', 'R2-A2b: 仅年份不符估分为 0-0', _r2_a2b)

            def _r2_a2c():
                amt_bad = [{'title': '仅金额不符', 'category': '业绩证明', 'nature': '已签合同', 'status': '已入库', 'verified': True,
                            'text': '合同编号：AMT-1 道路养护服务，2025年签订，合同金额50万元'}]
                _, m3 = eng.assess(rq_r2, sc_r2, amt_bad, f_r2)
                return m3[0]['low'] == 0 and m3[0]['high'] == 0, m3[0]
            check('F03', 'fixed', 'R2-A2c: 仅金额不符估分为 0-0', _r2_a2c)

            def _r2_a2d():
                miss_f = [{'title': '缺金额字段', 'category': '业绩证明', 'nature': '已签合同', 'status': '已入库', 'verified': True,
                           'text': '合同编号：MISS-1 道路养护服务，2025年签订'}]
                _, m4 = eng.assess(rq_r2, sc_r2, miss_f, f_r2)
                return m4[0]['low'] == 0 and '待核' in m4[0]['reason'], m4[0]
            check('F04', 'fixed', 'R2-A2d: 字段缺失标待核且确定分 low=0', _r2_a2d)

            def _r2_a2e():
                good1 = [{'title': '合格合同1', 'category': '业绩证明', 'nature': '已签合同', 'status': '已入库', 'verified': True,
                          'text': '合同编号：OK-1 道路养护服务，2025年签订，合同金额150万元'}]
                _, m5 = eng.assess(rq_r2, sc_r2, good1, f_r2)
                return m5[0]['low'] == 10 and m5[0]['high'] == 10, m5[0]
            check('F05', 'fixed', 'R2-A2e: 年份金额双合格给 10-10', _r2_a2e)

            def _r2_cont():
                doc_cont = Document()
                doc_cont.add_paragraph('第三章 评标标准')
                ta = doc_cont.add_table(rows=2, cols=2)
                ta.cell(0, 0).text, ta.cell(0, 1).text = '评分项', '分值（分）'
                ta.cell(1, 0).text, ta.cell(1, 1).text = '技术方案', '60'
                tb = doc_cont.add_table(rows=2, cols=2)
                tb.cell(0, 0).text, tb.cell(0, 1).text = '商务业绩', '20'
                tb.cell(1, 0).text, tb.cell(1, 1).text = '报价', '20'
                cbuf = io.BytesIO(); doc_cont.save(cbuf)
                cparts, _ = eng.normalize('cont.docx', cbuf.getvalue()); eng.route(cparts); _, _, cscores = eng.extract(cparts)
                return [(s['text'], s['points']) for s in cscores] == [('技术方案', 60.0), ('商务业绩', 20.0), ('报价', 20.0)], cscores
            check('F06', 'fixed', 'R2-DOCX续表: 续表首行继承表头补分，合计 60+20+20=100', _r2_cont)

            ml_txt = '\n'.join([
                '项目名称：双包预算排期测试',
                '第一包 城区主干道',
                '预算金额：100万元。投标截止时间：2027年3月10日10:00。',
                '第三章 评标标准', '技术方案60分；报价40分。',
                '第二包 郊区支路',
                '预算金额：300万元。投标截止时间：2027年3月20日10:00。',
                '第三章 评标标准', '技术方案70分；报价30分。',
            ])
            _, ml_job = call('/jobs', form({'type': 'strategy', 'title': 'R2-分包排期', 'intel': 'false'}, [('files', 'ml.txt', ml_txt.encode())]))
            ml_job = wait_job(ml_job['id'])

            def _r2_ml():
                ld = ml_job['result']['facts'].get('lot_details', {})
                t_lot1 = [t for t in ml_job['result']['tasks'] if t.get('lot') == '第一包']
                t_lot2 = [t for t in ml_job['result']['tasks'] if t.get('lot') == '第二包']
                ok = (ld.get('第一包', {}).get('budget') == '100万元' and ld.get('第二包', {}).get('budget') == '300万元'
                      and ld.get('第一包', {}).get('deadline', '').startswith('2027-03-10')
                      and ld.get('第二包', {}).get('deadline', '').startswith('2027-03-20')
                      and ml_job['result']['strategy']['total'] == 100.0
                      and t_lot1 and t_lot2 and t_lot1[-1]['due'] != t_lot2[-1]['due'])
                return ok, (ld, ml_job['result']['strategy']['total'])
            check('F07', 'fixed', 'R2-分包事实与排期: 逐包保存预算/截止/100分并分别倒排', _r2_ml)

            def _r2_amb():
                _, amb_sc = call('/jobs', form({'type': 'selfcheck', 'source': ml_job['id'], 'title': 'R2-无包号歧义'}, [('files', 'amb.txt', '技术方案：标准巡检流程与复核。'.encode())]))
                amb_sc = wait_job(amb_sc['id'])
                tech_checks = [c for c in amb_sc['result']['checks'] if c['text'] == '技术方案']
                return len(tech_checks) == 2 and all(c['status'] == '待确认' and '歧义' in c['fix'] for c in tech_checks), tech_checks
            check('F08', 'fixed', 'R2-分包自查歧义: 未标包号方案对两包均标 待确认', _r2_amb)

            call('/records/rules', {'id': 'REGION-001', 'title': '地域歧视与地方保护', 'layer': 'L1', 'zones': 'ABCE',
                                    'pattern': '(?:本市|本区|本省|当地|本地).{0,6}(?:注册|企业|业绩|户籍)', 'severity': '高',
                                    'enabled': True, 'basis': '《政府采购法实施条例》第二十条'})
            r2_comp_txt = '\n'.join([
                '第二章 资格条件',
                '投标人必须在本市注册，但不要求提供样品。',
                '无需提供样品，但投标人必须在本市注册。',
                '本项目不接受联合体。',
            ])
            _, c_loc = call('/jobs', form({'type': 'compliance', 'title': 'R2-局部否定', 'rule_set': '政府采购'}, [('files', 'loc.txt', r2_comp_txt.encode())]))
            c_loc = wait_job(c_loc['id'])

            def _r2_a4a():
                reg_hits = [f for f in c_loc['result']['findings'] if f['rule'] == 'REGION-001']
                ent_hits = [f for f in c_loc['result']['findings'] if f['rule'] == 'ENTITY-001']
                return (len(reg_hits) == 2 and all(f['verdict'] == '确定违规' for f in reg_hits) and ent_hits and ent_hits[0]['verdict'] == '待人工'), [(f['rule'], f['verdict']) for f in c_loc['result']['findings']]
            check('F09', 'fixed', 'R2-A4a: 跨分句“不要求提供样品”不掩盖本市注册且占位依据转待人工', _r2_a4a)

            def _r2_a4b():
                for f in [x for x in c_loc['result']['findings'] if x['rule'] == 'REGION-001']:
                    call(f'/jobs/{c_loc["id"]}/action/review', {'id': f['id'], 'review': '误报', 'note': '经核实误报'})
                _, ch_br = call('/chat', {'source': c_loc['id'], 'text': '总结这个项目'})
                brief_txt = ch_br['messages'][-1]['text']
                return '确定违规 0 条' in brief_txt and '地域歧视与地方保护(确定违规)' not in brief_txt, brief_txt
            check('F10', 'fixed', 'R2-A4b: 标为误报后对话项目摘要同步显示 0 条违规', _r2_a4b)

            def _r2_unv():
                a_unv = call('/upload/assets', form({'category': '资质证书', 'profile': 'default'}, [('files', 'unv.txt', '特级未核验示例资质证书'.encode())]))[1][0]
                call('/records/assets', {'id': a_unv['id'], 'status': '已入库', 'verified': False, 'nature': '证明原件'})
                _, ch_unv = call('/chat', {'text': '特级未核验示例资质证书'})
                t = ch_unv['messages'][-1]['text']
                return '未核验' in t and '不可直接作资质证明' in t, t
            check('F11', 'fixed', 'R2-资料问答: 通用问答返回未核验证书时显式标明参考/未核验', _r2_unv)

            def _r2_fwd():
                s_fwd, d_fwd = call('/records/skills', {'title': '前向依赖', 'steps': [
                    {'id': 's2', 'type': 'condition', 'title': '条件', 'expr': 'non_empty', 'input': '{{steps.s1.text}}'},
                    {'id': 's1', 'type': 'tool', 'title': '查分析', 'tool': 'jobs'},
                ]})
                return s_fwd == 400 and '前向' in str(d_fwd), d_fwd
            check('F12', 'fixed', 'R2-工作流: s2 前向引用未执行的 s1 保存被拒(400)', _r2_fwd)

            def _r2_dep():
                _, p_dep = call('/records/prompts', {'title': '送审绑定模板', 'text': 'PROMPT-V1-MARKER'})
                _, sk_dep = call('/records/skills', {'title': 'R2-审批依赖', 'action': 'question', 'prompt': p_dep['id']})
                _, ap_dep = call(f'/skills/{sk_dep["id"]}/publish', {})
                call('/records/prompts', {'id': p_dep['id'], 'title': '送审绑定模板', 'text': 'PROMPT-V2-MARKER'})
                s_ap_bad, d_ap_bad = call(f'/approvals/{ap_dep["id"]}', {'approve': True})
                return s_ap_bad == 400 and '重新提交审批' in str(d_ap_bad), d_ap_bad
            check('F13', 'fixed', 'R2-审批绑定: 送审后修改Prompt，原审批被拦截要求重审', _r2_dep)

            # Configure Mock Services
            call('/integrations', {
                'BID_MODEL_URL': f'http://127.0.0.1:{mock.port}/v1', 'BID_MODEL_KEY': 'sk-test-9999', 'BID_MODEL_NAME': 'mock-1',
                'BID_SEARCH_URL': f'http://127.0.0.1:{mock.port}/search', 'BID_SEARCH_KEY': 'sk-s',
                'BID_FEISHU_APP': 'app1', 'BID_FEISHU_SECRET': 'sec1', 'BID_FEISHU_BASE': f'http://127.0.0.1:{mock.port}',
            })

            def _r2_tm_ign():
                mock.ping_mode = 'ok_only'
                _, tm = call('/integrations/test/model', {})
                return tm.get('basic_ok') is True and tm.get('tools_protocol') is False, tm
            check('F14', 'fixed', 'R2-模型连接a: 忽略tools返回普通OK时 tools_protocol=False', _r2_tm_ign)

            def _r2_tm_ok():
                mock.ping_mode = 'full_pass'
                _, tm = call('/integrations/test/model', {})
                return tm.get('basic_ok') is True and tm.get('tools_protocol') is True, tm
            check('F15', 'fixed', 'R2-模型连接b: 实际调用ping工具完成往返时 tools_protocol=True', _r2_tm_ok)

            sc_tier_src = '项目名称：分档自查项目\n第三章 评标标准\n总分100分。类似业绩30分，每出具一份同类合同得10分，最高30分；方案40分；价格30分。'
            _, tbase = call('/jobs', form({'type': 'strategy', 'title': 'R2-A1分档基线', 'intel': 'false'}, [('files', 'tb.txt', sc_tier_src.encode())]))
            tbase = wait_job(tbase['id'])

            def _r2_a1():
                _, tsc = call('/jobs', form({'type': 'selfcheck', 'source': tbase['id'], 'title': 'R2-A1单合同自查'}, [('files', 'tb_bid.txt', '已签合同：合同编号XY-001 同类项目业绩。'.encode())]))
                tsc = wait_job(tsc['id'])
                perf_c = next(c for c in tsc['result']['checks'] if c['text'] == '类似业绩')
                return perf_c['estimate'] == 10.0 and mock.seen_selfcheck_criteria, (perf_c['status'], perf_c['estimate'], mock.seen_selfcheck_criteria)
            check('F16', 'fixed', 'R2-A1: 1份合同XY-001即使判已响应最高只得 10 分且模型收到细则', _r2_a1)

            def _r2_a5a():
                para = '第二章 资格条件\n投标人应当在本行政区域内依法登记设立。\n第三章 评标标准\n总分100分。方案50分；价格50分。'
                _, a5_c = call('/jobs', form({'type': 'compliance', 'title': 'R2-A5严格门控'}, [('files', 'a5.txt', para.encode())]))
                a5_c = wait_job(a5_c['id'])
                titles_a5 = [f['title'] for f in a5_c['result']['findings']]
                return '隐性地域保护' in titles_a5 and '缺ID反例' not in titles_a5 and '缺引文反例' not in titles_a5 and '跨段伪造ID' not in titles_a5, titles_a5
            check('F17', 'fixed', 'R2-A5a: 缺ID/缺引文/跨段伪造全拒绝', _r2_a5a)

            def _r2_a5b():
                _, ch_num = call('/chat', {'source': tbase['id'], 'text': '注册资本测试'})
                txt = ch_num['messages'][-1]['text']
                return '证据回查提示' in txt and '9000' in txt, txt
            check('F18', 'fixed', 'R2-A5b: 回复“注册资本9000万元[E1]”与E1原文不符触发回查提示', _r2_a5b)

            def _r2_long():
                long_lines = ['第二章 资格条件'] + [f'第{i}条 常规要求：' + ('说明文字' * 270) for i in range(1, 38)] + ['第39条 末段唯一标记 TAIL-MARKER-39。']
                _, long_c = call('/jobs', form({'type': 'compliance', 'title': 'R2-39段长文'}, [('files', 'long39.txt', '\n'.join(long_lines).encode())]))
                long_c = wait_job(long_c['id'])
                return mock.seen_tail_marker and any(f['title'] == '末段长文检出' for f in long_c['result']['findings']), (mock.seen_tail_marker, [f['title'] for f in long_c['result']['findings']])
            check('F19', 'fixed', 'R2-长文覆盖: 39段超35000字按预算分批，末段TAIL-MARKER-39完整到达并检出', _r2_long)

            def _r2_sse():
                req_s = urllib.request.Request(
                    base + '/api/chat/stream',
                    json.dumps({'text': '流式时序测试', 'attachmentText': '附件关键信息：交付期15天'}, ensure_ascii=False).encode(),
                    {'X-Bid-Actor': 'root', 'Content-Type': 'application/json'},
                )
                t0 = time.monotonic()
                event_times = []
                all_sse = ''
                with OPENER.open(req_s, timeout=20) as resp:
                    while True:
                        line = resp.readline()
                        if not line:
                            break
                        sline = line.decode('utf-8')
                        all_sse += sline
                        if sline.startswith('event: '):
                            event_times.append((sline.strip(), round(time.monotonic() - t0, 3)))
                total_t = round(time.monotonic() - t0, 3)
                first_step_t = next(t for ev, t in event_times if ev == 'event: step')
                first_tok_t = next(t for ev, t in event_times if ev == 'event: token')
                return (first_step_t < total_t - 0.35 and first_tok_t < total_t - 0.35 and '调用工具 read_attachment' in all_sse and '[资产:fake9999]' in all_sse), f'step={first_step_t}s tok1={first_tok_t}s total={total_t}s'
            check('F20', 'fixed', '真流式SSE+read_attachment+资产锚点拦截', _r2_sse)

            def _r2_fs1():
                mock.feishu_mode = 'retry_batch1'
                s_fs, d_fs = call(f'/jobs/{ml_job["id"]}/action/feishu', {})
                return s_fs == 200 and 'feishu.cn/docx/doc_mock_' in d_fs.get('url', ''), d_fs
            check('F21', 'fixed', 'Feishu: 首次块写入失败自动重试并成功', _r2_fs1)

            def _r2_fs2():
                mock.feishu_mode = 'fail_forever'
                s_fs2, d_fs2 = call(f'/jobs/{ml_job["id"]}/action/feishu', {})
                mock.feishu_mode = 'retry_batch1'
                return s_fs2 == 400 and '已写入' in str(d_fs2), d_fs2
            check('F22', 'fixed', 'Feishu: 持续失败返回已创建文档与写入进度', _r2_fs2)

            def _r2_eval():
                with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as tf:
                    json.dump({'cases': [
                        {'id': 'unrated-1', 'title': '缺标注样本', 'tender_text': '项目名称：空', 'expected': {}},
                        {'id': 'fp2-1', 'title': '双段误报统计', 'tender_text': '第二章 资格条件\n投标人必须为本市注册企业。\n投标人必须为本地企业。\n第三章 评标标准\n方案50分；报价50分。\n第四章 采购需求\n正常。\n第五章 合同条款\n正常。',
                         'expected': {'must_not_find_rules': ['REGION-001']}},
                    ]}, tf, ensure_ascii=False)
                    ev_path = Path(tf.name)
                try:
                    ev_rep = eval_harness.run_eval(ev_path)
                    unrated = ev_rep.get('unrated_cases', ev_rep.get('unrated'))
                    return unrated == 1 and ev_rep['details'][0]['status'] == '未评' and ev_rep['false_positive_share_of_alerts'].startswith('100.0% (2/2)'), (unrated, ev_rep['false_positive_share_of_alerts'])
                finally:
                    ev_path.unlink(missing_ok=True)
            check('F23', 'fixed', 'R2-评测统计: 缺标注标未评且同规则两段误报按告警数计 100%(2/2)', _r2_eval)

            def _r1_pdf():
                pdf = fitz.open()
                for i in range(202):
                    pg = pdf.new_page()
                    if i > 0:
                        pg.insert_text((50, 72), f'Page {i+1} content')
                _, errs_pdf = eng.normalize('long.pdf', pdf.tobytes())
                return any('空白页' in e for e in errs_pdf) and any('201–202' in e for e in errs_pdf), errs_pdf
            check('F24', 'fixed', 'R1-PDF: 报告空白页且明确列出第 201–202 页未检查', _r1_pdf)

            def _r1_csva():
                s_bad, d_bad = call('/upload/risks', form({}, [('files', 'bad.csv', '名称,表达式,措施\n工期罚款,逾期.{0,6}违约金,预留缓冲\n'.encode())]))
                return s_bad == 400 and '第 2 行' in str(d_bad), d_bad
            check('F25', 'fixed', 'R1-CSVa: 未加引号错列返回明确行号错误', _r1_csva)

            def _r1_csvb():
                s_ok, d_ok = call('/upload/risks', form({}, [('files', 'ok.csv', '名称,表达式,措施\n工期罚款,"逾期.{0,6}违约金",预留缓冲\n'.encode())]))
                hit_risk = eng.risks([{'text': '逾期支付违约金按日计算', 'evidence': 'E1'}], d_ok)
                return s_ok == 200 and d_ok[0]['pattern'] == '逾期.{0,6}违约金' and bool(hit_risk), d_ok
            check('F26', 'fixed', 'R1-CSVb: 标准引号正则不被转义且实际命中', _r1_csvb)

            def _r1_a1():
                sc_src = '项目名称：A1测试\n第二章 资格条件\n须提供营业执照。\n第三章 评标标准\n总分100分。技术方案60分；价格40分。'
                _, a1_base = call('/jobs', form({'type': 'strategy', 'title': 'R1-A1基线', 'intel': 'false'}, [('files', 'a1.txt', sc_src.encode())]))
                a1_base = wait_job(a1_base['id'])
                _, a1_sc = call('/jobs', form({'type': 'selfcheck', 'source': a1_base['id'], 'title': 'R1-A1自查'}, [('files', 'a1b.txt', '技术方案：详细流程如下。'.encode())]))
                a1_sc = wait_job(a1_sc['id'])
                r1 = next(c for c in a1_sc['result']['checks'] if '营业执照' in c['text'])
                s1 = next(c for c in a1_sc['result']['checks'] if c['text'] == '技术方案')
                return r1['status'] == '未响应' and s1['status'] == '未响应' and s1['estimate'] == 0, (r1['status'], s1['status'], s1['estimate'])
            check('F27', 'fixed', 'R1-A1: 拒绝越权修改未送审R1且S1改未响应后估分清零', _r1_a1)

            def _r1_a6():
                _, p_frz = call('/records/prompts', {'title': '冻结模板R1', 'text': 'PROMPT-V1-MARKER 参考：{{evidence}}'})
                _, sk_frz = call('/records/skills', {'title': 'R1-A6冻结', 'action': 'question', 'prompt': p_frz['id']})
                _, ap_frz = call(f'/skills/{sk_frz["id"]}/publish', {})
                call(f'/approvals/{ap_frz["id"]}', {'approve': True})
                call('/records/prompts', {'id': p_frz['id'], 'title': '冻结模板R1', 'text': 'PROMPT-V2-MARKER 参考：{{evidence}}'})
                s_c1, ch_v1 = call('/chat', {'skill': sk_frz['id'], 'text': '测试提示词冻结'})
                call('/records/skills', {'id': sk_frz['id'], 'title': 'R1-A6冻结', 'text': 'v2变更'})
                s_res, sk_res = call(f'/records/skills/{sk_frz["id"]}/restore', {'index': 0})
                s_c2, _ = call('/chat', {'skill': sk_frz['id'], 'text': '恢复后仍可用'})
                return s_c1 == 200 and ch_v1['messages'][-1]['text'] == 'USED-V1' and s_res == 200 and sk_res['status'] == '已发布' and s_c2 == 200, (s_c1, ch_v1['messages'][-1]['text'], sk_res['status'])
            check('F28', 'fixed', 'R1-A6: 线上冻结PromptV1且恢复历史版本不中断线上服务', _r1_a6)

            def _r1_fault():
                mock.mode = 'bad_json'
                _, j_fj = call('/jobs', form({'type': 'compliance', 'title': 'R1-故障非JSON'}, [('files', req_file.name, req_file.read_bytes())]))
                j_fj = wait_job(j_fj['id'])
                mock.mode = 'http_500'
                _, ch_f5 = call('/chat', {'text': '测试500降级'})
                mock.mode = 'normal'
                return j_fj['status'] == '已完成' and bool(ch_f5['messages'][-1]['text']), j_fj['status']
            check('F29', 'fixed', 'R1-故障注入: 非JSON与500均优雅降级', _r1_fault)

            # =========================================================================
            # NEW SUITE (Round 4 Engineering & Adversarial Tests)
            # =========================================================================

            # ---- R4-PROTO-MODEL: 3-stage test_model (ok_only, missing_id, bad_json, wrong_tool, mismatch_roundtrip_id, timeout, full_pass) ----
            def _r4_model_stages():
                import services as svc_mod
                outcomes = {}
                for pm in ('ok_only', 'missing_id', 'bad_json', 'wrong_tool', 'mismatch_roundtrip_id', 'full_pass'):
                    mock.ping_mode = pm
                    _, r = call('/integrations/test/model', {})
                    outcomes[pm] = (r.get('basic_ok'), r.get('tool_parse_ok'), r.get('tool_roundtrip_ok'), r.get('tools_protocol'))
                # Timeout probe directly with short timeout against mock delay
                mock.ping_mode = 'timeout'
                prev_env = {k: os.environ.get(k) for k in ('BID_MODEL_URL', 'BID_MODEL_KEY', 'BID_MODEL_NAME', 'BID_DATA')}
                os.environ.update({'BID_DATA': tmp, 'BID_MODEL_URL': f'http://127.0.0.1:{mock.port}/v1', 'BID_MODEL_KEY': 'sk-test-9999', 'BID_MODEL_NAME': 'mock-1'})
                try:
                    rt = svc_mod.test_model(timeout=0.35)
                finally:
                    for k, v in prev_env.items():
                        if v is None:
                            os.environ.pop(k, None)
                        else:
                            os.environ[k] = v
                outcomes['timeout'] = (rt.get('basic_ok'), rt.get('tool_parse_ok'), rt.get('tool_roundtrip_ok'), rt.get('tools_protocol'))
                mock.ping_mode = 'full_pass'
                ok = (
                    outcomes['ok_only'] == (True, False, False, False)
                    and outcomes['missing_id'] == (True, False, False, False)
                    and outcomes['bad_json'] == (True, False, False, False)
                    and outcomes['wrong_tool'] == (True, False, False, False)
                    and outcomes['mismatch_roundtrip_id'] == (True, True, False, False)
                    and outcomes['timeout'] == (True, False, False, False)
                    and outcomes['full_pass'] == (True, True, True, True)
                )
                return ok, outcomes
            check('N01', 'new', 'R4-外部协议-模型: 3阶段连通/解析/往返全覆盖（含缺ID/坏JSON/错工具/错回传ID/超时）', _r4_model_stages)

            # ---- R4-PROTO-SEARCH: 6 modes across test button & strategy S3 + no-cache-on-failure & immediate retry ----
            def _r4_search_matrix():
                import services as svc_mod
                btn_res = {}
                for sm in ('valid_1', 'empty_list', 'missing_results', 'bad_type', 'invalid_url'):
                    mock.search_mode = sm
                    _, r = call('/integrations/test/search', {})
                    btn_res[sm] = (r.get('ok'), r.get('code'))
                mock.search_mode = 'timeout'
                prev_env = {k: os.environ.get(k) for k in ('BID_SEARCH_URL', 'BID_SEARCH_KEY', 'BID_DATA')}
                os.environ.update({'BID_DATA': tmp, 'BID_SEARCH_URL': f'http://127.0.0.1:{mock.port}/search', 'BID_SEARCH_KEY': 'sk-s'})
                try:
                    st_to, _, _ = svc_mod.query_external_search('超时测试', timeout=0.35)
                finally:
                    for k, v in prev_env.items():
                        if v is None:
                            os.environ.pop(k, None)
                        else:
                            os.environ[k] = v
                btn_res['timeout'] = (st_to in ('has_results', 'empty_ok'), st_to)
                ok_btn = (
                    btn_res['valid_1'] == (True, 'has_results')
                    and btn_res['empty_list'] == (True, 'empty_ok')
                    and btn_res['missing_results'] == (False, 'failed')
                    and btn_res['bad_type'] == (False, 'failed')
                    and btn_res['invalid_url'] == (False, 'failed')
                    and btn_res['timeout'] == (False, 'failed')
                )
                # 2) Strategy S3: fail first with missing_results (MUST NOT cache failure!), then recover to valid_1 and immediately retry SAME query!
                q_doc = '项目名称：搜索缓存恢复测试项目\n采购人：测试采购局\n第三章 评标标准\n技术方案60分；报价40分。'
                mock.search_mode = 'missing_results'
                _, sj1 = call('/jobs', form({'type': 'strategy', 'title': 'R4-搜索失败不缓存1', 'intel': 'true'}, [('files', 's1.txt', q_doc.encode())]))
                sj1 = wait_job(sj1['id'])
                mock.search_mode = 'valid_1'
                _, sj2 = call('/jobs', form({'type': 'strategy', 'title': 'R4-搜索恢复立即重试2', 'intel': 'true'}, [('files', 's2.txt', q_doc.encode())]))
                sj2 = wait_job(sj2['id'])
                # Also verify empty_list in strategy returns empty_ok cleanly
                mock.search_mode = 'empty_list'
                q_doc_empty = '项目名称：搜索合法空集测试项目\n采购人：空集采购局\n第三章 评标标准\n技术方案60分；报价40分。'
                _, sj3 = call('/jobs', form({'type': 'strategy', 'title': 'R4-搜索合法空集3', 'intel': 'true'}, [('files', 's3.txt', q_doc_empty.encode())]))
                sj3 = wait_job(sj3['id'])
                mock.search_mode = 'valid_1'
                ok_s3 = (
                    sj1['result'].get('intel_code') == 'failed' and len(sj1['result']['intel']) == 0
                    and sj2['result'].get('intel_code') == 'has_results' and len(sj2['result']['intel']) == 1
                    and sj3['result'].get('intel_code') == 'empty_ok' and len(sj3['result']['intel']) == 0
                )
                return ok_btn and ok_s3, (btn_res, sj1['result'].get('intel_code'), sj2['result'].get('intel_code'), sj3['result'].get('intel_code'))
            check('N02', 'new', 'R4-外部协议-搜索: 统一解析区分有结果/合法空/失败，失败不缓存且恢复后立即可查', _r4_search_matrix)

            # ---- R4-PROTO-FEISHU: batch-2 fail, committed-disconnect reconciliation (0 duplicates), unknown-state 待确认 ----
            def _r4_feishu():
                # Build a multi-batch (>40 paragraphs) job so batch 2 exists
                big_lines = ['项目名称：飞书多批测试', '第二章 资格条件'] + [f'投标人须满足第 {i} 项要求：详细条款说明 {i}。' for i in range(1, 55)] + ['第三章 评标标准', '技术方案60分；报价40分。']
                _, fs_job = call('/jobs', form({'type': 'strategy', 'title': 'R4-飞书多批', 'intel': 'false'}, [('files', 'fsbig.txt', '\n'.join(big_lines).encode())]))
                fs_job = wait_job(fs_job['id'])

                # Case A: batch 2 fails -> reports batch 1 progress (batch size = 35)
                mock.feishu_mode = 'fail_batch2'
                s_b2, d_b2 = call(f'/jobs/{fs_job["id"]}/action/feishu', {})
                ok_b2 = s_b2 == 400 and '第 2 批' in str(d_b2) and '已写入 35/' in str(d_b2)

                # Case B: server committed batch 1 then dropped TCP -> client reconciles via GET and finishes remaining batches with ZERO duplicate blocks!
                mock.feishu_mode = 'disconnect_after_write'
                s_dc, d_dc = call(f'/jobs/{fs_job["id"]}/action/feishu', {})
                dc_written_count = len(mock.feishu_written_blocks)
                total_report_paras = len([l for l in eng.make_report(fs_job).splitlines() if l.strip()])
                ok_dc = s_dc == 200 and d_dc.get('status') == '已完成' and dc_written_count == total_report_paras

                # Case C: disconnect & GET also fails -> returns status='待确认' (never resends blindly!)
                mock.feishu_mode = 'disconnect_unknown'
                s_uk, d_uk = call(f'/jobs/{fs_job["id"]}/action/feishu', {})
                mock.feishu_mode = 'retry_batch1'
                ok_uk = s_uk == 200 and d_uk.get('status') == '待确认' and mock.feishu_block_calls == 1
                return ok_b2 and ok_dc and ok_uk, (d_b2, d_dc, dc_written_count, total_report_paras, d_uk)
            check('N03', 'new', 'R4-外部协议-飞书: 第2批失败报进度、已写断连核对无重复段、状态未知返回待确认', _r4_feishu)

            # ---- R4-EVAL: applicability (missing bid_text -> 未评), extraction fail vs explicit 0, tail marker fail ----
            def _r4_eval_strict():
                with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as tf:
                    json.dump({'version': 'test-r4', 'cases': [
                        {'id': 'no-bid', 'title': '有自查预期但无bid_text', 'tender_text': '项目名称：测试\n第二章 资格条件\n须提供营业执照。',
                         'bid_text': '', 'expected': {'must_be_unmatched_in_selfcheck': ['营业执照']}},
                        {'id': 'no-obj-extract', 'title': '有业绩预期但抽取不到档案项', 'tender_text': '项目名称：纯方案\n第三章 评标标准\n技术方案60分；报价40分。',
                         'expected': {'max_objective_score': 0}},
                        {'id': 'explicit-zero', 'title': '显式零业绩项负例', 'tender_text': '项目名称：纯方案\n第三章 评标标准\n技术方案60分；报价40分。',
                         'expected': {'expected_objective_items': 0}},
                        {'id': 'missing-tail', 'title': '尾段标记缺失判失败', 'tender_text': '项目名称：短文\n第三章 评标标准\n技术方案100分。',
                         'expected': {'must_include_tail_markers': ['NOT-PRESENT-999']}},
                    ]}, tf, ensure_ascii=False)
                    evp = Path(tf.name)
                try:
                    rep = eval_harness.run_eval(evp)
                    by_id = {d['id']: d for d in rep['details']}
                    ok = (
                        by_id['no-bid']['status'] == '未评'
                        and rep.get('unrated_assertions', 0) >= 1
                        and by_id['no-obj-extract']['status'] == '失败'
                        and by_id['explicit-zero']['status'] == '通过'
                        and by_id['missing-tail']['status'] == '失败'
                    )
                    return ok, {k: v['status'] for k, v in by_id.items()}
                finally:
                    evp.unlink(missing_ok=True)
            check('N04', 'new', 'R4-领域评测: 缺bid_text标未评、空档案项判抽取失败、显式零项通过、缺尾段判失败', _r4_eval_strict)

            # ---- R4-CITE-TABLE: 7 truth-table rows + 4 distractors + streaming state:generating -> verify ----
            def _r4_cite_table():
                parts = {
                    'E1': {'id': 'E1', 'lot': '第一包', 'doc_version': 'v2_cur', 'text': '预算 100 万元'},
                    'E2': {'id': 'E2', 'lot': '第一包', 'doc_version': 'v2_cur', 'text': '投标截止 2027 年 3 月 10 日 10:00'},
                    'E3': {'id': 'E3', 'lot': '第一包', 'doc_version': 'v2_cur', 'text': '投标保证金 100 万元'},
                    'E4': {'id': 'E4', 'lot': '第二包', 'doc_version': 'v2_cur', 'text': '预算 100 万元'},
                    'E5': {'id': 'E5', 'lot': '第一包', 'doc_version': 'v1_old', 'text': '预算 100 万元'},
                }
                vids = set(parts)
                vers = {'v2_cur'}
                # 7 truth-table rows
                truth = [
                    ('100 万元 [E1]', True),
                    ('1,000,000 元 [E1]', True),
                    ('100 亿元 [E1]', False),
                    ('10 万元 [E1]', False),
                    ('9000 万元 [E1]', False),
                    ('截止日 2027 年 3 月 10 日 [E2]', True),
                    ('截止日 2027 年 12 月 31 日 [E2]', False),
                ]
                t_res = []
                for ans, exp_ok in truth:
                    r = eng.verify_anchors(ans, valid_ids=vids, parts_by_id=parts, valid_doc_versions=vers)
                    t_res.append((ans, r['ok'] == exp_ok, r['invalid']))
                # 4 distractors
                d1 = eng.verify_anchors('预算 100 万元 [E3]', valid_ids=vids, parts_by_id=parts, valid_doc_versions=vers)  # deposit != budget
                d2 = eng.verify_anchors('第一包预算 100 万元 [E4]', valid_ids=vids, parts_by_id=parts, valid_doc_versions=vers)  # cross-lot
                d3 = eng.verify_anchors('预算 100 万元 [E5]', valid_ids=vids, parts_by_id=parts, valid_doc_versions=vers)  # old doc version
                d4 = eng.verify_anchors('本项目预算 100 万元，投标截止 2027 年 3 月 10 日。', valid_ids=vids, parts_by_id=parts, valid_doc_versions=vers)  # uncited
                all_truth_ok = all(x[1] for x in t_res)
                all_dist_ok = (not d1['ok']) and (not d2['ok']) and (not d3['ok']) and (not d4['ok'])
                # Also verify SSE emits event: state (generating) -> token -> event: verify -> done
                req_s = urllib.request.Request(
                    base + '/api/chat/stream',
                    json.dumps({'text': '流式时序测试', 'attachmentText': '附件关键信息：交付期15天'}, ensure_ascii=False).encode(),
                    {'X-Bid-Actor': 'root', 'Content-Type': 'application/json'},
                )
                evs = []
                with OPENER.open(req_s, timeout=20) as resp:
                    for raw_l in resp:
                        sl = raw_l.decode('utf-8')
                        if sl.startswith('event: '):
                            evs.append(sl.strip().split('event: ')[1])
                sse_ok = 'state' in evs and 'verify' in evs and evs.index('state') < evs.index('token') < evs.index('verify') < evs.index('done')
                return all_truth_ok and all_dist_ok and sse_ok, (t_res, d1['ok'], d2['ok'], d3['ok'], d4['ok'], evs)
            check('N05', 'new', 'R4-引用核验: 7行真值表+4类干扰项(同数异字段/跨包/旧版/无引文)+流式state→verify', _r4_cite_table)

            # ---- R4-G1: 6 date permutations + 2 money permutations + signup-only deadline 待核 ----
            def _r4_g1():
                date_items = [
                    '报名截止时间：2027年3月1日17:00。',
                    '提问截止时间：2027年3月3日17:00。',
                    '投标截止时间：2027年3月10日10:00。',
                ]
                date_ok = 0
                for perm in itertools.permutations(date_items):
                    txt = '项目名称：日期排列测试\n第一章 招标公告\n' + '\n'.join(perm)
                    ps, _ = eng.normalize('d.txt', txt.encode()); eng.route(ps); f, _, _ = eng.extract(ps)
                    if f.get('signup_deadline', '').startswith('2027-03-01') and f.get('qa_deadline', '').startswith('2027-03-03') and f.get('deadline', '').startswith('2027-03-10'):
                        date_ok += 1
                money_items = ['投标保证金：2万元。', '项目预算金额：100万元。']
                money_ok = 0
                for perm in itertools.permutations(money_items):
                    txt = '项目名称：金额排列测试\n第一章 招标公告\n' + '\n'.join(perm)
                    ps, _ = eng.normalize('m.txt', txt.encode()); eng.route(ps); f, _, _ = eng.extract(ps)
                    if f.get('deposit') == '2万元' and f.get('budget') == '100万元':
                        money_ok += 1
                only_signup = '项目名称：仅报名日期\n第一章 招标公告\n报名截止时间：2027年3月1日17:00。'
                ps, _ = eng.normalize('s.txt', only_signup.encode()); eng.route(ps); fs, _, _ = eng.extract(ps)
                signup_ok = (fs.get('deadline') == '' and '待核' in fs.get('deadline_status', ''))
                return date_ok == 6 and money_ok == 2 and signup_ok, (date_ok, money_ok, fs.get('deadline'), fs.get('deadline_status'))
            check('N06', 'new', 'R4-G1: 报名/提问/投标 6/6 全排列 + 保证金/预算 2/2 互换 + 仅报名时投标截止待核', _r4_g1)

            # ---- R4-G2: Multi-lot swapped order + no score table + predecessor.due <= successor.start + same lot scope ----
            def _r4_g2():
                # Swapped order: 第二包 first (Mar 20), 第一包 second (Mar 10)
                swapped = '\n'.join([
                    '项目名称：双包互换测试',
                    '第二包 郊区支路',
                    '预算金额：300万元。投标截止时间：2027年3月20日10:00。',
                    '第三章 评标标准', '技术方案70分；报价30分。',
                    '第一包 城区主干道',
                    '预算金额：100万元。投标截止时间：2027年3月10日10:00。',
                    '第三章 评标标准', '技术方案60分；报价40分。',
                ])
                _, sw_job = call('/jobs', form({'type': 'strategy', 'title': 'R4-G2互换', 'intel': 'false'}, [('files', 'sw.txt', swapped.encode())]))
                sw_job = wait_job(sw_job['id'])
                tasks = sw_job['result']['tasks']
                tmap = {t['id']: t for t in tasks}
                dep_violations = []
                for t in tasks:
                    if re.match(r'^20\d\d-\d\d-\d\d$', str(t.get('start', ''))):
                        for d_id in t.get('depends', []):
                            pred = tmap.get(d_id)
                            if pred and re.match(r'^20\d\d-\d\d-\d\d$', str(pred.get('due', ''))):
                                if pred['due'] > t['start']:
                                    dep_violations.append((d_id, pred['due'], t['id'], t['start']))
                st = sw_job['result']['strategy']
                # Primary lot scope check: archive_low/high + plan_high == total for primary_lot
                pl = st.get('primary_lot')
                pl_info = (st.get('lot_scores') or {}).get(pl, {})
                scope_ok = bool(pl) and st['total'] == pl_info.get('total') == 100.0 and round(pl_info.get('archive_high', 0) + pl_info.get('plan_high', 0), 2) == pl_info.get('total')

                # No score table: budgets & dates still preserved for both lots!
                no_score = '\n'.join([
                    '项目名称：无评分表双包',
                    '第一包 城区主干道',
                    '预算金额：100万元。投标截止时间：2027年3月10日10:00。',
                    '第二包 郊区支路',
                    '预算金额：300万元。投标截止时间：2027年3月20日10:00。',
                ])
                _, ns_job = call('/jobs', form({'type': 'strategy', 'title': 'R4-G2无评分表', 'intel': 'false'}, [('files', 'ns.txt', no_score.encode())]))
                ns_job = wait_job(ns_job['id'])
                ns_ld = ns_job['result']['facts'].get('lot_details', {})
                ns_ok = (ns_ld.get('第一包', {}).get('budget') == '100万元' and ns_ld.get('第一包', {}).get('deadline', '').startswith('2027-03-10')
                         and ns_ld.get('第二包', {}).get('budget') == '300万元' and ns_ld.get('第二包', {}).get('deadline', '').startswith('2027-03-20'))
                return (not dep_violations) and scope_ok and ns_ok, (dep_violations, pl, pl_info, ns_ld)
            check('N07', 'new', 'R4-G2: 交换包顺序+无评分表保留预算日期+前置截止<=后续开始+主分与分类分同包范围', _r4_g2)

            # ---- R4-G3: 1 contract + project no / device model / duplicate scan / 2nd valid contract (10/10/10/20 + basis) ----
            def _r4_g3():
                crit = '每份同类合同得10分，最高30分'
                c1 = {'title': '合同1', 'text': '道路养护服务，合同编号：HT-001，项目编号：PRJ-2026-001，设备型号：MODEL-900'}
                c1_dup = {'title': '合同1扫描件', 'text': '道路养护服务，合同编号：HT-001，项目编号：PRJ-2026-999，设备型号：MODEL-888（扫描件副本）'}
                c2 = {'title': '合同2', 'text': '道路养护服务，合同编号：HT-002，项目编号：PRJ-2026-002，设备型号：MODEL-700'}
                r_base = eng.score_contract_evidence(crit, [c1], 30, topic='道路养护')
                r_dup = eng.score_contract_evidence(crit, [c1, c1_dup], 30, topic='道路养护')
                r_two = eng.score_contract_evidence(crit, [c1, c1_dup, c2], 30, topic='道路养护')
                # Also verify via selfcheck compute_selfcheck_estimate
                chk_dup = {'kind': '评分项', 'text': '类似业绩', 'points': 30, 'criteria': crit, 'status': '已响应', 'response': 'E1', 'lot': '通用'}
                est_dup = eng.compute_selfcheck_estimate(chk_dup, bid_parts=[
                    {'id': 'E1', 'lot': '通用', 'text': c1['text']},
                    {'id': 'E2', 'lot': '通用', 'text': c1_dup['text']},
                ])
                chk_two = dict(chk_dup)
                est_two = eng.compute_selfcheck_estimate(chk_two, bid_parts=[
                    {'id': 'E1', 'lot': '通用', 'text': c1['text']},
                    {'id': 'E2', 'lot': '通用', 'text': c1_dup['text']},
                    {'id': 'E3', 'lot': '通用', 'text': c2['text']},
                ])
                ok = (
                    r_base['low'] == 10.0 and r_dup['low'] == 10.0 and r_two['low'] == 20.0
                    and est_dup == 10.0 and est_two == 20.0
                    and '计分合同 2 份' in r_two['basis'] and '排除 1 份' in r_two['basis']
                )
                return ok, (r_base['low'], r_dup['low'], r_two['low'], est_dup, est_two, r_two['basis'])
            check('N08', 'new', 'R4-G3: 抗项目编号/设备型号/扫描副本干扰(10/10/10)，仅第2份有效合同得20并输出依据', _r4_g3)

            # ---- R4-G4: Exact date (day-1/day/day+1) & Decimal amount (<,==,>) for 超过 vs 不低于 in assess & selfcheck ----
            def _r4_g4():
                c_ge = '签订日期不低于2024年3月10日且单份金额不低于100万元，每份同类合同得10分，最高30分'
                c_gt = '签订日期超过2024年3月10日且单份金额超过100万元，每份同类合同得10分，最高30分'
                # Date boundary: day-1 (03-09), day (03-10), day+1 (03-11) with valid amount 200万元
                d_m1 = {'title': 'd-1', 'text': '合同编号：D1 签订于2024-03-09 合同金额200万元'}
                d_eq = {'title': 'd0', 'text': '合同编号：D2 签订于2024-03-10 合同金额200万元'}
                d_p1 = {'title': 'd+1', 'text': '合同编号：D3 签订于2024-03-11 合同金额200万元'}
                # Amount boundary: 99.99万元 (<), 100万元 (==), 100.01万元 (>) with valid date 2024-03-11
                a_lt = {'title': 'a<', 'text': '合同编号：A1 签订于2024-03-11 合同金额99.99万元'}
                a_eq = {'title': 'a=', 'text': '合同编号：A2 签订于2024-03-11 合同金额100万元'}
                a_gt = {'title': 'a>', 'text': '合同编号：A3 签订于2024-03-11 合同金额100.01万元'}
                # Insufficient precision (only year 2024 when threshold is 2024-03-10) -> low=0 (待核)
                y_only = {'title': 'yr-only', 'text': '合同编号：Y1 2024年签订 合同金额200万元'}

                res_d_ge = [eng.score_contract_evidence(c_ge, [x], 30)['low'] for x in (d_m1, d_eq, d_p1)]
                res_d_gt = [eng.score_contract_evidence(c_gt, [x], 30)['low'] for x in (d_m1, d_eq, d_p1)]
                res_a_ge = [eng.score_contract_evidence(c_ge, [x], 30)['low'] for x in (a_lt, a_eq, a_gt)]
                res_a_gt = [eng.score_contract_evidence(c_gt, [x], 30)['low'] for x in (a_lt, a_eq, a_gt)]
                res_y = eng.score_contract_evidence(c_ge, [y_only], 30)
                # Confirm selfcheck gives identical boundary results
                sc_ge_eq = eng.compute_selfcheck_estimate({'kind': '评分项', 'text': '业绩', 'points': 30, 'criteria': c_ge, 'status': '已响应', 'response': 'E1', 'lot': '通用'},
                                                          bid_parts=[{'id': 'E1', 'lot': '通用', 'text': a_eq['text']}])
                sc_gt_eq = eng.compute_selfcheck_estimate({'kind': '评分项', 'text': '业绩', 'points': 30, 'criteria': c_gt, 'status': '已响应', 'response': 'E1', 'lot': '通用'},
                                                          bid_parts=[{'id': 'E1', 'lot': '通用', 'text': a_eq['text']}])
                ok = (
                    res_d_ge == [0.0, 10.0, 10.0]
                    and res_d_gt == [0.0, 0.0, 10.0]
                    and res_a_ge == [0.0, 10.0, 10.0]
                    and res_a_gt == [0.0, 0.0, 10.0]
                    and res_y['low'] == 0.0 and len(res_y['pending']) == 1
                    and sc_ge_eq == 10.0 and sc_gt_eq == 0.0
                )
                return ok, (res_d_ge, res_d_gt, res_a_ge, res_a_gt, res_y['low'], sc_ge_eq, sc_gt_eq)
            check('N09', 'new', 'R4-G4: 精确日期(前一天/当天/后一天)与金额(<,==,>)边界，超过vs不低于，策略与自查一致', _r4_g4)

            # ---- R4-G5: Forced model 已响应 on untagged / lot-1-only / explicit shared-lot evidence ----
            def _r4_g5():
                g5_tender = '\n'.join([
                    '项目名称：双包强模型自查测试',
                    '第一包 城区主干道',
                    '第三章 评标标准', '类似业绩20分，每份同类合同得10分，最高20分；技术方案80分。',
                    '第二包 郊区支路',
                    '第三章 评标标准', '类似业绩30分，每份同类合同得15分，最高30分；技术方案70分。',
                ])
                _, g5_base = call('/jobs', form({'type': 'strategy', 'title': 'R4-G5基线', 'intel': 'false'}, [('files', 'g5.txt', g5_tender.encode())]))
                g5_base = wait_job(g5_base['id'])
                mock.force_selfcheck_all_yes = True
                try:
                    # 1) Untagged evidence -> stays 待确认 & estimate=0 even though model forced 已响应!
                    _, sc_u = call('/jobs', form({'type': 'selfcheck', 'source': g5_base['id'], 'title': 'G5-未标包'},
                                                 [('files', 'u.txt', '已签合同：合同编号U-001 同类项目业绩。'.encode())]))
                    sc_u = wait_job(sc_u['id'])
                    u_perf = [c for c in sc_u['result']['checks'] if c['text'] == '类似业绩']
                    ok_u = len(u_perf) == 2 and all(c['status'] == '待确认' and c['estimate'] == 0 for c in u_perf)

                    # 2) Lot-1-only evidence -> NEVER leaks into Lot 2!
                    _, sc_l1 = call('/jobs', form({'type': 'selfcheck', 'source': g5_base['id'], 'title': 'G5-仅第一包'},
                                                  [('files', 'l1.txt', '第一包 城区主干道\n已签合同：合同编号L1-001 同类项目业绩。'.encode())]))
                    sc_l1 = wait_job(sc_l1['id'])
                    l1_c = next(c for c in sc_l1['result']['checks'] if c['text'] == '类似业绩' and c['lot'] == '第一包')
                    l2_c = next(c for c in sc_l1['result']['checks'] if c['text'] == '类似业绩' and c['lot'] == '第二包')
                    ok_l1 = l1_c['status'] == '已响应' and l1_c['estimate'] == 10.0 and l2_c['status'] == '未响应' and l2_c['estimate'] == 0

                    # 3) Explicit shared-lot (两包共用) -> scored independently per lot's own standard (Lot 1 = 10, Lot 2 = 15)!
                    _, sc_sh = call('/jobs', form({'type': 'selfcheck', 'source': g5_base['id'], 'title': 'G5-两包共用'},
                                                  [('files', 'sh.txt', '两包共用业绩证明：已签合同 合同编号SH-001 同类项目业绩。'.encode())]))
                    sc_sh = wait_job(sc_sh['id'])
                    sh1 = next(c for c in sc_sh['result']['checks'] if c['text'] == '类似业绩' and c['lot'] == '第一包')
                    sh2 = next(c for c in sc_sh['result']['checks'] if c['text'] == '类似业绩' and c['lot'] == '第二包')
                    ok_sh = sh1['status'] == '已响应' and sh1['estimate'] == 10.0 and sh2['status'] == '已响应' and sh2['estimate'] == 15.0
                finally:
                    mock.force_selfcheck_all_yes = False
                return ok_u and ok_l1 and ok_sh, ([(c['lot'], c['status'], c['estimate']) for c in u_perf], (l1_c['status'], l1_c['estimate'], l2_c['status'], l2_c['estimate']), (sh1['estimate'], sh2['estimate']))
            check('N10', 'new', 'R4-G5: 强模型判已响应下：未标包仍待确认、仅一包不流入二包、两包共用按各包分别计分(10/15)', _r4_g5)

            # ---- R4-G6: Continuation tables starting with 商务业绩/项目业绩/项目团队 + >10001-char single paragraph ----
            def _r4_g6():
                cont_ok = []
                for first_item in ('商务业绩', '项目业绩', '项目团队'):
                    d = Document()
                    d.add_paragraph('第三章 评标标准')
                    t1 = d.add_table(rows=2, cols=2)
                    t1.cell(0, 0).text, t1.cell(0, 1).text = '评分项', '分值（分）'
                    t1.cell(1, 0).text, t1.cell(1, 1).text = '技术方案', '60'
                    t2 = d.add_table(rows=2, cols=2)
                    t2.cell(0, 0).text, t2.cell(0, 1).text = first_item, '20'
                    t2.cell(1, 0).text, t2.cell(1, 1).text = '报价', '20'
                    buf = io.BytesIO(); d.save(buf)
                    ps, _ = eng.normalize(f'c_{first_item}.docx', buf.getvalue()); eng.route(ps); _, _, sc = eng.extract(ps)
                    cont_ok.append((first_item, len(sc) == 3 and sum(s['points'] for s in sc) == 100.0, [(s['text'], s['points']) for s in sc]))
                # Single paragraph with key clause AFTER char 10001
                big_para = '第四章 采购需求\n' + ('常规需求描述文字。' * 1200) + '★交付清单必须包含“超长尾段校验册10001”，缺少作无效投标处理。'
                ps_big, _ = eng.normalize('bigp.txt', big_para.encode()); eng.route(ps_big); _, rq_big, _ = eng.extract(ps_big)
                tail_hit = any('超长尾段校验册10001' in q['text'] and q.get('mandatory') for q in rq_big)
                tail_in_parts = any('超长尾段校验册10001' in p['text'] for p in ps_big)
                return all(x[1] for x in cont_ok) and tail_hit and tail_in_parts, (cont_ok, tail_hit, len(ps_big))
            check('N11', 'new', 'R4-G6: 续表首项(商务业绩/项目业绩/项目团队)均3行100分 + 单段第10001字后关键条款可定位提取', _r4_g6)

            # ---- R4-G7: Pure negation / 但 turn / 且 joining unrelated negation + positive + misreport sync across export/summary ----
            def _r4_g7():
                txt = '\n'.join([
                    '第二章 资格条件',
                    '本项目不要求投标人在本市注册，外地企业可参与。',
                    '无需提供样品，但投标人必须在本市注册。',
                    '本项目无需提供样品且要求投标人在本市注册。',
                ])
                _, g7_c = call('/jobs', form({'type': 'compliance', 'title': 'R4-G7否定与且', 'rule_set': '政府采购'}, [('files', 'g7.txt', txt.encode())]))
                g7_c = wait_job(g7_c['id'])
                reg = [f for f in g7_c['result']['findings'] if f['rule'] == 'REGION-001']
                ok_detect = len(reg) == 2 and all(f['verdict'] == '确定违规' for f in reg)
                # Mark both as 误报 -> check detail, summary, MD export, CSV export all consistent
                for f in reg:
                    call(f'/jobs/{g7_c["id"]}/action/review', {'id': f['id'], 'review': '误报', 'note': '人工确认误报'})
                _, ch = call('/chat', {'source': g7_c['id'], 'action': 'summary', 'text': '总结这个项目'})
                _, md_bytes = call(f'/jobs/{g7_c["id"]}/export/md', raw=True)
                _, csv_bytes = call(f'/jobs/{g7_c["id"]}/export/csv', raw=True)
                md_txt = md_bytes.decode('utf-8')
                csv_txt = csv_bytes.decode('utf-8')
                ok_sync = ('确定违规 0 条' in ch['messages'][-1]['text']
                           and '确定违规 0 条' in md_txt
                           and '误报' in csv_txt)
                return ok_detect and ok_sync, (len(reg), ch['messages'][-1]['text'][:100])
            check('N12', 'new', 'R4-G7: 纯否定排除、但/且连接无关否定不掩盖线索，误报后摘要与MD/CSV导出一致', _r4_g7)

        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            mock.close()

    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--target-dir', default=str(Path(__file__).parent.resolve()))
    parser.add_argument('--json', dest='json_out', default='')
    parser.add_argument('--continue-on-error', action='store_true')
    args = parser.parse_args()

    results = run_suite(Path(args.target_dir).resolve(), continue_on_error=args.continue_on_error)
    passed = sum(1 for r in results if r['passed'])
    failed = len(results) - passed
    fixed_p = sum(1 for r in results if r['suite'] == 'fixed' and r['passed'])
    fixed_t = sum(1 for r in results if r['suite'] == 'fixed')
    new_p = sum(1 for r in results if r['suite'] == 'new' and r['passed'])
    new_t = sum(1 for r in results if r['suite'] == 'new')
    print(f'\nSUMMARY: total={passed}/{len(results)} (fixed={fixed_p}/{fixed_t}, new={new_p}/{new_t}, failed={failed})')
    if args.json_out:
        Path(args.json_out).write_text(json.dumps({
            'target_dir': str(Path(args.target_dir).resolve()),
            'total': len(results), 'passed': passed, 'failed': failed,
            'fixed_passed': fixed_p, 'fixed_total': fixed_t,
            'new_passed': new_p, 'new_total': new_t,
            'results': results,
        }, ensure_ascii=False, indent=2), encoding='utf-8')
    sys.exit(0 if failed == 0 else 1)


if __name__ == '__main__':
    main()
