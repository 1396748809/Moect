"""Local-only retrieval bridge to the optional wxkit sidecar.

wxkit is a separate, MIT-licensed executable. Moect calls it as a child
process and never links against it, so the two keep their own licences:
this file stays GPL-3.0, wxkit stays MIT.

Everything here is offline. No network calls, no model calls.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

EXE_NAMES = ('wxkit.exe', 'wxkit')
DEFAULT_TIMEOUT = 120


def find_binary(root=None):
    """Locate the wxkit executable, or return None.

    Search order: WXKIT_PATH env var, then next to the app, then PATH.
    """
    env = os.environ.get('WXKIT_PATH')
    if env:
        path = Path(env)
        if path.is_file():
            return path
    candidates = []
    if root:
        candidates.append(Path(root) / 'tools' / EXE_NAMES[0])
        candidates.append(Path(root) / EXE_NAMES[0])
    here = Path(__file__).resolve().parent.parent
    candidates.append(here / 'tools' / EXE_NAMES[0])
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    found = shutil.which('wxkit')
    return Path(found) if found else None


def resolve_data_dir(service, override=None):
    """Return the xwechat_files directory wxkit expects, or None.

    wxkit wants the parent of an account folder (the xwechat_files root).
    """
    if override:
        path = Path(override)
        if path.is_dir():
            return path
    library = getattr(service, 'library', None) or {}
    account_dir = library.get('account_dir')
    if account_dir:
        parent = Path(account_dir).parent
        if parent.is_dir():
            return parent
    for account in (getattr(service, 'accounts', None) or {}).values():
        path = account.get('path')
        if path:
            parent = Path(path).parent
            if parent.is_dir():
                return parent
    return None


def run(exe, args, timeout=DEFAULT_TIMEOUT):
    """Run wxkit and return its parsed JSON, or raise ValueError."""
    command = [str(exe)] + list(args)
    env = dict(os.environ)
    env.setdefault('PYTHONIOENCODING', 'utf-8')
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            timeout=timeout,
            env=env,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        raise ValueError('检索超时（%d 秒），可以缩小范围或减少条数。' % timeout)
    except OSError as exc:
        raise ValueError('无法运行 wxkit：%s' % exc)
    raw = completed.stdout.decode('utf-8', 'replace').strip()
    if completed.returncode != 0:
        detail = completed.stderr.decode('utf-8', 'replace').strip() or raw
        detail = detail.splitlines()[-1] if detail else ''
        raise ValueError('wxkit 返回错误：%s' % (detail[:200] or completed.returncode))
    if not raw:
        raise ValueError('wxkit 没有返回内容')
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        raise ValueError('wxkit 返回的不是有效 JSON')


def _clip(text, limit=400):
    text = (text or '').strip()
    if len(text) <= limit:
        return text
    return text[:limit] + '…'


def _stamp(value):
    if not value:
        return ''
    try:
        seconds = int(value)
    except (TypeError, ValueError):
        return ''
    try:
        return time.strftime('%Y-%m-%d %H:%M', time.localtime(seconds))
    except (OSError, OverflowError, ValueError):
        return ''


KEY_SYNCED = set()


def _moect_keys_path(service):
    """Where Moect keeps the SQLCipher keys it already extracted."""
    library = getattr(service, 'library', None) or {}
    root = library.get('root')
    if root:
        candidate = Path(root).parent / 'keys.json'
        if candidate.is_file():
            return candidate
    storage_root = getattr(service, 'storage_root', None)
    if storage_root:
        archives = Path(storage_root) / 'archives'
        if archives.is_dir():
            for candidate in sorted(archives.glob('*/keys.json')):
                if candidate.is_file():
                    return candidate
    return None


def ensure_keys(binary, data_dir, service, timeout=180):
    """Let wxkit read the databases by handing it Moect's credentials.

    Moect extracts the SQLCipher keys itself when an account is connected.
    wxkit keeps a key store of its own, so without this it reports
    first_time_no_keys and every query returns nothing. The handover goes
    through a temporary TSV that is removed as soon as the sync finishes.
    """
    marker = (str(binary), str(data_dir))
    if marker in KEY_SYNCED:
        return

    try:
        rows = run(binary, ['keys', 'status', '--wechat-data-dir', str(data_dir),
                            '--no-interactive', '--json'], timeout=60)
    except ValueError:
        return
    if any(isinstance(row, dict) and row.get('status') == 'valid' for row in rows or []):
        KEY_SYNCED.add(marker)
        return

    source = _moect_keys_path(service)
    if not source:
        return
    try:
        credentials = json.loads(source.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return
    if not isinstance(credentials, dict):
        return

    lines = []
    for name, value in credentials.items():
        if not isinstance(value, dict):
            continue
        key = value.get('enc_key')
        if not isinstance(key, str) or len(key) != 64:
            continue
        lines.append('%s\traw\t%s' % (str(name).replace('\\', '/'), key))
    if not lines:
        return

    handle = tempfile.NamedTemporaryFile(
        'w', encoding='utf-8', newline='\n', suffix='.tsv', delete=False)
    try:
        handle.write('\n'.join(lines) + '\n')
        handle.close()
        run(binary, ['keys', 'sync', '--from', handle.name,
                     '--wechat-data-dir', str(data_dir),
                     '--no-interactive', '--json'], timeout=timeout)
        KEY_SYNCED.add(marker)
    except ValueError:
        pass
    finally:
        try:
            os.unlink(handle.name)
        except OSError:
            pass


def search(service, query, limit=20, data_dir=None, exe=None):
    """Full-text search over local messages. Returns a UI-ready dict."""
    query = (query or '').strip()
    if not query:
        raise ValueError('请输入要查的内容。')
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = 20
    limit = min(max(limit, 1), 100)

    binary = Path(exe) if exe else find_binary(getattr(service, 'root', None))
    if not binary or not binary.is_file():
        raise ValueError(
            '没有找到 wxkit。把 wxkit.exe 放到程序的 tools 目录，'
            '或用环境变量 WXKIT_PATH 指定路径。'
        )
    root = resolve_data_dir(service, data_dir)
    if not root:
        raise ValueError('没有找到微信数据目录，请先在设置里连接账号。')
    ensure_keys(binary, root, service)

    args = ['messages', 'search', query,
            '--wechat-data-dir', str(root),
            '--no-interactive', '--json', '--limit', str(limit)]
    started = time.monotonic()
    data = run(binary, args)
    elapsed = int((time.monotonic() - started) * 1000)

    messages = []
    for item in (data.get('messages') or []):
        chat = item.get('chat_name') or item.get('group_display_name') or ''
        sender = item.get('sender_name') or item.get('group_display_name') or ''
        if item.get('is_self'):
            sender = '我'
        body = item.get('matched_snippet') or item.get('content') or ''
        messages.append({
            'chat': chat,
            'sender': sender,
            'time': _stamp(item.get('create_time')),
            'text': _clip(body),
            'self': bool(item.get('is_self')),
            'type': item.get('base_type'),
        })

    return {
        'ok': True,
        'query': query,
        'count': len(messages),
        'has_more': bool(data.get('has_more')),
        'elapsed_ms': elapsed,
        'messages': messages,
        'decode_errors': data.get('decode_error_count') or 0,
    }


def status(service, data_dir=None, exe=None):
    """Report whether the sidecar is present and can read local data."""
    binary = Path(exe) if exe else find_binary(getattr(service, 'root', None))
    if not binary or not binary.is_file():
        return {'available': False, 'reason': '找不到 wxkit.exe', 'path': ''}
    root = resolve_data_dir(service, data_dir)
    if not root:
        return {'available': False, 'reason': '没有找到微信数据目录',
                'path': str(binary)}
    ensure_keys(binary, root, service)
    try:
        data = run(binary, ['status', '--wechat-data-dir', str(root),
                            '--no-interactive', '--json'], timeout=60)
    except ValueError as exc:
        return {'available': True, 'ready': False, 'reason': str(exc),
                'path': str(binary), 'data_dir': str(root)}
    coverage = data.get('coverage') or {}
    readable = coverage.get('readable') or 0
    total = coverage.get('total') or 0
    state = data.get('key_state') or ''
    return {
        'available': True,
        'ready': readable > 0,
        'path': str(binary),
        'data_dir': str(root),
        'wxid': data.get('wxid') or '',
        'key_state': state,
        'readable': readable,
        'total': total,
        'reason': '' if readable > 0 else (data.get('next_step') or '密钥尚未就绪'),
    }
