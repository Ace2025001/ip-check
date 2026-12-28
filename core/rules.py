# -*- coding: utf-8 -*-
"""每个检测源怎么算过、怎么算不过。规则在这个文件里改，改完同步改 README.md 第一部分的表。

每个 judge_* 收一份整理好的字段（见 parse.py），返回 Verdict：
  home  家宽这一边：像不像真家宽    None=这个源不看这一边，[]=过，有内容=不过的原因
  pure  纯净这一边：有没有风险记录  同上
  missing  页面上没拿到的字段（影响这一边的，算待查，不当成过）
查不到就返回 None，外面一律记成“待查”。
"""
import datetime as dt
import re

HOME, PURE = "home", "pure"

# ---- 分数由哪些源组成：要增减源、改归属，只改这里 --------------------------
SCORE = {
    HOME: ["coffee", "ping0", "ippure", "ipqs", "scam", "ipapi_is", "ip_api", "ipok"],
    PURE: ["coffee", "ping0", "ippure", "ipqs", "scam", "ipapi_is", "shodan", "ipok", "ripe"],
}

# ---- 显示顺序：位置固定，不随用途变。先是主要看家宽的，再是主要看风险的 ----------
ORDER = ["ping0", "ippure", "ipapi_is", "coffee", "ip_api", "ipok", "ipqs", "scam", "shodan", "ripe"]

# ---- 适合什么：每种用途看哪几个关键源，越靠前越重要。只提示，不影响上面两个分数 --
# 按各源查的内容推断的，平台没有公开自己用哪家的数据。
# "coffee:ai" 只看 net.coffee 的 AI 场景分，其余看这个源整体过没过。
# care 是在乎什么，more 是补充说明，keys 是（源，为什么关键）。
USES = [
    {"id": "account", "short": "养号电商", "name": "养号、TikTok、跨境电商",
     "care": "像不像普通人家里的网",
     "more": "机房 IP 或很多人共用的 IP，容易被要求验证、限制流量。",
     "keys": [("ping0", "判家宽、估共用人数"), ("ippure", "判家宽和风险"),
              ("ipapi_is", "判机房和代理"), ("coffee", "信任分")], "shared": True},
    {"id": "pay", "short": "金融付款", "name": "金融、支付、怕被风控",
     "care": "有没有欺诈和代理记录",
     "more": "风险分高，付款容易被拒或多一道验证。IP 所在国家最好和账号、银行卡一致。",
     "keys": [("ipqs", "欺诈评分"), ("scam", "欺诈评分")]},
    {"id": "ai", "short": "AI", "name": "ChatGPT、Claude",
     "care": "所在地区支不支持，IP 有没有被滥用过",
     "more": "分数只是参考，以实际能不能打开为准。",
     "keys": [("coffee:ai", "AI 场景分"), ("ipqs", "欺诈评分"), ("scam", "欺诈评分")]},
    {"id": "node", "short": "上网节点", "name": "自己上网、搭节点",
     "care": "快、稳、没有多开的端口",
     "more": "像不像家宽不重要，速度和线路要另外测。",
     "keys": [("shodan", "开放端口")]},
]

# ---- 门槛 -------------------------------------------------------------------
COFFEE_TRUST_MIN = 90        # 信任分低于它不过
COFFEE_SCENE_MIN = 6         # 场景分低于它不过
COFFEE_HUMAN_MIN = 50        # 人类流量占比低于它不过（%）
COFFEE_DNSBL_MAX = 1         # 黑名单最多允许命中几家
CLEAN_BANDS = ("极度纯净", "纯净")   # ping0、IPPure 的标签
CLEAN_PCT_MAX = 25           # 没有标签时看百分比
PING0_HOME_MIN = 50          # 家宽概率低于它不过（%）
PING0_SHARE_MAX = 100        # 共享人数到它就不过
PING0_STAR_MIN = 3           # 场景星级低于它不过
PING0_CHANGE_DAYS = 365      # 多少天内换过 ASN / 国家算近期易主
IPQS_SCORE_MAX = 75          # 欺诈分到它就不过
SCAM_SCORE_MAX = 30          # 超过它不过
IPOK_RISK_MAX = 30           # 超过它不过
SHODAN_PORTS_MAX = 1         # 开放端口最多几个

