# -*- coding: utf-8 -*-
"""存结果、算两个分数、写一句结论。"""
import datetime as dt
import ipaddress
import json
import os
import re
import tempfile
import threading

from . import parse, rules, sources
from .parse import NotReady

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.environ.get("IPCHECK_RESULTS") or os.path.join(ROOT, "results")
CONFIG = os.environ.get("IPCHECK_CONFIG") or os.path.join(ROOT, "config.local.json")
ORDER = rules.ORDER
_lock = threading.RLock()


# ---------------------------------------------------------------- 输入
def check_ip(text):
    """认一个 IP，认不出或查不了就说人话。"""
    t = str(text).strip().strip("[]").rstrip("/")
    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}:\d+", t):
        t = t.rsplit(":", 1)[0]
    try:
        ip = ipaddress.ip_address(t)
    except ValueError:
        raise NotReady("“%s”不是 IP 地址，要像 8.8.8.8 这样" % t[:60])
    if ip.version == 6:
        raise NotReady("只能查 IPv4。%s 是 IPv6，好几个源不支持" % t)
    if not ip.is_global:
        raise NotReady("%s 是内网或保留地址，外面查不到" % t)
    return str(ip)


def split_ips(text, limit=20):
    """一段文字里的 IP，去重保序。返回 (能查的, [(原文, 为什么不能查)])。"""
    good, bad = [], []
    for tok in re.split(r"[\s,，;；、]+", str(text)):
        if not tok:
            continue
        try:
            ip = check_ip(tok)
            if ip not in good:
                good.append(ip)
        except NotReady as e:
            bad.append((tok[:60], str(e)))
    if len(good) > limit:
        bad += [(x, "一次最多查 %d 个，这个先没查" % limit) for x in good[limit:]]
        good = good[:limit]
    return good, bad


# ---------------------------------------------------------------- 本地设置（只有 ipapi.is 密钥）
def api_key():
    if os.environ.get("IPAPI_IS_KEY"):
        return os.environ["IPAPI_IS_KEY"].strip()
    try:
        with open(CONFIG, encoding="utf-8") as f:
            return str(json.load(f).get("ipapi_is_key") or "")
    except (OSError, ValueError):
        return ""


def _write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")   # 只有自己能读
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def set_api_key(key):
    key = str(key or "").strip()
    if key and not re.fullmatch(r"[\w.\-]{6,100}", key):
        raise NotReady("这不像密钥，检查一下有没有多复制空格或文字")
    if key:
        _write(CONFIG, {"ipapi_is_key": key})
    elif os.path.exists(CONFIG):
        os.remove(CONFIG)


# ---------------------------------------------------------------- 结果存取
def _path(ip):
    return os.path.join(RESULTS, check_ip(ip) + ".json")


def load(ip):
    try:
        with open(_path(ip), encoding="utf-8") as f:
            rec = json.load(f)
        if isinstance(rec.get("sources"), dict):
            return rec
    except (OSError, ValueError, AttributeError):
        pass
    return {"ip": ip, "sources": {}}


def save(ip, key, data=None, error=None):
    """记一个源的结果。这次没查到时，保留上次查到的，并写明这次为什么没查到。"""
    now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    with _lock:
        rec = load(ip)
        old = rec["sources"].get(key) or {}
        if error is None:
            rec["sources"][key] = {"data": data, "at": now}
        else:
            rec["sources"][key] = {**{k: old[k] for k in ("data", "at") if k in old},
                                   "error": error, "error_at": now}
        _write(_path(ip), rec)


def restore(ip, rec):
    """把以前存的整份结果放回来。只收认识的源。"""
    got = {k: v for k, v in (rec.get("sources") or {}).items() if k in ORDER and isinstance(v, dict)}
    _write(_path(ip), {"ip": ip, "sources": got})


def hide_values(ip):
    """条款不许公开数据的源，只留过没过。放进公开回帖之前用。"""
    rec = load(ip)
    country = ((rec["sources"].get("ip_api") or {}).get("data") or {}).get("countryCode")
    for key in rules.NO_REPUBLISH:
        got = rec["sources"].get(key) or {}
        if got.get("data"):
            got["data"] = rules.only_verdict(key, got["data"], country)
    _write(_path(ip), rec)


