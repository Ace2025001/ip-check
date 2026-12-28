# IP 多源检测

一份让 AI 照着做的检查说明：查一个 IP 像不像真家宽、干不干净，也能把一台 VPS 从头到尾检查一遍。

> 非官方工具，和下面任何一家检测站都没有关系。只给自己偶尔查自己要用的 IP。不要做成对外的查询网站，不要批量扫 IP。

## 怎么用

把这份说明给你平时用的 AI：**[IP 和 VPS 检查说明](docs/IP和VPS检查说明.md)**，再说一句：

> 按这份说明查一下这个 IP：1.2.3.4

> 按这份说明全面检查我这台 VPS

- **查 IP：** 10 个检测站各看一次，给出两个分数、每个站为什么过或不过。
- **查 VPS：** 再加配置、CPU、硬盘、回国线路、测速、AI 解锁。不改代理、端口和系统设置，但会临时装检测工具，跑之前先告诉你。

要真人点的验证，AI 会让你来点。查不到的写“待查”。

下面是可选的，不用也行。

## 可选：在 GitHub 上填表单查 IP

填 IP，约 1 分钟后结果自动回帖。自动查到 5 个源，其余要填密钥或自己复制来补。

**[打开“测 IP”表单](https://github.com/Ace2025001/ip-check/issues/new?template=test-ip.yml)**（只有仓库主人提交才会查，别人看下一节）

1. 填 IP，一行一个，一次最多 3 个，点提交（Create）。
2. 先回“正在查”，查完换成结果：两个分数、一句结论、每个源过没过和原因、4 种用途合不合适。
3. 有待查的源，点它的名字打开网页，整页复制，贴成一条回复。分数自动更新。
4. 回复“重查”，再查一遍。

**公开仓库里填的 IP 和结果谁都能看到。** 自己的 VPS、家里的 IP，建议在私有仓库或电脑版里测。

| 源 | 在 GitHub 上 |
|---|---|
| net.coffee、ip-api、Shodan、IPOK、RIPEstat | 自动 |
| ipapi.is、Scamalytics | 填了密钥就自动，不填就待查 |
| ping0、IPPure、IPQS | 自己打开，复制来补 |

## 可选：表单放到自己账号里用

1. 点右上角 **Use this template** 或 **Fork**。没有第一个按钮，就用 GitHub 的[导入功能](https://github.com/new/import)，可以选成私有。
2. 在你那份的 **Settings** 里打开 Issues，在 **Actions** 页启用工作流。
3. 在你那份的 Issues 里点 New issue，选“测 IP”。

**密钥（可选）：** 在你那份的 Settings → Secrets and variables → Actions 里添加。只有你的工作流能读。不要写进文件或回复。

- `IPAPI_IS_KEY`：[ipapi.is](https://ipapi.is/) 免费账号，每天 1000 次。
- `SCAMALYTICS_USER`、`SCAMALYTICS_KEY`：[Scamalytics 接口](https://scamalytics.com/ip/api/pricing)免费档，每月 5000 次。它不给“网页代理”这一项，家宽这边最多显示待查，不会算过；想补齐就复制网页。

各站和 GitHub 的规定见[来源与条款](docs/来源与条款.md)。

## 分数

| | 看什么 | 几个源 | 哪些 |
|---|---|---|---|
| 家宽分 | 像不像真家宽 | 8 | net.coffee、ping0、IPPure、IPQS、Scamalytics、ipapi.is、ip-api、IPOK |
| 纯净分 | 有没有风险记录 | 9 | net.coffee、ping0、IPPure、IPQS、Scamalytics、ipapi.is、Shodan、IPOK、RIPEstat |

- 分子是“过”的源数。没查到写“待查”，不算过，也不算不过。
- 每种用途看哪几个关键源，见下面。
- 每个源看哪些字段、过线是多少：[判定规则](docs/判定规则.md)，6 个源有标注图。
- 各站自己也会改结果，同一个 IP 隔几天分数会变。

## 适合什么

GitHub 的结果里 4 种用途都会列出来。电脑版网页点一个用途：标出关键源和重要度（“关键 1”最重要），写明过了几个、哪个没过、哪个待查，点名字能跳过去。源的位置不变。同时查几个 IP 时有对比表，点列头排序，再点一次恢复。命令行会把 4 种用途都列出来。

| 用途 | 在乎什么 | 关键源，越靠前越重要 |
|---|---|---|
| 养号、TikTok、跨境电商 | **像不像普通人家里的网。** 机房 IP 或很多人共用的 IP，容易被要求验证、限制流量 | ping0（判家宽、估共用人数）、IPPure（判家宽和风险）、ipapi.is（判机房和代理）、net.coffee（信任分） |
| 金融、支付、怕被风控 | **有没有欺诈和代理记录。** 风险分高，付款容易被拒或多一道验证。IP 所在国家最好和账号、银行卡一致 | IPQS、Scamalytics（欺诈评分） |
| ChatGPT、Claude | **所在地区支不支持，IP 有没有被滥用过。** 分数只是参考，以实际能不能打开为准 | net.coffee（AI 场景分）、IPQS、Scamalytics（欺诈评分） |
| 自己上网、搭节点 | **快、稳、没有多开的端口。** 像不像家宽不重要，速度和线路要另外测 | Shodan（开放端口） |

这是按各站查的内容推断的，平台没有公开自己用哪家的数据。它只提示，不改两个分数。

- 适合：关键源全过。要留意：没过的不到一半。不建议：一半以上没过。
- 关键源没查齐就写“没查齐”，不下结论。
- 一个源家宽和纯净两边都过，才算它过。

介绍和对应关系都在 `core/rules.py` 的 `USES`，改那里就行。

## 可选：电脑版

想在自己电脑上用，下载整个仓库，双击 `start.bat`（Windows）或 `start.command`（Mac），要有 Python 3.8 以上。

![电脑版查 8.8.8.8 的结果页](docs/images/screenshot.png)

- ip-api、Shodan、RIPEstat、IPOK 自动查，ipapi.is 在“设置”里填密钥后自动查。
- 其余 5 个站点开，按 Ctrl+A、Ctrl+C，回到工具按 Ctrl+V。
- 命令行：`python3 ipcheck.py 1.2.3.4`，多个 IP 用空格隔开。

## 你的数据

- 在 GitHub 上测的结果留在那个仓库的 Issues 里。仓库公开，结果就公开。不想留就删掉那条。
- 公开仓库里，IPQS、Scamalytics、IPPure、RIPEstat、ipapi.is 只写过没过，不写数值，因为它们的条款不许公开数据。
- 公开仓库里，贴的整页读完就删。但删之前那一小会儿别人能看到，IPPure 的网页上带着你自己的 IP，贴之前先把“My IP”那一行删掉。
- 电脑版的结果只存在本机 `results` 文件夹，整页文字不保存。
- 被查的 IP 会发给上面这些站，这是查询必须的。ip-api 的免费接口走 http，途中不加密。

## 常见情况

| 情况 | 怎么办 |
|---|---|
| 提交后一直没有回帖 | 只有仓库主人提交才会查。是主人的话，去 Actions 页看是不是没启用、额度用完或 GitHub 出故障 |
| 电脑版一个站都连不上 | 检查网络和代理。工具跟着系统代理走 |
| 复制回来说“没加载完” | 回那一页等几秒，看到结果再复制 |
| ping0 的家宽是“待查” | 先点它页面上“大模型检测”旁边的“点击检测”，再复制 |
| IPQS 说次数用完 | 明天再查 |
| 填了 IPv6 | 只支持 IPv4，好几个源不支持 IPv6 |

## 改规则

门槛、哪个源算哪个分，都在 `core/rules.py` 开头。改完跑一遍 `python3 -m unittest discover tests`。

## 其他

- 参考了哪些项目、改进了什么：[参考与改进](docs/参考与改进.md)
- 版本记录：[CHANGELOG](CHANGELOG.md)
- 许可证：[MIT](LICENSE)，只管这里的程序和说明。各站的名称、商标、界面和数据归各站所有，按它们自己的条款用。
- 数据来源包括 [IPOK](https://ipok.io)、[RIPEstat](https://stat.ripe.net) 等，完整名单见[来源与条款](docs/来源与条款.md)。
