"""Persist the lifecycle of an action candidate.

A candidate is only useful if it remembers where it got to. Without storage the
list is just "messages that matched a regex today", and every morning starts
from zero. Four states cover the loop the reference workflow uses:

    pending  → 新捞出来的，还没看
    today    → 今天要处理
    done     → 处理完了
    ignored  → 看过，决定不管

Storage is one small JSON file under the app data folder. Writes go through
atomic_write_bytes so a crash mid-save cannot truncate the list, and the file
stays readable by hand if someone wants to inspect it.
"""
import json
import time
from pathlib import Path

STATES = ('pending', 'today', 'done', 'ignored')
VERSION = 1


def key_of(session_id, message_id):
    """Stable identity for one message inside one chat."""
    return '%s::%s' % (session_id, message_id)


class ActionStore:
    def __init__(self, path):
        self.path = Path(path)
        self._items = None

    # ---- io -------------------------------------------------------------
    def _blank(self):
        return {'version': VERSION, 'items': {}}

    def load(self):
        if self._items is not None:
            return self._items
        try:
            raw = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raw = None
        if not isinstance(raw, dict) or not isinstance(raw.get('items'), dict):
            raw = self._blank()
        raw.setdefault('version', VERSION)
        self._items = raw
        return self._items

    def save(self):
        from .paths import atomic_write_bytes
        data = self.load()
        payload = json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_bytes(self.path, payload)

    # ---- writes ---------------------------------------------------------
    def upsert(self, candidates):
        """Add new candidates, keep the state of ones we already know."""
        data = self.load()
        items = data['items']
        added = 0
        for candidate in candidates:
            key = key_of(candidate.get('session_id') or '', candidate.get('message_id') or '')
            record = items.get(key)
            if record is None:
                items[key] = {
                    'status': 'pending',
                    'priority': candidate.get('priority') or '',
                    'score': candidate.get('score') or 0,
                    'reasons': list(candidate.get('reasons') or []),
                    'chat': candidate.get('chat') or '',
                    'session_id': candidate.get('session_id') or '',
                    'sender': candidate.get('sender') or '',
                    'time': candidate.get('time') or 0,
                    'text': candidate.get('text') or '',
                    'message_id': candidate.get('message_id') or '',
                    'first_seen': int(time.time()),
                    'updated': int(time.time()),
                    'note': '',
                }
                added += 1
            else:
                # refresh volatile fields, never touch status or note
                record['score'] = max(record.get('score') or 0, candidate.get('score') or 0)
                if candidate.get('priority'):
                    record['priority'] = candidate['priority']
                if candidate.get('reasons'):
                    record['reasons'] = list(candidate['reasons'])
                record['updated'] = int(time.time())
        if added:
            self.save()
        return added

    def set_status(self, key, status, note=None):
        if status not in STATES:
            raise ValueError('状态只能是 %s' % ' / '.join(STATES))
        data = self.load()
        record = data['items'].get(key)
        if record is None:
            raise KeyError(key)
        record['status'] = status
        record['updated'] = int(time.time())
        if note is not None:
            record['note'] = str(note)[:500]
        self.save()
        return record

    def prune(self, keep_days=60):
        """Drop finished items older than keep_days. Pending/today stay forever."""
        data = self.load()
        cutoff = int(time.time()) - keep_days * 86400
        stale = [key for key, record in data['items'].items()
                 if record.get('status') in ('done', 'ignored')
                 and (record.get('updated') or 0) < cutoff]
        for key in stale:
            data['items'].pop(key, None)
        if stale:
            self.save()
        return len(stale)

    # ---- reads ----------------------------------------------------------
    def list(self, status=None, limit=50):
        data = self.load()
        rows = list(data['items'].values())
        if status and status != 'all':
            if status not in STATES:
                raise ValueError('状态只能是 %s / all' % ' / '.join(STATES))
            rows = [row for row in rows if row.get('status') == status]
        # unfinished work first, then the most urgent, then the most recent.
        # Sorting by time alone buries the one message that actually @-mentioned
        # the user under a pile of chatter from the last hour.
        order = {'today': 0, 'pending': 1, 'done': 2, 'ignored': 3}
        rows.sort(key=lambda row: (order.get(row.get('status'), 9),
                                   -(row.get('score') or 0),
                                   -(row.get('time') or 0)))
        return rows[:limit]

    def summary(self):
        data = self.load()
        counts = {state: 0 for state in STATES}
        for record in data['items'].values():
            state = record.get('status')
            if state in counts:
                counts[state] += 1
        counts['total'] = sum(counts.values())
        counts['file'] = str(self.path)
        return counts


def default_path():
    from .paths import app_data_root
    return app_data_root() / 'actions.json'
