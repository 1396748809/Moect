# YourArchive

**把微信里说过的话，变成一份能离线打开、长期保存的档案。**

本地处理 · 数据不出本机 · 不接云端大模型

---

## 这是什么

换手机、清缓存、删好友、公众号停更 —— 这些年说过的话很容易就没了。

YourArchive 在**你自己的电脑上**读取微信的本地数据，导出成可以双击打开、断网也能看的档案。它只读，不修改、不回写微信；全过程不联网，也不把内容发到任何服务器。

代码是 Python 3.11 + pywebview/WebView2 + React/TypeScript，界面用 WebView2 渲染。

## 能留下什么

| 内容 | 说明 |
| --- | --- |
| 聊天记录 | 单聊、群聊、公众号、系统消息；文字、图片、语音、视频、文件、引用、转账、合并转发 |
| 朋友圈 | 我的、公共、指定账号；九宫格、视频、可用的点赞评论 |
| 表情包 | 收藏的表情、自定义表情、已安装专辑，保留动画 |
| 微信收藏 | 按类型、日期、关键词筛选，导出正文与可用附件 |

导出格式：**HTML / JSON / JSONL / TXT / CSV / Markdown / Excel / SQLite**，可选 ZIP 与 AES-256 加密。

导出的 HTML 自带搜索、按时间筛选、引用展开、合并转发独立页，媒体随包保存。

## 怎么工作

```
连接微信（或打开已解密的备份）
      ↓
本机读取、本机解密、本机解析
      ↓
导出成文件夹：网页阅读器 + 原始数据
```

**没有服务器参与。** 你在断网状态下也能跑完整流程。

### 默认位置

数据、导出和安装都放在**非系统盘**的 `YourArchive` 目录（D/E/F/G 中第一个可写的盘）。机器上只有 C 盘时退回 `%LOCALAPPDATA%\YourArchive`。

导出目录可以在设置里改。

## 接入 Agent（MCP）

`YourArchiveMCP.exe` 以 stdio 提供 10 个工具，供 Codex、Claude Code 一类的本地 agent 调用：

| 工具 | 作用 |
| --- | --- |
| `library_info` | 账号、快照位置、会话总数 |
| `list_conversations` | 按名称找会话 |
| `session_summary` | 一个会话有多少条、时间范围 |
| `read_messages` | 分页读消息，支持关键词与日期 |
| `list_favorites` | 翻收藏 |
| `list_moments` | 看朋友圈 |
| `list_action_candidates` | 规则粗筛出「可能要处理」的消息 |
| `update_action_status` | 改状态：待判断 / 今日待办 / 已处理 / 已忽略 |
| `action_summary` | 四个状态各多少条 |
| `export_chat` | 导出（默认关闭，需在设置里显式开启） |

九个只读，一个受限写。

**路径不再硬编码**：启动器 `scripts/mcp_launcher.mjs` 会依次查 `YOURARCHIVE_MCP` 环境变量、`install.json`、`YOURARCHIVE_HOME`、用户级安装目录，最后才扫 D/E/F 盘。程序换位置不用改 agent 配置。

```toml
# Codex 的 ~/.codex/config.toml
[mcp_servers.yourarchive]
command = "node"
args = ["<repo>/scripts/mcp_launcher.mjs"]
```

## 边界

**只做本人账号。** 只用来导出你本人账号的记录。配偶、员工、他人的账号一律不做。

**软件免费。** 不接代导的单，也不卖任何形式的服务。自己下载、自己导出。

**只做 Windows。** Windows 10 1809 或更新的 64 位系统，需要 WebView2 Runtime。上游的 macOS 与 Linux 版本不在本仓库。

**不破解。** 读取的是本机上已存在的微信数据，不抓包、不碰服务器、不伪造登录态。

**朋友圈只能导出本机缓存过的部分。** 没刷到过的动态不在本机，任何工具都拿不到。

## 和上游的关系

