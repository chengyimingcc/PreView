"""Deterministic contract eligibility. Ambiguous criteria can contribute only to the upper estimate."""
from dataclasses import dataclass, field
import datetime as dt
import operator
import re
from bid_fields import MONEY, NUMBER, money_value, operator as money_operator

DAY=r'20\d\d[年./-]\d{1,2}[月./-]\d{1,2}日?'
YEAR=r'20\d\d年'
WHEN=re.compile(DAY+'|'+YEAR)
JOIN=r'(?:至|到|~|～|—|–|－|-)'
OPS={'>':operator.gt,'>=':operator.ge,'<':operator.lt,'<=':operator.le,'==':operator.eq}
PER=r'每(?:出具|提供|提交|具有|具备|有)?(?:一|1)?(?:份|项|个|单|件)'
BY_UNIT=re.compile(PER+r'(?:(?!最高|上限|封顶|最多)[^。；;]){0,80}?(?<![\d.])(\d+(?:\.\d+)?)\s*分')
GENERIC=re.compile(r'^(?:(?:同类|类似|同类型|同等|相关|相同|有效|已签订|已签署|签订|项目|业绩|服务|业务|合同|采购|的|要求|提供|证明|满足|以上|符合|该类))*$')

def subject_in(criteria):
    """Extract a noun phrase near 合同/协议, independent of the position of 每份."""
    c=re.sub(r'\s+','',criteria)
    if '合同' not in c and '协议' not in c:
        return ''
    candidates=[]
    for m in re.finditer(r'合同|协议',c):
        pre=c[max(0,m.start()-65):m.start()]
        # Skip references to a monetary or date field, e.g. 单份合同金额.
        prefix=re.split(r'[，,。；;、：:|｜（）()《》]|'+PER+r'|(?:签订|签署|提供|出具|提交|具备|具有|要求|属于|完成|承担)(?:的|过)?|(?:[万亿]?元|日|年)(?:以来|及以上|以上|起|至今|的)',pre)[-1]
        if re.match(r'(?:总?金额|总?价款?|额|编号|签订日期|签署时间)',c[m.end():]) and re.fullmatch(r'(?:单份|单个|单项|单笔|单一|每个|每一份|每笔|每项|每份|且|其中|要求|该|各|的|上述)*',prefix):
            continue
        prefix=re.sub(r'^(?:有效|已签|同类|类似|相关|同类型|履约完毕|同等|一份|的|采购人|投标人|供应商|本项目|须|应|须有|且|为|类)+','',prefix)
        prefix=re.sub(r'(?:类|相关|同类|类似|的|项目)$','',prefix)
        if not prefix or GENERIC.fullmatch(prefix) or re.search(r'\d|不低于|不少于|以上|金额|签订日期|不超过|期间|近[一二三四五]',prefix):
            continue
        if len(prefix)>=2:
            candidates.append(prefix)
    return candidates[0] if candidates else ''

def subject_match(topic, text):
    '''Return None for insufficient evidence. Notes and plans cannot prove contract scope.'''
    if not topic:
        return True
    core=re.split(r'备注[：:]?|拟投项目|意向(?:项目)?|未签约项目|计划采购',text,maxsplit=1)[0]
    named=re.search(r'(?:合同|协议)(?:名称|标的)[：:\s]*([^，,。；;\n|｜]+)',core)
    if named:
        core=named[1]
    compact=re.sub(r'\s+','',core)
    if re.search(r'(?:非|不属于|不包含|不涉及|不含|未涉及|不包括)'+re.escape(topic),compact):
        return False
    if topic in compact:
        return True
    if named or re.search(r'[\u4e00-\u9fff]{2,}(?:合同|协议)(?!编号|号|金额|名称)',compact):
        return False
    return None


def _period(token):
    digits=list(map(int,re.findall(r'\d+',token)))
    if len(digits)==1:
        return dt.date(digits[0],1,1),dt.date(digits[0],12,31)
    d=dt.date(*digits)
    return d,d

def _date_op(before,after):
    for op,pattern in [('>=',r'不早于|不低于|不少于|>=|≥|自|从'),('<=',r'不晚于|不迟于|不超过|截至|截止至|<=|≤'),
                       ('>',r'晚于|超过|大于|>'),('<',r'早于|小于|<')]:
        if re.search('(?:'+pattern+')$',before):
            return op
    for op,pattern in [('<=',r'及以前|及之前|以前|前含'),('<',r'之前|前签'),('>',r'之后|不含当[天日]'),
                       ('>=',r'以来|以后|及以后|起|至今|含当[天日]')]:
        if re.match(pattern,after):
            return op
    return '=='

def _boundaries(s, match, op):
    post=s[match.end():]
    if re.match(r'[（(]?不含(?:当[日天]|本数)?[）)]?',post):
        return {'>=':'>','<=':'<'}.get(op,op)
    if re.match(r'[（(]含(?:当[日天]|本数)?[）)]',post):
        return {'>':'>=','<':'<='}.get(op,op)
    return op

