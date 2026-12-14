"""Document normalization, review, bidding, scheduling and output generation."""
from __future__ import annotations

import csv
import datetime as dt
from decimal import Decimal, InvalidOperation
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from collections import Counter
from typing import NamedTuple
from pathlib import Path

from contract_rules import BY_UNIT, parse_conditions, subject_in, subject_match
from bid_fields import (DATE, FactIndex, extract_date_mentions, extract_money_mentions)

import pymupdf as fitz
from docx import Document
from openpyxl import Workbook, load_workbook
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import Paragraph, SimpleDocTemplate
from xml.sax.saxutils import escape

MAX_BYTES = 40 * 1024 * 1024
MAX_EXPANDED = 100 * 1024 * 1024
MAX_FILES = 80
MAX_PAGES = 200
RULE_NAMES = [
    ('SCALE','企业规模门槛','L1','AB','500强|行业前[十名]'),
    ('AGE','成立时间年限','L1','ABE','成立(?:满|不低于)|连续经营[一二三四五六七八九十0-9]'),
    ('CAPITAL','注册资本与资本规模','L1','ABE','(?:注册资本|净资产|实缴资本|注册资金).{0,12}(?:至少|不少于|不低于|以上|超过)'),
    ('FINANCE','纳税、营收财务指标','L1','ABE','纳税.{0,5}[Aa]级|(?:营业收入|营收|销售额).{0,8}(?:不少于|不低于|超过)'),
    ('REGION','地域歧视与地方保护','L1','ABCE','(?:本市|本区|本省|当地|本地).{0,6}(?:注册|企业|业绩|户籍)|(?:注册地|所在地).{0,7}(?:本市|本区|本省)'),
    ('BRAND','品牌指定与产品倾向性','L2','AC','指定品牌|(?:必须|仅限|指定).{0,12}(?:华为|思科|微软|联想|阿里云)'),
    ('IP','专利与知识产权强制','L2','ABC','(?:必须|须).{0,10}(?:自主知识产权|自主专利)'),
    ('PERF','业绩不合理','L2','ABE','本地业绩|央企业绩|指定客户业绩'),
    ('STAFF','人员资质歧视性要求','L2','ABC','985|211|双一流|本地户籍'),
    ('CERT','非必要认证资质','L2','ABE',r'ISO\s?\d{4,5}|CMMI\s?\d'),
    ('EXCL','排他性强制约束词汇','L2','ABEF','唯一供应商|仅限于|独家授权'),
    ('ENTITY','供应商身份限制','L1','AE','不接受(?:联合体|代理商|经销商|小微企业)|仅限生产厂家'),
    ('SCORE','评分项倾向性违规','L2','B','(?:当地|本地|本市)企业.{0,8}(?:加分|得分)'),
    ('CONTRACT','商务霸王条款与权责不对等','L2','D','最终解释权|无限责任|单方解释权|无限赔偿'),
    ('PRICE','价格与废标条款违规','L2','BF','一票否决|禁止.{0,8}报价澄清|自动废标'),
    ('PROC','程序时限与日期','L3','*',''),
    ('QUANT','评分因素未细化量化','L3','B','横向比较|酌情给分|综合判断'),
    ('STRUCT','评分合计与章节完整性','L3','*',''),
    ('DUP','资格条件与评分项重复设置','L3','AB',''),
    ('RATIO','主观分占比','L3','B',''),
    ('BAND','评分分档区间','L3','B',''),
]
BUILTIN_RISKS = [
    ('签章缺失','废标否决','高','商务','签字|盖章|签章','逐项核对签字位置和公章。'),
    ('保证金与保函不符','废标否决','高','财务','保证金|保函','核对金额、到账期限及保函有效期。'),
    ('投标有效期不符','废标否决','高','商务','投标有效期','向编制人员确认有效期。'),
    ('证书即将或已经过期','资格业绩','高','资质','证书|资质|营业执照','核对投标日有效版本和主体。'),
    ('业绩证明口径不符','资格业绩','中','资质','类似业绩|同类合同|验收','逐份核对服务范围、时间和签章。'),
    ('报价超过限价','报价成本','高','造价','限价|控制价','单独核对投标函、报价表和限价。'),
    ('付款条件影响现金流','商务合同','中','财务','预付款|付款|结算','按合同节点测算现金流。'),
    ('交付排期过紧','工期进度','中','项目管理','工期|交付|服务期','核对资源、工序及验收前置条件。'),
    ('实质性指标偏离','技术方案','高','技术','★|▲|不得偏离','建立逐条响应表，确认技术证据。'),
    ('履约安全要求','安全环保','中','施工技术','安全生产|安全环保','核对安全方案与证照。'),
    ('数据处理责任','法律合规','中','法务','数据安全|保密|隐私','核对合同义务及处理范围。'),
    ('验收文件缺失','履约实施','中','项目管理','验收|交付清单','冻结交付清单及验收责任人。'),
]
CATEGORIES = ['资质证书','业绩证明','人员证书','技术参数','施工方案与工法','常用文案','历史标书','荣誉奖项','企业档案','未分类']
NATURES = ['证明原件','已签合同','企业档案','参考文案','历史招标要求']
PROOF_NATURES = {'证明原件','已签合同'}
PLACEHOLDER_BASIS = {'','待核验','按采购场景复核规则的正式依据','规则库内部线索，提交业务复核'}
NEGATION = r'(?:暂无|尚未|未取得|未提供|未办理|缺少|缺失|不具备|无法提供|后续补交|暂缺|待补办)'
COMPLIANCE_NEGATION = r'(?:不要求|不得要求|无需|不限制|不限于|不以.{0,10}为条件|外地企业可参与|外地供应商可参与|均可参与|不得限制|禁止.{0,6}限制|非强制|示例|例如)'
FORM = [
    ('签字盖章','签字|盖章|签章'),('授权','授权委托|授权代表'),('有效期','投标有效期'),
    ('保证金','保证金|保函'),('份数','正本|副本|份数'),('密封','密封|封装'),
    ('偏离表','偏离表'),('信用承诺','信用承诺|信用查询')
]

def decode(raw):
    for encoding in ('utf-8-sig','gb18030','utf-16'):
        try:
            return raw.decode(encoding)
        except UnicodeError:
            pass
    return raw.decode('utf-8', errors='replace')


def run_process(args, timeout=25):
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, check=True)


# Interpret a scoring table by column roles. Criteria may contain other scores.
_HEADER = {
    'label':r'评分(?:项(?:目)?|内容|因素|指标|名称)|评审(?:项目|项|因素|内容|指标)|指标(?:名称)?|项目名称|项目|评标因素|考核内容',
    'points':r'(?:最高|最大|对应|标准|项|总)?(?:分值|满分|分数|得分|评分分值|分)(?:[（(]分[）)])?',
    'criteria':r'(?:评分|评审|评标|打分|计分|得分)(?:标准|办法|细则|规则|依据|说明|要求)|备注|具体要求',
    'lot':r'标段(?:名称|编号)?|包号|分包|包件',
}
def _column(value):
    name=re.sub(r'[\s:：]','',value)
    return next((k for k,p in _HEADER.items() if re.fullmatch(p,name)),None)

def _table_line(add, values, headers, location):
    vals=[re.sub(r'\s+',' ',str(v or '').strip()) if v!=0 else '0' for v in values]
    if not any(vals):
        return headers
    roles=[_column(v) for v in vals]
    if 'points' in roles and ('label' in roles or 'criteria' in roles):
        add(' ｜ '.join(vals),cell=location)
        return vals
    if not headers or len(vals)!=len(headers):
        add(' ｜ '.join(vals),cell=location)
        return headers
    roles=[_column(h) for h in headers]
    enriched=[v+'分' if role=='points' and re.fullmatch(r'\d+(?:\.\d+)?',v) else v
              for v,role in zip(vals,roles)]
    add(' ｜ '.join(enriched),cell=location,
        extra={'table_headers':headers,'table_row':dict(zip(headers,vals))})
    return headers

def _score_cells(part):
    cells=part.get('table_row') or {}
    grouped={}
    for h,v in cells.items():
        role=_column(h)
        if role and v:
            grouped.setdefault(role,[]).append(v.strip())
    if not cells or not any(_column(h)=='points' for h in cells):
        return None
    if re.search(r'^(?:总计|合计|小计|总分)', ''.join(grouped.get('label',[]))) or any(
            re.fullmatch(r'(?:总计|合计|小计|总分)[：:]?',v) for v in cells.values()):
        return {}
    labels=grouped.get('label',[])
    points=grouped.get('points',[])
    criteria='；'.join(grouped.get('criteria',[]))
    if len(labels)!=1 or len(points)!=1 or not re.fullmatch(r'\d{1,3}(?:\.\d+)?\s*分?',points[0]):
        return {'error':'评分项名称或分值缺失、重复或不明确'}
    score=float(points[0].rstrip('分'))
    if not 0 < score <= 100:
        return {'error':'分值不在可自动确认范围'}
    return dict(text=labels[0],points=score,criteria=criteria or labels[0])


