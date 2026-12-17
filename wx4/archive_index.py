# -*- coding: utf-8 -*-
"""本地归档索引：把已解密的聊天记录建成一个可全文检索的 SQLite 库。

全程本机，不联网。索引文件默认放在仓库外（`app/DataBase/index.db`）。

用法：
    python -m wx4 index                    建立/更新索引
    python -m wx4 find "关键词"             检索
    python -m wx4 find "关键词" --json      输出 JSON（供下游模型使用）
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from . import paths
from .cli import DEFAULT_DECRYPT_DIR, log
from .reader import open_data

DEFAULT_INDEX = 'app/DataBase/index.db'
MIN_TRIGRAM = 3   # FTS5 trigram 至少要 3 个字才能命中


def _connect(path):
    con = sqlite3.connect(str(path))
    con.execute('PRAGMA journal_mode=WAL')
    con.execute('PRAGMA synchronous=NORMAL')
    return con


def _create(con):
    con.executescript('''
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        CREATE TABLE IF NOT EXISTS session (
            username TEXT PRIMARY KEY,
            display  TEXT,
            category TEXT,
            total    INTEGER DEFAULT 0,
            first_ts INTEGER,
            last_ts  INTEGER
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS msg USING fts5(
            session UNINDEXED,
            sender  UNINDEXED,
            ts      UNINDEXED,
            body,
            tokenize='trigram'
        );
    ''')


def _unix(value):
    """把 reader 给出的时间转成 Unix 秒；解析不了就返回 None。"""
    if isinstance(value, (int, float)) and value > 0:
        return int(value)
    return None


def cmd_index(args):
    decrypted = Path(getattr(args, 'decrypted_dir', None) or DEFAULT_DECRYPT_DIR).expanduser().resolve()
    if not decrypted.is_dir():
        raise SystemExit('解密目录不存在：%s' % decrypted)
    index_path = Path(getattr(args, 'index_file', None) or DEFAULT_INDEX).expanduser().resolve()
    index_path.parent.mkdir(parents=True, exist_ok=True)
    if getattr(args, 'rebuild', False) and index_path.exists():
        index_path.unlink()
        for suffix in ('-wal', '-shm'):
            Path(str(index_path) + suffix).unlink(missing_ok=True)
        log('已删除旧索引')

    wxid = getattr(args, 'wxid', None) or ''
    if not wxid:
        acc = paths.find_account(None)
        wxid = acc['wxid'] if acc else ''

    log('[1/2] 读取解密库 …')
    log('     root  = %s' % decrypted)
    log('     wxid  = %s' % (wxid or '(未指定)'))
    account = paths.find_account(wxid or None)
    data = open_data(str(decrypted), wxid, progress=log,
                     account_dir=account['path'] if account else None)
    if not data.msg_dbs:
        raise SystemExit('目录里没有可读的消息库：%s' % decrypted)
    if not data.wxid and account:
        data.wxid = account['wxid']

    con = _connect(index_path)
    try:
        _create(con)
        existing = {row[0] for row in con.execute('SELECT username FROM session')}
        sessions = [row for row in data.sessions()]
        log('[2/2] 建索引 … 共 %d 个会话，其中已索引 %d 个' % (len(sessions), len(existing)))
        started = time.monotonic()
        added = skipped = total = 0
        for position, row in enumerate(sessions, 1):
            username = row['username']
            display = row.get('display') or username
            if username in existing and not getattr(args, 'rebuild', False):
                skipped += 1
                continue
            if not data.has_messages(username):
                continue
            messages = data.messages(username)
            if not messages:
                continue
            rows = []
            first_ts = last_ts = None
            for msg in messages:
                stamp = _unix(msg.get('create_time'))
                if stamp is not None:
                    first_ts = stamp if first_ts is None else first_ts
                    last_ts = stamp
                body = msg.get('text') or ''
                if not body.strip():
                    continue
                rows.append((username, msg.get('sender') or '', stamp or 0, body))
            if not rows:
                continue
            con.execute('DELETE FROM msg WHERE session = ?', (username,))
            con.executemany('INSERT INTO msg(session, sender, ts, body) VALUES (?,?,?,?)', rows)
            con.execute('INSERT OR REPLACE INTO session(username, display, category, total, first_ts, last_ts)'
                        ' VALUES (?,?,?,?,?,?)',
                        (username, display, row.get('category') or '', len(rows), first_ts, last_ts))
            con.commit()
            added += 1
            total += len(rows)
            if added % 50 == 0 or position == len(sessions):
                log('     已处理 %d/%d 个会话，入库 %d 条' % (position, len(sessions), total))
        con.execute('INSERT OR REPLACE INTO meta(key, value) VALUES (?,?)',
                    ('built_at', time.strftime('%Y-%m-%d %H:%M:%S')))
        con.execute('INSERT OR REPLACE INTO meta(key, value) VALUES (?,?)',
                    ('source', str(decrypted)))
        con.commit()
        elapsed = time.monotonic() - started
    finally:
        con.close()
        try:
            data.close()
        except Exception:
            pass

    log('')
    log('完成：新增 %d 个会话 / %d 条消息，跳过 %d 个已索引会话，用时 %d 秒'
        % (added, total, skipped, int(elapsed)))
    log('索引文件：%s（%s）' % (index_path, _size_text(index_path.stat().st_size)))
    return 0


def _size_text(value):
    for unit, scale in (('GB', 1024 ** 3), ('MB', 1024 ** 2), ('KB', 1024)):
        if value >= scale:
            return '%.1f %s' % (value / scale, unit)
    return '%d B' % value


def _rows(con, query, limit):
    """三字以上走 FTS5 trigram，短词退回 LIKE 扫描。"""
    term = query.strip()
    if len(term) >= MIN_TRIGRAM:
        sql = ('SELECT m.session, s.display, m.sender, m.ts, snippet(msg, 3, "【", "】", "…", 18) '
               'FROM msg m LEFT JOIN session s ON s.username = m.session '
               'WHERE msg MATCH ? ORDER BY m.ts DESC LIMIT ?')
        return con.execute(sql, ('"%s"' % term.replace('"', '""'), limit)).fetchall()
    sql = ('SELECT m.session, s.display, m.sender, m.ts, substr(m.body, 1, 120) '
           'FROM msg m LEFT JOIN session s ON s.username = m.session '
           'WHERE m.body LIKE ? ORDER BY m.ts DESC LIMIT ?')
    return con.execute(sql, ('%' + term + '%', limit)).fetchall()


def cmd_find(args):
    index_path = Path(getattr(args, 'index_file', None) or DEFAULT_INDEX).expanduser().resolve()
    if not index_path.exists():
        raise SystemExit('索引不存在：%s\n请先运行：python -m wx4 index' % index_path)
    limit = max(1, int(getattr(args, 'limit', 20) or 20))
    con = sqlite3.connect('file:%s?mode=ro' % index_path.as_posix(), uri=True)
    try:
        rows = _rows(con, args.query, limit)
        built = con.execute("SELECT value FROM meta WHERE key='built_at'").fetchone()
    finally:
        con.close()
    if getattr(args, 'json', False):
        payload = [{'session': r[0], 'name': r[1], 'sender': r[2], 'ts': r[3], 'snippet': r[4]}
                   for r in rows]
        print(json.dumps({'query': args.query, 'count': len(payload), 'items': payload},
                         ensure_ascii=False, indent=2))
        return 0
    if not rows:
        log('没有命中：%s' % args.query)
        return 0
    log('命中 %d 条（索引建立于 %s）' % (len(rows), built[0] if built else '未知'))
    log('')
    for session, name, sender, ts, snippet in rows:
        when = time.strftime('%Y-%m-%d %H:%M', time.localtime(ts)) if ts else '时间未知'
        log('%s  %s' % (when, name or session))
        log('  %s：%s' % (sender or '?', (snippet or '').replace('\n', ' ')))
    return 0


def cmd_index_stats(args):
    index_path = Path(getattr(args, 'index_file', None) or DEFAULT_INDEX).expanduser().resolve()
    if not index_path.exists():
        raise SystemExit('索引不存在：%s' % index_path)
    con = sqlite3.connect('file:%s?mode=ro' % index_path.as_posix(), uri=True)
    try:
        sessions = con.execute('SELECT COUNT(*) FROM session').fetchone()[0]
        messages = con.execute('SELECT COUNT(*) FROM msg').fetchone()[0]
        built = con.execute("SELECT value FROM meta WHERE key='built_at'").fetchone()
    finally:
        con.close()
    log('会话 %d 个，消息 %d 条' % (sessions, messages))
    log('建立时间：%s' % (built[0] if built else '未知'))
    log('索引大小：%s' % _size_text(index_path.stat().st_size))
    return 0


def add_commands(sub):
    i = sub.add_parser('index', help='把解密库建成可全文检索的本地索引（不联网）')
    i.add_argument('--decrypted-dir', default=DEFAULT_DECRYPT_DIR)
    i.add_argument('--wxid')
    i.add_argument('--index-file', default=DEFAULT_INDEX)
    i.add_argument('--rebuild', action='store_true', help='丢弃旧索引重建')
    i.set_defaults(func=cmd_index)

    f = sub.add_parser('find', help='在本地索引里检索（不联网）')
    f.add_argument('query')
    f.add_argument('--index-file', default=DEFAULT_INDEX)
    f.add_argument('-n', '--limit', type=int, default=20)
    f.add_argument('--json', action='store_true', help='输出 JSON，便于交给下游模型')
    f.set_defaults(func=cmd_find)

    s = sub.add_parser('index-stats', help='看索引规模')
    s.add_argument('--index-file', default=DEFAULT_INDEX)
    s.set_defaults(func=cmd_index_stats)
