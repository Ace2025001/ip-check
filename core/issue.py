# -*- coding: utf-8 -*-
"""在 GitHub 上测 IP：读“测 IP”表单，查完把结果写成回帖。由 .github/workflows/test-ip.yml 调用。

结果的原始字段藏在回帖末尾的注释里，补粘贴时从那里接着算，不用另存数据库。
"""
import base64
import concurrent.futures as cf
import json
import os
import re
import sys
import traceback
import urllib.request

from . import browser, parse, report, sources
from .parse import NotReady

MAX_IPS = 3
PUBLIC = False       # 仓库是不是公开的，从事件里读
TAG = "<!-- ip-check:"
BOT = "github-actions[bot]"
ICON = {"ok": "✅", "bad": "❌", "pending": "⏳"}
REPO = os.environ.get("GITHUB_REPOSITORY", "")
KEY_NAMES = {"ipapi_is": "`IPAPI_IS_KEY`", "scam": "`SCAMALYTICS_USER` 和 `SCAMALYTICS_KEY`"}


def api(method, path, body=None):
    req = urllib.request.Request(
        "%s/repos/%s/%s" % (os.environ.get("GITHUB_API_URL", "https://api.github.com"), REPO, path), method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Accept": "application/vnd.github+json",
                 "User-Agent": "ip-check"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"null")


# ---------------------------------------------------------------- 文字
def esc(s):
    """各站给的文字只当文字显示，不让它变成链接、标签或 @人。"""
    return re.sub(r"[&<>|`*_\[\]@#~\\]", lambda m: "&#%d;" % ord(m.group(0)), str(s)).replace("\n", " ")


def unmark(text):
    """在 GitHub 里粘贴网页，链接和表格会被转成 Markdown，这里还原成普通文字。"""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text.replace("\r", ""))
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    out = []
    for line in text.split("\n"):
        if re.fullmatch(r"\s*\|[\s|:\-]+\|\s*", line):
            continue
        s = line.strip()
        out += s.strip("|").split("|") if s.startswith("|") and s.endswith("|") else [re.sub(r"^#+ |\*\*", "", line)]
    return "\n".join(x.replace("\\_", "_").strip() for x in out)


def pack(ips):
    raw = json.dumps({ip: report.load(ip) for ip in ips}, ensure_ascii=False).encode()
    return "%s%s -->" % (TAG, base64.b64encode(raw).decode())


def unpack(body):
    """把回帖里存的字段放回结果文件，返回 IP 列表。"""
    data = json.loads(base64.b64decode(body.split(TAG, 1)[1].split(" -->")[0]))
    ips = [report.check_ip(ip) for ip in data]
    for ip in ips:
        report.restore(ip, data[ip])
    return ips


def _pending(x):
    """一个待查的源：缺什么、怎么补。"""
    link = "[%s](%s)" % (x["name"], x["url"])
    if x["key"] in KEY_NAMES and not sources.has_key(x["key"]):
        text = "没填密钥，可选。填了就自动查，[去填](https://github.com/%s/settings/secrets/actions)，名字是 %s" % (
            REPO, KEY_NAMES[x["key"]])
        return "- %s：%s" % (link, text + ("。不填也可以打开网页复制来补" if x["key"] == "scam" else ""))
    if x["at"]:
        lack = [z for s in ("home", "pure") if x[s] and x[s]["status"] == "pending" for z in x[s]["reasons"]]
        return "- %s：%s" % (link, esc("；".join(dict.fromkeys(lack))))
    if x["key"] in ("ping0", "ipqs", "ippure"):
        why = {"ping0": "要真人验证，得你打开", "ipqs": "每天限次，得你打开",
               "ippure": "GitHub 上打开不出结果，得你打开"}[x["key"]]
        return "- %s：%s。%s" % (link, why, x["tip"])
    return "- %s：%s" % (link, esc(x["error"] or "还没查"))


def to_md(r):
    s = r["score"]
    def part(name, k):
        t = s[k]
        return "**%s %d/%d**%s" % (name, t["ok"], t["total"], "（待查 %d）" % t["pending"] if t["pending"] else "")
    out = ["## " + r["ip"], esc(r["who"]), "", "%s　%s" % (part("家宽", "home"), part("纯净", "pure")), "",
           esc(r["conclusion"]), "", "| 源 | 家宽 | 纯净 |", "|---|:-:|:-:|"]
    for x in r["sources"]:
        out.append("| [%s](%s) | %s | %s |" % (x["name"], x["url"], *(ICON[x[k]["status"]] if x[k] else "－" for k in ("home", "pure"))))
    bad = []
    for x in r["sources"]:
        why = list(dict.fromkeys(z for k in ("home", "pure") if x[k] and x[k]["status"] == "bad" for z in x[k]["reasons"]))
        if why:
            bad.append("- **%s**：%s" % (x["name"], esc("；".join(why))))
    if bad:
        out += ["", "**没过的原因**", ""] + bad
    todo = [x for x in r["sources"] if any(x[k] and x[k]["status"] == "pending" for k in ("home", "pure"))]
    if todo:
        out += ["", "**待查**（还没有结果，不算过，也不算不过）", ""] + [_pending(x) for x in todo]
    out += ["", "**适合什么**（推断，不影响分数）", ""]
    for u in r["uses"]:
        out.append("- **%s**：%s，关键源过了 %d/%d%s。在乎%s" % (
            u["short"], u["verdict"], u["ok"], u["total"], "，待查 %d" % u["pending"] if u["pending"] else "", u["care"]))
    detail = ["- %s：%s" % (x["name"], esc(x["summary"])) for x in r["sources"] if x["summary"]]
    if detail:
        out += ["", "<details><summary>各源读到的数值</summary>", ""] + detail + ["", "</details>"]
    return "\n".join(out)


