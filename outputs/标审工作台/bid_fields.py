"""Typed bid facts shared by project extraction, citations and evaluation."""
import datetime as dt
import re
from collections import defaultdict
from decimal import Decimal

DATE = r'(20\d\d)\s*[年./-]\s*(\d{1,2})\s*[月./-]\s*(\d{1,2})\s*日?(?:\s*(上午|下午)?\s*(\d{1,2})(?:[:：](?=\d{2})|[时点])(\d{2})?(?:分|整)?)?'
NUMBER = r'(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?'
MONEY = r'(?<![\d.,])(?:人民币\s*|[¥￥]\s*)?('+NUMBER+r')\s*(亿元|万元|元|万(?=人民币|整|[^\u4e00-\u9fff]|$))'
FACT_NAMES = {'budget':'预算','ceiling':'最高限价','deposit':'保证金','deadline':'投标截止',
              'opening':'开标时间','signup_deadline':'报名截止','qa_deadline':'提问截止','published':'公告日期'}
MONEY_KEYS = {
    'budget':r'预算(?:总额|金额|价)?',
    'ceiling':r'最高(?:投标|响应|报价)?限价|限价|(?:招标)?控制价|最高投标报价',
    'deposit':r'保证金|保函',
    'capital':r'注册资本|实缴资本|净资产',
    'contract':r'合同(?:总金额|金额|总价款?|额|价款|价)|签约合同价',
    'price':r'报价|中标价|成交价|总价',
}
DATE_KEYS = {
    'signup_deadline':r'报名|获取(?:招标|采购|磋商)?文件|领取(?:招标|采购)?文件',
    'qa_deadline':r'提问|质疑|答疑|澄清',
    'opening':r'开标(?:日期|时间|日)?',
    'published':r'公告日期|公告发布|发布(?:日期|时间|日)|发出(?:日期|时间)',
    'signed':r'签订|签署|签约|订立',
    'accepted':r'验收',
    'deadline':r'(?:投标|响应)(?:文件)?(?:的)?(?:提交|递交|上传|接收)?(?:的)?截止|(?:递交|提交|上传|接收)(?:投标|响应)?(?:文件)?(?:的)?截止|投标截至|递交截至',
}
def _labels(keys):
    return re.compile('|'.join('(?P<'+k+'>'+v+')' for k,v in keys.items()))

MONEY_LABELS = _labels(MONEY_KEYS)
DATE_LABELS = _labels(DATE_KEYS)
SPLIT = re.compile(r'[，；;。\n]|(?<!\d),|,(?!\d{3}(?:\D|$))')
OPS = (('>=',r'不低于|不少于|不小于|至少|≥|>=|达到|满'), ('<=',r'不超过|不高于|不大于|至多|≤|<='),
       ('>',r'超过|大于|高于|>'), ('<',r'低于|小于|不足|<'))
UNIT = {'亿元':Decimal(100000000),'万':Decimal(10000),'万元':Decimal(10000),'元':Decimal(1)}

def money_value(match):
    return Decimal(match[1].replace(',', '')) * UNIT[match[2]]

def exact_money(value):
    m = re.fullmatch(MONEY, str(value).strip().replace('，',','))
    return money_value(m) if m else None

def operator(prefix, suffix):
    for op, pat in OPS:
        if re.search(r'(?:'+pat+r')\s*[:：]?\s*$',prefix):
            return op
    if re.match(r'\s*及?以上',suffix):
        return '>='
    if re.match(r'\s*及?以下',suffix):
        return '<='
    return '=='

def _fields(prefix, pattern):
    tail = SPLIT.split(prefix)[-1]
    labels = list(pattern.finditer(tail))
    if not labels:
        if pattern is DATE_LABELS and re.fullmatch(r'\s*截止(?:日|时间|日期)(?:为|是|[:：])?\s*',tail):
            return ('deadline',)
        return ('generic',)
    field = labels[-1].lastgroup
    if len(labels)>1 and re.fullmatch(r'(?:时间|日期)?\s*(?:和|及|与|、|/|暨)\s*',tail[labels[-2].end():labels[-1].start()]):
        pair = (labels[-2].lastgroup,field)
        if set(pair) in ({'budget','ceiling'},{'deadline','opening'}):
            return pair
    return (field,)

def _prefix(s, m, previous):
    return s[max(previous,m.start()-60):m.start()]

def extract_money_mentions(text):
    s = str(text or '')
    out = []
    # Move a unit from a field heading to the value, preserving the original evidence elsewhere.
    s=re.sub(r'([（(])\s*(亿元|万元|元)\s*[）)]\s*[:：为]?\s*('+NUMBER+r')(?![\d.万亿元])',
             r'：\3\2',s)
    previous = 0
    for m in re.finditer(MONEY,s):
        pre = _prefix(s,m,previous)
        for field in _fields(pre,MONEY_LABELS):
            out.append(dict(raw=m[0],yuan=money_value(m),unit=m[2],field=field,op=operator(pre,s[m.end():m.end()+8])))
        previous=m.end()
    return out

