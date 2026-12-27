# -*- coding: utf-8 -*-
"""把接口返回或从网页复制来的文字，整理成 rules.py 要的字段。

只留判定和显示要用的字段，整页原文不保存（网页里可能带着查询人自己的 IP）。
"""
import json
import re

from . import rules

IPV4 = r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])"


class NotReady(Exception):
    """页面不完整、不是结果页，或者站点拒绝了。文字直接给人看。"""


def _num(v):
    m = re.search(r"-?\d+(?:\.\d+)?", str(v if v is not None else ""))
    return float(m.group(0)) if m else None


def _lines(t):
    return [x.strip() for x in t.replace("\u00a0", " ").replace("\t", "\n").splitlines() if x.strip()]


def _flat(t):
    return re.sub(r"\s+", " ", t.replace("\u00a0", " "))


def _after(lines, label, n=1, skip=("(说明?)", "ⓘ", "说明?")):
    """某个标签后面的第 n 行（跳过说明按钮）。"""
    for i, line in enumerate(lines):
        if re.sub(r"\s*(\(说明\?\)|[ⓘⒾ])\s*$", "", line) == label:
            rest = [x for x in lines[i + 1:i + 8] if x not in skip]
            return rest[n - 1] if len(rest) >= n else None
    return None


# ================================================================ 要粘贴的网页
def coffee(text):
    ls, flat = _lines(text), _flat(text)
    m = re.search(r"IP\s+%s\s+评分" % IPV4, flat)
    ip = m.group(1) if m else None
    d = {}
    m = re.search(r"100 可信 (\d+)(?: (\S+))?", flat) or re.search(r"信任评分 (\d+)", flat)
    if not m:
        raise NotReady("没找到信任分。可能页面还没加载完，等几秒再全选复制")
    d["trust"] = float(m.group(1))
    m = re.search(r"人类 ([\d.]+)% 机器 ([\d.]+)%", flat)
    if not m:
        raise NotReady("“人机流量”还没出百分比，页面没加载完。等几秒，看到“人类 x% / 机器 y%”再复制")
    d["human_pct"] = float(m.group(1))
    d["human_label"] = "机器偏多" if "机器偏多" in ls else "人类偏多" if "人类偏多" in ls else ""
    scenes, labels = [], []
    for name in ("TikTok", "社媒运营", "AI应用"):
        m = re.search(r"(?<!\d)(\d{1,2}) %s (\S+)" % name, flat)
        if m:
            scenes.append(float(m.group(1)))
            labels.append(m.group(2))
    if len(scenes) == 3:
        d["scenes"], d["scene_labels"] = scenes, labels
    native = _after(ls, "IP 原生性")
    if native:
        # 国家和“原生 IP”有时在同一行，有时分两行
        native += " " + str(_after(ls, "IP 原生性", 2) or "")
        d["native_type"] = "广播IP" if "广播" in native else "原生IP" if "原生" in native else None
    d["mark_type"] = _after(ls, "标记")
    kind = _after(ls, "ASN 自报类型")
    if kind:
        m = re.match(r"[A-Za-z_]+", kind)
        d["asn_kind"] = m.group(0).lower() if m else kind
    d["rpki_status"] = (re.match(r"[A-Za-z]+", _after(ls, "RPKI 状态") or "") or [None])[0]
    d["risk_label"] = _after(ls, "滥用等级")
    mark = _after(ls, "风险标记")
    if mark and "未发现" not in mark:
        d["is_abuser"] = "滥用" in mark
        d["is_crawler"] = "爬虫" in mark
        d["notes"] = ["风险标记：" + mark]
    honey = _after(ls, "HTTP 蜜罐黑名单")
    d["honeypot_hit"] = bool(honey) and honey not in ("纯净", "未命中", "-")
    for label, key in (("VPN", "is_vpn"), ("代理 (Proxy)", "is_proxy"), ("Tor", "is_tor"),
                       ("爬虫/机器人", "is_crawler")):
        v = _after(ls, label)
        if v and re.search(r"检测到|命中|是", v) and "未" not in v:
            d[key] = True
        elif v and "未检测到" in v:
            d.setdefault(key, False)
    m = re.search(r"(\d+) 检测源 (\d+) 纯净 (\d+) 黑名单", flat)
    if m:
        d["dnsbl_hits"], d["dnsbl_total"] = int(m.group(3)), int(m.group(1))
        if d["dnsbl_hits"]:
            names = []
            for eng in ("Spamhaus ZEN", "SpamCop BL", "Barracuda BRBL", "DroneBL", "Surriel PSBL",
                        "Blocklist.de", "WPBL", "GBUdb Truncate", "Tornevall", "JunkEmailFilter",
                        "S5h All", "Manitu ixHash"):
                v = _after(ls, eng, 2)
                if v and not v.startswith("纯净"):
                    names.append(eng)
            d["dnsbl_hit_names"] = names
    return ip, d


