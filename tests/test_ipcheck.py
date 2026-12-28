# -*- coding: utf-8 -*-
"""python3 -m unittest discover tests

页面样例只保留各站的排版，数值和 IP 都是编的（203.0.113.x 是文档专用地址）。
"""
import datetime as dt
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

_TMP = tempfile.mkdtemp()
os.environ["IPCHECK_RESULTS"] = os.path.join(_TMP, "results")
os.environ["IPCHECK_CONFIG"] = os.path.join(_TMP, "config.json")
os.environ.pop("IPAPI_IS_KEY", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import issue, parse, report, rules, server, sources   # noqa: E402
from core.parse import NotReady                          # noqa: E402

IP = "203.0.113.10"
COFFEE = """IP查询
Claude AI IP 检测
IP 203.0.113.10 评分
查询
0 高危
25
50
75
100 可信
96
极度纯净
使用场景 / 类型
IP 原生性
韩国 原生 IP
标记
家庭住宅IP
运营商类型
ISP
人机流量
人类 71.5%
机器 28.5%
人类偏多
场景评估ⓘ
10
TikTok
极佳
9
社媒运营
极佳
8
AI应用
推荐
ASN 自报类型
residential（住宅宽带）
IP 情报（威胁指标）
风险标记
未发现明显威胁
滥用等级
极度纯净
HTTP 蜜罐黑名单ⓘ
纯净
RPKI 状态ⓘ
NotFound（未声明）
风险深度检测
VPN
未检测到
代理 (Proxy)ⓘ
未检测到
Torⓘ
未检测到
爬虫/机器人
未检测到
12
检测源
12
纯净
0
黑名单
Spamhaus ZEN
zen.spamhaus.org
纯净ⓘ
© 2026 Net.Coffee · IP查询"""
PING0 = """PING0
IP 查询
查询结果
IP 地址
203.0.113.10

IP 位置
(说明?)
韩国 首尔错误提交
IP 类型
(说明?)
家庭宽带 IP
为什么双ISP还会显示"IDC机房IP"?
风控值 (说明?)
3%
极度纯净
原生 IP
(说明?)
原生 IP
大模型检测
(说明?)
家庭宽带的概率为 82%
共享人数 (说明?)
10 - 100 (一般)
适用场景 (说明?)
TikTok
★ ★ ★ ★ ★
✅ 非常适合
跨境电商
★ ★ ★ ★ ★
✅ 非常适合
社媒运营
★ ★ ★ ★ ☆
✅ 适合
AI 应用
★ ★ ★ ☆ ☆
⚠️ 可以尝试
🎋
ASN 历史
CIDR
信息
国家
首次出现
最近活跃 说明?
AS64500
203.0.113.0/24
ISP Example Telecom
韩国
-
📅 2026-12-27 20:26
AS64501
203.0.0.0/16
ISP Old Telecom
韩国
📅 2019-11-06 08:34
📅 2020-11-19 20:26
💥
企业历史
🐸
IP 位置历史
位置
时间
203.0.113.0/24
韩国 首尔
📅 -
🗺️
地图定位"""
IPPURE = """IPPure
Search
My IP 198.51.100.7 IPv4 Only
IP
203.0.113.10
ASN
AS64500 - Example
人机流量比
human 75%
IP来源
原生IP
IP属性
住宅IP
IPPure系数
12% 极度纯净
0
15"""
IPQS = """Proxy Detection Test for 203.0.113.10
Country
KR
VPN
No
PROXY
Yes
TOR
No
Fraud Score
80
Mail SPAM Block List
Blacklisted
Proxy/VPN Detection
Proxy/VPN Detected
IPQualityScore"""
SCAM = """203.0.113.10 Fraud Risk
Low Risk
← Lowest Risk
Fraud Score: 4
100
Scamalytics see low levels of traffic
Datacenter
Does the connecting device reside in a datacenter?
Datacenter
No
External Blacklists
Firehol
No
IP2ProxyLite
No
IPsum
No
Spamhaus
No
X4Bnet Spambot
No
Proxies
Anonymizing VPN
No
Tor Exit Node
No
Server
Yes
Public Proxy
No
Web Proxy
No
Search Engine Robot
No
Residential Proxy
Is this IP address part of a residential proxy network?
Residential Proxy
Yes
Scamalytics Ltd operate"""


def side(key, d, which, **kw):
    v = rules.JUDGES[key](d, **kw)
    return v and v.side(which)


class Pages(unittest.TestCase):
    def test_detect(self):
        for key, t in (("coffee", COFFEE), ("ping0", PING0), ("ippure", IPPURE), ("ipqs", IPQS), ("scam", SCAM)):
            self.assertEqual(parse.detect(t), key)
            self.assertEqual(parse.PARSERS[key](t)[0], IP, key)
        self.assertIsNone(parse.detect("随便一段字"))

    def test_coffee(self):
        d = parse.coffee(COFFEE)[1]
        self.assertEqual(side("coffee", d, "home"), ("ok", []))
        self.assertEqual(side("coffee", d, "pure"), ("ok", []))
        bad = COFFEE.replace("韩国 原生 IP", "韩国\n广播 IP").replace("NotFound（未声明）", "Invalid（无效）") \
            .replace("residential（住宅宽带）", "backbone（骨干网）").replace("滥用等级\n极度纯净", "滥用等级\n中风险") \
            .replace("12\n纯净\n0\n黑名单", "10\n纯净\n2\n黑名单").replace("爬虫/机器人\n未检测到", "爬虫/机器人\n已检测到")
        d = parse.coffee(bad)[1]
        self.assertEqual(len(side("coffee", d, "home")[1]), 3)
        self.assertEqual(len(side("coffee", d, "pure")[1]), 3)

    def test_coffee_still_loading(self):
        with self.assertRaisesRegex(NotReady, "没加载完"):
            parse.coffee(COFFEE.replace("人类 71.5%\n机器 28.5%\n", ""))

    def test_ping0(self):
        d = parse.ping0(PING0)[1]
        self.assertEqual((d["type"], d["home_prob"], d["stars"], d["share"]), ("家庭宽带", 82, [5, 5, 4, 3], "10 - 100"))
        self.assertEqual([h["asn"] for h in d["asn_history"]], ["AS64500", "AS64501"])
        self.assertEqual(side("ping0", d, "home"), ("ok", []))
        self.assertEqual(side("ping0", d, "pure"), ("ok", []))

    def test_ping0_recent_owner(self):
        d = parse.ping0(PING0.replace("-\n📅 2026-12-27 20:26", "📅 2026-08-01 10:00\n📅 2026-12-27 20:26"))[1]
        v = rules.judge_ping0(d, today=dt.date(2026, 12, 27))
        self.assertEqual(v.side("home"), ("bad", ["一年内换过 ASN"]))

    def test_ping0_not_clicked_is_pending(self):
        d = parse.ping0(PING0.replace("家庭宽带的概率为 82%", "点击检测"))[1]
        self.assertEqual(side("ping0", d, "home")[0], "pending")

    def test_ippure_drops_my_ip(self):
        d = parse.ippure(IPPURE)[1]
        self.assertNotIn("198.51.100.7", json.dumps(d))
        self.assertEqual(side("ippure", d, "home"), ("ok", []))

    def test_ipqs(self):
        d = parse.ipqs(IPQS)[1]
        self.assertEqual(len(side("ipqs", d, "pure")[1]), 2)
        self.assertEqual(len(side("ipqs", d, "home")[1]), 2)
        ok = parse.ipqs(IPQS.replace("PROXY\nYes", "PROXY\nNo").replace("\n80\n", "\n10\n").replace("\nBlacklisted", "\nNo SPAM Reports Found")
                        .replace("Proxy/VPN Detected", "Clean IP"))[1]
        self.assertEqual((side("ipqs", ok, "home"), side("ipqs", ok, "pure")), (("ok", []), ("ok", [])))
        with self.assertRaisesRegex(NotReady, "次数用完"):
            parse.ipqs("Proxy Detection Test You've reached your daily max lookups!")

    def test_scam(self):
        d = parse.scam(SCAM)[1]
        self.assertEqual(side("scam", d, "home"), ("bad", ["标记服务器"]))     # 住宅代理 Yes 放过
        self.assertEqual(side("scam", d, "pure"), ("ok", []))


class Apis(unittest.TestCase):
    def test_ip_api(self):
        ok = {"status": "success", "query": IP, "isp": "Example Telecom", "org": "", "mobile": False, "proxy": False, "hosting": False}
        self.assertEqual(side("ip_api", parse.ip_api(json.dumps(ok))[1], "home"), ("ok", []))
        d = parse.ip_api(json.dumps({**ok, "isp": "Amazon.com", "hosting": True}))[1]
        self.assertEqual(len(side("ip_api", d, "home")[1]), 2)
        self.assertEqual(side("ip_api", {**d, "mobile": True}, "home"), ("ok", []))
        with self.assertRaises(NotReady):
            parse.ip_api('{"status":"fail","message":"private range"}')

    def test_shodan(self):
        self.assertEqual(side("shodan", parse.shodan('{"detail":"No information available"}')[1], "pure"), ("ok", []))
        self.assertEqual(side("shodan", {"ports": [443], "tags": [], "hostnames": []}, "pure"), ("ok", []))
        self.assertEqual(len(side("shodan", {"ports": [22, 1080], "tags": ["vpn"], "hostnames": []}, "pure")[1]), 3)
        self.assertEqual(side("shodan", {"ports": []}, "home")[0], None)

    def test_ipapi_is_needs_key(self):
        with self.assertRaisesRegex(NotReady, "密钥"):
            parse.ipapi_is(json.dumps({"ip": IP, "company": "Example", "asn": "AS64500 Example"}))

    def test_ripe(self):
        raw = {"data": {"announced": True, "resource": "203.0.113.0/24", "asns": [{"asn": 64500, "holder": "x"}]}}
        self.assertEqual(side("ripe", parse.ripe(json.dumps(raw))[1], "pure"), ("ok", []))
        raw["data"]["asns"].append({"asn": 64501})
        self.assertEqual(side("ripe", parse.ripe(json.dumps(raw))[1], "pure")[0], "bad")

    def test_ipok(self):
        raw = {"geo": {"ip": IP}, "ipType": "residential", "risk": 35, "signals": ["hosting"]}
        ip, d = parse.ipok(json.dumps(raw))
        self.assertEqual((ip, side("ipok", d, "home")[0], side("ipok", d, "pure")[0]), (IP, "ok", "bad"))
        d = parse.ipok(json.dumps({**raw, "risk": 5, "ipType": "hosting", "signals": ["vpn"]}))[1]
        self.assertEqual((side("ipok", d, "home")[0], side("ipok", d, "pure")[0]), ("bad", "bad"))
        text = "目标 IP  203.0.113.10  (IPv4)\n网络类型  residential\n综合风险分  1/100  (低)\n特征信号  proxy\nAI 地区快照  x"
        self.assertEqual(parse.ipok(text)[1]["proxy"], True)


class Reports(unittest.TestCase):
    def test_score_layout(self):
        self.assertEqual((len(rules.SCORE["home"]), len(rules.SCORE["pure"])), (8, 9))
        self.assertEqual(sorted(report.ORDER), sorted(sources.SOURCES))
        self.assertEqual(set(report.ORDER), set(rules.SCORE["home"]) | set(rules.SCORE["pure"]))

    def test_input(self):
        good, bad = report.split_ips("8.8.8.8, 1.1.1.1:443\n8.8.8.8 192.168.1.1 2001:4860:4860::8888 abc")
        self.assertEqual(good, ["8.8.8.8", "1.1.1.1"])
        self.assertEqual(len(bad), 3)

    def test_missing_is_never_pass(self):
        r = report.build("9.9.9.9")
        self.assertEqual((r["score"]["home"]["ok"], r["score"]["home"]["pending"]), (0, 8))
        self.assertEqual(r["conclusion"], "还没有结果。")

    def test_add_and_keep_old_on_failure(self):
        page = IPPURE.replace(IP, "8.8.4.4")
        self.assertEqual(report.add_text(page, ["8.8.4.4"]), ("8.8.4.4", "ippure"))
        with self.assertRaisesRegex(NotReady, "不在这次查的"):
            report.add_text(page, ["1.1.1.1"])
        report.save("8.8.4.4", "ippure", error="连不上")
        x = next(s for s in report.build("8.8.4.4")["sources"] if s["key"] == "ippure")
        self.assertEqual((x["home"]["status"], x["error"]), ("ok", "连不上"))
        self.assertIn("8.8.4.4", report.to_text(report.build("8.8.4.4")))

    def test_uses(self):
        ip = "8.8.4.8"
        def got():
            return {u["name"]: u for u in report.build(ip)["uses"]}
        self.assertEqual({u["verdict"] for u in got().values()}, {"没查齐"})
        report.save(ip, "shodan", {"found": False})
        report.save(ip, "ipqs", parse.ipqs(IPQS)[1])
        self.assertEqual(got()["自己上网、搭节点"]["verdict"], "适合")
        self.assertEqual(got()["金融、支付、怕被风控"]["verdict"], "没查齐")      # 有没过的，也还差一个
        report.save(ip, "scam", parse.scam(SCAM.replace("Server\nYes", "Server\nNo"))[1])
        self.assertEqual(got()["金融、支付、怕被风控"]["verdict"], "不建议")
        report.save(ip, "coffee", parse.coffee(COFFEE)[1])
        ai = got()["ChatGPT、Claude"]
        self.assertEqual((ai["verdict"], ai["ok"]), ("要留意", 2))
        report.save(ip, "ip_api", {"countryCode": "HK", "isp": "x", "hosting": False, "proxy": False})
        self.assertIn("用不了", got()["ChatGPT、Claude"]["text"])
        report.save(ip, "ping0", parse.ping0(PING0)[1])
        self.assertIn("10 - 100", got()["养号、TikTok、跨境电商"]["text"])
        self.assertIn("在乎：", report.to_text(report.build(ip)))
        for u in rules.USES:
            self.assertTrue(u["care"] and u["more"])
            self.assertTrue(all(k.split(":")[0] in rules.ORDER and role for k, role in u["keys"]))
        before = report.build(ip)["score"]
        old, rules.USES = rules.USES, []
        try:
            self.assertEqual(report.build(ip)["score"], before)             # 不影响分数
        finally:
            rules.USES = old

    def test_wrong_ip_rejected(self):
        old = sources._get
        sources._get = lambda *a, **k: json.dumps({"status": "success", "query": "1.0.0.1", "isp": "x"})
        try:
            with self.assertRaisesRegex(NotReady, "没采用"):
                sources.fetch("ip_api", "1.1.1.1")
        finally:
            sources._get = old


class Issue(unittest.TestCase):
    """GitHub 上的“测 IP”：用假的 GitHub 接口走一遍。"""
    def setUp(self):
        self.calls, self.comments = [], []
        self.old = issue.api, issue.run
        issue.api, issue.run = self.api, lambda ips: [report.save(ip, "ip_api", {"hosting": False, "proxy": False, "isp": "x|@a<b>"}) for ip in ips]

    def tearDown(self):
        issue.api, issue.run = self.old
        for ip in report.saved():
            report.remove(ip)

    def api(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "GET":
            return self.comments
        if method == "POST":
            c = {"id": len(self.comments) + 1, "html_url": "u", "user": {"login": issue.BOT}, "body": body["body"]}
            self.comments.append(c)
            return c
        if method == "PATCH" and "comments/" in path:
            self.comments[int(path.rsplit("/", 1)[1]) - 1]["body"] = body["body"]

    def test_flow(self):
        ip = "9.9.9.9"
        report.remove(ip)
        issue.on_open({"number": 1, "body": "### 要测的 IP\n\n%s\n10.0.0.1 $(id)" % ip})
        body = self.comments[0]["body"]
        self.assertIn("**家宽 1/8**", body)
        self.assertIn("不算过，也不算不过", body)
        self.assertNotIn("@a", body)
        self.assertIn("家宽 1/8", self.calls[-1][2]["title"])
        report.remove(ip)                                    # 换一台机器，只靠回帖里存的字段
        page = IPQS.replace(IP, ip).replace("Report", "[Report](https://x.example/a)")
        issue.on_comment({"number": 1}, {"body": page})
        self.assertIn("补上了 9.9.9.9 的 IPQS", self.comments[-1]["body"])
        self.assertIn("ip-check:", self.comments[0]["body"])
        self.assertEqual(report.load(ip)["sources"]["ip_api"]["data"]["isp"], "x|@a<b>")
        issue.on_comment({"number": 1}, {"body": "随便聊聊"})
        self.assertIn("认不出", self.comments[-1]["body"])

    def test_public_hides_values(self):
        ip, issue.PUBLIC = "9.9.9.9", True
        self.addCleanup(setattr, issue, "PUBLIC", False)
        issue.on_open({"number": 1, "body": "### 要测的 IP\n\n" + ip})
        issue.on_comment({"number": 1}, {"id": 77, "body": IPQS.replace(IP, ip)})
        body = self.comments[0]["body"]
        self.assertIn(("DELETE", "issues/comments/77", None), self.calls)
        self.assertIn("**IPQS**：没过，数值看原站", body)
        self.assertNotIn("80", body.split(issue.TAG)[0])
        issue.unpack(body)
        self.assertEqual(report.load(ip)["sources"]["ipqs"]["data"], {"judged": {"home": "bad", "pure": "bad"}})
        report.hide_values(ip)                               # 再来一遍也不变
        self.assertEqual(report.load(ip)["sources"]["ipqs"]["data"]["judged"]["pure"], "bad")

    def test_bad_input(self):
        issue.on_open({"number": 1, "body": "### 要测的 IP\n\n; rm -rf / 10.0.0.1"})
        self.assertIn("没有能查的 IP", self.comments[0]["body"])

    def test_limit(self):
        good, bad = issue.pick("1.1.1.1 8.8.8.8 9.9.9.9 8.8.4.4")
        self.assertEqual((len(good), len(bad)), (3, 1))
        self.assertEqual(issue.pick("[8.8.8.8](https://ip.net.coffee/ip/8.8.8.8)")[0], ["8.8.8.8"])

    def test_unmark(self):
        self.assertEqual(issue.unmark("| [A](http://x) | B |\n| --- | --- |\n## C"), "A \n B".replace(" ", "") + "\nC")

    def test_scam_api_missing_is_pending(self):
        ext = {"firehol": {"ip_blacklisted_30": False, "ip_blacklisted_1day": False, "is_proxy": False},
               "ip2proxy_lite": {"proxy_type": "0", "ip_blacklisted": False}, "ipsum": {"ip_blacklisted": False},
               "spamhaus_drop": {"ip_blacklisted": False}, "x4bnet": {"is_tor": False, "is_blacklisted_spambot": False}}
        raw = {"scamalytics": {"status": "ok", "ip": IP, "scamalytics_score": 5, "scamalytics_risk": "low",
                               "scamalytics_proxy": {"is_datacenter": False, "is_vpn": False}}, "external_datasources": ext}
        ip, d = parse.scam_api(raw)
        v = rules.judge_scam(d)
        self.assertEqual((ip, v.side("home"), v.side("pure")[0]), (IP, ("pending", ["缺：网页代理"]), "ok"))
        raw["scamalytics"]["scamalytics_proxy"]["is_vpn"] = True
        self.assertEqual(rules.judge_scam(parse.scam_api(raw)[1]).side("home")[0], "bad")
        ext["firehol"] = {}
        self.assertEqual(rules.judge_scam(parse.scam_api(raw)[1]).side("pure")[0], "pending")


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = server.Server(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = "http://127.0.0.1:%d" % cls.srv.server_port

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def call(self, path, body=None, **headers):
        h = {"X-IP-Check": "1", **headers}
        req = urllib.request.Request(self.url + path, None if body is None else json.dumps(body).encode(), h)
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with op.open(req) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_page_and_guards(self):
        self.assertEqual(self.call("/")[0], 200)
        self.assertEqual(self.call("/", Host="evil.example")[0], 403)
        self.assertEqual(self.call("/api/state", {}, **{"X-IP-Check": "0"})[0], 403)
        self.assertEqual(self.call("/../ipcheck.py")[0], 404)
        self.assertEqual(self.call("/api/start", {})[0], 400)

    def test_key_not_returned(self):
        self.assertEqual(self.call("/api/key", {"key": "test_key_123"})[0], 200)
        code, body = self.call("/api/state", {})
        self.assertNotIn(b"test_key_123", body)
        self.assertTrue(json.loads(body)["key"])
        if os.name != "nt":
            self.assertEqual(os.stat(report.CONFIG).st_mode & 0o077, 0)
        self.call("/api/key", {"key": ""})
        self.assertFalse(os.path.exists(report.CONFIG))


if __name__ == "__main__":
    unittest.main()