def page(ips, bad=()):
    if PUBLIC:
        for ip in ips:
            report.hide_values(ip)
    out = [to_md(report.build(ip)) for ip in ips]
    if bad:
        out.append("没查：" + "；".join(esc(w) for w in bad))
    out.append("**补待查：** 打开那个站，整页复制，直接贴成一条回复，分数会自动更新。回复“重查”就再查一遍。")
    return "\n\n---\n\n".join(out) + "\n\n" + pack(ips)


def title(ips):
    one = []
    for ip in ips:
        s = report.build(ip)["score"]
        one.append("%s 家宽 %d/%d 纯净 %d/%d" % (ip, s["home"]["ok"], s["home"]["total"], s["pure"]["ok"], s["pure"]["total"]))
    return "；".join(one)


# ---------------------------------------------------------------- 查
def run(ips):
    with cf.ThreadPoolExecutor(5) as ex:
        list(ex.map(lambda a: report.run_auto(*a), [(ip, k) for ip in ips for k in sources.auto_keys()]))
    try:
        with browser.Browser() as b:
            for ip in ips:
                for key in browser.KEYS:
                    try:
                        report.save(ip, key, b.read(key, ip))
                    except NotReady as e:
                        report.save(ip, key, error=str(e))
    except NotReady as e:
        for ip in ips:
            for key in browser.KEYS:
                if key not in report.load(ip)["sources"]:
                    report.save(ip, key, error=str(e))
    for ip in ips:       # 超时或没连上的，再试一次
        for key in sources.auto_keys():
            if re.search("没回应|连不上", report.load(ip)["sources"][key].get("error") or ""):
                report.run_auto(ip, key)
    for ip in ips:       # 运行记录里只写源和有没有查到
        for k, v in report.load(ip)["sources"].items():
            print(sources.SOURCES[k]["name"], v.get("error") or "查到了", flush=True)


def pick(text):
    good, bad = report.split_ips(unmark(text), MAX_IPS)      # 从网页复制的 IP 会带着链接
    if not good:
        raise NotReady("没有能查的 IP。" + "；".join(w for _, w in bad[:5]))
    return good, [w for _, w in bad[:10]]


def on_open(issue):
    num = issue["number"]
    cid = api("POST", "issues/%d/comments" % num, {"body": "正在查，一两分钟后结果会出现在这里。"})["id"]
    try:
        ips, bad = pick(str(issue["body"]).split("\n", 1)[1].split("\n---")[0])
        run(ips)
        body = page(ips, bad)
    except NotReady as e:
        api("PATCH", "issues/comments/%d" % cid, {"body": esc(e) + "\n\n重新开一个表单再填一次。"})
        return
    except Exception:
        api("PATCH", "issues/comments/%d" % cid, {"body": "这次没跑完。重新开一个表单再试；还不行就看 Actions 里的记录。"})
        traceback.print_exc()
        return
    api("PATCH", "issues/comments/%d" % cid, {"body": body})
    api("PATCH", "issues/%d" % num, {"title": title(ips)})


def on_comment(issue, comment):
    num, text = issue["number"], str(comment["body"])
    def say(t):
        api("POST", "issues/%d/comments" % num, {"body": t})
    old = next((c for c in api("GET", "issues/%d/comments?per_page=100" % num)
                if c["user"]["login"] == BOT and TAG in c["body"]), None)
    if not old:
        return say("这里还没有结果，没法补。先开一个“测 IP”表单。")
    ips = unpack(old["body"])
    if text.strip().split("\n")[0].strip() in ("重查", "重测"):
        say("正在重查，上面的结果一两分钟后更新。")
        run(ips)
        msg = "重查好了"
    else:
        try:
            ip, key = report.add_text(unmark(text), ips)
        except NotReady as e:
            return say(esc(e))
        msg = "补上了 %s 的 %s" % (ip, sources.SOURCES[key]["name"])
    api("PATCH", "issues/comments/%d" % old["id"], {"body": page(ips)})
    api("PATCH", "issues/%d" % num, {"title": title(ips)})
    if PUBLIC and msg.startswith("补上"):      # 整页内容是别人站的，读完就删，不留在公开页面上
        api("DELETE", "issues/comments/%d" % comment["id"])
        msg += "，贴的整页已删"
    say("%s：%s。完整结果看[上面](%s)。" % (msg, title(ips), old["html_url"]))


def main():
    global PUBLIC
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
        ev = json.load(f)
    PUBLIC = not (ev.get("repository") or {}).get("private", False)
    if "comment" in ev:
        on_comment(ev["issue"], ev["comment"])
    elif "issue" in ev:
        on_open(ev["issue"])
    else:
        ips, bad = pick(str((ev.get("inputs") or {}).get("ips") or ""))
        run(ips)
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(page(ips, bad).split("**补待查：**")[0])


if __name__ == "__main__":
    try:
        main()
    except NotReady as e:
        print(e)
    except Exception:          # 正常结束，免得 GitHub 发“运行失败”的邮件；详情在运行记录里
        traceback.print_exc()
    sys.exit(0)