def ping0(text):
    ls, flat = _lines(text), _flat(text)
    m = re.search(r"IP 地址 %s" % IPV4, flat)
    ip = m.group(1) if m else None
    d = {}
    m = re.search(r"风控值 (?:\(说明\?\) )?([\d.]+)% ?(\S+)", flat)
    if not m:
        raise NotReady("没找到风控值。如果页面让你做真人验证，先自己过了验证，看到结果再复制")
    d["pct"], d["band"] = float(m.group(1)), m.group(2)
    d["type"] = re.sub(r"\s*IP$", "", _after(ls, "IP 类型") or "") or None
    native = _after(ls, "原生 IP")
    d["native"] = None if not native else False if "广播" in native else True if "原生" in native else None
    m = re.search(r"家庭宽带的概率为 ?([\d.]+) ?%", flat)
    if m:
        d["home_prob"] = float(m.group(1))
    m = re.search(r"共享人数 (?:\(说明\?\) )?([\d,]+ ?[-~] ?[\d,]+|[\d,]+ ?\+?)", flat)
    d["share"] = m.group(1) if m else None
    seg = flat.split("适用场景", 1)[-1]
    stars = []
    for name in ("TikTok", "跨境电商", "社媒运营", "AI 应用"):
        m = re.search(re.escape(name) + r" ((?:[★☆] ?){5})", seg)
        if m:
            stars.append(m.group(1).count("★"))
    d["stars"] = stars if len(stars) == 4 else []

    def section(start, end):
        i = next((k for k, x in enumerate(ls) if x == start), None)
        if i is None:
            return []
        j = next((k for k in range(i + 1, len(ls)) if ls[k] == end), len(ls))
        return ls[i + 1:j]

    def date(x):
        m = re.search(r"\d{4}-\d\d-\d\d", x)
        return m.group(0) if m else None

    hist, cur = [], []
    for line in section("ASN 历史", "企业历史") + ["AS0"]:
        if re.fullmatch(r"AS\d+", line):
            if len(cur) >= 5:       # ASN、网段、信息、国家、首次出现、最近活跃
                hist.append({"asn": cur[0], "first_seen": date(cur[-2] if date(cur[-1]) else cur[-1])})
            cur = [line]
        elif cur and not re.fullmatch(r"\W{1,3}", line) or line == "-":
            cur.append(line)
    d["asn_history"] = hist
    loc, rows = [], section("IP 位置历史", "地图定位")
    for i, line in enumerate(rows):
        if re.fullmatch(r"[\d.]+/\d+", line) and i + 2 < len(rows):
            loc.append({"country": rows[i + 1].split()[0], "first_seen": date(rows[i + 2])})
    d["location_history"] = loc
    return ip, d


def ippure(text):
    flat = _flat(text)
    m = re.search(r"(?<!My )\bIP %s ASN" % IPV4, flat)
    ip = m.group(1) if m else None
    m = re.search(r"IPPure系数 ([\d.]+)% ?(\S+)", flat)
    if not m:
        raise NotReady("没找到 IPPure 系数。页面开头会显示 Loading，等几秒看到系数再复制")
    d = {"pct": float(m.group(1)), "band": m.group(2)}
    for label, key in (("IP属性", "type"), ("IP来源", "source")):
        m = re.search(label + r" (\S+?IP)\b", flat)
        d[key] = m.group(1) if m else None
    return ip, d


def ipqs(text):
    flat = _flat(text)
    if re.search(r"reached your daily max lookups", flat, re.I):
        raise NotReady("IPQS 今天的免费次数用完了，明天再查")
    m = re.search(r"Proxy Detection Test for %s" % IPV4, flat) or re.search(r"%s Report" % IPV4, flat)
    ip = m.group(1) if m else None
    m = re.search(r"Fraud Score ?[:：]? ?(\d+)", flat)
    if not m:
        raise NotReady("没找到 Fraud Score。确认打开的是这个 IP 的结果页")
    d = {"fraud_score": float(m.group(1))}
    for label, key in (("VPN", "vpn"), ("PROXY", "proxy"), ("TOR", "tor")):
        m = re.search(r"\b%s ?[:：]? ?(Yes|No)\b" % label, flat)
        d[key] = None if not m else m.group(1) == "Yes"
    m = re.search(r"Mail SPAM Block List ?[:：]? ?(\S+)", flat)
    d["spam"] = None if not m else not re.match(r"No\b", m.group(1))
    m = re.search(r"Proxy/VPN Detection ?[:：]? ?(\S+)", flat)
    d["detection_clean"] = None if not m else m.group(1).lower() == "clean"
    return ip, d


