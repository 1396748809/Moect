"""Move the data folder to the data disk.

New installs already default to the data disk. An installation created before
that change keeps its folder on C: on purpose: relocating live snapshots
automatically is how people lose work. This script does the move once, when
asked, verifies the copy, and leaves the old folder in place so the user can
delete it after checking the app still runs.

Usage:
    python scripts/migrate_data.py            # copy, verify, keep source
    python scripts/migrate_data.py --dry-run  # show what would happen
    python scripts/migrate_data.py --remove-source   # delete old folder after success
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.paths import app_data_root, default_data_root, spare_drive  # noqa: E402


def folder_stats(folder):
    files = 0
    total = 0
    for path in folder.rglob("*"):
        if path.is_file():
            files += 1
            try:
                total += path.stat().st_size
            except OSError:
                pass
    return files, total


def human(size):
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return "%.1f %s" % (size, unit)
        size /= 1024.0
    return "%.1f GB" % size


def copy_tree(source, target, dry_run):
    """robocopy is dramatically faster than shutil on tens of thousands of files."""
    if dry_run:
        return True
    robocopy = shutil.which("robocopy")
    if robocopy:
        result = subprocess.run(
            [robocopy, str(source), str(target), "/E", "/COPY:DAT", "/R:2", "/W:2",
             "/NFL", "/NDL", "/NJH", "/NJS"],
            capture_output=True, text=True)
        # robocopy reports success in the low bits: 0-7 all mean it worked.
        if result.returncode >= 8:
            print(result.stdout[-800:])
            return False
        return True
    shutil.copytree(source, target, dirs_exist_ok=True, symlinks=True)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="show the plan only")
    parser.add_argument("--remove-source", action="store_true",
                        help="delete the old folder once the copy is verified")
    args = parser.parse_args()

    drive = spare_drive()
    if not drive:
        raise SystemExit("没有找到可用的数据盘（D/E/F/G），数据目录保持原位。")

    source = app_data_root()
    target = default_data_root()

    print("数据盘      :", drive)
    print("当前数据目录:", source)
    print("目标数据目录:", target)
    print()

    if source.resolve() == target.resolve():
        print("已经在数据盘上，不需要迁移。")
        return 0

    if target.exists() and any(target.iterdir()):
        raise SystemExit("目标目录已存在且非空，已停止，避免覆盖。请先确认：%s" % target)

    files, size = folder_stats(source)
    print("待迁移: %d 个文件，共 %s" % (files, human(size)))

    if args.dry_run:
        print("\n[dry-run] 未执行任何复制。")
        return 0

    print("\n开始复制…")
    if not copy_tree(source, target, False):
        raise SystemExit("复制失败，旧目录未改动。")

    new_files, new_size = folder_stats(target)
    print("复制完成: %d 个文件，共 %s" % (new_files, human(new_size)))
    if new_files < files or new_size < size:
        raise SystemExit("校验未通过（目标比源少），请检查 %s" % target)

    if not (target / "config.json").is_file():
        raise SystemExit("目标目录缺少 config.json，迁移不完整。")

    print("\n校验通过。下次启动程序会使用:", target)

    if args.remove_source:
        print("正在删除旧目录:", source)
        shutil.rmtree(source, ignore_errors=True)
        print("已删除。")
    else:
        print("旧目录保留在:", source)
        print("确认程序正常后，可手动删除它，或加 --remove-source 重跑本脚本。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