PROXY_PORTS = {1080, 3128, 8080, 8888, 8118, 9050, 1194, 1723}
BAD_TAGS = {"cloud", "vpn", "proxy", "tor", "honeypot", "scanner", "c2",
            "compromised", "malware"}
CLOUD_HOSTNAMES = ("amazonaws", "googleusercontent", "vultr", "linode", "digitalocean",
                   "azure", "oraclecloud", "hetzner", "ovh", "contabo", "leaseweb", "akamai")
CLOUD_NAMES = ("gocodeit", "akamai", "linode", "digitalocean", "hostpapa", "3xk",
               "webhorizon", "halocloud", "datacamp", "choopa", "vultr", "ovh", "amazon",
               "aws", "google cloud", "microsoft", "azure", "oracle", "alibaba", "tencent",
               "m247", "leaseweb", "contabo", "hetzner", "atlas", "cloudflare", "scaleway",
               "upcloud", "kamatera")
# 投诉邮箱属于 IP 租赁平台
LEASE_DOMAINS = ("ipv4.global", "ipxo.com", "ipbroker.com", "ipv4broker.com",
                 "ipaddressbroker.com")


# 条款不许转发或公开数据的源。公开仓库的回帖里只写过没过，不写数值，也不存数值
NO_REPUBLISH = ("ipqs", "scam", "ippure", "ripe", "ipapi_is")


class Verdict:
    def __init__(self, home, pure, summary, missing_home=(), missing_pure=(), notes=()):
        self.home, self.pure, self.summary = home, pure, summary
        self.missing = {HOME: list(missing_home), PURE: list(missing_pure)}
        self.notes = list(notes)

    def side(self, which):
        """返回 (状态, 原因)。状态：ok / bad / pending；None=不看这一边。"""
        reasons = getattr(self, which)
        if reasons is None:
            return None, []
        if reasons:
            return "bad", list(reasons)
        if self.missing[which]:
            return "pending", ["缺：" + "、".join(self.missing[which])]
        return "ok", []


def _n(x):
    return "%g" % x


def _region(country):
    """有些地区本来就用不了部分场景，不拿来扣分。"""
    c = str(country or "").strip().upper()
    if c in ("HK", "MO"):
        return {"TikTok", "AI"}
    if c == "IN":
        return {"TikTok"}
    return set()