def scam(text):
    flat = _flat(text)
    m = re.search(IPV4 + r" (?:\([^)]*\) )?Fraud Risk", flat)
    ip = m.group(1) if m else None
    m = re.search(r"Fraud Score:? ?(\d+)", flat)
    if not m:
        raise NotReady("没找到 Fraud Score。确认打开的是这个 IP 的结果页")
    d = {"score": float(m.group(1)), "proxies": {}, "blacklists": {}}
    m = re.search(r"Fraud Risk (Very High|Low|Medium|High) Risk", flat, re.I)
    d["risk"] = m.group(1).lower().replace(" ", "_") if m else None
    tail = flat.split("External Blacklists", 1)[-1]
    for label, key in (("Anonymizing VPN", "anonymizing_vpn"), ("Tor Exit Node", "tor_exit_node"),
                       ("Server", "server"), ("Public Proxy", "public_proxy"),
                       ("Web Proxy", "web_proxy"), ("Search Engine Robot", "search_engine_robot"),
                       ("network\\? Residential Proxy", "residential_proxy")):
        m = re.search(label + r" (Yes|No)\b", tail)
        if m:
            d["proxies"][key] = m.group(1) == "Yes"
    for label, key in (("Firehol", "firehol"), ("IP2ProxyLite", "ip2proxylite"), ("IPsum", "ipsum"),
                       ("Spamhaus", "spamhaus"), ("X4Bnet Spambot", "x4bnet_spambot")):
        m = re.search(label + r" (Yes|No)\b", tail)
        if m:
            d["blacklists"][key] = m.group(1) == "Yes"
    d["datacenter"] = bool(re.search(r"Datacenter Yes\b", flat))
    m = re.search(r"Last Proxy Provider (.+?)(?= First Seen| Last Seen| Days Seen|$)", flat)
    if m:
        d["proxy_provider"] = m.group(1)[:80]
    return ip, d


# ================================================================ 能自动查的接口
def _json(raw, name):
    if isinstance(raw, dict):
        return raw
    try:
        v = json.loads(raw)
    except ValueError:
        v = None
    if not isinstance(v, dict):
        raise NotReady("%s 返回的不是数据，可能被中间的网络页面挡住了" % name)
    return v


def _pick(d, keys):
    return {k: d[k] for k in keys if k in d}


def ip_api(raw):
    d = _json(raw, "ip-api")
    if d.get("status") == "fail":
        raise NotReady("ip-api 查不了这个 IP（%s）" % (d.get("message") or "没说原因"))
    return d.get("query"), _pick(d, ("country", "countryCode", "city", "isp", "org", "as", "asname",
                                     "mobile", "proxy", "hosting"))


def scam_api(raw):
    """Scamalytics 官方接口。免费档没有“网页代理”这一项，留空，判定时算待查。"""
    v = _json(raw, "Scamalytics")
    d = v.get("scamalytics") if isinstance(v.get("scamalytics"), dict) else {}
    if d.get("status") != "ok" or d.get("scamalytics_score") is None:
        err = str(d.get("error") or v.get("error") or d.get("status") or "")
        raise NotReady("Scamalytics 本月次数用完了" if "limit" in err.lower() else
                       "Scamalytics 说密钥不对" if "auth" in err.lower() else "Scamalytics 没给出结果")
    ext = v.get("external_datasources") or {}

    def flag(group, *names):
        """任一项为真就算真；一项都没给就是没拿到。"""
        g = d.get(group) if group == "scamalytics_proxy" else ext.get(group)
        vals = [g.get(n) for n in names] if isinstance(g, dict) else []
        vals = [str(x).lower() in ("true", "1") for x in vals if str(x).lower() in ("true", "false", "0", "1")]
        return any(vals) if vals else None

    def either(*vals):
        vals = [x for x in vals if x is not None]
        return any(vals) if vals else None

    pub = (ext.get("ip2proxy_lite") or {}).get("proxy_type")
    dc = flag("scamalytics_proxy", "is_datacenter")
    proxies = {"anonymizing_vpn": flag("scamalytics_proxy", "is_vpn"), "tor_exit_node": flag("x4bnet", "is_tor"),
               "server": either(dc, flag("x4bnet", "is_datacenter")),
               "public_proxy": either(None if pub is None else str(pub).upper() == "PUB", flag("firehol", "is_proxy")),
               "search_engine_robot": flag("google", "is_googlebot"),
               "residential_proxy": flag("scamalytics_proxy", "is_resproxy")}
    lists = {"firehol": flag("firehol", "ip_blacklisted_30", "ip_blacklisted_1day"),
             "ip2proxylite": flag("ip2proxy_lite", "ip_blacklisted"), "ipsum": flag("ipsum", "ip_blacklisted"),
             "spamhaus": flag("spamhaus_drop", "ip_blacklisted"), "x4bnet_spambot": flag("x4bnet", "is_blacklisted_spambot")}
    return d.get("ip"), {"score": float(d["scamalytics_score"]), "datacenter": bool(dc),
                         "risk": str(d.get("scamalytics_risk") or "").lower().replace(" ", "_") or None,
                         "proxies": {k: x for k, x in proxies.items() if x is not None},
                         "blacklists": {k: x for k, x in lists.items() if x is not None}}


