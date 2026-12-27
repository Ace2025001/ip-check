# -*- coding: utf-8 -*-
"""用无头 Chrome 打开公开网页，读一次可见文字。给 GitHub 上的运行机用。

不改浏览器标识，不碰站点接口，不点验证，被拦就如实说。
走 chromedriver 的本机 HTTP 接口，不用装别的库。
"""
import json
import os
import re
import shutil
import socket
import subprocess
import time
import urllib.request

from . import parse, sources
from .parse import NotReady

KEYS = ("ippure",)      # 核对过规定、允许偶尔打开一次的两站
WAIT = 35                        # 每页最多等几秒
BLOCKED = re.compile(r"just a moment|verify you are human|checking your browser|attention required|access denied|"
                     r"真人验证|人机验证|安全验证|正在进行安全", re.I)


def _driver():
    d = os.environ.get("CHROMEWEBDRIVER")
    p = os.path.join(d, "chromedriver") if d else ""
    return p if p and os.path.exists(p) else shutil.which("chromedriver")


class Browser:
    def __enter__(self):
        exe = _driver()
        if not exe:
            raise NotReady("这台机器没有浏览器")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.base, self.sid = "http://127.0.0.1:%d" % port, None
        self.proc = subprocess.Popen([exe, "--port=%d" % port], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(50):
                try:
                    if self._call("GET", "/status")["ready"]:
                        break
                except OSError:
                    time.sleep(0.2)
            opts = {"args": ["--headless=new", "--window-size=1280,1600", "--lang=zh-CN", "--disable-dev-shm-usage"]}
            self.sid = self._call("POST", "/session", {"capabilities": {"alwaysMatch": {
                "browserName": "chrome", "pageLoadStrategy": "eager", "timeouts": {"pageLoad": 30000},
                "goog:chromeOptions": opts}}})["sessionId"]
        except Exception:
            self.__exit__()
            raise NotReady("浏览器没启动起来")
        return self

    def __exit__(self, *a):
        try:
            if self.sid:
                self._call("DELETE", "/session/" + self.sid)
        except (OSError, ValueError):
            pass
        self.proc.kill()
        self.proc.wait()

    def _call(self, method, path, body=None):
        req = urllib.request.Request(self.base + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=60) as r:
            return json.loads(r.read())["value"]

    def read(self, key, ip):
        """打开一次，等结果出来。返回整理好的字段。"""
        name, s = sources.SOURCES[key]["name"], "/session/" + self.sid
        try:
            self._call("POST", s + "/url", {"url": sources.page(key, ip)})
        except (OSError, ValueError):
            raise NotReady("%s 的网页没打开" % name)
        end, text, last = time.time() + WAIT, "", None
        while time.time() < end:
            time.sleep(2)
            try:
                text = self._call("POST", s + "/execute/sync", {"args": [], "script":
                                  "return document.title+'\\n'+(document.body?document.body.innerText:'')"}) or ""
                got, d = parse.PARSERS[key](text)
                if got == ip and d != last:      # 连续两次读到一样的，才算加载完
                    last = d
                    continue
                if got == ip:
                    return d
            except NotReady:
                pass
            except (OSError, ValueError):
                break
        if last:
            return last
        print('DBG', repr(text[:6000]), flush=True)
        if BLOCKED.search(text[:3000]):
            raise NotReady("%s 要真人验证，GitHub 上的机器过不去" % name)
        raise NotReady("%s 的网页打开了，等了 %d 秒没出结果" % (name, WAIT))