@dataclass
class Conditions:
    dates:list=field(default_factory=list)
    amounts:list=field(default_factory=list)
    unknown:list=field(default_factory=list)

    def date_rule(self,op,token):
        first,last=_period(token)
        if op=='==' and first!=last:
            self.dates.extend([('>=',first),('<=',last)])
        else:
            self.dates.append((op,last if op in ('<=','>') else first))

    def evaluate(self, signed, amount):
        """Treat year-only evidence as a range. Never invent a day."""
        pending=list(self.unknown)
        excluded=[]
        day,precision=signed
        if self.dates and not day:
            pending.append('缺少签订日期或签订日期存在冲突')
        elif self.dates:
            last=day.replace(month=12,day=31) if precision=='year' else day
            for op,boundary in self.dates:
                ends=[OPS[op](d,boundary) for d in (day,last)]
                if all(ends):
                    continue
                if any(ends) or (op=='==' and day<=boundary<=last):
                    pending.append(f'仅有年份 {day.year}，无法核验完整日期门槛 {op}{boundary}')
                else:
                    excluded.append(f'签订日期 {day.year if precision=="year" else day} 不满足 {op}{boundary}')
        if self.amounts and amount is None:
            pending.append('缺少合同金额或合同金额存在冲突')
        elif self.amounts:
            for op,boundary in self.amounts:
                if not OPS[op](amount,boundary):
                    excluded.append(f'合同金额 {amount} 元不满足 {op}{boundary} 元')
        return pending,excluded


def parse_conditions(criteria):
    c=re.sub(r'\s+','',str(criteria or ''))
    rules=Conditions()
    if len(set(BY_UNIT.findall(c)))>1 or (re.search(PER,c) and not BY_UNIT.search(c)):
        rules.unknown.append('单份计分口径不明确或有多个档次')
    if re.search(r'面积|公里|国家级|省级|甲级|乙级|验收报告|中标通知书|以验收|验收日期|累计金额|合计金额|另加|分档|或(?:者)?(?:合同|提供|签订|金额|20\d\d)',c):
        rules.unknown.append('评分细则含需人工核对的附加条件')
    # The end of a same-year range often omits the year.
    c=re.sub(r'(20\d\d)(年\d{1,2}月\d{1,2}日?(?:[（(]含[）)])?'+JOIN+r')(?=\d{1,2}月)',r'\1\2\1年',c)
    dates=list(WHEN.finditer(c))
    try:
        if len(dates)==2 and re.fullmatch(r'(?:[（(]不?含(?:当日)?[）)])?'+JOIN,c[dates[0].end():dates[1].start()]):
            start,end=dates
            rules.date_rule(_boundaries(c,start,'>='),start[0])
            rules.date_rule(_boundaries(c,end,'<='),end[0])
            post=c[end.end():]
            if re.search('不含首尾|不含起始日',post):
                rules.dates[0]=('>',_period(start[0])[1])
            if re.search('不含首尾|不含截止日',post):
                rules.dates[1]=('<',_period(end[0])[0])
            if rules.dates[0][1]>rules.dates[1][1]:
                raise ValueError('日期倒置')
        else:
            for m in dates:
                op=_date_op(c[:m.start()],c[m.end():])
                if op=='==' and (len(dates)>1 or re.match(r'至(?!今)|到|[~～—]|[0-9]+月',c[m.end():])):
                    rules.unknown.append('时间区间不明确')
                    continue
                rules.date_rule(_boundaries(c,m,op),m[0])
        rel=re.search(r'近([一二三四五1-5])年',c)
        if rel:
            n=int(rel[1]) if rel[1].isdigit() else '一二三四五'.index(rel[1])+1
            today=dt.date.today()
            try:
                initial=today.replace(year=today.year-n)
            except ValueError:
                initial=today.replace(year=today.year-n,day=28)
            rules.dates.extend([('>=',initial),('<=',today)])
    except ValueError:
        rules.dates.clear()
        rules.unknown.append('日期条件无效')
    if not dates and re.search(r'20\d\d[年./-]|近.{1,3}年',c) and not rules.dates:
        rules.unknown.append('无法确定签订时间区间')
    # Supply the shared unit in ranges such as 100至200万元.
    c=re.sub(r'('+NUMBER+r')('+JOIN+r')('+NUMBER+r')(亿元|万元|元)',r'\1\4\2\3\4',c)
    amounts=list(re.finditer(MONEY,c))
    if len(amounts)==2 and re.fullmatch(r'(?:[（(]不?含(?:本数)?[）)])?'+JOIN,c[amounts[0].end():amounts[1].start()]):
        lo,hi=map(money_value,amounts)
        if lo>hi:
            rules.unknown.append('金额区间倒置')
        else:
            rules.amounts.extend([(_boundaries(c,amounts[0],'>='),lo),(_boundaries(c,amounts[1],'<='),hi)])
    else:
        for m in amounts:
            pre=c[:m.start()]
            post=c[m.end():]
            op=money_operator(pre,post)
            if re.match(r'及?以上[（(]不含',post):
                op='>'
            if re.match(r'及?以下[（(]不含',post):
                op='<'
            if op=='==' and not re.search(r'(?:金额|合同额|合同价)(?:为|等于|[:：])?$',pre):
                rules.unknown.append('合同金额比较条件不明确')
                continue
            rules.amounts.append((_boundaries(c,m,op),money_value(m)))
    if not amounts and re.search(r'(?:金额|合同额|合同价).{0,10}(?:\d|[壹贰叁肆伍陆柒捌玖拾佰仟一二三四五六七八九十百千]+[万亿元圆])',c):
        rules.unknown.append('未识别金额单位')
    return rules