def shodan(raw):
    d = _json(raw, "Shodan")
    if "No information" in str(d.get("detail") or ""):
        return None, {"found": False}
    if "ports" not in d:
        raise NotReady("Shodan 返回里没有端口信息")
    return d.get("ip"), _pick(d, ("ports", "tags", "hostnames", "vulns"))


def ipapi_is(raw):
    d = _json(raw, "ipapi.is")
    if d.get("error"):
        raise NotReady("ipapi.is 说：%s" % str(d["error"])[:120])
    if d.get("is_datacenter") is None and not isinstance(d.get("company"), dict):
        raise NotReady("ipapi.is 没给机房、代理这些字段。它要免费密钥才给，在设置里填上再查")
    out = _pick(d, ("is_datacenter", "is_proxy", "is_vpn", "is_tor", "is_abuser", "is_crawler",
                    "is_bogon", "is_mobile"))
    for k, keep in (("company", ("name", "type", "abuser_score", "abuse")), ("asn", ("asn", "org", "type", "abuse")),
                    ("abuse", ("email",))):
        if isinstance(d.get(k), dict):
            out[k] = _pick(d[k], keep)
    return d.get("ip"), out


def ripe(raw):
    d = _json(raw, "RIPEstat")
    data = d.get("data") if isinstance(d.get("data"), dict) else {}
    if "asns" not in data and "announced" not in data:
        raise NotReady("RIPEstat 返回里没有广播信息")
    return None, {"announced": data.get("announced"), "prefix": data.get("resource"),
                  "asns": [a.get("asn") if isinstance(a, dict) else a for a in data.get("asns") or []]}


def ipok(raw):
    """接口返回 JSON；它的文字报告（/check）粘贴进来也认。"""
    if not str(raw).lstrip().startswith("{"):
        t = _flat(re.sub(r"\x1b\[[0-9;]*m", "", str(raw)))
        m = re.search(r"综合风险分 (\d+)/100", t)
        if not m:
            raise NotReady("IPOK 返回里没有综合风险分")
        typ = re.search(r"网络类型 (\S+)", t)
        sig = re.search(r"特征信号 (.*?) (?:AI 地区快照|场景适应度|$)", t)
        ip = re.search(r"目标 IP " + IPV4, t)
        v = {"geo": {"ip": ip and ip.group(1)}, "ipType": typ and typ.group(1), "risk": int(m.group(1)),
             "signals": re.split(r"[\s,、]+", sig.group(1)) if sig else []}
    else:
        v = _json(raw, "IPOK")
    if v.get("risk") is None or (v.get("riskAssessment") or {}).get("scoreAvailable") is False:
        raise NotReady("IPOK 这次没给出风险分，过会儿再试")
    signals = [str(x).lower() for x in v.get("signals") or []]
    return (v.get("geo") or {}).get("ip"), {
        "risk": float(v["risk"]), "type": str(v.get("ipType") or "").lower(), "signals": signals,
        "shared": (v.get("sharedUsers") or {}).get("range"),
        "proxy": any("proxy" in x for x in signals), "vpn": any("vpn" in x for x in signals)}


PARSERS = {"coffee": coffee, "ping0": ping0, "ippure": ippure, "ipqs": ipqs, "scam": scam,
           "ip_api": ip_api, "shodan": shodan, "ipapi_is": ipapi_is, "ipok": ipok, "ripe": ripe}
assert set(PARSERS) == set(rules.JUDGES)


def detect(text):
    """看一段粘贴来的文字是哪个源的。认不出返回 None。"""
    t = text.strip()
    if t.startswith("{"):
        d = _json(t, "粘贴的内容")
        if "query" in d and "status" in d:
            return "ip_api"
        if "ports" in d and "hostnames" in d or "No information" in str(d.get("detail") or ""):
            return "shodan"
        if "is_bogon" in d or "is_datacenter" in d:
            return "ipapi_is"
        if isinstance(d.get("data"), dict) and "asns" in d["data"]:
            return "ripe"
        if "ipType" in d and "risk" in d:
            return "ipok"
        return None
    flat = _flat(t)
    for key, pat in (("scam", r"Scamalytics (?:Ltd|see|analysis)"), ("ippure", r"IPPure"),
                     ("coffee", r"Net\.Coffee|Claude AI IP 检测"), ("ping0", r"PING0|风控值"),
                     ("ipqs", r"IPQualityScore|Proxy Detection Test|IPQS"), ("ipok", r"综合风险分")):
        if re.search(pat, flat, re.I):
            return key
    return None