# ---------------------------------------------------------------- net.coffee
def judge_coffee(d, country=None):
    if d.get("trust") is None:
        return None
    home, pure = [], []
    skip = _region(country or d.get("country_code"))
    if d["trust"] < COFFEE_TRUST_MIN:
        pure.append("信任分 %s，低于 %d" % (_n(d["trust"]), COFFEE_TRUST_MIN))
    labels = d.get("scene_labels") or []
    for i, s in enumerate((d.get("scenes") or [])[:3]):
        name = ("TikTok", "社媒运营", "AI 应用")[i]
        label = labels[i] if i < len(labels) else ""
        if ("TikTok", "", "AI")[i] in skip or label == "地区不可用":
            continue
        if label == "不推荐" or (not label and s < COFFEE_SCENE_MIN):
            pure.append("%s 场景 %s 分，不推荐" % (name, _n(s)))
    human = d.get("human_pct")
    if d.get("human_label") == "机器偏多" or (human is not None and human < COFFEE_HUMAN_MIN):
        pure.append("机器流量偏多" + ("（人类 %s%%）" % _n(human) if human is not None else ""))
    if (d.get("dnsbl_hits") or 0) > COFFEE_DNSBL_MAX:
        names = d.get("dnsbl_hit_names") or []
        pure.append("命中 %d 家黑名单%s" % (d["dnsbl_hits"], "：" + "、".join(names) if names else ""))
    risk = str(d.get("risk_label") or "")
    if "高风险" in risk or risk.strip() in ("风险", "中风险", "风险IP", "high", "very high"):
        pure.append("滥用等级标%s" % risk)
    if d.get("is_abuser"):
        pure.append("标记滥用")
    if d.get("honeypot_hit"):
        pure.append("蜜罐黑名单命中")
    if d.get("is_crawler"):
        pure.append("标记爬虫")
    if "广播" in str(d.get("native_type") or ""):
        home.append("广播 IP")
    if "机房" in str(d.get("mark_type") or ""):
        home.append("标记为机房")
    if str(d.get("rpki_status") or "").lower() == "invalid":
        home.append("RPKI 无效")
    kind = str(d.get("asn_kind") or "").lower()
    if kind and kind not in ("residential", "mobile"):
        home.append("网络类型是%s" % {"backbone": "骨干网", "hosting": "机房托管",
                                     "business": "企业"}.get(kind, " " + kind))
    for key, name in (("is_proxy", "代理"), ("is_vpn", "VPN"), ("is_tor", "Tor")):
        if d.get(key):
            home.append("标记%s" % name)
    out = ["信任 %s" % _n(d["trust"])]
    if len(d.get("scenes") or []) == 3:
        out.append("场景 %s/%s/%s" % tuple(_n(x) for x in d["scenes"]))
    if human is not None:
        out.append("人类 %s%%" % _n(human))
    if d.get("mark_type"):
        out.append(str(d["mark_type"]))
    return Verdict(home, pure, "，".join(out),
                   [n for n, k in (("原生性", "native_type"), ("ASN 类型", "asn_kind"),
                                   ("RPKI", "rpki_status")) if not d.get(k)],
                   [n for n, k in (("人机流量", "human_pct"), ("场景", "scenes"),
                                   ("黑名单", "dnsbl_hits")) if d.get(k) in (None, [])],
                   d.get("notes") or [])


def coffee_ai(d, country=None):
    """net.coffee 的 AI 场景。返回 (状态, 说明)。"""
    scenes, labels = d.get("scenes") or [], d.get("scene_labels") or []
    label = labels[2] if len(labels) > 2 else ""
    if "AI" in _region(country or d.get("country_code")) or label == "地区不可用":
        return "bad", "这个地区用不了"
    if len(scenes) < 3:
        return "pending", ""
    bad = label == "不推荐" or (not label and scenes[2] < COFFEE_SCENE_MIN)
    return ("bad" if bad else "ok"), "%s 分 %s" % (_n(scenes[2]), label)


# ---------------------------------------------------------------- ping0
def _clean_band(pct, band, what):
    if band:
        return [] if band in CLEAN_BANDS else ["%s%s %s" % (what, _n(pct) + "%" if pct is not None else "", band)]
    return ["%s %s%%，高于 %d%%" % (what, _n(pct), CLEAN_PCT_MAX)] if pct > CLEAN_PCT_MAX else []


def _recent_change(history, key, today):
    """不同取值多于一个，且有一个是最近一年内才出现的。没写日期的不算。"""
    values = {str(h.get(key)) for h in history if h.get(key)}
    if len(values) < 2:
        return False
    limit = today - dt.timedelta(days=PING0_CHANGE_DAYS)
    for h in history:
        try:
            if dt.date.fromisoformat(str(h.get("first_seen"))[:10]) >= limit:
                return True
        except ValueError:
            pass
    return False


