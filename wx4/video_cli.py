# -*- coding: utf-8 -*-
"""视频清单：把聊天记录里的视频列成表（日期 / 大小 / 时长 / 归属），不导出文件。

视频消息的 XML 里自带 ``length``（字节）与 ``playlength``（秒），
所以即使视频从未下载到本地，也能列出大小与时长。

用法：
    python -m wx4 videos                      全部会话
    python -m wx4 videos --session <wxid>     指定会话
    python -m wx4 videos --since 2026-01-01   只看某天之后
    python -m wx4 videos --format csv --out 视频清单.csv
"""
from __future__ import annotations

import csv
import json
import re
import time
from datetime import datetime
from pathlib import Path

from . import paths
from .cli import DEFAULT_DECRYPT_DIR, log
from .reader import open_data

FIELDS = ('时间', '会话', '发送者', '大小MB', '时长秒', '本地文件', '消息ID')

_LENGTH = re.compile(r'\blength="(\d+)"')
_PLAY = re.compile(r'\bplaylength="(\d+)"')
_MD5 = re.compile(r'\bmd5="([0-9a-f]{32})"')


def _attr(pattern, text):
    match = pattern.search(text or '')
    return int(match.group(1)) if match else 0


def _collect(data, sessions, since, until):
    items = []
    for position, row in enumerate(sessions, 1):
        username = row['username']
        if not data.has_messages(username):
            continue
        try:
            messages = data.messages(username)
        except Exception:
            continue
        display = row.get('display') or username
        for msg in messages:
            if msg.get('kind') != 'video':
                continue
            stamp = int(msg.get('create_time') or 0)
            if since and stamp < since:
                continue
            if until and stamp > until:
                continue
            xml = msg.get('content') or ''
            media = msg.get('_media') or {}
            paths = media.get('paths') or []
            items.append({
                'ts': stamp,
                'session': username,
                'name': display,
                'sender': msg.get('sender') or '',
                'bytes': _attr(_LENGTH, xml),
                'seconds': _attr(_PLAY, xml),
                'md5': (_MD5.search(xml).group(1) if _MD5.search(xml) else ''),
                'local': bool(paths),
                'message_id': str(msg.get('server_id') or msg.get('local_id') or ''),
            })
        if position % 200 == 0:
            log('     已扫 %d/%d 个会话，视频 %d 条' % (position, len(sessions), len(items)))
    items.sort(key=lambda item: item['ts'])
    return items


def _human_mb(value):
    return round(value / 1048576, 2)


def cmd_videos(args):
    decrypted = Path(getattr(args, 'decrypted_dir', None) or DEFAULT_DECRYPT_DIR).expanduser().resolve()
    if not decrypted.is_dir():
        raise SystemExit('解密目录不存在：%s' % decrypted)
    wxid = getattr(args, 'wxid', None) or ''
    if not wxid:
        account = paths.find_account(None)
        wxid = account['wxid'] if account else ''
    account = paths.find_account(wxid or None)
    log('[1/2] 读取解密库 …')
    data = open_data(str(decrypted), wxid, progress=log,
                     account_dir=account['path'] if account else None)
    if not data.msg_dbs:
        raise SystemExit('目录里没有可读的消息库：%s' % decrypted)
    if getattr(args, 'session', None):
        target = getattr(args, 'session')
        sessions = [row for row in data.sessions() if row['username'] == target]
        if not sessions:
            raise SystemExit('找不到会话：%s' % target)
    else:
        sessions = list(data.sessions())
    since = getattr(args, 'since', None)
    until = getattr(args, 'until', None)
    log('[2/2] 扫描视频消息 … 共 %d 个会话' % len(sessions))
    started = time.monotonic()
    items = _collect(data, sessions,
                     int(datetime.strptime(since, '%Y-%m-%d').timestamp()) if since else 0,
                     int(datetime.strptime(until, '%Y-%m-%d').timestamp()) + 86399 if until else 0)
    data.close()
    elapsed = time.monotonic() - started

    total_bytes = sum(item['bytes'] for item in items)
    total_seconds = sum(item['seconds'] for item in items)
    local = sum(1 for item in items if item['local'])
    log('')
    log('完成：%d 条视频，合计 %s，总时长 %s，其中本地已下载 %d 条，用时 %d 秒'
        % (len(items), _size(total_bytes), _hms(total_seconds), local, int(elapsed)))

    fmt = getattr(args, 'format', 'table') or 'table'
    out = getattr(args, 'out', None)
    rows = [{
        '时间': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(item['ts'])) if item['ts'] else '',
        '会话': item['name'],
        '发送者': item['sender'],
        '大小MB': _human_mb(item['bytes']),
        '时长秒': item['seconds'],
        '本地文件': '有' if item['local'] else '未下载',
        '消息ID': item['message_id'],
    } for item in items]

    if fmt == 'json':
        text = json.dumps(rows, ensure_ascii=False, indent=2)
    elif fmt == 'csv':
        buffer = []
        import io
        handle = io.StringIO()
        writer = csv.DictWriter(handle, fieldnames=list(FIELDS))
        writer.writeheader()
        writer.writerows(rows)
        text = handle.getvalue()
    else:
        if not rows:
            log('没有符合条件的视频。')
            return 0
        widths = [max(len(str(f)), *(len(str(r[f])) for r in rows)) for f in FIELDS[:5]]
        header = '  '.join(str(f).ljust(w) for f, w in zip(FIELDS[:5], widths))
        lines = [header, '  '.join('-' * w for w in widths)]
        for row in rows[: getattr(args, 'limit', 40) or 40]:
            lines.append('  '.join(str(row[f]).ljust(w) for f, w in zip(FIELDS[:5], widths)))
        text = '\n'.join(lines)
        if len(rows) > (getattr(args, 'limit', 40) or 40):
            text += '\n… 共 %d 条，用 --format csv/json --out 导出完整清单' % len(rows)

    if out:
        path = Path(out).expanduser().resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8-sig' if fmt == 'csv' else 'utf-8')
        log('已写入：%s' % path)
    else:
        log('')
        log(text)
    return 0


def _size(value):
    for unit, scale in (('GB', 1024 ** 3), ('MB', 1024 ** 2), ('KB', 1024)):
        if value >= scale:
            return '%.1f %s' % (value / scale, unit)
    return '%d B' % value


def _hms(seconds):
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    return '%d 小时 %d 分' % (hours, minutes) if hours else '%d 分 %d 秒' % (minutes, secs)


def add_commands(sub):
    v = sub.add_parser('videos', help='列出视频清单（日期/大小/时长/归属），不导出文件')
    v.add_argument('--decrypted-dir', default=DEFAULT_DECRYPT_DIR)
    v.add_argument('--wxid')
    v.add_argument('--session', help='只看某个会话（wxid）')
    v.add_argument('--since', help='起始日期 YYYY-MM-DD')
    v.add_argument('--until', help='结束日期 YYYY-MM-DD')
    v.add_argument('-f', '--format', default='table', choices=['table', 'csv', 'json'])
    v.add_argument('--out', help='写到文件（csv/json 建议给）')
    v.add_argument('-n', '--limit', type=int, default=40, help='表格模式最多显示多少行')
    v.set_defaults(func=cmd_videos)
