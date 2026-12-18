"""Scan recent messages for things that look like they need an action.

Deliberately a coarse filter, not a judge: it lifts candidates out of thousands
of messages using rules that are easy to explain and cheap to run, and leaves
the actual decision to a person or an agent. Nothing leaves the machine and no
model is called here.

First version scored "@所有人" as an urgent mention, which made group adverts
(the bread shop, the AI group's recruiting pitch) outrank a real personal
ping. A broadcast is not a request aimed at you, so it now scores low and any
marketing vocabulary pushes a message further down.
"""
import re
import time

RULES = (
    # direct mention: this one is actually aimed at you
    (100, 'at-me', re.compile(r'@我(?![们])')),
    # group broadcast: mostly adverts, so barely above background noise
    (25, 'broadcast', re.compile(r'@所有人|@全体成员')),
    (85, 'deadline-today', re.compile(r'(?:今天|今日|今晚|马上|立刻)[^。！？\n]{0,12}(?:前|截止|完成|回复|交)')),
    (70, 'deadline-date', re.compile(r'(?:\d{1,2}\s*月\s*\d{1,2}\s*[日号]|\d{1,2}[-/]\d{1,2})[^。！？\n]{0,10}(?:前|截止)')),
    (55, 'explicit-ask', re.compile(r'(?:请|麻烦|需要你|需要您|帮我|求)(?:你|您)?[^。！？\n]{0,20}(?:回复|确认|提交|填写|报名|转账|付款|发我|给我|处理|查看)')),
    (50, 'money', re.compile(r'(?:转账|付款|打款|收款|尾款|定金)')),
    (35, 'signup', re.compile(r'(?:报名|接龙|填写|填表|登记|预约)')),
    (20, 'question', re.compile(r'[?？]\s*$')),
)

# Marketing vocabulary. A message carrying these and no direct mention is
# almost always a shop or a promoter talking, however urgent its wording.
MARKETING = re.compile(
    r'福利|优惠|下单|赠送|新品|限时|折扣|满减|包邮|特价|秒杀|加我|扫码|进群|备注|'
    r'推广|接单|代发|招募|开课|直播开始|点击下方|私信')

# Pure acknowledgement: never worth surfacing.
NOISE = re.compile(r'^(?:好的?|收到|谢谢|感谢|辛苦了?|嗯+|哈+|在吗|早上好|晚安|OK|ok)[!！。.\s]*$')


def _clip(text, limit=90):
    text = (text or '').strip().replace('\n', ' ')
    return text if len(text) <= limit else text[:limit] + '…'


def classify(text):
    """Return (score, labels) for one message body."""
    body = (text or '').strip()
    if not body or NOISE.match(body):
        return 0, []

    hits = []
    score = 0
    for weight, label, pattern in RULES:
        if pattern.search(body):
            hits.append(label)
            score += weight

    if not hits:
        return 0, []

    # Marketing gets pushed down unless it genuinely mentions the reader.
    if 'at-me' not in hits and MARKETING.search(body):
        score = int(score * 0.35)
        hits.append('marketing')

    return score, hits


def priority(score):
    if score >= 90:
        return 'P0'
    if score >= 50:
        return 'P1'
    if score >= 25:
        return 'P2'
    return ''


def scan(archive, sessions, hours=24, limit=40, cancel=lambda: None, now=None,
         min_score=20):
    """Walk recent messages in the given sessions and return ranked candidates."""
    now = now if now is not None else time.time()
    since = int(now - hours * 3600)
    options = {'start': since, 'end': None, 'query': ''}
    candidates = []

    for row in sessions:
        cancel()
        username = row.get('username')
        display = row.get('display') or username
        try:
            page = archive.page(username, options, before=None, limit=200)
        except Exception:
            continue
        for message in page.get('messages') or []:
            body = message.get('text') or ''
            score, hits = classify(body)
            if not hits or score < min_score:
                continue
            candidates.append({
                'priority': priority(score),
                'score': score,
                'reasons': hits,
                'chat': display,
                'session_id': username,
                'sender': message.get('sender') or '',
                'time': message.get('create_time') or 0,
                'text': _clip(body),
                'message_id': message.get('server_id'),
            })

    candidates.sort(key=lambda item: (-item['score'], -item['time']))
    return candidates[:limit], len(candidates)