def judge_ping0(d, country=None, today=None):
    if d.get("pct") is None and not d.get("band"):
        return None
    home, pure = [], _clean_band(d.get("pct"), d.get("band"), "风控值 ")
    today = today or dt.date.today()
    if "机房" in str(d.get("type") or "") or "IDC" in str(d.get("type") or "").upper():
        home.append("类型是%s" % d["type"])
    if d.get("native") is False:
        home.append("广播 IP")
    low = re.match(r"\s*([\d,]+)", str(d.get("share") or ""))
    if low and int(low.group(1).replace(",", "")) >= PING0_SHARE_MAX:
        home.append("共享人数 %s" % d["share"])
    prob = d.get("home_prob")
    if prob is not None and prob < PING0_HOME_MIN:
        home.append("家宽概率只有 %s%%" % _n(prob))
    if _recent_change(d.get("asn_history") or [], "asn", today):
        home.append("一年内换过 ASN")
    if _recent_change(d.get("location_history") or [], "country", today):
        home.append("一年内换过国家")
    skip = _region(country)
    names = ("TikTok", "跨境电商", "社媒运营", "AI 应用")
    stars = d.get("stars") or []
    for i, s in enumerate(stars[:4]):
        if len(stars) >= 4 and ("TikTok", "", "", "AI")[i] in skip:
            continue
        if s < PING0_STAR_MIN:
            pure.append("%s 只有 %d 星" % (names[i], s))
    out = ["%s%s" % (_n(d["pct"]) + "% " if d.get("pct") is not None else "", d.get("band") or "")]
    if d.get("type"):
        out.append(d["type"])
    if prob is not None:
        out.append("家宽概率 %s%%" % _n(prob))
    if stars:
        out.append("场景 %s 星" % "/".join(map(str, stars)))
    miss = [n for n, k in (("IP 类型", "type"), ("原生 IP", "native")) if d.get(k) is None]
    if prob is None:
        miss.append("家宽概率（要先点页面上的“点击检测”）")
    return Verdict(home, pure, "，".join(x.strip() for x in out), miss, [] if stars else ["场景星级"])


# ---------------------------------------------------------------- IPPure
def judge_ippure(d, country=None):
    if d.get("pct") is None and not d.get("band"):
        return None
    home = []
    if "机房" in str(d.get("type") or ""):
        home.append("标记为机房")
    if "广播" in str(d.get("source") or ""):
        home.append("广播 IP")
    out = [("%s%% %s" % (_n(d["pct"]), d.get("band") or "")).strip()] if d.get("pct") is not None else [d["band"]]
    out += [str(d[k]) for k in ("type", "source") if d.get(k)]
    return Verdict(home, _clean_band(d.get("pct"), d.get("band"), "IPPure 系数 "), "，".join(out),
                   [n for n, k in (("IP 属性", "type"), ("IP 来源", "source")) if not d.get(k)])


# ---------------------------------------------------------------- IPQS
def judge_ipqs(d, country=None):
    if d.get("fraud_score") is None:
        return None
    home, pure = [], []
    if d["fraud_score"] >= IPQS_SCORE_MAX:
        pure.append("欺诈分 %s，到了 %d" % (_n(d["fraud_score"]), IPQS_SCORE_MAX))
    if d.get("spam"):
        pure.append("在垃圾邮件黑名单上")
    for key, name in (("proxy", "代理"), ("vpn", "VPN"), ("tor", "Tor")):
        if d.get(key):
            home.append("标记%s" % name)
    if d.get("detection_clean") is False:
        home.append("代理/VPN 检测没通过")
    return Verdict(home, pure, "欺诈分 %s" % _n(d["fraud_score"]),
                   [n for n, k in (("代理", "proxy"), ("VPN", "vpn"), ("TOR", "tor"),
                                   ("代理/VPN 检测", "detection_clean")) if d.get(k) is None],
                   ["垃圾邮件名单"] if d.get("spam") is None else [])


# ---------------------------------------------------------------- Scamalytics
SCAM_FLAGS = (("anonymizing_vpn", "匿名 VPN"), ("tor_exit_node", "Tor 出口"),
              ("server", "服务器"), ("public_proxy", "公开代理"), ("web_proxy", "网页代理"))
SCAM_LISTS = (("firehol", "Firehol"), ("ip2proxylite", "IP2ProxyLite"), ("ipsum", "IPsum"),
              ("spamhaus", "Spamhaus"), ("x4bnet_spambot", "X4Bnet"))