def extract_date_mentions(text, invalid_fields=None):
    s = str(text or '')
    out = []
    previous = 0
    for m in re.finditer(DATE,s):
        y,mo,d,ap,h,mi = m.groups()
        pre = _prefix(s,m,previous)
        previous=m.end()
        try:
            stamp = dt.date(int(y),int(mo),int(d))
            hh = int(h or 0)
            if ap and not 1 <= hh <= 12:
                raise ValueError('十二小时制时刻无效')
            if ap:
                hh = hh % 12 + (12 if ap=='下午' else 0)
            tm = dt.time(hh,int(mi or 0))
        except ValueError:
            if invalid_fields is not None:
                invalid_fields.update(_fields(pre,DATE_LABELS))
            continue
        for field in _fields(pre,DATE_LABELS):
            out.append(dict(raw=m[0],iso=stamp.isoformat(),time=tm.strftime('%H:%M') if h else '',field=field))
    return out

def lot_value_matches(key, expected, actual):
    """A day-only expectation allows a more precise timestamp, never a partial number."""
    if expected is None or actual is None or not str(expected).strip():
        return False
    if key in ('budget','deposit','ceiling'):
        value = exact_money(expected)
        return value is not None and value == exact_money(actual)
    if key in ('deadline','signup_deadline','qa_deadline','opening','published'):
        def parse(value):
            s=str(value).strip()
            return extract_date_mentions(s) if re.fullmatch(DATE,s) else []
        a,b=parse(expected),parse(actual)
        return bool(a and b and a[0]['iso']==b[0]['iso'] and (not a[0]['time'] or a[0]['time']==b[0]['time']))
    return actual==expected

class FactIndex:
    """Keep candidate values per lot. Never take another lot's date as a fallback."""
    def __init__(self):
        self.values=defaultdict(lambda:defaultdict(dict))
        self.warnings=[]
        self.invalid_deadlines=set()

    def add(self,lot,text,ref):
        for m in extract_money_mentions(text):
            field=m['field']
            if field in FACT_NAMES:
                self.values[lot][field].setdefault(m['yuan'],(m['raw'],ref))
        invalid=set()
        dates=extract_date_mentions(text,invalid)
        if 'deadline' in invalid or (re.search(DATE_KEYS['deadline'],text) and not any(d['field']=='deadline' for d in dates)):
            if 'deadline' in invalid or re.search(r'\d{1,2}\s*月\s*\d{1,2}\s*日|20\d\d[-./]',text):
                self.warnings.append(f'{lot} [{ref}] 投标截止日期不完整或无效，请核对年份和时刻')
                self.invalid_deadlines.add(lot)
                self.values[lot]['deadline']
        for d in dates:
            field=d['field']
            if field in FACT_NAMES:
                value=(d['iso']+' '+d['time']).strip()
                self.values[lot][field].setdefault(value,(value,ref))

    def resolve(self,facts,lots):
        for lot,fields in self.values.items():
            target=facts if lot=='通用' else lots.setdefault(lot,{})
            for key,options in fields.items():
                if not options or (key=='deadline' and lot in self.invalid_deadlines):
                    target[key]=''
                    target[key+'_status']='待核：请核对原文日期和时刻'
                    continue
                if len(options)==1:
                    target[key]=next(iter(options.values()))[0]
                    continue
                values='、'.join(f'{v} [{ref}]' for v,ref in list(options.values())[:4])
                reason=f'{lot}的{FACT_NAMES[key]}有多个值（{values}），请核对原文'
                self.warnings.append(reason)
                target[key]=''
                target[key+'_status']='待核：'+reason
        for key in FACT_NAMES:
            if key in self.values.get('通用',{}):
                for lot,target in lots.items():
                    if key not in target and key+'_status' not in target and facts.get(key) and key in ('deadline','opening'):
                        target[key]=facts[key]
                continue
            candidates={target.get(key) for target in lots.values()}
            if len(candidates)==1 and None not in candidates and '' not in candidates:
                facts[key]=candidates.pop()
        if lots and any(t.get('deadline_status') for t in lots.values()):
            facts['deadline']=''
            facts['deadline_status']='待核：部分标段截止日期无效或冲突'
        elif len(lots)==1:
            target=next(iter(lots.values()))
            for key in ('deadline','opening'):
                if key in target:
                    facts[key]=target[key]
                    if target.get(key+'_status'):
                        facts[key+'_status']=target[key+'_status']
        elif len(lots)>1 and all(t.get('deadline') for t in lots.values()):
            deadlines={t['deadline'] for t in lots.values()}
            if len(deadlines)>1:
                facts['deadline']=min(deadlines)
                facts['deadline_status']='最早标段截止，实际递交时间按各标段分别确认'
            else:
                facts['deadline']=next(iter(deadlines))
        if not facts.get('deadline'):
            if lots and any(t.get('deadline') for t in lots.values()):
                facts.setdefault('deadline_status','按标段分别核对递交截止时间')
            elif any(facts.get(k) for k in ('opening','signup_deadline','qa_deadline')):
                facts.setdefault('deadline_status','待核（未识别投标截止时间）')

