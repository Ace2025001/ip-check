# 给 AI

查 IP、检查 VPS：照 [README.md](README.md) 做，不用运行这个仓库的程序。

## 改代码时

- GitHub 上测 IP：`.github/workflows/test-ip.yml` 触发和权限，`core/issue.py` 读表单和写回帖，`core/browser.py` 打开网页。表单内容不要拼进命令。
- `core/rules.py` 判定和门槛，改了要同步改 `README.md` 第一部分的表，`core/parse.py` 读网页和接口，`core/sources.py` 网址和查询方式，`web/index.html` 界面。
- 网站改版导致认不出：只改 `parse.py`，在 `tests` 里加一条编的样例，跑 `python3 -m unittest discover tests`。
- 真实 IP、密钥、代理地址都不进仓库。