def judge_scam(d, country=None):
    if d.get("score") is None:
        return None
    home, pure = [], []
    if d["score"] > SCAM_SCORE_MAX:
        pure.append("分数 %s，高于 %d" % (_n(d["score"]), SCAM_SCORE_MAX))
    if d.get("risk") and d["risk"] != "low":
        pure.append("风险等级 %s" % {"medium": "中", "high": "高", "very_high": "很高"}.get(d["risk"], d["risk"]))
    flags, lists = d.get("proxies") or {}, d.get("blacklists") or {}
    home += ["标记%s" % name for key, name in SCAM_FLAGS if flags.get(key)]
    if flags.get("search_engine_robot"):
        pure.append("标记搜索引擎机器人")
    pure += ["%s 黑名单命中" % name for key, name in SCAM_LISTS if lists.get(key)]
    if d.get("datacenter"):
        home.append("标记机房")
    if re.search(r"data\s*-?\s*center", str(d.get("proxy_provider") or ""), re.I):
        home.append("代理商类型是机房")
    notes = ["标了住宅代理，按规则放过"] if flags.get("residential_proxy") else []
    return Verdict(home, pure, "分数 %s" % _n(d["score"]),
                   [name for key, name in SCAM_FLAGS if flags.get(key) is None],
                   [name for key, name in SCAM_LISTS if lists.get(key) is None], notes)


# ---------------------------------------------------------------- ip-api
def judge_ip_api(d, country=None):
    if d.get("hosting") is None and d.get("proxy") is None and not (d.get("isp") or d.get("org")):
        return None
    home = []
    if not d.get("mobile"):          # 移动网络直接算过
        if d.get("hosting"):
            home.append("标记机房")
        if d.get("proxy"):
            home.append("标记代理/VPN")
        names = " ".join(str(d.get(k) or "") for k in ("isp", "org", "asname", "as")).lower()
        hit = next((k for k in CLOUD_NAMES if k in names), None)
        if hit:
            home.append("运营商是云厂商 %s" % hit)
    kind = "移动网络" if d.get("mobile") else "机房" if d.get("hosting") else "非机房"
    return Verdict(home, None, "，".join(x for x in (kind, d.get("isp")) if x),
                   [n for n, k in (("hosting", "hosting"), ("proxy", "proxy")) if d.get(k) is None])


# ---------------------------------------------------------------- Shodan
def judge_shodan(d, country=None):
    if d.get("found") is False:
        return Verdict(None, [], "没有开放端口记录")
    if not any(k in d for k in ("ports", "tags", "hostnames")):
        return None
    ports = [int(p) for p in d.get("ports") or []]
    pure = []
    tags = sorted({str(t).lower() for t in d.get("tags") or []} & BAD_TAGS)
    if tags:
        pure.append("标签 %s" % "、".join(tags))
    if len(ports) > SHODAN_PORTS_MAX:
        pure.append("开了 %d 个端口：%s" % (len(ports), "、".join(map(str, ports))))
    bad = sorted(set(ports) & PROXY_PORTS)
    if bad:
        pure.append("开了代理常用端口 %s" % "、".join(map(str, bad)))
    host = next((h for h in d.get("hostnames") or [] if any(k in str(h).lower() for k in CLOUD_HOSTNAMES)), None)
    if host:
        pure.append("域名属于云厂商：%s" % host)
    return Verdict(None, pure, "端口 %s" % ("、".join(map(str, ports)) or "无"))


# ---------------------------------------------------------------- ipapi.is
def _abuser_high(v):
    s = str(v or "")
    if "Very High" in s or "(High)" in s:
        return True
    if isinstance(v, (int, float)):
        return v >= 0.03
    m = re.search(r"([\d.]+)\s*%", s)
    return bool(m) and float(m.group(1)) >= 3


