# -*- coding: utf-8 -*-
"""账户资源（微信收藏 / 朋友圈 / 表情）命令行入口。

GUI 里由 ``core.service.Service.export_account`` 调用：
``export_favorites`` / ``export_moments`` / ``export_stickers``。
这里复用同一批函数，把入口暴露给命令行，供批量与脚本化交付使用。

当前实现：``favorites``。``moments`` 与 ``stickers`` 走同一套装配逻辑，
按同样方式接入即可。
"""
from __future__ import annotations

import sys
import time
from datetime import datetime, time as _dtime
from pathlib import Path

from core.data import Archive

from . import paths
from . import key as keymod


DEFAULT_KEY_FILE = "wx4_keys.json"
DEFAULT_DECRYPT_DIR = "app/DataBase/decrypted"


def log(msg):
    print(msg, flush=True)


def _repo_root():
    """仓库根目录（本文件在 <root>/wx4/ 下）。"""
    return Path(__file__).resolve().parent.parent


def _assets_dir():
    """导出用的界面资源目录 <root>/ui。"""
    return _repo_root() / "ui"


def _noop_cancel():
    """取消检查桩：命令行不做中断。"""
    return None


_last_status = {"text": None}


def _status(msg):
    """重复的相邻状态只打一次，避免刷屏。"""
    text = str(msg)
    if text == _last_status["text"]:
        return
    _last_status["text"] = text
    log("    " + text)


