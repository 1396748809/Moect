# 发版流程

签名私钥在本机 `C:\Users\cui19\.moect-publisher\signing-key.pem`。

**它不在仓库里，也永远不要提交或上传。** 丢了就等于失去更新渠道，只能让所有客户端换公钥重新发版。

## 现在的渠道

```
清单   https://updates.cdymail.top/channel/stable.json
Worker yourarchive-channel（Cloudflare，自定义域）
公钥   ui/online-config.json 里的 public_key
```

清单是 Ed25519 签名的静态 JSON，客户端用内置公钥验签。服务器不需要任何逻辑，只负责发文件。

## 一次性初始化

只有第一次需要，已经有密钥就跳过。

```powershell
python scripts/publish_channel.py init --domain cdymail.top
```

它会生成密钥、写 `ui/online-config.json`、在网络外建一个空的发布草稿。

> 若 `ui/online-config.json` 已存在但密钥不在，脚本会拒绝执行——这是防止悄悄换掉线上公钥的保护。真要换，先把旧配置挪走。

## 每次发版

```powershell
# 1. 改版本号
#    core/version.py 里的 VERSION

# 2. 构建安装包与便携包
.\scripts\installer\build.ps1 -OutputDirectory .\release

# 3. 发布
python scripts/publish_channel.py release `
  --version 2.0.0-windows `  # 注意：版本号必须是 x.y.z
  --installer .\release\YourArchive-2.0.0-windows-Setup-x64.exe `
  --portable  .\release\YourArchive-2.0.0-windows-Windows-x64.zip `
  --notes .\release\notes.md `
  --dry-run                  # 先空跑，确认无误再去掉
```

发布器会做这些检查，任何一条不过就中止：

- 安装包的文件版本号与填写的版本一致
- 便携包里的 `program-files.json` 版本一致，且含更新组件
- 两种包裹里的 `online-config.json` 公钥与当前一致
- 版本必须高于已发布版本
- 每个文件的 sha256 写进清单

**超过 20 MB 的包会自动切成 20 MB 分片**逐块上传，所以 76 MB 的安装包也能走 Cloudflare，不需要另找大文件托管。

## 公告

```powershell
python scripts/publish_channel.py announce --title "2.0.0 已发布" --file notice.md --days 90
```

正文里的本地图片会被自动上传并替换成线上地址。

## 撤下某条公告

```powershell
python scripts/publish_channel.py withdraw --id <公告编号>
```

## 发布后必须验一遍

```powershell
# 抓下来看
curl.exe -sS --noproxy '*' https://updates.cdymail.top/channel/stable.json

# 用程序自己的逻辑验签
python -c "import json,urllib.request,sys; sys.path.insert(0,'.'); from core.online_protocol import verify_feed; cfg=json.load(open('ui/online-config.json',encoding='utf-8')); op=urllib.request.build_opener(urllib.request.ProxyHandler({})); req=urllib.request.Request(cfg['endpoint'],headers={'User-Agent':'MoectUpdater/1.2.0'}); print(verify_feed(json.loads(op.open(req).read()),cfg['public_key'],set(cfg['hosts']))['release'])"
```

## 两个坑

**一、本机代理会拦新域名。** 用 `--noproxy '*'` 或 `ProxyHandler({})`。Cloudflare 还会按 UA 拦，脚本里的 `MoectUpdater/1.2.0` 是能通的，别用浏览器 UA 之外的默认 UA 去测。

**二、清单里的 `expires_at` 是一年。** 到期前必须再发布一次，否则客户端会认为清单失效。发版频率低于一年时，单独跑一次 `publish` 续期即可。

## 与安装包的关系

`ui/online-config.json` 会被打进安装包。**换公钥必须同时换清单与客户端**，否则老客户端验不过新清单。这也是为什么脚本要拦住“静默更换密钥”。