本仓库是 [mofan6/Moect](https://github.com/mofan6/Moect) 的二次开发版本，遵循 GPL-3.0。

上游同时维护 Windows / macOS / Linux 三条线；**本分支只做 Windows**，macOS 与 Linux 的源码在上游各自的 `macos` / `linux` 分支里，这里不含。

我们的改动集中在这几处：品牌与字体（Noto Sans SC）、数据目录、MCP 接口、待办清单、若干上游 bug 修复。

按 GPL-3.0，`LICENSE`、`THIRD_PARTY_LICENSES/` 与源码里的著作权声明全部保留。**上游的预编译包与本分支不通用**，请勿混装。

## 下载

最新版在 [Releases](https://github.com/bruee-lab/YourArchive/releases/latest)。

| 包 | 适合 |
| --- | --- |
| `YourArchive-*-Setup-x64.exe` | 普通使用，双击安装 |
| `YourArchive-*-Windows-x64.zip` | 免安装，解压即用 |
| `YourArchive-*-Source.zip` | 对应的源码 |

需要 Windows 10 1809 或更新、64 位。缺少 WebView2 时安装包会自动准备（这一步需要联网）。

装好后：打开并登录电脑微信 → 启动 YourArchive → 点「连接微信」。

也可以先打开已有的解密备份，或用虚构的演示数据体验界面。

## 从源码构建

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
python scripts/build.py

# 安装 Inno Setup 6.5+ 后生成安装包
.\scripts\installer\build.ps1 -OutputDirectory .\release
```

装好后：打开并登录电脑微信 → 启动 YourArchive → 点「连接微信」。

## 还没做的

写在这里，免得有人以为已经能用：

- **定时日报**：还没有每天定时跑一遍的能力
- **macOS / Linux**：不做

## 合规与风险

这个工具做的事，在腾讯看来属于「规避技术措施」，而不是「导出自己的数据」。

2025-10-20，chatlog 与 PyWxDump 在同一天清空仓库，只留下一份移除通知。2026-07-07，腾讯依据 17 U.S.C. §1201 向 GitHub 发函，一次性连带删除 **3.2k 个仓库**（含全部 fork）。同一个 DMCA 仓库里，2026 年腾讯相关通知有三十余条。

关键的一点：那些通知里，腾讯明确承认「用户对其数据保有全部合法权利」。它主张的是**数据库格式、密钥派生与技术措施**受保护，提取密钥构成规避。

所以问题不在导出，在拿钥匙。

本项目的两条读取路径，风险完全不同：

| 路径 | 做什么 | 风险 |
| --- | --- | --- |
| **打开已解密的备份** | 只读普通 SQLite 与文件 | 低 |
| **连接正在运行的微信** | 在 `Weixin.exe` 进程内存里定位并还原数据库密钥 | 高 |

第二条路径对应 `wx4/key.py`：枚举微信进程、在可读内存里找 `com.Tencent.WCDB.Config.Cipher` 配置对象、按固定掩码异或还原密钥、再用数据库首页的 HMAC-SHA512 校验。这套实现约 26 KB，且随微信版本变化失效——**它正是 DMCA §1201 指向的那一步**。

而真正把数据解出来的部分（`wx4/decrypt.py`）只有约 10 KB：SQLCipher 4 的页面解密是公开算法，逐页 AES-256-CBC 加 HMAC 校验，本身不构成争议。

**换句话说：技术难点和合规风险，落在同一处。**

使用本工具请自行评估：导出的是你本人账号的记录，风险与后果由使用者承担。项目不提供规避技术措施的服务，也不对因使用产生的争议负责。

## 交流与反馈

- **QQ 群：1136429729** —— 用户交流、问题反馈、版本通知。在 QQ 里按群号搜索即可加入。
- 提交问题请附：Windows 版本、微信版本、卡在哪一步的截图。
- 也可以在 [Issues](https://github.com/bruee-lab/YourArchive/issues) 反馈。

> 与本工具的处理边界一致：本群只讨论**本人**账号的记录导出，不承接他人账号。

## 许可证

[GPL-3.0](LICENSE)。YourArchive 是独立项目，与微信、腾讯及相关开源项目没有隶属关系。

- [原始著作权声明](THIRD_PARTY_LICENSES/Moect-NOTICES.txt)
- [第三方许可证](THIRD_PARTY_LICENSES)
- 上游项目：[mofan6/Moect](https://github.com/mofan6/Moect)