def _progress_reporter(step_ratio=20):
    """按总量百分比回报，不逐条打印。"""
    state = {"shown": 0}

    def report(count, total):
        total = total or 0
        if total and count >= total:
            log("     完成 %d/%d" % (count, total))
            _last_status["text"] = None
            return
        step = max(1, total // step_ratio) if total else 100
        if count - state["shown"] < step:
            return
        state["shown"] = count
        _last_status["text"] = None
        if total:
            log("     已处理 %d/%d（%d%%）" % (count, total, 100 * count // total))
        else:
            log("     已处理 %d" % count)

    return report


def _decrypted_dir(args):
    value = getattr(args, "decrypted_dir", None) or DEFAULT_DECRYPT_DIR
    p = Path(value).expanduser().resolve()
    if not p.is_dir():
        raise SystemExit("解密目录不存在：%s\n请先运行：python -m wx4 decrypt" % p)
    if not (p / "favorite" / "favorite.db").exists() and not (p / "message").is_dir():
        raise SystemExit("目录里没有可识别的库文件：%s" % p)
    return p


def _wxid(args):
    """取 wxid：显式参数优先，否则用最近登录账号。"""
    explicit = getattr(args, "wxid", None)
    if explicit:
        return explicit
    acc = paths.find_account(None)
    return acc["wxid"] if acc else ""


def _epoch(value, end_of_day=False):
    """把 YYYY-MM-DD 或 ISO 时间转成本地（微信时区）Unix 秒。"""
    if value is None:
        return None
    try:
        if len(value) == 10:
            day = datetime.strptime(value, "%Y-%m-%d").date()
            stamp = datetime.combine(day, _dtime(23, 59, 59) if end_of_day else _dtime(0, 0, 0))
        else:
            stamp = datetime.fromisoformat(value)
    except ValueError:
        raise SystemExit("日期格式无效：%s（支持 YYYY-MM-DD 或 ISO 8601）" % value)
    return int(stamp.timestamp())


def _new_folder(export_dir, label):
    base = Path(export_dir).expanduser().resolve()
    base.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    folder = base / ("%s_%s" % (label, stamp))
    folder.mkdir()
    return folder


def _size_text(value):
    if value < 1024:
        return "%d B" % value
    if value < 1024 ** 2:
        return "%.1f KB" % (value / 1024)
    if value < 1024 ** 3:
        return "%.1f MB" % (value / 1024 ** 2)
    return "%.2f GB" % (value / 1024 ** 3)


def _package(folder, password):
    """把导出目录打成 zip（给了密码就是 AES-256），返回路径、大小和哈希。"""
    import hashlib

    from core.archive_packaging import package_folder

    target = folder.with_suffix(".zip")
    if target.exists():
        raise SystemExit("压缩包已存在：%s" % target)
    if isinstance(password, str):
        password = password.encode("utf-8")
    log("[3/3] 打包 …")
    package_folder(folder, target, password, _noop_cancel, _status, lambda _v: None,
                   root_name=folder.name)
    digest = hashlib.sha256()
    with target.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    log("     压缩包校验通过")
    return {"path": target, "size_text": _size_text(target.stat().st_size),
            "sha256": digest.hexdigest(), "encrypted": bool(password)}


def _open_archive(decrypted, wxid):
    library = {"root": str(decrypted), "wxid": wxid}
    account = paths.find_account(wxid or None)
    if account:
        library["account_dir"] = account.get("path")
    assets = _assets_dir()
    if not (assets / "favorites.html").exists():
        raise SystemExit("缺少导出模板：%s" % (assets / "favorites.html"))
    return library, Archive(library)


# ---------------------------------------------------------------------------
def cmd_favorites(args):
    from core.favorites import export_favorites

    decrypted = _decrypted_dir(args)
    wxid = _wxid(args)
    log("[1/2] 打开解密库 …")
    log("     root = %s" % decrypted)
    log("     wxid = %s" % (wxid or "(未指定)"))
    library, archive = _open_archive(decrypted, wxid)
    try:
        profile = archive.profile()
        log("     账号 = %s" % profile.get("name"))
        options = {
            "articles": not getattr(args, "no_articles", False),
            "favoriteType": getattr(args, "type", "all") or "all",
            "_start": _epoch(getattr(args, "start", None)),
            "_end": _epoch(getattr(args, "end", None), end_of_day=True),
            "_theme": None,
        }
        log("[2/2] 导出收藏 …")
        log("     时间范围 = %s ~ %s" % (args.start or "最早", args.end or "最新"))
        log("     类型 = %s   联网取正文 = %s" % (options["favoriteType"], options["articles"]))
        folder = _new_folder(getattr(args, "export_dir", None) or "app/DataBase/export", "favorites")
        started = time.monotonic()
        result = export_favorites(archive, library, options, folder, _assets_dir(),
                                  _progress_reporter(), _noop_cancel, _status)
        elapsed = time.monotonic() - started
    finally:
        archive.close()

    package = _maybe_package(args, folder)

    log("")
    log("完成：%s 条收藏，用时 %d 秒" % (result["count"], int(elapsed)))
    if not (package and getattr(args, "remove_plain", False)):
        log("索引页：%s" % result["path"])
        log("输出目录：%s" % folder)
    _report_package(package)
    return 0


def _counted_progress(step=500):
    state = {"n": 0}

    def report(count):
        if count - state["n"] >= step:
            state["n"] = count
            log("        已处理 %d 条" % count)

    return report


def _maybe_package(args, folder):
    """按参数决定是否打包；返回压缩包信息或 None。"""
    if not (getattr(args, "zip", False) or getattr(args, "password", None)
            or getattr(args, "ask_password", False)):
        return None
    password = getattr(args, "password", None)
    if getattr(args, "ask_password", False) and not password:
        import getpass
        password = getpass.getpass("压缩包密码（留空 = 不加密）：").strip() or None
    package = _package(folder, password)
    if package and getattr(args, "remove_plain", False):
        import shutil
        shutil.rmtree(folder, ignore_errors=True)
        log("     已删除明文目录：%s" % folder)
    return package


def _report_package(package):
    if not package:
        return
    log("")
    log("压缩包：%s" % package["path"])
    log("  大小  %s" % package["size_text"])
    log("  加密  %s" % ("AES-256" if package["encrypted"] else "未加密"))
    log("  sha256")
    log("  %s" % package["sha256"])


def cmd_stickers(args):
    from core.account_exporting import export_stickers

    decrypted = _decrypted_dir(args)
    wxid = _wxid(args)
    log("[1/2] 打开解密库 …")
    log("     账号 = %s" % (wxid or "(未指定)"))
    library, archive = _open_archive(decrypted, wxid)
    try:
        from core.account_assets import StickerCatalog

        catalog = StickerCatalog(library)
        summary = catalog.summary()
        available = summary.get("groups") or []
        log("     专辑 %d 个，共 %d 张表情" % (len(available), summary.get("total") or 0))
        for group in available:
            log("       %-14s %4d 张  %s" % (group["name"], group["count"], group["id"]))
        if not available:
            log("没有可导出的表情分类：本机可能尚未缓存表情，或微信里没收藏过。")
            return 0
        if getattr(args, "list", False):
            return 0
        groups = getattr(args, "group", None)
        if not groups:
            groups = [group["id"] for group in available]
            log("     未指定 --group，导出全部 %d 个分类" % len(groups))
        known = {group["id"] for group in available}
        unknown = [key for key in groups if key not in known]
        if unknown:
            raise SystemExit("没有这些分类：%s" % ", ".join(unknown))
        options = {
            "download": not getattr(args, "no_download", False),
            "groups": groups,
            "_theme": None,
        }
        log("[2/2] 导出表情包 …  联网取图 = %s" % options["download"])
        folder = _new_folder(getattr(args, "export_dir", None) or "app/DataBase/export", "stickers")
        started = time.monotonic()
        result = export_stickers(archive, library, options, folder, _assets_dir(),
                                 _progress_reporter(), _noop_cancel, _status)
        elapsed = time.monotonic() - started
    finally:
        archive.close()

    package = _maybe_package(args, folder)
    log("")
    log("完成：%s 张表情，用时 %d 秒" % (result["count"], int(elapsed)))
    if not (package and getattr(args, "remove_plain", False)):
        log("索引页：%s" % result["path"])
        log("输出目录：%s" % folder)
    _report_package(package)
    return 0


def cmd_moments(args):
    """导出朋友圈：我的 / 公共时间线 / 指定账号。"""
    from core.account_exporting import export_moments

    scope = getattr(args, "scope", None) or "self"
    if scope not in ("self", "timeline", "account"):
        raise SystemExit("范围无效：%s（可选 self / timeline / account）" % scope)
    author = getattr(args, "author", None) or ""
    if scope == "account" and not author.strip():
        raise SystemExit("范围是「指定账号」时必须给 --author（微信号 / 昵称 / UID）")
    decrypted = _decrypted_dir(args)
    wxid = _wxid(args)
    log("[1/2] 打开解密库 …")
    log("     账号 = %s" % (wxid or "(未指定)"))
    library, archive = _open_archive(decrypted, wxid)
    try:
        options = {
            "scope": scope,
            "authorId": author.strip(),
            "includeImages": not getattr(args, "no_images", False),
            "includeVideos": not getattr(args, "no_videos", False),
            "_start": _epoch(getattr(args, "start", None)),
            "_end": _epoch(getattr(args, "end", None), end_of_day=True),
            "_theme": None,
        }
        labels = {"self": "我的朋友圈", "timeline": "公共朋友圈", "account": "指定账号"}
        log("[2/2] 导出朋友圈 … 范围 = %s%s"
            % (labels[scope], ("（" + author + "）") if scope == "account" else ""))
        log("     时间范围 = %s ~ %s" % (args.start or "最早", args.end or "最新"))
        log("     含图片 = %s   含视频 = %s" % (options["includeImages"], options["includeVideos"]))
        folder = _new_folder(getattr(args, "export_dir", None) or "app/DataBase/export", "moments")
        started = time.monotonic()
        result = export_moments(archive, library, options, folder, _assets_dir(),
                                _progress_reporter(), _noop_cancel, _status)
        elapsed = time.monotonic() - started
    finally:
        archive.close()

    package = _maybe_package(args, folder)
    log("")
    log("完成：%s 条朋友圈，用时 %d 秒" % (result["count"], int(elapsed)))
    if not (package and getattr(args, "remove_plain", False)):
        log("索引页：%s" % result["path"])
        log("输出目录：%s" % folder)
    _report_package(package)
    return 0


def cmd_session(args):
    """用 GUI 同款导出器导出会话，支持 md / xlsx / sqlite / jsonl 等 8 种格式。"""
    from core.exporting import FORMATS, export_session

    fmt = getattr(args, "format", "html")
    if fmt not in FORMATS:
        raise SystemExit("不支持的格式：%s（可选：%s）" % (fmt, ", ".join(sorted(FORMATS))))
    decrypted = _decrypted_dir(args)
    wxid = _wxid(args)
    log("[1/2] 打开解密库 …")
    log("     账号 = %s" % (wxid or "(未指定)"))
    library, archive = _open_archive(decrypted, wxid)
    try:
        rows = {row["username"]: row for row in archive.sessions()}
        if getattr(args, "session", None):
            row = rows.get(args.session)
            if row is None:
                raise SystemExit("找不到会话：%s（先跑 python -m wx4 sessions 看列表）" % args.session)
            targets = [row]
        elif getattr(args, "all", False):
            targets = list(rows.values())
        else:
            raise SystemExit("请用 --session <wxid> 指定会话，或用 --all 导出全部")
        folder = _new_folder(getattr(args, "export_dir", None) or "app/DataBase/export",
                             "session_%s" % fmt)
        log("[2/2] 导出 %d 个会话 → 格式 %s" % (len(targets), fmt))
        started = time.monotonic()
        options = {"format": fmt, "_theme": None}
        if getattr(args, "no_media", False):
            options["quick_export"] = True
            log("     跳过媒体与头像（--no-media）")
        total = 0
        for index, row in enumerate(targets, 1):
            if len(targets) > 1:
                log("  (%d/%d) %s" % (index, len(targets), row["display"]))
            result = export_session(archive, row, options, folder, _assets_dir(),
                                    _counted_progress(), _noop_cancel, _status)
            total += result["count"]
        elapsed = time.monotonic() - started
    finally:
        archive.close()
    log("")
    log("完成：%d 个会话，%d 条消息，用时 %d 秒" % (len(targets), total, int(elapsed)))
    log("输出目录：%s" % folder)
    return 0


def add_commands(sub):
    """把账户资源类子命令挂到主解析器上。"""
    f = sub.add_parser("favorites", help="导出微信收藏（带时间，可按日期筛选）")
    f.add_argument("--decrypted-dir", default=DEFAULT_DECRYPT_DIR, help="已解密目录（默认 %s）" % DEFAULT_DECRYPT_DIR)
    f.add_argument("--wxid", help="指定账号 wxid（默认取最近登录账号）")
    f.add_argument("--export-dir", default="app/DataBase/export", help="导出父目录")
    f.add_argument("--start", help="起始日期 YYYY-MM-DD（含）")
    f.add_argument("--end", help="结束日期 YYYY-MM-DD（含）")
    f.add_argument("--type", default="all", help="收藏类型，all 或数字（all/1/3/5/18 …）")
    f.add_argument("--no-articles", action="store_true", help="不联网抓取公众号正文，只存标题摘要和链接")
    f.add_argument("--zip", action="store_true", help="导出后打成压缩包")
    f.add_argument("--password", help="压缩包密码（AES-256）。会留在命令历史里，敏感场景改用 --ask-password")
    f.add_argument("--ask-password", action="store_true", help="交互输入压缩包密码，不落命令行历史")
    f.add_argument("--remove-plain", action="store_true", help="打包成功后删除明文目录（交付用）")
    f.set_defaults(func=cmd_favorites)

    t = sub.add_parser("stickers", help="导出表情包（收藏的表情与专辑）")
    t.add_argument("--decrypted-dir", default=DEFAULT_DECRYPT_DIR, help="已解密目录（默认 %s）" % DEFAULT_DECRYPT_DIR)
    t.add_argument("--wxid", help="指定账号 wxid（默认取最近登录账号）")
    t.add_argument("--export-dir", default="app/DataBase/export", help="导出父目录")
    t.add_argument("--list", action="store_true", help="只列出分类，不导出")
    t.add_argument("--group", action="append", help="只导某个专辑（可重复）")
    t.add_argument("--no-download", action="store_true", help="不联网取图，只用本机缓存")
    t.add_argument("--zip", action="store_true", help="导出后打成压缩包")
    t.add_argument("--password", help="压缩包密码（AES-256）")
    t.add_argument("--ask-password", action="store_true", help="交互输入密码")
    t.add_argument("--remove-plain", action="store_true", help="打包成功后删除明文目录")
    t.set_defaults(func=cmd_stickers)

    m = sub.add_parser("moments", help="导出朋友圈：我的 / 公共时间线 / 指定账号")
    m.add_argument("--decrypted-dir", default=DEFAULT_DECRYPT_DIR, help="已解密目录（默认 %s）" % DEFAULT_DECRYPT_DIR)
    m.add_argument("--wxid", help="指定账号 wxid（默认取最近登录账号）")
    m.add_argument("--export-dir", default="app/DataBase/export", help="导出父目录")
    m.add_argument("--scope", default="self", choices=["self", "timeline", "account"],
                   help="self=我的朋友圈 timeline=公共朋友圈 account=指定账号")
    m.add_argument("--author", help="scope=account 时必填：微信号 / 昵称 / UID")
    m.add_argument("--start", help="起始日期 YYYY-MM-DD（含）")
    m.add_argument("--end", help="结束日期 YYYY-MM-DD（含）")
    m.add_argument("--no-images", action="store_true", help="不导出朋友圈图片")
    m.add_argument("--no-videos", action="store_true", help="不导出朋友圈视频")
    m.add_argument("--zip", action="store_true", help="导出后打成压缩包")
    m.add_argument("--password", help="压缩包密码（AES-256）")
    m.add_argument("--ask-password", action="store_true", help="交互输入密码")
    m.add_argument("--remove-plain", action="store_true", help="打包成功后删除明文目录")
    m.set_defaults(func=cmd_moments)
    s = sub.add_parser("session", help="导出会话，支持 html/json/jsonl/txt/csv/md/xlsx/sqlite")
    s.add_argument("--decrypted-dir", default=DEFAULT_DECRYPT_DIR, help="已解密目录（默认 %s）" % DEFAULT_DECRYPT_DIR)
    s.add_argument("--wxid", help="指定账号 wxid（默认取最近登录账号）")
    s.add_argument("--export-dir", default="app/DataBase/export", help="导出父目录")
    s.add_argument("-f", "--format", default="html",
                   help="导出格式：html / json / jsonl / txt / csv / md / xlsx / sqlite")
    s.add_argument("--session", help="会话 wxid（单个，先用 python -m wx4 sessions 查）")
    s.add_argument("--all", action="store_true", help="导出全部会话（数量多时很慢）")
    s.add_argument("--no-media", action="store_true", help="不导出图片/语音/文件，只出数据（xlsx/sqlite 等建议开）")
    s.set_defaults(func=cmd_session)
    return f
