"""Moect storage, with compatibility for an existing pre-rename installation."""
import json
import os
import stat
import sys
import tempfile
import uuid
from pathlib import Path


def atomic_write_bytes(path, data):
    """Publish a cache entry only after the full value has been written."""
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temporary.write_bytes(data)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def is_link(path):
    """Include Windows junctions and other reparse points in link checks."""
    try:
        return is_link_stat(Path(path).lstat())
    except OSError:
        return True


def is_link_stat(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0)
                                            & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0))


def _writable(folder):
    """True when we can actually create a file there."""
    probe = folder/('.probe-'+uuid.uuid4().hex)
    try:
        folder.mkdir(parents=True,exist_ok=True)
        probe.write_bytes(b'')
        probe.unlink()
        return True
    except OSError:
        return False


def spare_drive():
    """First writable drive that is not the system drive, or None.

    Data and caches belong on a data disk when the machine has one, so the
    system drive is not eaten by exports and snapshots. Machines with only
    C: fall through to the old location.
    """
    if os.name != 'nt':
        return None
    system=os.environ.get('SystemDrive','C:').rstrip('\\').upper()
    for letter in 'DEFG':
        drive=letter+':'
        if drive==system[:2]:continue
        root=Path(drive+'\\')
        try:
            if not root.is_dir():continue
        except OSError:
            continue
        if _writable(root):
            return root
    return None


def default_data_root():
    """Preferred location for data when the user has not chosen one yet."""
    root=spare_drive()
    return root/new_folder_name() if root else _local_app_dir()/new_folder_name()


def new_folder_name():
    from .version import FOLDER_NAME
    return FOLDER_NAME


def _local_app_dir():
    # macOS has no LOCALAPPDATA and no drive letters; without this the
    # fallback would put user data in the system temp folder.
    if sys.platform == 'darwin':
        return Path.home()/'Library'/'Application Support'
    if os.name != 'nt':
        return Path(os.environ.get('XDG_DATA_HOME') or (Path.home()/'.local'/'share'))
    return Path(os.environ.get('LOCALAPPDATA',tempfile.gettempdir()))


def app_data_root():
    # An explicit override always wins; used by tests and portable setups.
    override=os.environ.get('YOURARCHIVE_HOME')
    if override:
        path=Path(override)
        if _writable(path):return path

    local=_local_app_dir()
    current=local/new_folder_name()
    renamed=local/'Moect'
    legacy=local/'WeChatExporter'
    on_c=[folder for folder in (current,renamed,legacy) if (folder/'config.json').is_file()]

    drive=spare_drive()
    if drive:
        migrated=drive/new_folder_name()
        # A location that already holds settings on the data disk wins, so a
        # finished migration is not undone by the old copy left on C:.
        if (migrated/'config.json').is_file():return migrated
        # Otherwise an existing install keeps using its settings where they
        # are: moving live data behind the user's back is how people lose
        # snapshots. scripts/migrate_data.py moves them on purpose.
        if on_c:return on_c[0]
        return migrated

    if on_c:return on_c[0]
    return current


def default_export_root():
    """Where exports go before the user picks a folder.

    Kept visible and easy to find: on the data disk when there is one,
    otherwise the usual Documents folder.
    """
    root=spare_drive()
    if root:return root/new_folder_name()/'exports'
    return Path.home()/'Documents'/new_folder_name()/'exports'


def install_locator_path():
    """Small file that tells outside tools where this installation lives.

    The MCP launcher reads it so it does not have to guess between drives.
    Written by the desktop app on every start, which covers portable builds
    that were never installed.
    """
    return _local_app_dir()/new_folder_name()/'install.json'


def record_install_location(folder=None):
    """Remember where the program lives, next to the unavoidable EXE names.

    Best effort: a locked or read-only profile must never stop the app from
    starting, so every failure here is swallowed.
    """
    if folder is None:
        # Only a frozen build knows its real installation folder; running from
        # source would record the venv's Scripts directory instead.
        if not getattr(sys,'frozen',False):
            return None
        folder=Path(sys.executable).resolve().parent
    folder=Path(folder).resolve()
    payload={'install_dir':str(folder),'exe':'YourArchive.exe'}
    try:
        from .version import EXE_NAME
        payload['exe']=EXE_NAME
    except Exception:
        pass
    target=install_locator_path()
    try:
        target.parent.mkdir(parents=True,exist_ok=True)
        atomic_write_bytes(target,json.dumps(payload,ensure_ascii=False).encode('utf-8'))
        return target
    except OSError:
        return None
