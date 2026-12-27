# -*- coding: utf-8 -*-
"""10 个检测源：名字、网页地址、怎么查。

how=auto   程序直接查。只用站点公开给程序用的接口
how=paste  你在浏览器里打开，全选复制，粘贴回来。原因写在 why
每个源的条款核对见 docs/来源与条款.md。
"""
import json
import os
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request

from . import __version__, parse
from .parse import NotReady

TIMEOUT = 20
SOURCES = {
    "ip_api": {"name": "ip-api", "how": "auto", "page": "https://ip-api.com/#{ip}"},
    "shodan": {"name": "Shodan", "how": "auto", "page": "https://www.shodan.io/host/{ip}"},
    "ripe": {"name": "RIPEstat", "how": "auto", "page": "https://stat.ripe.net/resource/{ip}"},
    "ipok": {"name": "IPOK", "how": "auto", "page": "https://ipok.io/ip/{ip}"},
    "ipapi_is": {"name": "ipapi.is", "how": "auto", "key": True, "page": "https://api.ipapi.is/?q={ip}"},
    "coffee": {"name": "net.coffee", "how": "paste", "page": "https://ip.net.coffee/ip/{ip}",
               "why": "站点不让程序访问它的接口",
               "tip": "等“人机流量”出现百分比（约 6 秒）再复制"},
    "ippure": {"name": "IPPure", "how": "paste", "page": "https://ippure.com/?ip={ip}",
               "why": "结果要在浏览器里才出得来", "tip": "等系数出现（约 6 秒）再复制"},
    "ping0": {"name": "ping0", "how": "paste", "page": "https://ping0.cc/ip/{ip}",
              "why": "要真人验证", "tip": "先点“大模型检测”旁边的“点击检测”，出了家宽概率再复制"},
    "scam": {"name": "Scamalytics", "how": "paste", "page": "https://scamalytics.com/ip/{ip}",
             "why": "站点条款禁止程序抓取", "tip": "页面打开就能复制"},
    "ipqs": {"name": "IPQS", "how": "paste",
             "page": "https://www.ipqualityscore.com/free-ip-lookup-proxy-vpn-test/lookup/{ip}",
             "why": "网页每天限次", "tip": "提示次数用完就明天再查"},
}


def has_key(key):
    """要密钥的两个源填了没有。Scamalytics 只从环境变量读。"""
    if key == "scam":
        return bool(os.environ.get("SCAMALYTICS_USER") and os.environ.get("SCAMALYTICS_KEY"))
    return bool(os.environ.get("IPAPI_IS_KEY")) if key == "ipapi_is" else True


def auto_keys():
    """能直接查的源。填了 Scamalytics 官方接口的密钥，它也自动查。"""
    return [k for k, s in SOURCES.items() if s["how"] == "auto"] + (["scam"] if has_key("scam") else [])


def page(key, ip):
    return SOURCES[key]["page"].format(ip=ip)


def _get(url, name, data=None, missing_ok=False):
    req = urllib.request.Request(url, data=data, headers={
        "User-Agent": "ip-check/%s" % __version__, "Accept": "application/json, text/plain, */*",
        **({"Content-Type": "application/json"} if data else {})})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.read(2_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read(5000).decode("utf-8", "replace")
        if e.code == 404 and missing_ok:
            return body
        if e.code == 429:
            raise NotReady("%s 说查得太勤或今天次数用完了，过会儿再试" % name)
        if e.code in (401, 403):
            raise NotReady("%s 拒绝了这次查询（%d）" % (name, e.code))
        raise NotReady("%s 那边出错了（%d），过会儿再试" % (name, e.code))
    except (TimeoutError, socket.timeout):
        raise NotReady("%s 等了 %d 秒没回应，过会儿再试" % (name, TIMEOUT))
    except urllib.error.URLError as e:
        if isinstance(e.reason, (TimeoutError, socket.timeout)):
            raise NotReady("%s 等了 %d 秒没回应，过会儿再试" % (name, TIMEOUT))
        if isinstance(e.reason, ssl.SSLError):
            raise NotReady("%s 的安全连接没建起来，检查代理或系统时间" % name)
        raise NotReady("连不上 %s，检查网络或代理" % name)
    except OSError:
        raise NotReady("连不上 %s，检查网络或代理" % name)


def fetch(key, ip, api_key=None):
    """自动查一个源，返回整理好的字段。失败抛 NotReady。"""
    name, q = SOURCES[key]["name"], urllib.parse.quote(ip)
    if key == "ip_api":      # 免费接口只有 http
        raw = _get("http://ip-api.com/json/%s?fields=status,message,country,countryCode,city,isp,org,"
                   "as,asname,mobile,proxy,hosting,query" % q, name)
    elif key == "shodan":
        raw = _get("https://internetdb.shodan.io/" + q, name, missing_ok=True)
    elif key == "ripe":
        raw = _get("https://stat.ripe.net/data/prefix-overview/data.json?sourceapp=ip-check&resource=" + q, name)
    elif key == "ipok":
        raw = _get("https://ipok.io/api/ip?ip=" + q, name)
    elif key == "ipapi_is":
        if not api_key:
            raise NotReady("要先填 ipapi.is 的免费密钥，没有它看不到机房、代理这些字段")
        raw = _get("https://api.ipapi.is/", name, data=json.dumps({"q": ip, "key": api_key}).encode())
    elif key == "scam" and has_key("scam"):
        return _scam(ip, name)
    else:
        raise NotReady("%s 要在浏览器里打开再粘贴回来" % name)
    got, d = parse.PARSERS[key](raw)
    if got and got != ip:
        raise NotReady("%s 返回的是 %s 的结果，不是 %s，没采用" % (name, got, ip))
    return d


def _scam(ip, name):
    """官方接口。账号只归美国或欧洲其中一个节点，先试美国。"""
    user, key = (urllib.parse.quote(os.environ[k].strip(), safe="") for k in ("SCAMALYTICS_USER", "SCAMALYTICS_KEY"))
    for host in ("api11", "api12"):
        try:
            got, d = parse.scam_api(_get("https://%s.scamalytics.com/v3/%s/?key=%s&ip=%s" % (host, user, key, ip), name))
        except NotReady as e:
            if host == "api11" and ("拒绝" in str(e) or "密钥" in str(e)):
                continue
            raise
        if got != ip:
            raise NotReady("%s 返回的不是 %s 的结果，没采用" % (name, ip))
        return d