def normalize(name, raw, budget=None, depth=0):
    if budget is None:
        budget = [0, 0]
    budget[0] += len(raw)
    budget[1] += 1
    if budget[0] > MAX_EXPANDED or budget[1] > MAX_FILES or depth > 3:
        raise ValueError('文件包超过展开资源限额')
    suffix = Path(name).suffix.lower()
    out = []
    errors = []
    if suffix in ('.rar','.7z'):
        if not shutil.which('bsdtar'):
            raise ValueError('请安装具备 RAR/7z 支持的 bsdtar')
        with tempfile.TemporaryDirectory() as tmp:
            archive=Path(tmp)/('source'+suffix)
            archive.write_bytes(raw)
            listing=decode(run_process(['bsdtar','-tf',str(archive)]).stdout).splitlines()
            for entry in listing[:MAX_FILES]:
                if entry.endswith('/') or not entry.strip():
                    continue
                remaining=max(0,MAX_EXPANDED-budget[0])
                with subprocess.Popen(['bsdtar','-xOf',str(archive),'--',entry],
                                      stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as command:
                    try:
                        # The cap bounds Total output independently of archive metadata.
                        import selectors
                        import time
                        payload=bytearray()
                        until=time.monotonic()+20
                        with selectors.DefaultSelector() as selector:
                            selector.register(command.stdout,selectors.EVENT_READ)
                            while selector.select(max(0,until-time.monotonic())):
                                chunk=os.read(command.stdout.fileno(),min(65536,remaining+1-len(payload)))
                                if not chunk:
                                    break
                                payload.extend(chunk)
                                if len(payload)>remaining:
                                    raise ValueError('解包超限')
                            else:
                                raise ValueError('解包超时')
                        if command.wait(timeout=2):
                            raise ValueError('压缩条目提取失败')
                        pieces,warnings=normalize(Path(entry).name,bytes(payload),budget,depth+1)
                        out.extend(pieces);errors.extend(warnings)
                    except (ValueError,subprocess.SubprocessError) as exc:
                        command.kill()
                        errors.append(f'{Path(entry).name}：{exc}')
            return out,errors
    if suffix == '.zip':
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            for entry in archive.infolist():
                if entry.is_dir() or '__MACOSX' in entry.filename:
                    continue
                if budget[0] + entry.file_size > MAX_EXPANDED:
                    errors.append('解包超限，后续文件未解析')
                    break
                try:
                    parts, notes = normalize(Path(entry.filename).name, archive.read(entry), budget, depth + 1)
                    out.extend(parts)
                    errors.extend(notes)
                except Exception as exc:
                    errors.append(f'{Path(entry.filename).name}：{exc}')
        return out, errors
    if suffix in ('.docx','.xlsx'):
        with zipfile.ZipFile(io.BytesIO(raw)) as container:
            if sum(x.file_size for x in container.infolist()) > MAX_EXPANDED:
                raise ValueError('Office 文件展开超限')
    def add(text, page=None, cell=None, extra=None):
        text = text.strip()
        if not text:
            return
        max_seg = 9500
        if len(text) <= max_seg:
            item = {'file':name,'text':text,'page':page,'cell':cell,'line':len(out)+1}
            if extra:
                item.update(extra)
            out.append(item)
            return
        # Split >9500-char single paragraph into contiguous sub-segments so tail clauses are never silently dropped
        orig_line = len(out) + 1
        pos = 0
        part_idx = 1
        while pos < len(text):
            end = min(len(text), pos + max_seg)
            if end < len(text):
                cut = max(text.rfind('。', pos, end), text.rfind('；', pos, end), text.rfind('\n', pos, end))
                if cut > pos + 2000:
                    end = cut + 1
            chunk = text[pos:end].strip()
            if chunk:
                item = {'file':name,'text':chunk,'page':page,'cell':cell or f'段 {orig_line}-{part_idx}','line':len(out)+1,'orig_line':orig_line,'split_part':part_idx}
                if extra:
                    item.update(extra)
                out.append(item)
                part_idx += 1
            pos = end
    if suffix == '.docx':
        from docx.table import Table
        from docx.text.paragraph import Paragraph as DocParagraph
        doc = Document(io.BytesIO(raw))
        prev_headers = []
        for element in doc.element.body:
            if element.tag.endswith('}p'):
                txt = DocParagraph(element, doc._body).text
                if txt.strip():
                    prev_headers = []
                add(txt)
            elif element.tag.endswith('}tbl'):
                tbl_rows = Table(element, doc._body).rows
                header_cells = prev_headers
                for row_index, row in enumerate(tbl_rows, 1):
                    vals = []
                    prev_tc = None
                    for cell in row.cells:
                        # Keep merged cell grid positions; do not shift later columns.
                        vals.append(cell.text if cell._tc is not prev_tc else '')
                        prev_tc = cell._tc
                    header_cells = _table_line(add, vals, header_cells, f'表格行 {row_index}')
                prev_headers = header_cells
    elif suffix == '.xlsx':
        workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        try:
            for sheet in workbook:
                header_cells = []
                for i, row in enumerate(sheet.iter_rows(values_only=True), 1):
                    if i > 10000 or len(out) >= 15000:
                        errors.append(f'{sheet.title}：行数超过解析限额（第 {i} 行起未解析）')
                        break
                    vals = [str(v).strip() if v is not None else '' for v in row]
                    header_cells = _table_line(add, vals, header_cells, f'{sheet.title}!A{i}')
        finally:
            workbook.close()
    elif suffix == '.pdf':
        with fitz.open(stream=raw, filetype='pdf') as doc:
            if len(doc) > MAX_PAGES:
                errors.append(f'文档共 {len(doc)} 页，仅解析前 {MAX_PAGES} 页（第 {MAX_PAGES+1}–{len(doc)} 页未检查）')
            for index in range(min(len(doc),MAX_PAGES)):
                page = doc[index]
                value = page.get_text()
                meaningful = re.sub(r'[\s\-—_第页共0-9/·.]+', '', value)
                has_images = bool(page.get_images())
                if not value.strip() or (len(meaningful) < 4 and has_images):
                    if not has_images and not value.strip():
                        errors.append(f'第 {index+1} 页为空白页（无文本层且无图像）')
                        continue
                    if not shutil.which('tesseract'):
                        errors.append(f'第 {index+1} 页疑似扫描页（有效文字不足）且未找到 OCR')
                        continue
                    try:
                        with tempfile.TemporaryDirectory() as tmp:
                            path = str(Path(tmp)/'page.png')
                            page.get_pixmap(matrix=fitz.Matrix(1.5,1.5)).save(path)
                            lang = os.getenv('BID_OCR_LANG','chi_sim+eng')
                            tsv = decode(run_process(['tesseract',path,'stdout','-l',lang,'tsv']).stdout)
                            confs, words = [], []
                            for tline in tsv.splitlines()[1:]:
                                cols = tline.split('\t')
                                if len(cols) >= 12 and cols[11].strip():
                                    words.append(cols[11].strip())
                                    try:
                                        cv = float(cols[10])
                                        if cv >= 0:
                                            confs.append(cv)
                                    except ValueError:
                                        pass
                            ocr_text = decode(run_process(['tesseract',path,'stdout','-l',lang]).stdout)
                            if ocr_text.strip():
                                value = ocr_text
                                avg_conf = round(sum(confs)/len(confs), 1) if confs else 0.0
                                if avg_conf and avg_conf < 65:
                                    errors.append(f'第 {index+1} 页 OCR 低置信度（{avg_conf}%），必须人工核对')
                                else:
                                    errors.append(f'第 {index+1} 页使用 OCR（置信度 {avg_conf}%），需核对')
                            else:
                                errors.append(f'第 {index+1} 页 OCR 未识别出有效文字')
                    except (subprocess.SubprocessError, OSError):
                        errors.append(f'第 {index+1} 页 OCR 失败')
                for line in value.splitlines():
                    add(line,index+1)
    elif suffix in ('.doc','.xls'):
        if not shutil.which('soffice'):
            raise ValueError('需要 LibreOffice 进行旧格式转换')
        target = {'.doc':'docx','.xls':'xlsx'}[suffix]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/('source'+suffix)
            path.write_bytes(raw)
            run_process(['soffice',f'-env:UserInstallation={(Path(tmp)/"lo-profile").as_uri()}',
                         '--headless','--convert-to',target,'--outdir',tmp,str(path)])
            parts, notes = normalize(str(Path(name).with_suffix('.'+target)),(Path(tmp)/('source.'+target)).read_bytes(),budget,depth+1)
            return parts, notes
    elif suffix in ('.txt','.md','.csv'):
        for line in decode(raw).splitlines()[:15000]:
            add(line)
    else:
        raise ValueError(f'当前部署不支持 {suffix}')
    return out, errors


SHARED_LOT_RE = r'(?:两包共用|各包共用|各包通用|通用标段|所有标段(?:适用|通用)|适用于?(?:全部|所有|各)标段|第[一二三四五1-5]包(?:与|和|及|、)第[一二三四五1-5]包)'
ZONE = {'B':r'评标|评审|评分','A':r'资格|供应商条件','F':r'废标|否决|无效投标',
        'C':r'采购需求|技术要求|服务要求','D':r'合同','E':r'前附表|投标人须知','X':r'响应格式|投标文件格式|招标公告'}
HEADING = r'^(?:#{1,6}\s+|第[一二三四五六七八九十百〇零0-9]+[章篇部分卷]\s*|[一二三四五六七八九十]+[、．.]\s*)'
LOT = r'(?:第[一二三四五六七八九十0-9]+(?:标段|包|标|段)|[A-Za-z](?:标段|包|标|段)|标段[一二三四五六七八九十0-9A-Za-z]+)'
SCORE = r'(?:[\d.]+[、.)．]\s*)?([^：:，,；;。｜|（）()\s0-9]{2,28})[：:\s（(｜|]*(\d{1,3}(?:\.\d+)?)\s*分'


def route(parts):
    sections = []
    prior = None
    section, zone, lot = '未识别章节','X','通用'
    for n, item in enumerate(parts,1):
        text = item['text']
        if item['file'] != prior:
            section, zone, lot = '未识别章节','X','通用'
            prior = item['file']
        is_heading = bool(re.match(HEADING,text))
        if re.search(SHARED_LOT_RE, text[:48]):
            lot = '通用'
        elif is_heading or len(text) <= 40 or re.match(r'^\s*' + LOT + r'(?:[\s：:（(，,]|$)', text):
            lot_hit = re.search(LOT, text[:40])
            if lot_hit and (is_heading or len(text) <= 28 or re.match(r'^\s*' + LOT + r'(?:[\s：:（(，,]|$)', text)):
                lot = lot_hit[0]
        if is_heading or len(text) <= 32:
            matched = next((key for key, pattern in ZONE.items() if re.search(pattern,text[:32])), None)
            if matched and (is_heading or len(text) <= 18):
                section, zone = text[:80],matched
                sections.append({'name':section,'zone':zone,'lot':lot,'evidence':f'E{n}'})
        lot_cell=next((v for h,v in item.get('table_row',{}).items() if _column(h)=='lot'),None)
        if lot_cell and re.fullmatch(LOT,lot_cell):
            lot=lot_cell
        item.update(id=f'E{n}',section=section,zone=zone,lot=lot)
    return sections


def sentences(part):
    return [x.strip() for x in re.split(r'[。；;]\s*',part['text']) if x.strip()]


def date_in(text):
    matches=extract_date_mentions(text)
    if not matches:
        return ''
    return (matches[0]['iso']+' '+matches[0]['time']).strip()


def extract(parts):
    kinds = {'资格门槛':r'(投标人|供应商).{0,10}(?:须|必须|应|不[得能])|不接受联合体|独立法人|具备.{1,25}资质|独立承担民事责任',
             '技术要求':r'★|▲|交付清单|(?:须|必须|应当).{0,12}(?:交付|提供技术)',
             '否决条款':r'无效投标|投标无效|否决投标|作废标|视为废标|按无效处理|作无效处理|不予受理',
             '材料清单':r'营业执照|资质证书|业绩证明|(?:须|应)提交|(?:须|应)提供',
             '响应格式':r'报价表|偏离表|正本|签字|盖章|响应格式'}
    facts = {'project':'','buyer':'','budget':'','deposit':'','deadline':'','signup_deadline':'','qa_deadline':'','duration':'','number':'','method':''}
    lot_facts = {}
    index = FactIndex()
    table_notes = []
    table_scores = {}
    requirement, scores = [],[]
    seen = set()
    for part in parts:
        part_lot = part.get('lot','通用')
        if part_lot != '通用':
            lot_facts.setdefault(part_lot, {})
        cell_score = _score_cells(part)
        if cell_score and part.get('split_part',1)==1:
            if cell_score.get('error'):
                table_notes.append(f'{part["id"]} {part.get("cell","")}：{cell_score["error"]}，请人工核对评分表')
            else:
                key=(part_lot,'score',cell_score['text'])
                if key in seen:
                    if table_scores.get(key)!=cell_score:
                        table_notes.append(f'{part["id"]} {part_lot}同名评分项「{key[-1]}」存在不同分值或条件，未重复累计，请核对')
                else:
                    table_scores[key]=cell_score
                    scores.append(dict(id=f'S{len(scores)+1}',kind='评分项',evidence=part['id'],lot=part_lot,**cell_score))
                    seen.add(key)
        for line in sentences(part):
            for prop, pattern in {
                'project':r'(?:项目名称|采购项目名称)[：:]\s*(.+)',
                'buyer':r'(?:采购人|招标人)[：:]\s*(.+)',
                'duration':r'(?:服务期|工期|交付期)[：:]\s*(.+)',
                'number':r'(?:项目编号|招标编号|采购编号)[：:]\s*(.+)',
                'method':r'(?:采购方式|招标方式)[：:]\s*(.+)'}.items():
                match = re.search(pattern,line)
                if match:
                    val = match.group(1).strip()
                    if not facts[prop]:
                        facts[prop] = val
                    if part_lot != '通用' and prop == 'duration':
                        lot_facts[part_lot].setdefault('duration', val)
            if cell_score is None:
                index.add(part_lot,line,part['id'])

            for label, pattern in kinds.items():
                if re.search(pattern,line) and (part_lot,label,line) not in seen:
                    seen.add((part_lot,label,line))
                    requirement.append(dict(id=f'R{len(requirement)+1}',kind=label,text=line,evidence=part['id'],
                                            lot=part_lot,
                                            mandatory=bool(re.search(r'★|▲|无效投标|投标无效|否决投标|按无效处理|作无效处理',line))))
            if cell_score is None and (part['zone'] == 'B' or '总分' in line or '评分' in line):
                matches = list(re.finditer(SCORE,line))
                for i, match in enumerate(matches):
                    label = match[1].removeprefix('其中').strip()
                    points = float(match[2])
                    lot_key = (part_lot, 'score', label)
                    if label in ('总分','最高','得','满分','合计','分值','评分项') or label.startswith(('最高','每份','每出具','每提供','共','合计')) or not 0 < points <= 100 or lot_key in seen:
                        continue
                    criteria = line[match.end():].strip('，,:：。｜| ')
                    scores.append(dict(id=f'S{len(scores)+1}',kind='评分项',text=label,points=points,
                                       criteria=criteria or line,evidence=part['id'],lot=part_lot))
                    seen.add(lot_key)
                    break
    index.resolve(facts,lot_facts)
    if table_notes or index.warnings:
        facts['review_notes']=(table_notes+index.warnings)[:80]
    if table_notes:
        facts['score_status']='待核'
    lot_totals = {}
    for s in scores:
        lk = s.get('lot','通用')
        lot_totals[lk] = round(lot_totals.get(lk, 0.0) + s['points'], 2)
    if lot_facts or len(lot_totals) > 1 or (len(lot_totals) == 1 and '通用' not in lot_totals):
        for lk, tot in lot_totals.items():
            if lk != '通用':
                lot_facts.setdefault(lk, {})['score_total'] = tot
        if lot_totals:
            facts['lots'] = lot_totals
        if lot_facts:
            facts['lot_details'] = lot_facts
    trunc = []
    if len(requirement) > 550:
        trunc.append(f'提取要件共 {len(requirement)} 条，超出上限 550 条，第 551–{len(requirement)} 条未纳入')
    if len(scores) > 150:
        trunc.append(f'提取评分项共 {len(scores)} 条，超出上限 150 条，第 151–{len(scores)} 条未纳入')
    if trunc:
        facts['truncation_notes'] = trunc
    return facts, requirement[:550], scores[:150]


def verify_quote(parts, ref, quote, strict_ref=True, allowed_lot=None):
    """Unified Quote Verification Gate: strict_ref requires explicit ref and forbids cross-part/cross-lot jumps."""
    q = str(quote or '').strip()
    if len(q) < 4:
        return None, ''
    by_ref = {p['id']: p for p in parts}
    norm = lambda s: re.sub(r'\s+', '', s)
    nq = norm(q)
    if strict_ref:
        if not ref:
            return None, ''
        part = by_ref.get(ref)
        if not part:
            return None, ''
        if allowed_lot and part.get('lot','通用') not in (allowed_lot, '通用'):
            return None, ''
        if q in part['text'] or (len(nq) >= 6 and nq in norm(part['text'])):
            return part['id'], q
        return None, ''
    pool = [p for p in parts if not allowed_lot or p.get('lot','通用') in (allowed_lot, '通用')]
    for part in pool:
        if q in part['text'] or (len(nq) >= 6 and nq in norm(part['text'])):
            return part['id'], q
    return None, ''


def parse_money_decimal(text):
    """Parse monetary value into exact Decimal yuan."""
    m = re.search(r'(\d+(?:,\d{3})*(?:\.\d+)?)\s*(亿元|万元|万|元)', str(text or ''))
    if not m:
        return None
    try:
        val = Decimal(m.group(1).replace(',', ''))
    except InvalidOperation:
        return None
    unit = m.group(2)
    if unit == '亿元':
        return val * Decimal('100000000')
    if unit in ('万元', '万'):
        return val * Decimal('10000')
    return val


def verify_anchors(text, valid_ids=None, valid_asset_ids=None, valid_job_ids=None, parts_by_id=None, expected_lot=None, valid_doc_versions=None, assets_by_id=None):
    """Exact Decimal money, full ISO date, field-type, lot, version & ACL citation verifier."""
    s = str(text or '')
    invalid = []
    found_e = re.findall(r'\[(E\d+)\]', s)
    if valid_ids is not None:
        invalid.extend(f'[{x}]' for x in found_e if x not in valid_ids)
    found_assets = re.findall(r'(?:《[^》]{1,80}》\[|\[资产[:：\s]*)([A-Za-z0-9_-]{4,32})\]', s)
    if valid_asset_ids is not None:
        invalid.extend(f'[资产:{x}]' for x in found_assets if x not in valid_asset_ids)
    found_jobs = re.findall(r'\[项目\s+([a-f0-9]{6,32})\]', s)
    if valid_job_ids is not None:
        invalid.extend(f'[项目 {x}]' for x in found_jobs if x not in valid_job_ids)
    found_vers = re.findall(r'\[版本[:：\s]*([A-Za-z0-9_.\-]+)\]', s)
    if valid_doc_versions is not None:
        invalid.extend(f'[版本:{v}]（非当前有效文档版本）' for v in found_vers if v not in valid_doc_versions)

    fact_mismatches = []
    parts_by_id = parts_by_id or {}
    assets_by_id = assets_by_id or {}
    for seg in re.split(r'[。；;\n]+', s):
        seg = seg.strip()
        if not seg:
            continue
        cited_raw = re.findall(r'\[(E\d+)\]', seg)
        cited = [eid for eid in cited_raw if eid in parts_by_id]
        missing = [eid for eid in cited_raw if eid not in parts_by_id]
        invalid.extend(f'[{eid}] 缺少适用原文' for eid in missing)
        assets = re.findall(r'(?:《[^》]{1,80}》\[|\[资产[:：\s]*)([A-Za-z0-9_-]{4,32})\]', seg)
        sources = [parts_by_id[eid] for eid in cited] + [assets_by_id[a] for a in assets if a in assets_by_id]
        seg_money = extract_money_mentions(seg)
        if re.search(r'[壹贰叁肆伍陆柒捌玖拾佰仟一二三四五六七八九十百千零〇两][壹贰叁肆伍陆柒捌玖拾佰仟一二三四五六七八九十百千零〇两万亿]*[元圆]',seg):
            fact_mismatches.append(f'「{seg[:40]}」文字金额待人工核对')
        seg_dates = extract_date_mentions(seg)
        if len(seg_dates) < len(re.findall(DATE, seg)):
            fact_mismatches.append(f'「{seg[:40]}」含无效日期')
        # Time-only or partial timestamps must not inherit support from a date-only anchor.
        remaining = re.sub(DATE, '', seg)
        if (re.search(r'(?:截止|开标|报名|递交|日期|时间)', seg)
                and re.search(r'\d{1,2}\s*(?:[:：]\d{2}|[时点]|\s*月\s*\d{1,2}\s*日)', remaining)):
            fact_mismatches.append(f'「{seg[:40]}」日期或时刻不完整，需核对原文')
        quantities = list(re.finditer(r'(?<!\d)(\d+(?:\.\d+)?)\s*(个自然日|个工作日|天|盒|套|台|份|%|分)(?!\d)', seg))
        if not sources:
            if seg_money or seg_dates or quantities:
                fact_mismatches.append(f'「{seg[:40]}」缺少有效原文引用，不得作为确定事实（待核）')
            continue

        # Distractor 2 & 3: cross-lot citation check (both explicit expected_lot and lot mentioned in seg) + doc_version check
        seg_lots = [] if re.search(SHARED_LOT_RE, seg) else list(dict.fromkeys(re.findall(LOT, seg)))
        target_lot = expected_lot if (expected_lot and expected_lot != '通用') else (seg_lots[0] if len(seg_lots) == 1 else None)
        if target_lot:
            for eid in cited:
                plot = parts_by_id[eid].get('lot', '通用')
                if plot not in (target_lot, '通用'):
                    fact_mismatches.append(f'[{eid}] 属于{plot}，不能作为{target_lot}依据')
        if valid_doc_versions is not None:
            for eid in cited:
                dv = parts_by_id[eid].get('doc_version')
                if dv and dv not in valid_doc_versions:
                    fact_mismatches.append(f'[{eid}] 属于旧版文档（{dv}），不能作为当前版本依据')
        texts = [item.get('text', '') for item in sources]
        label = ','.join([f'[{eid}]' for eid in cited] + [f'[资产:{aid}]' for aid in assets])
        # Parse each source separately so a label cannot leak across paragraphs.
        src_money = [m for t in texts for m in extract_money_mentions(t)]
        src_dates = [d for t in texts for d in extract_date_mentions(t)]
        for claim in seg_money:
            values = {(m['yuan'], m['op']) for m in src_money
                      if claim['field'] == 'generic' or m['field'] == claim['field']}
            if (claim['yuan'], claim['op']) not in values:
                fact_mismatches.append(f'金额「{claim["raw"]}」与 {label} 原文数值、比较符或字段不一致')
            elif len(values) != 1:
                fact_mismatches.append(f'{label} 金额存在多个候选值，无法唯一核验')
        for claim in seg_dates:
            dates = [d for d in src_dates if claim['field'] == 'generic' or d['field'] == claim['field']]
            if not dates or {d['iso'] for d in dates} != {claim['iso']}:
                fact_mismatches.append(f'日期「{claim["raw"]}」与 {label} 原文日期或字段不一致，或来源冲突')
            elif claim['time'] and {d['time'] for d in dates} != {claim['time']}:
                fact_mismatches.append(f'时刻「{claim["time"]}」缺少 {label} 原文支持或来源冲突')
        for qm in quantities:
            num_s, unit_s = qm.groups()
            if not any(Decimal(m[1]) == Decimal(num_s) and m[2] == unit_s
                       for t in texts for m in qm.re.finditer(t)):
                fact_mismatches.append(f'数量「{qm.group(0)}」与 {label} 原文不一致')

    all_bad = list(dict.fromkeys(invalid + fact_mismatches))
    status = '已核验' if not all_bad else '待核'
    return {'found': found_e + found_assets + found_jobs + found_vers, 'invalid': all_bad,
            'fact_mismatches': fact_mismatches, 'status': status, 'ok': not all_bad}


def is_proof_asset(item):
    """Strict metadata whitelist: only explicitly tagged proof/signed-contract assets qualify."""
    return item.get('nature') in PROOF_NATURES and item.get('category') != '历史标书'


def filter_assets(assets, profile=None, verified_only=False, proof_only=False, category=None):
    """Shared asset filter across scoring, recommendations, and RAG Q&A."""
    out = []
    for a in assets:
        if a.get('archived') or a.get('status') != '已入库' or not is_current(a):
            continue
        if profile and a.get('profile') != profile:
            continue
        if verified_only and not a.get('verified'):
            continue
        if proof_only and not is_proof_asset(a):
            continue
        if category and a.get('category') != category:
            continue
        out.append(a)
    return out


NOISE_CODE_RE = re.compile(r'(?:项目编号|招标编号|采购编号|标段编号|设备型号|产品型号|规格型号|型号)[：:\s]*[A-Za-z0-9\-_/]+', re.I)
CONTRACT_ID_RE = re.compile(r'(?:合同编号|合同号|协议编号)[：:\s]*([A-Za-z0-9][A-Za-z0-9\-_/]{2,31})', re.I)
SCAN_MARKER_RE = re.compile(r'[（(【\[]?(?:扫描件|复印件|电子扫描件|原件扫描|扫描副本|副本|原件|重复件|附件\d*)[）)】\]]?')


def _strip_noise_codes(text):
    return NOISE_CODE_RE.sub('', str(text or ''))


def _normalize_contract_fp(text):
    s = _strip_noise_codes(text)
    s = SCAN_MARKER_RE.sub('', s)
    s = re.sub(r'[\s，,。；;：:、（）()【】\[\]《》"\'\-]+', '', s)
    return s[:200].lower()


def _contract_key(asset):
    text = asset.get('text', '') if isinstance(asset, dict) else str(asset or '')
    cleaned = _strip_noise_codes(text)
    m = CONTRACT_ID_RE.search(cleaned)
    if m:
        return 'no:' + m.group(1).upper()
    blob = (asset.get('file') or {}).get('blob') if isinstance(asset, dict) else None
    fp = _normalize_contract_fp(cleaned)
    if fp:
        return 'fp:' + fp
    if blob:
        return 'blob:' + blob
    return 'txt:' + re.sub(r'\s+', '', cleaned)[:200]


def supplement_requirements(parts, requirements, candidate):
    """Accept model candidates only when every quote passes Quote Verification Gate."""
    allowed={'资格门槛','技术要求','否决条款','材料清单','响应格式'}
    by_ref={part['id']:part for part in parts}
    prior={(row['kind'],row['text'],row['evidence']) for row in requirements}
    if not isinstance(candidate,list):
        return requirements
    for row in candidate[:70]:
        if not isinstance(row,dict):
            continue
        kind,quote,ref=row.get('kind'),str(row.get('quote','')).strip(),row.get('id')
        if kind not in allowed or not 6<=len(quote)<=360:
            continue
        verified_ref, verified_quote = verify_quote(parts, ref, quote)
        if not verified_ref:
            continue
        if (kind,verified_quote,verified_ref) in prior or any(r['kind']==kind and r['evidence']==verified_ref and verified_quote in r['text'] for r in requirements):
            continue
        part = by_ref[verified_ref]
        requirements.append({'id':f'R{len(requirements)+1}','kind':kind,'text':verified_quote,'evidence':verified_ref,
                             'lot':part.get('lot','通用'),
                             'mandatory':kind=='否决条款' or bool(re.search('★|▲|不予受理|无效投标|按无效处理',verified_quote)),
                             'origin':'模型摘录，原文已核验'})
        prior.add((kind,verified_quote,verified_ref))
    return requirements


def project_kind(title):
    if re.search('工程|施工|总承包|EPC|改造|项目建设',title,re.I):
        return '工程'
    if re.search('服务|培训|咨询|维保|运维|代理|监理|租赁',title):
        return '服务'
    if re.search('设备|物资|耗材|采购套件|产品',title):
        return '货物'
    return '自动'


def _extract_contract_date(text):
    """Only explicit signing dates are eligible. Ambiguity cannot establish a lower bound."""
    s = _strip_noise_codes(text)
    dates = set()
    for match in re.finditer(DATE + r'|(20\d{2})\s*年(?!\s*\d+\s*月)', s):
        before = s[max(0, match.start()-24):match.start()]
        after = s[match.end():match.end()+14]
        if not (re.search(r'(?:签订|签署|签约|订立)(?:合同)?(?:日期|时间|日)?[\s：:为是于]*$', before)
                or re.match(r'\s*(?:正式)?(?:签订|签署|签约|订立)', after)):
            continue
        year, month, day, _, _, _, only_year = match.groups()
        try:
            dates.add((dt.date(int(year or only_year), int(month or 1), int(day or 1)),
                       'year' if only_year else 'day'))
        except ValueError:
            return None, None
    return dates.pop() if len(dates) == 1 else (None, None)


def _extract_contract_year(text):
    d, _ = _extract_contract_date(text)
    return d.year if d else None


def _extract_contract_amount(text):
    """Do not substitute a guarantee, budget, payment or other unlabelled amount."""
    s = _strip_noise_codes(text)
    values = set()
    for match in re.finditer(r'(?:合同(?:总金额|金额|总价款?|价款|额|价)|签约合同价|'
                             r'(?:^|[，,；;。\n])\s*(?:金额|总价))'
                             r'[\s:：为是共计]*(?:人民币)?[\s¥￥]*'
                             r'(\d+(?:,\d{3})*(?:\.\d+)?\s*(?:亿元|万元|元))', s):
        values.add(parse_money_decimal(match.group(1)))
    return values.pop() if len(values) == 1 else None


def _split_contract_entries(item):
    """Split a text snippet into individual contract entries when multiple distinct contract IDs appear in one block."""
    text = item.get('text', '')
    cleaned = _strip_noise_codes(text)
    matches = list(CONTRACT_ID_RE.finditer(cleaned))
    if len(matches) <= 1:
        return [item]
    # Split by lines/semicolons/contract-id boundaries so each contract keeps its own date and amount
    out = []
    for idx, m in enumerate(matches):
        start = m.start()
        # Include preceding prefix up to previous newline/semicolon if first match or clean boundary
        if idx == 0:
            prev_cut = max(cleaned.rfind('\n', 0, start), cleaned.rfind('；', 0, start), cleaned.rfind(';', 0, start))
            seg_start = prev_cut + 1 if prev_cut >= 0 else 0
        else:
            prev_end = matches[idx - 1].end()
            prev_cut = max(cleaned.rfind('\n', prev_end, start), cleaned.rfind('；', prev_end, start), cleaned.rfind(';', prev_end, start), cleaned.rfind('。', prev_end, start))
            seg_start = prev_cut + 1 if prev_cut >= 0 else start
        seg_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(cleaned)
        if idx + 1 < len(matches):
            next_cut = max(cleaned.rfind('\n', m.end(), seg_end), cleaned.rfind('；', m.end(), seg_end), cleaned.rfind(';', m.end(), seg_end), cleaned.rfind('。', m.end(), seg_end))
            if next_cut > m.end():
                seg_end = next_cut + 1
        seg_text = cleaned[seg_start:seg_end].strip()
        out.append({**item, 'title': f"{item.get('title', item.get('id', '合同'))}#{m.group(1).upper()}", 'text': seg_text})
    return out


class _ContractCopy(NamedTuple):
    item: dict
    signed: tuple
    amount: Decimal | None
    subject: bool | None
    negative: bool
    missing: list
    excluded: list

    def preference(self):
        # A scan marker is not additional evidence. Equal proofs retain source order.
        scan = bool(re.search(r'扫描件|扫描副本|复印件|重复件|副本', self.item.get('text','')))
        return (self.subject is not True, len(self.missing), self.signed[0] is None,
                self.amount is None, scan)


def score_contract_evidence(criteria, items, top_points, topic=''):
    """Unified contract scoring engine shared by strategy assess() and selfcheck()."""
    rules = parse_conditions(criteria)
    topic = subject_in(criteria) or topic
    per = BY_UNIT.search(re.sub(r'\s+','',str(criteria or '')))
    unit_pts = float(per.group(1)) if per else 0.0
    counted, pending, excluded = [], [], []
    # Evaluate whole copies, never assemble a passing contract from partial files.
    groups={}
    for item in items:
        for evidence in _split_contract_entries(item):
            text=evidence.get('text','')
            signed=_extract_contract_date(text)
            amount=_extract_contract_amount(text)
            matched=subject_match(topic,text)
            negative=bool(re.search(r'(?:未签订|尚未签署|未提供|已作废|暂无|不含|待补交|拟签订).{0,12}(?:合同|协议)|(?:合同|协议).{0,5}(?:未签订|未签署|已作废|待补交)|已作废|已撤销|尚未签署',text))
            missing,fail=rules.evaluate(signed,amount)
            groups.setdefault(_contract_key(evidence),[]).append(
                _ContractCopy(evidence,signed,amount,matched,negative,missing,fail))
    for ck,copies in groups.items():
        dates={r.signed for r in copies if r.signed[0]}
        amounts={r.amount for r in copies if r.amount is not None}
        subjects={r.subject for r in copies if r.subject is not None}
        negations={r.negative for r in copies}
        copies.sort(key=_ContractCopy.preference)
        it,signed,amount,subject_ok,negative,reasons_pending,reasons_excluded=copies[0]
        atext=it.get('text','')
        title=it.get('title') or it.get('id') or '未命名合同'
        for other,*_ in copies[1:]:
            excluded.append(dict(title=other.get('title') or other.get('id') or '未命名合同',key=ck,reason='重复合同或副本已去重'))
        if any(len(values)>1 for values in (dates,amounts,subjects,negations)):
            pending.append(dict(title=title,key=ck,reason='同一合同编号存在冲突日期、金额、主题或签署状态，请核对原件'))
            continue
        if subject_ok is False:
            excluded.append(dict(title=title,key=ck,reason=f'不满足合同主题「{topic}」'))
            continue
        if subject_ok is None:
            reasons_pending.append(f'缺少可确认「{topic}」的合同内容')
        if negative:
            reasons_excluded.append('原文否定或尚未签订')
        if it.get('refs') and not re.search(r'合同(?:编号|号|名称)|协议编号|已签(?:订|署)?合同|签订合同|项目案例',atext):
            reasons_pending.append('缺少合同标识或签订依据')
        if reasons_excluded:
            excluded.append({'title': title, 'key': ck, 'reason': '；'.join(reasons_excluded)})
            continue
        if reasons_pending:
            pending.append({'title': title, 'key': ck, 'reason': '；'.join(reasons_pending)})
            continue
        counted.append({'title': title, 'key': ck, 'refs':it.get('refs',[]), 'reason': '满足本条已解析条件且合同未重复'})

    if unit_pts:
        low = round(min(float(top_points), len(counted) * unit_pts), 2)
        high = round(min(float(top_points), (len(counted) + len(pending)) * unit_pts), 2)
    else:
        low = 0.0
        high = float(top_points) if (counted or pending) else 0.0

    basis_parts = []
    if counted:
        basis_parts.append(f'计分合同 {len(counted)} 份（' + '、'.join(x['title'] for x in counted) + '）')
    if pending:
        basis_parts.append(f'待核合同 {len(pending)} 份（' + '；'.join(f'{x["title"]}:{x["reason"]}' for x in pending) + '）')
    if excluded:
        basis_parts.append(f'排除 {len(excluded)} 份（' + '；'.join(f'{x["title"]}:{x["reason"]}' for x in excluded[:5]) + '）')
    return {
        'low': low,
        'high': high,
        'unit_pts': unit_pts,
        'counted': counted,
        'pending': pending,
        'excluded': excluded,
        'basis': '；'.join(basis_parts) if basis_parts else '无匹配有效合同',
    }


def assess(reqs, scores, assets, facts):
    qualifications, matrix = [],[]
    for req in reqs:
        if req['kind'] != '资格门槛':
            continue
        status = '需承诺' if re.search('不接受联合体|签字盖章|承诺函',req['text']) and '注册' not in req['text'] else '待确认'
        qualifications.append({**req,'status':status,'reason':'核验投标主体及有效证明' if status=='待确认' else '确认响应安排及签署文件'})
    for score in scores:
        name = score['text']
        top = score['points']
        extra = {}
        if re.search('价格|报价',name):
            low,high,category,reason=0,top,'方案','缺少实际投标价或评审基准价，保留全区间。'
            refs = []
        elif re.search('业绩|合同|案例|资质|证书',name):
            topic = re.sub(r'(?:服务|项目).*$','',facts.get('project','')).strip()
            label = '业绩证明' if re.search('业绩|合同|案例',name) else '资质证书'
            candidates = filter_assets(assets, verified_only=True, proof_only=True, category=label)
            if label == '业绩证明':
                candidates = [a for a in candidates if a.get('nature') == '已签合同']
            res = score_contract_evidence(score.get('criteria',''), candidates, top, topic=topic)
            low, high = res['low'], res['high']
            refs = [x['title'] for x in res['counted']] + [x['title'] for x in res['pending']]
            category = '档案'
            if res['counted'] and not res['pending']:
                reason = f'仅计同主体、已核验、满足日期/金额门槛且去重的有效证明。{res["basis"]}'
            elif res['pending']:
                reason = f'存在字段缺失或无法自动解析门槛的证明（待核），禁止直接计为确定分。{res["basis"]}'
            else:
                reason = f'缺少满足日期/金额及主体条件的已核验同类证明。{res["basis"]}'
            extra = {
                'counted_contracts': res['counted'],
                'pending_contracts': res['pending'],
                'excluded_contracts': res['excluded'],
                'score_basis': res['basis'],
            }
        else:
            low,high,category,reason=0,top,'方案','方案尚未编制，须按评分标准验证。'
            refs = []
        matrix.append({**score,'low':low,'high':high,'category':category,'reason':reason,'references':refs,**extra})
    return qualifications,matrix


def is_current(item):
    end = item.get('expires')
    return not end or end >= dt.date.today().isoformat()


def effective_verdict(f):
    rev = f.get('review')
    if rev == '误报':
        return '误报'
    if rev == '确认违规':
        return '确定违规'
    if rev == '待定':
        return '待人工'
    return f.get('verdict') or '待人工'


def compliance_summary(findings):
    definite = sum(effective_verdict(f) == '确定违规' for f in findings)
    manual = sum(effective_verdict(f) == '待人工' for f in findings)
    false_pos = sum(effective_verdict(f) == '误报' for f in findings)
    return {'违规': definite, '待人工': manual, '误报': false_pos}


def finding(rule, part, hit, why='', human=False):
    return dict(rule=rule.get('id'), title=rule['title'],severity=rule['severity'], layer=rule['layer'],
                evidence=part['id'] if part else None, lot=part.get('lot','通用') if part else '通用',
                match=hit, reason=why,
                remedy=rule.get('remedy','核对业务必要性、适用口径及附件后修订。'),
                basis=rule.get('basis','规则库内部线索，提交业务复核'),
                verdict='待人工' if human else '确定违规', review='',note='')


def audit(parts, sections, rules, mode, facts, scores, reqs):
    hits = []
    for rule in rules:
        if not rule.get('enabled',True) or not rule.get('pattern'):
            continue
        try:
            pattern = re.compile(rule['pattern'],re.I)
        except re.error:
            continue
        basis_txt = str(rule.get('basis','')).strip()
        lacks_basis = (not basis_txt) or (basis_txt in PLACEHOLDER_BASIS) or ('待核验' in basis_txt) or ('复核规则的正式依据' in basis_txt)
        for part in parts:
            if len(hits)>=300:
                break
            if rule['zones']!='*' and part['zone'] not in rule['zones']:
                continue
            for sent in sentences(part):
                clauses = [cl.strip() for cl in re.split(r'[，；;]|(?<!\d),(?!\d)|(?=(?:但是|但|然而|不过|并且|同时|且))', sent) if cl.strip()]
                matched_clause = None
                match = None
                for cl in clauses:
                    m = pattern.search(cl)
                    if not m or any(x and x in cl for x in rule.get('exemptions',[])):
                        continue
                    # Local-window negation: only exclude if negation is within the SAME clause and modifies this match
                    pre_win = cl[max(0, m.start()-18):m.start()]
                    post_win = cl[m.end():min(len(cl), m.end()+18)]
                    if re.search(COMPLIANCE_NEGATION, pre_win) or re.search(r'(?:外地企业可参与|外地供应商可参与|均可参与|非强制)', post_win):
                        continue
                    matched_clause, match = cl, m
                    break
                if not match:
                    continue
                manual = mode=='企业自主采购' or rule['layer']!='L1' or '或同等' in matched_clause or lacks_basis
                hits.append(finding(rule,part,match[0],'需核对采购口径、依据、必要性及适用例外' if manual else '章节内命中已启用规则',manual))
                break
    structural = {rule['id'].split('-')[0]:rule for rule in rules if rule.get('enabled',True)}
    def add(code,title,description,part=None):
        if code in structural:
            hits.append(finding({**structural[code],'title':title},part,description,'结构异常请复核',True))
    wanted={'A':'资格条件','B':'评分标准','C':'业务需求','D':'合同条款'}
    missing=[label for key,label in wanted.items() if not any(s['zone']==key for s in sections)]
    if missing:
        add('STRUCT','章节不完整','未识别：'+'、'.join(missing))
    for part in parts:
        if re.search(r'20\d{2}年\s*月\s*日|\[日期\]|【日期】',part['text']):
            add('PROC','关键日期未填写',part['text'][:140],part)
            break
    by_lot = {}
    for s in scores:
        by_lot.setdefault(s.get('lot','通用'), []).append(s)
    for lot_name, lot_scores in by_lot.items():
        lot_prefix = f'[{lot_name}] ' if lot_name != '通用' else ''
        total = sum(x['points'] for x in lot_scores)
        lot_parts = [x for x in parts if x.get('lot','通用') in (lot_name, '通用')]
        stated = next((re.search(r'总分\s*[：:]?\s*(\d+(?:\.\d+)?)',x['text']) for x in lot_parts
                       if re.search(r'总分\s*[：:]?\s*\d+',x['text'])),None)
        if total and stated and total != float(stated[1]):
            add('STRUCT',lot_prefix+'分值合计异常',f'识别评分项合计 {total:g}，标称 {stated[1]}')
        subjective = sum(x['points'] for x in lot_scores if re.search(r'方案|表现|陈述',x['text']))
        if total and subjective/total > .6:
            add('RATIO',lot_prefix+'主观评分占比偏高',f'方案类占比 {subjective/total:.0%}，确认量化评分刻度。')
    for score in scores:
        matched = next((q for q in reqs if q['kind']=='资格门槛' and q.get('lot','通用') in (score.get('lot','通用'),'通用') and score['text'] in q['text']),None)
        if matched:
            add('DUP','资格与评分重复条件',score['text'],next((p for p in parts if p['id']==matched['evidence']),None))
        intervals = sorted((float(a),float(b)) for a,b in re.findall(r'(\d+)\s*[—–~-]\s*(\d+)\s*分',score['criteria']))
        if any(a[1] >= b[0] or b[0]-a[1]>1 for a,b in zip(intervals,intervals[1:])):
            add('BAND','分档不连续或重叠',score['criteria'])
    found_date = facts.get('published')
    if found_date and facts['deadline']:
        days=(dt.date.fromisoformat(facts['deadline'][:10])-dt.date.fromisoformat(found_date[:10])).days
        if days<20 and '招标' in facts['method']:
            add('PROC','发出至投标不足 20 天',f'识别间隔 {days} 天，核对项目具体口径。')
    for i,row in enumerate(hits,1):
        row['id']=f'F{i:03}'
    return hits


def outline(reqs, scores, kind, lots=None):
    rows=[]
    lot_names=list(dict.fromkeys([s.get('lot','通用') for s in scores if s.get('lot','通用')!='通用'] + [lk for lk in (lots or []) if lk!='通用']))
    multi_lot=len(lot_names)>1
    def node(id,title,level,role,links=(),score=0,lot='通用'):
        rows.append(dict(id=id,title=title,level=level,role=role,links=list(links),score=score,lot=lot))
    node('1','商务部分',1,'商务')
    node('1.1','投标响应与资格证明',2,'商务')
    if multi_lot:
        for idx, lk in enumerate(lot_names, 1):
            node(f'1.1.1.{idx}',f'[{lk}] 投标函及授权书',3,'商务',[q['id'] for q in reqs if q['kind']=='响应格式' and q.get('lot','通用') in (lk,'通用')],lot=lk)
    else:
        node('1.1.1','投标函及授权书',3,'商务',[q['id'] for q in reqs if q['kind']=='响应格式'])
    node('1.1.2','资格、证明材料与承诺',3,'资质',[q['id'] for q in reqs if q['kind'] in ('资格门槛','材料清单')])
    node('1.2','报价与附表',2,'造价')
    if multi_lot:
        for idx, lk in enumerate(lot_names, 1):
            node(f'1.2.{idx}',f'[{lk}] 报价表及商务偏离表',3,'造价',[s['id'] for s in scores if '价' in s['text'] and s.get('lot','通用')==lk],lot=lk)
    else:
        node('1.2.1','报价表及商务偏离表',3,'造价',[s['id'] for s in scores if '价' in s['text']])
    node('2','技术部分',1,'技术')
    node('2.1','施工组织设计' if kind=='工程' else '技术与服务方案',2,'技术')
    if multi_lot:
        for idx, lk in enumerate(lot_names, 1):
            node(f'2.1.0.{idx}',f'[{lk}] 服务范围、进度与验收',3,'施工技术' if kind=='工程' else '技术',
                 [q['id'] for q in reqs if q['kind'] in ('技术要求','否决条款') and q.get('lot','通用') in (lk,'通用')],lot=lk)
    else:
        node('2.1.1','服务范围、进度与验收',3,'施工技术' if kind=='工程' else '技术',
             [q['id'] for q in reqs if q['kind'] in ('技术要求','否决条款')])
    for i,s in enumerate((x for x in scores if '价' not in x['text']),2):
        slot=s.get('lot','通用')
        label=f'[{slot}] {s["text"]}' if multi_lot and slot!='通用' else s['text']
        node(f'2.1.{i}',label,3,'资质' if '业绩' in s['text'] else '技术',[s['id']],s['points'],lot=slot)
    if kind=='工程':
        node('2.2','专项施工方案',2,'施工技术')
        for i,role in enumerate(('建筑','结构','机电','施工技术'),1):
            node(f'2.2.{i}',role+'专项方案',3,role)
    return rows


def schedule(nodes, deadline, prior=(), lot_deadlines=None):
    existing={x['id']:x for x in prior}
    tasks=[]
    anchors={}
    leaves=[x for x in nodes if int(x['level'])==3]
    for leaf in leaves:
        i=leaf['id']
        role=leaf['role']
        leaf_lot=leaf.get('lot','通用')
        depends = []
        if '报价' in leaf['title']:
            depends=[n['id']+'-核稿' for n in leaves if n['role'] in ('技术','施工技术') and (leaf_lot=='通用' or n.get('lot','通用')==leaf_lot)]
        elif '投标函' in leaf['title']:
            depends=[n['id']+'-核稿' for n in leaves if '报价' in n['title'] and (leaf_lot=='通用' or n.get('lot','通用')==leaf_lot)]
        for index,step in enumerate(('素材','初稿','核稿')):
            identity=f'{i}-{step}'
            old=existing.get(identity,{})
            dependencies = depends if index==0 else [f'{i}-{("素材","初稿")[index-1]}']
            hours = 1 + (round(float(leaf.get('score',0))/15) if step=='初稿' else 0)
            tasks.append(dict(id=identity,title=f'{step}：{leaf["title"]}',role=role,lot=leaf_lot,owner=old.get('owner',''),
                              status=old.get('status','未开始'),duration=hours,depends=dependencies))
            anchors[identity]=0
    for _ in tasks:
        changed=False
        for task in reversed(tasks):
            for dep in task['depends']:
                if dep in anchors and anchors[dep]<anchors[task['id']]+task['duration']:
                    anchors[dep]=anchors[task['id']]+task['duration'];changed=True
        if not changed:
            break
    else:
        if tasks:
            raise ValueError('任务依赖存在环或无法排序')
    def display(offset, dl):
        base=dt.date.fromisoformat(dl[:10]) if dl else None
        relative=not base or base<dt.date.today()
        return f'T-{offset}' if relative else (base-dt.timedelta(days=offset)).isoformat()
    for task in tasks:
        end=anchors[task['id']]
        old=existing.get(task['id'],{})
        dl=(lot_deadlines or {}).get(task.get('lot','通用'),deadline)
        task.update(start=display(end+task['duration'],dl),due=old.get('manual_due') or display(end,dl),
                    manual_due=old.get('manual_due',''),offset=end)
        manual=task['manual_due']
        if manual:
            if re.fullmatch(r'20\d{2}-\d\d-\d\d',str(manual)):
                try:
                    due=dt.date.fromisoformat(manual)
                    task['start']=(due-dt.timedelta(days=task['duration'])).isoformat()
                    if dl and manual>dl[:10]:
                        task['schedule_warning']='手工截止晚于投标截止，请核对'
                except ValueError:
                    task['schedule_warning']='手工日期无效，请核对'
            elif re.fullmatch(r'T-\d{1,4}',str(manual)):
                offset=int(manual[2:])
                task.update(start=f'T-{offset+task["duration"]}',offset=offset)
            else:
                task['schedule_warning']='无法解析手工截止，请使用 YYYY-MM-DD 或 T-天数'
    def calendar_day(t, key):
        value=str(t[key])
        if re.fullmatch(r'T-\d+',value):
            dl=(lot_deadlines or {}).get(t.get('lot','通用'),deadline)
            if not dl:
                raise ValueError('未确定截止日')
            return dt.date.fromisoformat(dl[:10])-dt.timedelta(days=int(value[2:]))
        return dt.date.fromisoformat(value)
    # Only automatic predecessors may move. Surface contradictory manual dates.

    by_id={t['id']:t for t in tasks}
    for _ in range(len(tasks) + 1):
        adjusted=False
        for task in tasks:
            for dep_id in task['depends']:
                dep=by_id.get(dep_id)
                if not dep:
                    continue
                if (re.fullmatch(r'T-\d+',str(dep['due'])) and re.fullmatch(r'T-\d+',str(task['start']))
                        and dep.get('lot')==task.get('lot')):
                    limit=int(task['start'][2:])
                    if dep['offset']<limit:
                        if dep.get('manual_due'):
                            dep['schedule_warning']='手工截止晚于后续任务开始，请核对'
                            continue
                        dep.update(offset=limit,due=f'T-{limit}',start=f'T-{limit+dep["duration"]}')
                        adjusted=True
                    continue
                try:
                    pred_due=calendar_day(dep,'due')
                    succ_start=calendar_day(task,'start')
                except ValueError:
                    task.setdefault('schedule_warning','依赖日期无法比较，请核对截止日及手工日期')
                    continue
                if pred_due > succ_start:
                    if dep.get('manual_due'):
                        dep['schedule_warning']='手工截止晚于后续任务开始，请核对'
                        continue
                    dep['due']=succ_start.isoformat()
                    dep['start']=(succ_start - dt.timedelta(days=int(dep['duration']))).isoformat()
                    adjusted=True
        if not adjusted:
            break
    for task in tasks:
        dl=(lot_deadlines or {}).get(task.get('lot','通用'),deadline)
        if dl:
            try:
                remaining=(dt.date.fromisoformat(dl[:10])-dt.date.fromisoformat(task['due'])).days
                task['offset']=max(0,remaining)
            except (TypeError,ValueError):
                pass
    return tasks


def _negated_hit(text, kw):
    if kw not in text:
        return True
    ek = re.escape(kw)
    if re.search(rf'{NEGATION}.{{0,8}}{ek}|{ek}.{{0,8}}(?:缺失|暂缺|尚未办理|未提供|后续补交|待补办)', text):
        return True
    return False


def is_shared_lot_part(part):
    return bool(re.search(SHARED_LOT_RE, str((part or {}).get('text', ''))))


def _contract_parts(check, parts):
    """Assemble adjacent labelled lines only within a single file and lot."""
    lot=check.get('lot','通用')
    records=[]
    last_scope=None
    for p in parts:
        text=p.get('text','')
        plot=p.get('lot','通用')
        scope=(p.get('file'),p.get('doc_version'),plot)
        allowed=(lot=='通用' or plot==lot or is_shared_lot_part(p)
                 or (p.get('id')==check.get('response') and plot=='通用'))
        if not allowed or re.search(r'【待补|【待确认|^要求 [RS]\d+|(?:未提供|暂无|待补充|无法提供|后续补交)[^。；\n]{0,18}合同',text):
            last_scope=None
            continue
        keyed=CONTRACT_ID_RE.search(text)
        if records and last_scope==scope:
            prev=records[-1]
            if re.match(r'^(?:合同(?:名称|金额|总价|签订|签署)|签订日期|签约日期|签署日期|协议金额|合同编号|合同号|协议编号)',text):
                single=not keyed or not CONTRACT_ID_RE.search(prev['text'])
                same_field=re.match(r'^(合同名称|合同金额|签订日期|签约日期|签署日期)',text)
                if single and not (same_field and same_field[1] in prev['text']):
                    prev['text']+='\n'+text
                    prev['refs'].append(p['id'])
                    continue
        if not re.search(r'合同编号|合同号|协议编号|合同名称|已签(?:署|订)?合同|项目案例|签订合同|合同[。；]?$|合同金额',text):
            last_scope=None
            continue
        records.append({'id':p['id'],'title':p['id'],'refs':[p['id']],'text':text,'file':{'blob':p.get('doc_version','')}})
        last_scope=scope
    return records


def compute_selfcheck_estimate(check, bid_parts=None):
    """Tiered score estimation sharing score_contract_evidence with strategy assess()."""
    if check.get('kind') != '评分项' or re.search('价', str(check.get('text',''))):
        return None
    if check.get('status') != '已响应' or not check.get('response') or check.get('ambiguous_lot'):
        return 0
    top = round(float(check.get('points', 0)), 2)
    criteria = str(check.get('criteria') or '')
    per = BY_UNIT.search(re.sub(r'\s+','',criteria))
    if per or re.search(r'业绩|合同|案例',check.get('text','')):
        usable_parts = _contract_parts(check, bid_parts or [])
        res = score_contract_evidence(criteria, usable_parts, top, topic=check.get('contract_topic',''))
        check['score_basis'] = res['basis']
        check['counted_contracts'] = res['counted']
        check['pending_contracts'] = res['pending']
        check['excluded_contracts'] = res['excluded']
        if not res['counted']:
            check['status'] = '待确认' if res['pending'] or not res['excluded'] else '弱响应'
            check['fix'] = res['basis']
        return res['low']
    # For non-tiered items, never promote an unproved hard threshold to full marks.
    rules=parse_conditions(criteria)
    if rules.amounts or rules.dates or rules.unknown:
        evidence=next((x.get('text','') for x in (bid_parts or []) if x.get('id')==check.get('response')),'')
        pending,excluded=rules.evaluate(_extract_contract_date(evidence),_extract_contract_amount(evidence))
        if pending or excluded:
            check['status']='弱响应' if excluded else '待确认'
            check['fix']='；'.join(excluded+pending)
            return 0
    return top


def selfcheck(source, bid_parts):
    requirements=source['requirements']+source['scores']
    corpus='\n'.join(x['text'] for x in source.get('parts',[]))
    checks=[]
    usable=[p for p in bid_parts if not re.search(r'【待补|【待确认|^要求 [RS]\d+',p['text'])]
    bid_lots={p.get('lot','通用') for p in usable if p.get('lot','通用')!='通用'}
    src_lots={r.get('lot','通用') for r in requirements if r.get('lot','通用')!='通用'}
    multi_lot=len(src_lots)>1
    for req in requirements:
        label=req['kind']
        text=req['text']
        req_lot=req.get('lot','通用')
        is_score=label=='评分项'
        quote=re.findall(r'[“「"]([^”」"]{2,32})[”」"]',text)
        key=next((x for x in ('营业执照','签字','盖章','授权委托','合同','保证金','密封') if x in text),'')
        keywords=quote or ([key] if key else re.findall(r'[\u4e00-\u9fff]{2,5}',text)[:6])
        if is_score and '价' in text:
            keywords=['报价','总价']
        ambiguous_lot=False
        shared_lot=False
        if req_lot != '通用':
            same_lot=[p for p in usable if p.get('lot','通用')==req_lot]
            explicit_shared=[p for p in usable if is_shared_lot_part(p)]
            untagged_general=[p for p in usable if p.get('lot','通用')=='通用' and not is_shared_lot_part(p)]
            if same_lot or explicit_shared:
                evidence_pool=same_lot + [p for p in explicit_shared if p not in same_lot]
                shared_lot=bool(explicit_shared and not same_lot)
            elif bid_lots:
                # Other lot has explicit evidence, none for this lot -> strict isolation, no leak!
                evidence_pool=[]
            else:
                evidence_pool=untagged_general
                if multi_lot:
                    ambiguous_lot=True
        else:
            evidence_pool=usable
        if is_score and '业绩' in text:
            keywords=['合同编号','合同号','合同名称','合同金额','已签合同','项目案例','验收证明','签订合同']
            evidence_pool=[p for p in evidence_pool if re.search(
                r'(?:合同编号|合同号|协议编号|合同名称|合同金额|项目案例|验收证明)[：:]?\s*[^\s【\[：:]|已签(?:署|订).{3,25}合同|20\d{2}年.{2,25}签订合同',
                _strip_noise_codes(p['text']))]
        if is_score and '方案' in text:
            keywords=['方案','流程','复核']
        score_fn = lambda x: sum(1 for k in keywords if k in x['text'] and not _negated_hit(x['text'], k))
        best=max(evidence_pool,key=score_fn,default=None)
        if best and score_fn(best) == 0:
            best=None
        negative='否决' in label
        if best and ambiguous_lot:
            status='待确认'
            fix=f'响应片段未标注标段（需核实是否适用于{req_lot}），存在跨包歧义'
        elif best and quote:
            status='已响应' if all(k in best['text'] and not _negated_hit(best['text'], k) for k in quote) else '弱响应'
            fix='复核原段'
        elif best:
            status='待确认' if negative else '弱响应'
            fix='复核原段（两包共用证据，按本包标准单独计分）' if (shared_lot or is_shared_lot_part(best)) else '复核原段'
        else:
            status='待确认' if negative and not quote else '未响应'
            fix='补充对应材料和响应内容'
        item={**req,'status':status,'response':best['id'] if best else '','fix':fix,
              'ambiguous_lot':bool(best and ambiguous_lot),'shared_lot':bool(best and is_shared_lot_part(best))}
        if is_score and re.search(r'业绩|合同|案例',text):
            project=source.get('facts',{}).get('project','')
            if re.search(r'.{2,}(?:服务|工程|采购)',project):
                item['contract_topic']=re.sub(r'(?:服务|项目).*$', '',project).strip()
        item['estimate']=compute_selfcheck_estimate(item, bid_parts=usable)
        checks.append(item)
    for name, pattern in FORM:
        applicable=re.search(pattern,corpus)
        best=next((p for p in usable if applicable and re.search(pattern,p['text']) and not re.search(rf'{NEGATION}.{{0,8}}(?:{pattern})',p['text'])),None)
        checks.append(dict(id=f'G{len(checks)+1}',kind='形式项',text=name,
                           status='不适用' if not applicable else '待确认' if best else '未响应',
                           response=best['id'] if best else '',fix='核对当前文件与招标要求'))
    return checks


def term_match(query, value):
    query=query.casefold().strip()
    value=value.casefold()
    if not query:
        return 1
    words=set(re.findall(r'[a-z0-9]+|[\u4e00-\u9fff]{2,}',query))
    score=sum(len(w) for w in words if w in value)
    for word in words:
        if re.fullmatch(r'[\u4e00-\u9fff]+',word):
            score+=sum(word[i:i+2] in value for i in range(len(word)-1))
    return score+(8 if query in value else 0)


def recommend(nodes, assets, profile=None):
    out=[]
    valid=filter_assets(assets, profile=profile, verified_only=True, proof_only=True)
    for node in nodes:
        if int(node['level'])!=3:
            continue
        ranked=sorted(valid, key=lambda a:-term_match(node['title'],a['title']+a.get('text','')))
        picked=[a for a in ranked if term_match(node['title'],a['title']+a.get('text',''))>0][:3]
        if picked:
            out.append({'node':node['title'],'items':[{'id':a['id'],'title':a['title'],'category':a.get('category','')} for a in picked]})
    return out


def risks(reqs, ledger):
    matches=[]
    for risk in ledger:
        try:
            found=[r for r in reqs if re.search(risk.get('pattern') or re.escape(risk['title']),r['text'])]
        except re.error:
            continue
        if found:
            matches.append({**risk,'evidence':found[0]['evidence'],'excerpt':found[0]['text']})
    return matches


def drafts(result, call_model=None):
    all_reqs={r['id']:r for r in result['requirements']+result['scores']}
    facts=result['facts']
    sections=[]
    for node in result['outline']:
        if int(node['level'])!=3:
            continue
        relevant=[all_reqs[r] for r in node.get('links',[]) if r in all_reqs]
        body=[f'项目名称：{facts.get("project") or result["title"]}',f'项目编号：{facts.get("number") or "【待补：正式编号】"}']
        if '投标函' in node['title']:
            body.extend((f'致：{facts.get("buyer") or "【待补：采购单位】"}',
                f'我方拟提交本项目投标文件。服务或交付期限：{facts.get("duration") or "【待补：服务期限】"}。',
                '投标总价：【待补：核定报价】。投标有效期：【待补：有效期】。',
                '投标人：【待补：确认主体】。授权代表签章：【待补】。'))
        for req in relevant:
            body.append(f'要求 {req["id"]}：{req["text"]}。响应及佐证：【待补：核实后填写】。')
        if not relevant:
            body.append('正文及附件：【待补：负责人补充经核验的响应内容】。')
        if call_model:
            answer=call_model('按提供的项目事实起草该章。保留引用的要件编号；不得填写缺失的价格、人员、业绩、签章；缺失标待补。',
                              {'section':node['title'],'facts':facts,'requirements':relevant},900)
            if answer:
                body+=['模型辅助稿（待人工核验）',answer]
        sections.append(dict(id=node['id'],title=node['title'],text='\n\n'.join(body),links=[r['id'] for r in relevant],
                             status='待补充', issues=['须确认本章事实与证据','须补齐标记字段及附件']))
    return sections


def make_report(job):
    result=job.get('result') or {}
    lines=[f'# {job["title"]}',f'类型：{job["type"]}　状态：{job["status"]}']
    for name,val in result.get('facts',{}).items():
        if val: lines.append(f'- {name}：{val}')
    for task in result.get('tasks',[]):
        if task.get('schedule_warning'):
            lines.append(f'- 排期待核 {task["title"]}：{task["schedule_warning"]}')
    if result.get('findings'):
        cs=compliance_summary(result['findings'])
        lines.append(f'- 有效合规结论：确定违规 {cs["违规"]} 条 · 待人工 {cs["待人工"]} 条 · 误报 {cs["误报"]} 条')
    for header,key,fields in [('评分','matrix',('lot','text','points','low','high','reason')),('命中','findings',('id','lot','title','verdict','effective','match','review')),('检查','checks',('id','lot','text','status','estimate','fix')),('任务','tasks',('id','title','due','status')),('要件','requirements',('id','lot','kind','text','evidence'))]:
        if result.get(key):
            lines.append('## '+header)
            for row in result[key]:
                view={**row,'effective':effective_verdict(row)} if key=='findings' else row
                lines.append('- '+' ｜ '.join(str(view.get(k,'')) for k in fields))
    return '\n\n'.join(lines)


def make_export(job, fmt, template=None):
    markdown=make_report(job)
    out=io.BytesIO()
    result=job.get('result') or {}
    if fmt=='md':
        return markdown.encode(),'text/markdown; charset=utf-8'
    if fmt=='json':
        return json.dumps(job,ensure_ascii=False,indent=2).encode(),'application/json'
    if fmt=='csv':
        buf=io.StringIO()
        writer=csv.writer(buf)
        if result.get('findings'):
            writer.writerow(['ID','类别','标段','初判','有效结论','原文','位置','复核','备注'])
            for f in result['findings']:
                writer.writerow([f.get('id'),f.get('title'),f.get('lot','通用'),f.get('verdict'),effective_verdict(f),
                                 f.get('match'),f.get('evidence'),f.get('review'),f.get('note')])
        elif result.get('checks'):
            writer.writerow(['ID','类别','标段','结论','预计得分','原文','位置','说明'])
            for c in result['checks']:
                writer.writerow([c.get('id'),c.get('kind'),c.get('lot','通用'),c.get('status'),
                                 c.get('estimate'),c.get('text'),c.get('response'),c.get('fix')])
        else:
            writer.writerow(['ID','类别','标段','内容','分值/实质性','预计得分','位置','说明'])
            for s in result.get('matrix',[]):
                writer.writerow([s.get('id'),'评分项',s.get('lot','通用'),s.get('text'),s.get('points'),f"{s.get('low',0)}-{s.get('high',0)}",s.get('evidence'),s.get('reason')])
            for q in result.get('requirements',[]):
                writer.writerow([q.get('id'),q.get('kind'),q.get('lot','通用'),q.get('text'),'实质性' if q.get('mandatory') else '', '', q.get('evidence'), ''])
        return buf.getvalue().encode('utf-8-sig'),'text/csv; charset=utf-8'
    if fmt=='xlsx':
        wb=Workbook()
        wb.remove(wb.active)
        tasks=result.get('tasks',[])
        for name,rows in [('任务总表',tasks)]+[(r,[t for t in tasks if t['role']==r]) for r in sorted(set(t['role'] for t in tasks))]:
            sh=wb.create_sheet(name)
            sh.append(['编号','任务','专业','负责人','开始','截止','状态','依赖'])
            for t in rows:
                sh.append([t['id'],t['title'],t['role'],t['owner'],t['start'],t['due'],t['status'],', '.join(t['depends'])])
        for title,key,fields in [('得分矩阵','matrix',['id','lot','text','points','low','high','reason']),('投标大纲','outline',['id','title','level','role','score'])]:
            sh=wb.create_sheet(title)
            sh.append(fields)
            for row in result.get(key,[]):
                sh.append([row.get(k) for k in fields])
        wb.save(out)
        return out.getvalue(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    if fmt in ('docx','draft','revision'):
        doc=Document(io.BytesIO(template)) if template and fmt=='draft' else Document()
        if template and fmt=='draft':
            for child in list(doc.element.body):
                if not child.tag.endswith('}sectPr'):
                    doc.element.body.remove(child)
        doc.add_heading(job['title'],0)
        if fmt=='draft':
            from docx.oxml import OxmlElement
            from docx.oxml.ns import qn
            doc.add_paragraph('投标文件')
            doc.add_page_break()
            doc.add_heading('目录',level=1)
            for page_section in doc.sections:
                footer=page_section.footer.paragraphs[0]
                if not footer.text.strip() and not footer._p.xpath('.//w:fldSimple'):
                    page_number=OxmlElement('w:fldSimple')
                    page_number.set(qn('w:instr'),'PAGE')
                    footer._p.append(page_number)
            field=OxmlElement('w:fldSimple')
            field.set(qn('w:instr'),'TOC \\o "1-3" \\h \\z \\u')
            doc.add_paragraph()._p.append(field)
            for sec in result.get('draft',[]):
                doc.add_heading(sec['id']+' '+sec['title'],level=2)
                for paragraph in sec['text'].split('\n'):
                    doc.add_paragraph(paragraph)
        elif fmt=='revision':
            for f in result.get('findings',[]):
                doc.add_heading(f['title'],2)
                doc.add_paragraph(f['match'])
                doc.add_paragraph(f.get('revision') or f.get('remedy',''))
        else:
            for line in markdown.splitlines():
                if line.strip():
                    doc.add_paragraph(line.lstrip('#- '))
        doc.save(out)
        return out.getvalue(),'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    if fmt=='pdf':
        pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))
        style=ParagraphStyle('zh',fontName='STSong-Light',fontSize=10,leading=16,wordWrap='CJK')
        SimpleDocTemplate(out,title=job['title']).build([Paragraph(escape(line),style) for line in markdown.splitlines() if line])
        return out.getvalue(),'application/pdf'
    raise ValueError('未知导出格式')
