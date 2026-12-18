VERSION = '1.6.0'
# Change only when a redesigned guide needs to be shown again.
TUTORIAL_REVISION = '1.3.0'
# 品牌名：改这里会同时影响导出物元信息、md/txt 文件头、目录页署名与默认导出目录。
# 按 GPL-3.0，下面的 PROJECT_URL / SOURCE_URLS 与 LICENSE 必须保留，不得删除。
APP_NAME = 'YourArchive'
# 程序文件名集中在这里：改一处即可，别再散落到各脚本。
# 用英文名而不是「YourArchive.exe」，中文与空格在命令行、快捷方式和
# 第三方工具里都容易出问题。
EXE_NAME = 'YourArchive.exe'
UPDATER_NAME = 'YourArchiveUpdater.exe'
MCP_NAME = 'YourArchiveMCP.exe'
FOLDER_NAME = 'YourArchive'
# 改名前的程序名。更新器靠它认出老版本目录，老用户才能升级到新版，
# 因此不要删除，除非确认没有旧安装在外面。
LEGACY_EXE_NAMES = ('Moect.exe',)
# 改名前导出的归档里，manifest 的 application 写的是旧品牌名。
# 增量更新要认得出这些老档案，否则改名之前导的东西全都用不了。
LEGACY_APP_NAMES = ('Moect',)
PROJECT_URL = 'https://github.com/mofan6/Moect'
# 本仓库：客户手里这份程序对应的源码在这里。GPL-3.0 第 6 条要求分发时
# 能取得「对应源码」，指向上游是不够的——上游没有我们的改动。
FORK_URL = 'https://github.com/bruee-lab/YourArchive'
SOURCE_URLS = {
    'author':'https://github.com/mofan6',
    'article':'https://github.com/mofan6/wechat-article-mcp',
    'sonora':'https://github.com/mofan6/Sonora',
    'wechat':'https://github.com/LC044/WeChatMsg',
    'wx4':'https://github.com/chenanhan230-del/WeChatMsg-4x',
    # project 是客户取源码的入口，必须指向本仓库。
    'project':FORK_URL,
    # upstream 标明来自哪里，供 GPL 的来源说明与致谢。
    'upstream':PROJECT_URL,'qce':PROJECT_URL,
    'website':'https://mofan6.github.io/moect/',
}
