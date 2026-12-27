# IP 多源检测

填一个 IP，10 个检测站的结果放在一起，告诉你它像不像真家宽、干不干净，每个站为什么过、为什么不过。VPS、静态住宅、代理出口都能查。

![查 8.8.8.8 的结果页](docs/images/screenshot.png)

## 怎么用

**网页版：** 双击 `start.bat`（Windows）或 `start.command`（Mac），浏览器会自动打开。

1. 填 IP，点“检测”。5 个站自动查，几秒出结果。
2. 蓝色框里还有 5 个站，点开，在那一页按 Ctrl+A、Ctrl+C。
3. 回到工具按 Ctrl+V。它自己认是哪个站、哪个 IP，分数马上更新。

每一行右边的“打开”会跳到那个站上这个 IP 的页面。

**让 AI 查：** 把这个文件夹或仓库给它，说一句：

> 按 AGENTS.md 测一下这个 IP：1.2.3.4

**命令行：** `python3 ipcheck.py 1.2.3.4`，多个 IP 用空格隔开。

只要电脑上有 Python 3.8 以上，不用装别的东西。

## 分数

| | 看什么 | 几个源 | 哪些 |
|---|---|---|---|
| 家宽分 | 像不像真家宽 | 8 | net.coffee、ping0、IPPure、IPQS、Scamalytics、ipapi.is、ip-api、IPOK |
| 纯净分 | 有没有风险记录 | 9 | net.coffee、ping0、IPPure、IPQS、Scamalytics、ipapi.is、Shodan、IPOK、RIPEstat |

- 分子是“过”的源数。没查到写“待查”，不算过，也不算不过。
- 点“用来做什么”里的用途，会标出关键源，见下面。
- 每个源看哪些字段、过线是多少：[判定规则](docs/判定规则.md)，每个源都有一张标注图。
- 各站自己也会改结果，同一个 IP 隔几天分数会变。

## 适合什么

网页版点一个用途：标出关键源和重要度（“关键 1”最重要），写明过了几个、哪个没过、哪个待查，点名字能跳过去。源的位置不变。同时查几个 IP 时有对比表，点列头排序，再点一次恢复。命令行会把 4 种用途都列出来。

| 用途 | 关键源，越靠前越重要 | 另外要看 |
|---|---|---|
| 养号、TikTok、跨境电商 | ping0、IPPure、ipapi.is、net.coffee | ping0、IPOK 估的共用人数 |
| 金融、支付、怕被风控 | IPQS、Scamalytics | |
| ChatGPT、Claude | net.coffee 的 AI 场景分、IPQS、Scamalytics | 以实际能不能打开为准 |
| 自己上网、搭节点 | Shodan | 线路和速度要另外测 |

这是按各站查的内容推断的，平台没有公开自己用哪家的数据。它只提示，不改两个分数。

- 适合：关键源全过。要留意：没过的不到一半。不建议：一半以上没过。
- 关键源没查齐就写“没查齐”，不下结论。
- 一个源家宽和纯净两边都过，才算它过。

对应关系在 `core/rules.py` 的 `USES`，改那里就行。

## 自动查和要打开网页的

| 自动查 | 打开网页，复制回来 | 为什么不能自动 |
|---|---|---|
| ip-api | net.coffee | 站点不让程序访问它的接口 |
| Shodan | IPPure | 结果要在浏览器里才出得来 |
| RIPEstat | ping0 | 要真人验证 |
| IPOK（每天 15 次） | Scamalytics | 站点条款禁止程序抓取 |
| ipapi.is（要免费密钥） | IPQS | 网页每天限次 |

各站条款的核对结果在 [来源与条款](docs/来源与条款.md)。

**ipapi.is 密钥：** 在 [ipapi.is](https://ipapi.is/) 注册免费账号就有，每天 1000 次。填在网页版的“设置”里，或设成环境变量 `IPAPI_IS_KEY`。不填也能用，这个源一直是“待查”。

## 新买了 VPS

填 IP 能看家宽和纯净。CPU、硬盘、网速、回国线路要登录到那台机器上测：

1. 先跑一次 [NodeQuality](https://github.com/LloydAsp/NodeQuality) 看硬件和线路：`bash <(curl -sL https://run.NodeQuality.com)`。结果会传到网页上。
2. 再跑 [Check.Place 的 IP 质量脚本](https://github.com/xykt/IPQuality) 看 ChatGPT、流媒体能不能用：`bash <(curl -sL https://IP.Check.Place) -p -n`。

这些结果单独看，不算进两个分数。都是别人的脚本，正在给人用代理的机器避开高峰再跑。

## 你的数据

- 查询结果存在本机 `results` 文件夹，不上传。
- 被查的 IP 会发给上面这些站，这是查询必须的。ip-api 的免费接口走 http，途中不加密。
- 粘贴的网页只留判定用的字段，整页文字不保存。IPPure 页面上带着你自己的 IP，也不会存。
- 网页版只有本机能打开。
- 删掉整个文件夹就是卸载。

## 常见情况

| 情况 | 怎么办 |
|---|---|
| 一个站都连不上 | 检查网络和代理。工具跟着系统代理走 |
| 复制回来说“没加载完” | 回那一页等几秒，看到结果再复制 |
| ping0 的家宽是“待查” | 先点它页面上“大模型检测”旁边的“点击检测”，再复制 |
| IPQS 说次数用完 | 明天再查 |
| 填了 IPv6 | 只支持 IPv4，好几个源不支持 IPv6 |

## 改规则

门槛、哪个源算哪个分，都在 `core/rules.py` 开头。改完跑一遍 `python3 -m unittest discover tests`。

## 其他

- 参考了哪些项目、改进了什么：[参考与改进](docs/参考与改进.md)
- 版本记录：[CHANGELOG](CHANGELOG.md)
- 许可证还没定，定之前保留所有权利。标注图里各站的界面、名称和商标归各站所有。