def saved():
    """查过的 IP，最近的在前。"""
    try:
        names = [f for f in os.listdir(RESULTS) if f.endswith(".json")]
    except OSError:
        return []
    names.sort(key=lambda f: os.path.getmtime(os.path.join(RESULTS, f)), reverse=True)
    return [f[:-5] for f in names if re.fullmatch(r"\d+(\.\d+){3}\.json", f)]


def remove(ip):
    with _lock:
        if os.path.exists(_path(ip)):
            os.remove(_path(ip))


# ---------------------------------------------------------------- 查和补
def run_auto(ip, key):
    try:
        save(ip, key, sources.fetch(key, ip, api_key()))
    except NotReady as e:
        save(ip, key, error=str(e))


def add_text(text, ips, key=None):
    """把粘贴来的一页归到对应的 IP 和源。返回 (ip, key)。"""
    if not text.strip():
        raise NotReady("没有内容。在网页上全选（Ctrl+A）、复制（Ctrl+C），再回来粘贴")
    key = key or parse.detect(text)
    if not key:
        raise NotReady("认不出这是哪个站的页面。要在结果页上全选整页再复制，别只选一段")
    name = sources.SOURCES[key]["name"]
    ip, data = parse.PARSERS[key](text)
    if not ip and key in ("shodan", "ripe") and len(ips) == 1:
        ip = ips[0]          # 这两个的返回里不带 IP
    if not ip:
        raise NotReady("%s 这页里没找到 IP，确认是整页复制的" % name)
    if ip not in ips:
        raise NotReady("这是 %s 的 %s 页面，不在这次查的 IP 里，没有采用" % (ip, name))
    save(ip, key, data)
    return ip, key


# ---------------------------------------------------------------- 判定和分数
def _conclude(home, pure, total_home, total_pure):
    hp, hb, hw = home
    pp, pb, pw = pure
    if not (hp + hb + pp + pb):
        return "还没有结果。"
    def h():
        if not hp + hb:
            return "像不像家宽还没有结果"
        if not hb:
            return "查到的 %d 个源都认为像家宽" % hp
        if not hp:
            return "查到的 %d 个源都不认为是家宽" % hb
        return ("多数源认为像家宽，%d 个有异议" % hb if hp > hb else
                "多数源不认为是家宽（%d 比 %d）" % (hb, hp) if hb > hp else "家宽这边各占一半，分歧大")
    def p():
        if not pp + pb:
            return "干不干净还没有结果"
        if not pb:
            return "查到的 %d 个源都没发现风险" % pp
        return ("多数源觉得干净，%d 个提示风险" % pb if pp > pb else "提示风险的源不少（%d 个），不算干净" % pb)
    wait = hw + pw
    tail = "。还有源没查到，补齐后结论可能变" if wait else ""
    return "%s；%s%s。" % (h(), p(), tail)


def _uses(rec, rows, country):
    """每种用途的关键源过没过。没查齐就不下结论。"""
    by = {r["key"]: r for r in rows}

    def one(k, role):
        key, _, part = k.partition(":")
        data = (rec["sources"].get(key) or {}).get("data")
        if part:
            st, why = rules.coffee_ai(data, country) if data else ("pending", "")
            return {"key": k, "name": by[key]["name"] + " 的 AI 场景", "role": role, "status": st, "why": why}
        sides = [by[key][s]["status"] for s in ("home", "pure") if by[key][s]]
        st = "bad" if "bad" in sides else "pending" if "pending" in sides else "ok"
        return {"key": k, "name": by[key]["name"], "role": role, "status": st, "why": ""}

    out = []
    for use in rules.USES:
        items = [one(k, role) for k, role in use["keys"]]
        n = {s: sum(x["status"] == s for x in items) for s in ("ok", "bad", "pending")}
        verdict = ("没查齐" if n["pending"] else "适合" if not n["bad"] else
                   "不建议" if n["bad"] * 2 >= len(items) else "要留意")
        shared = []
        if use.get("shared"):
            for key in ("ping0", "ipok"):
                v = ((rec["sources"].get(key) or {}).get("data") or {}).get({"ping0": "share", "ipok": "shared"}[key])
                if v:
                    shared.append("%s 估 %s 人" % (by[key]["name"], v))
        out.append({"id": use["id"], "short": use["short"], "name": use["name"], "care": use["care"], "more": use["more"], "items": items, "ok": n["ok"],
                    "bad": n["bad"], "pending": n["pending"], "total": len(items), "verdict": verdict,
                    "status": "pending" if n["pending"] else "bad" if n["bad"] else "ok", "shared": "，".join(shared)})
    return out


