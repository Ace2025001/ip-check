# -*- coding: utf-8 -*-
"""网页版的本机服务。只听 127.0.0.1，别的机器连不上。"""
import json
import os
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__, report, sources
from .parse import NotReady

PAGE = os.path.join(report.ROOT, "web", "index.html")
AUTO = [k for k in report.ORDER if sources.SOURCES[k]["how"] == "auto"]
_gate = threading.BoundedSemaphore(6)      # 同时最多查 6 个，别把人家站点查烦


class Handler(BaseHTTPRequestHandler):
    server_version = "ip-check"
    timeout = 60

    def log_message(self, *a):
        pass

    def _send(self, body, code=200, ctype="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _local(self):
        """只认本机地址，挡住别的网页借浏览器来访问。"""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        if host in ("127.0.0.1", "localhost"):
            return True
        self._send({"error": "只能在本机打开"}, 403)
        return False

    def do_GET(self):
        if not self._local():
            return
        if self.path.split("?")[0] == "/":
            with open(PAGE, "rb") as f:
                self._send(f.read(), ctype="text/html; charset=utf-8")
        else:
            self._send({"error": "没有这个页面"}, 404)

    def do_POST(self):
        if not self._local():
            return
        if self.headers.get("X-IP-Check") != "1":      # 别的网站发不出这个头
            return self._send({"error": "请从工具自己的网页里操作"}, 403)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 3_000_000:
                raise NotReady("内容太大，只要复制结果页就行")
            body = json.loads(self.rfile.read(n) or b"{}")
            fn = API.get(self.path)
            if not fn or not isinstance(body, dict):
                return self._send({"error": "没有这个操作"}, 404)
            self._send(fn(body))
        except NotReady as e:
            self._send({"error": str(e)}, 400)
        except (ValueError, KeyError, TypeError, AttributeError):
            self._send({"error": "请求不完整，刷新页面再试"}, 400)
        except OSError as e:
            self._send({"error": "结果存不进去：%s" % (e.strerror or "磁盘出错")}, 500)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"      # Windows 上开着会让两个窗口抢同一个端口


def a_start(b):
    good, bad = report.split_ips(b["text"])
    return {"ips": [report.build(ip) for ip in good], "bad": [w for _, w in bad]}


def a_state(b):
    return {"version": __version__, "auto": AUTO, "key": bool(report.api_key()),
            "key_env": bool(os.environ.get("IPAPI_IS_KEY")), "saved": report.saved()[:50]}


def a_check(b):
    ip, key = report.check_ip(b["ip"]), b["source"]
    if key not in AUTO:
        raise NotReady("这个源要在浏览器里打开再粘贴")
    with _gate:
        report.run_auto(ip, key)
    return report.build(ip)


def a_paste(b):
    ip, key = report.add_text(str(b["text"]), [report.check_ip(x) for x in b["ips"]])
    return {"name": sources.SOURCES[key]["name"], "source": key, "result": report.build(ip)}


def a_key(b):
    report.set_api_key(b.get("key"))
    return {"key": bool(report.api_key())}


def a_remove(b):
    report.remove(report.check_ip(b["ip"]))
    return {"saved": report.saved()[:50]}


API = {"/api/state": a_state, "/api/start": a_start, "/api/check": a_check,
       "/api/paste": a_paste, "/api/key": a_key, "/api/remove": a_remove}


def run(port=8642, open_browser=True):
    srv = None
    for p in [port] + list(range(port + 1, port + 10)):
        try:
            srv = Server(("127.0.0.1", p), Handler)
            break
        except OSError:
            continue
    if not srv:
        raise NotReady("端口 %d 到 %d 都被占用了，用 --port 换一个" % (port, port + 9))
    url = "http://127.0.0.1:%d/" % srv.server_port
    print("IP 多源检测 %s 已打开：%s\n关掉这个窗口或按 Ctrl+C 就停止。" % (__version__, url), flush=True)
    if open_browser:
        threading.Timer(0.5, webbrowser.open, [url]).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        srv.server_close()
    return 0
