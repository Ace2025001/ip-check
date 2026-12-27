#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""IP 多源检测。

  python3 ipcheck.py                      打开网页版（只在本机能访问）
  python3 ipcheck.py 8.8.8.8 [更多IP]     在命令行里查，打印报告
  python3 ipcheck.py add 8.8.8.8 页面.txt  把网页复制来的文字补进去（文件名写 - 表示从输入读）
  python3 ipcheck.py show 8.8.8.8         看已有结果，不重新查
  加 --json 输出给程序读的格式；--port 换网页端口；--no-open 不自动打开浏览器
"""
import argparse
import concurrent.futures as cf
import json
import sys

if sys.version_info < (3, 8):
    sys.exit("要 Python 3.8 或更新的版本，现在是 %s" % sys.version.split()[0])

from core import __version__, report, sources   # noqa: E402
from core.parse import NotReady                 # noqa: E402

AUTO = [k for k in report.ORDER if sources.SOURCES[k]["how"] == "auto"]


def show(ips, as_json):
    data = [report.build(ip) for ip in ips]
    print(json.dumps(data, ensure_ascii=False, indent=1) if as_json else "\n".join(map(report.to_text, data)))


def main():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                usage=argparse.SUPPRESS, add_help=False)
    p.add_argument("args", nargs="*", help=argparse.SUPPRESS)
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--port", type=int, default=8642, help=argparse.SUPPRESS)
    p.add_argument("--no-open", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("-h", "--help", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--version", action="version", version="ip-check " + __version__, help=argparse.SUPPRESS)
    a = p.parse_args()
    if a.help:
        print(__doc__)
        return 0
    if not a.args:
        from core import server
        return server.run(a.port, not a.no_open)
    if a.args[0] == "add":
        if len(a.args) != 3:
            raise NotReady("写法：python3 ipcheck.py add 8.8.8.8 页面.txt")
        ip = report.check_ip(a.args[1])
        if a.args[2] == "-":
            text = sys.stdin.buffer.read().decode("utf-8", "replace")
        else:
            try:
                with open(a.args[2], encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError:
                raise NotReady("打不开文件 %s" % a.args[2])
        _, key = report.add_text(text, [ip])
        print("已补进 %s" % sources.SOURCES[key]["name"], file=sys.stderr)
        show([ip], a.json)
        return 0
    only_show = a.args[0] == "show"
    ips, bad = report.split_ips(" ".join(a.args[1:] if only_show else a.args))
    for _, why in bad:
        print(why, file=sys.stderr)
    if not ips:
        raise NotReady("没有能查的 IP")
    if not only_show:
        print("正在查 %d 个 IP、每个 %d 个源……" % (len(ips), len(AUTO)), file=sys.stderr)
        with cf.ThreadPoolExecutor(5) as ex:
            jobs = {ex.submit(report.run_auto, ip, k): (ip, k) for ip in ips for k in AUTO}
            for n, j in enumerate(cf.as_completed(jobs), 1):
                j.result()
                ip, k = jobs[j]
                err = report.load(ip)["sources"][k].get("error")
                print("  %d/%d %s %s %s" % (n, len(jobs), ip, sources.SOURCES[k]["name"], err or "查到了"), file=sys.stderr)
        if all("连不上" in (report.load(ip)["sources"][k].get("error") or "") for ip in ips for k in AUTO if k != "ipapi_is"):
            print("这台机器一个站都连不上。检查网络；如果是不能联网的 AI 沙箱，"
                  "改用浏览器打开每个源的网页，再用 add 补进来。", file=sys.stderr)
    show(ips, a.json)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except NotReady as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit("已停止")