def judge_ipapi_is(d, country=None):
    comp = d.get("company") if isinstance(d.get("company"), dict) else {}
    asn = d.get("asn") if isinstance(d.get("asn"), dict) else {}
    flags = ("is_datacenter", "is_proxy", "is_vpn", "is_tor")
    if all(d.get(k) is None for k in flags) and not (comp.get("type") or asn.get("type")):
        return None          # 没有密钥时只返回归属，判不了
    home, pure = [], []
    for key, name in (("is_datacenter", "机房"), ("is_proxy", "代理"), ("is_vpn", "VPN"), ("is_tor", "Tor")):
        if d.get(key):
            home.append("标记%s" % name)
    if comp.get("type") == "hosting":
        home.append("公司类型是机房")
    if asn.get("type") == "hosting":
        home.append("ASN 类型是机房")
    abuse = d.get("abuse")
    mails = [abuse.get("email") if isinstance(abuse, dict) else abuse, asn.get("abuse"), comp.get("abuse")]
    for mail in mails:
        dom = str(mail or "").strip().lower().split("@")[-1] if "@" in str(mail or "") else ""
        parts = dom.split(".")
        if dom and (any(dom == x or dom.endswith("." + x) for x in LEASE_DOMAINS)
                    or "ipxo" in parts or "ipbroker" in parts):
            home.append("投诉邮箱是 IP 租赁商 %s" % dom)
            break
    for key, name in (("is_abuser", "滥用"), ("is_crawler", "爬虫"), ("is_bogon", "假地址")):
        if d.get(key):
            pure.append("标记%s" % name)
    if _abuser_high(comp.get("abuser_score")):
        pure.append("公司滥用分 %s" % comp["abuser_score"])
    return Verdict(home, pure, "公司 %s，ASN %s" % (comp.get("type") or "未知", asn.get("type") or "未知"),
                   [k for k in flags if d.get(k) is None],
                   [k for k in ("is_abuser", "is_crawler") if d.get(k) is None])


# ---------------------------------------------------------------- IPOK
def judge_ipok(d, country=None):
    if d.get("risk") is None:
        return None
    typ = str(d.get("type") or "").lower()
    home, pure = [], []
    if typ and typ not in ("residential", "mobile", "unknown"):
        home.append("类型是%s" % {"hosting": "机房", "datacenter": "机房"}.get(typ, " " + typ))
    if d["risk"] > IPOK_RISK_MAX:
        pure.append("风险 %s，高于 %d" % (_n(d["risk"]), IPOK_RISK_MAX))
    if d.get("proxy") or d.get("vpn"):
        pure.append("标记%s" % ("代理" if d.get("proxy") else "VPN"))
    name = {"residential": "住宅", "mobile": "移动", "hosting": "机房"}.get(typ, typ or "类型未知")
    return Verdict(home, pure, "%s，风险 %s/100" % (name, _n(d["risk"])),
                   ["网络类型"] if typ in ("", "unknown") else [])


# ---------------------------------------------------------------- RIPEstat
def judge_ripe(d, country=None):
    asns, announced = d.get("asns"), d.get("announced")
    if asns is None and announced is None:
        return None
    pure = []
    if announced is False:
        pure.append("路由上没有广播")
    if len(asns or []) > 1:
        pure.append("%d 个 ASN 同时广播" % len(asns))
    if not pure and not asns:
        return None
    return Verdict(None, pure, "、".join("AS%s" % a for a in asns or []) or "没有广播")


JUDGES = {"coffee": judge_coffee, "ping0": judge_ping0, "ippure": judge_ippure,
          "ipqs": judge_ipqs, "scam": judge_scam, "ip_api": judge_ip_api,
          "shodan": judge_shodan, "ipapi_is": judge_ipapi_is, "ipok": judge_ipok,
          "ripe": judge_ripe}


def judge(key, d, country=None):
    """判一个源。只存了结论的（见 only_verdict），直接用存下的结论。"""
    j = d.get("judged")
    if not isinstance(j, dict):
        return JUDGES[key](d, country)
    said = {"bad": ["没过，数值看原站"], "ok": [], "pending": []}
    return Verdict(said.get(j.get(HOME)), said.get(j.get(PURE)), "", *(
        ["有字段没读到"] if j.get(s) == "pending" else [] for s in (HOME, PURE)))


def only_verdict(key, d, country=None):
    """去掉数值，只留两边过没过。"""
    v = judge(key, d, country)
    return {"judged": {s: v.side(s)[0] for s in (HOME, PURE)}} if v else {}