def use_line(u):
    """一种用途写成一行字。"""
    parts = ["%d 个关键源过了 %d 个" % (u["total"], u["ok"])]
    for st, word in (("bad", "没过"), ("pending", "待查"), ("ok", "过了")):
        names = [x["name"] + ("（%s）" % x["why"] if x["why"] and st != "pending" else "") for x in u["items"] if x["status"] == st]
        if names:
            parts.append("%s：%s" % (word, "、".join(names)))
    if u["shared"]:
        parts.append("共用人数：" + u["shared"])
    return "；".join(parts)


def build(ip):
    """一个 IP 的完整结果，网页和命令行都用它。"""
    rec = load(ip)
    api = (rec["sources"].get("ip_api") or {}).get("data") or {}
    country = api.get("countryCode")
    auto = sources.auto_keys()
    rows, tally = [], {"home": [0, 0, 0], "pure": [0, 0, 0]}
    for key in ORDER:
        src, got = sources.SOURCES[key], rec["sources"].get(key) or {}
        v = rules.judge(key, got["data"], country) if got.get("data") else None
        row = {"key": key, "name": src["name"], "how": "auto" if key in auto else "paste", "url": sources.page(key, ip),
               "why": src.get("why", ""), "tip": src.get("tip", ""), "summary": v.summary if v else "",
               "notes": v.notes if v else [], "at": got.get("at"), "error": got.get("error"),
               "error_at": got.get("error_at"), "checked": bool(got)}
        for side in ("home", "pure"):
            if key not in rules.SCORE[side]:
                row[side] = None
                continue
            st, reasons = v.side(side) if v else ("pending", [])
            tally[side][("ok", "bad", "pending").index(st)] += 1
            row[side] = {"status": st, "reasons": reasons}
        rows.append(row)
    who = " · ".join(str(x) for x in (api.get("country"), api.get("city"), api.get("isp"),
                                      str(api.get("as") or "").split(" ")[0]) if x)
    score = {s: {"ok": t[0], "bad": t[1], "pending": t[2], "total": sum(t)} for s, t in tally.items()}
    uses = _uses(rec, rows, country)
    for u in uses:
        u["text"] = use_line(u)
    return {"ip": ip, "who": who, "score": score, "sources": rows, "uses": uses,
            "conclusion": _conclude(tally["home"], tally["pure"], score["home"]["total"], score["pure"]["total"])}


MARK = {"ok": "过", "bad": "不过", "pending": "待查"}


def to_text(r):
    s = r["score"]
    out = ["", "%s   %s" % (r["ip"], r["who"]),
           "家宽 %d/%d   纯净 %d/%d" % (s["home"]["ok"], s["home"]["total"], s["pure"]["ok"], s["pure"]["total"])
           + ("   （待查：家宽 %d 个，纯净 %d 个）" % (s["home"]["pending"], s["pure"]["pending"])
              if s["home"]["pending"] + s["pure"]["pending"] else ""),
           "结论：" + r["conclusion"], ""]
    for x in r["sources"]:
        side = "  ".join("%s %s" % (n, MARK[x[k]["status"]]) for k, n in (("home", "家宽"), ("pure", "纯净")) if x[k])
        out.append("- %s：%s%s" % (x["name"], side, "（%s）" % x["summary"] if x["summary"] else ""))
        why = list(dict.fromkeys(z for k in ("home", "pure") if x[k] for z in x[k]["reasons"]))
        if why:
            out.append("    " + "；".join(why))
        if x["error"]:
            out.append("    这次没查到：" + x["error"])
        out += ["    " + n for n in x["notes"]]
    out += ["", "适合什么（按各源查的内容推断，不影响分数）："]
    for u in r["uses"]:
        out += ["- %s：%s。%s" % (u["name"], u["verdict"], u["text"]), "    在乎：%s。%s" % (u["care"], u["more"])]
    todo = [x for x in r["sources"] if x["how"] == "paste" and not x["at"]]
    if todo:
        out += ["", "还要在浏览器里打开这几页，全选复制，再用 add 补进来："]
        out += ["  %s  %s\n      %s" % (x["name"], x["url"], x["tip"]) for x in todo]
    return "\n".join(out)
