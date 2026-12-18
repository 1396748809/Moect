"""Fetch the optional wxkit sidecar used by the local search page.

wxkit is a separate MIT-licensed executable. It is not vendored into this
repository: tools/wxkit.exe is gitignored, so a fresh clone has to pull it
on purpose before building. The download is verified against a pinned
SHA-256 so a swapped binary cannot slip in unnoticed.

Usage:
    python scripts/fetch_wxkit.py            # download if missing
    python scripts/fetch_wxkit.py --force    # re-download even if present
    python scripts/fetch_wxkit.py --check    # verify only, no download
"""
import argparse
import hashlib
import shutil
import sys
import urllib.request
import zipfile
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
TARGET = TOOLS / "wxkit.exe"

VERSION = "0.10.0"
ASSET = "wxkit-x86_64-windows.zip"
URL = "https://github.com/liusheng22/wxkit/releases/download/v%s/%s" % (VERSION, ASSET)
# Pinned from the v0.10.0 release's SHA256SUMS: this is the archive hash.
EXPECTED_SHA256 = "a91d2c60b39eace0361fb2f40db9e02216374d69d78f183c8f46753d74ae5aef"
# The unpacked wxkit.exe hash, used when checking an existing install.
EXPECTED_EXE_SHA256 = "d240072817ec4837a1878a8d3ef5b58bfa0835dc7f1980f15e9cd8b90479209d"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def download():
    print("downloading %s" % URL)
    request = urllib.request.Request(URL, headers={"User-Agent": "YourArchive-fetch/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response:
        payload = response.read()
    print("  %.2f MB" % (len(payload) / 1024 / 1024))

    digest = sha256(payload)
    print("  sha256   %s" % digest)
    print("  expected %s" % EXPECTED_SHA256)
    if digest != EXPECTED_SHA256:
        raise SystemExit("校验失败：下载到的包与预期 SHA-256 不一致，已停止。")
    print("  校验通过")
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="download even if present")
    parser.add_argument("--check", action="store_true", help="verify the existing file only")
    args = parser.parse_args()

    TOOLS.mkdir(parents=True, exist_ok=True)

    if TARGET.is_file() and not args.force:
        digest = sha256(TARGET.read_bytes())
        print("already present: %s" % TARGET)
        print("  %.2f MB  sha256 %s" % (TARGET.stat().st_size / 1024 / 1024, digest))
        if digest != EXPECTED_EXE_SHA256:
            print("  expected %s" % EXPECTED_EXE_SHA256)
            if args.check:
                raise SystemExit("校验失败：现有 wxkit.exe 与预期不一致，可用 --force 重新下载。")
            print("  注意：与预期不一致，建议 --force 重新下载。")
        else:
            print("  ok")
        return 0

    if args.check:
        raise SystemExit("文件不存在：%s" % TARGET)

    payload = download()

    with zipfile.ZipFile(BytesIO(payload)) as archive:
        names = archive.namelist()
        print("  archive entries: %s" % ", ".join(names))
        inner = [name for name in names if name.lower().endswith("wxkit.exe")]
        if not inner:
            raise SystemExit("压缩包里没有 wxkit.exe")
        with archive.open(inner[0]) as source, TARGET.open("wb") as output:
            shutil.copyfileobj(source, output)

    size = TARGET.stat().st_size
    print("\ninstalled: %s" % TARGET)
    print("  %.2f MB" % (size / 1024 / 1024))
    print("\nThe local search page will pick this up automatically.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
