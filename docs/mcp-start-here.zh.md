# 三步本机试用：不需要 Docker、Qwen 或模型 API Key

**你现在拿到的是本机证据检索工具，不是一个可以贴到 ChatGPT 网页的公网地址。** 不用购买服务，不用改变原网站。这套包只附虚构的 Alder 示例，不含论文、教材和任何人的聊天。版本：`1.0.0+git.73cf201762f6`。接入真实资料或外部 AI 是之后独立授权的步骤。

## 1. 在用户文件夹安装

将本机试用 ZIP 解压到新文件夹，在该文件夹打开 PowerShell。使用 Windows 的 Python 3.12 创建专用环境，不要使用管理员权限。先核对 wheel 的 SHA-256：应为 `4be939da5157ddf68cecbff8b7b05e9f143c059c3c35cfb40226e9b75e689773`。不一致就停止。

```powershell
$Wheel = '.\ecargo_evidence_local-1.0.0+git.73cf201762f6-py3-none-any.whl'
(Get-FileHash $Wheel -Algorithm SHA256).Hash
py -3.12 -m venv .\.trial
$Py = '.\.trial\Scripts\python.exe'
```

如果已有适用于 Windows / Python 3.12 的已核验依赖 wheel 目录，使用离线方式：

```powershell
& $Py -m pip install --no-index --find-links 'C:\你的依赖wheel目录' --only-binary=:all: -c .\constraints-py312.txt $Wheel
& $Py -m pip check
```

没有离线依赖且愿意访问官方 PyPI 时，**代替上一段**执行如下命令，仅安装到本次虚拟环境：

```powershell
& $Py -m pip --isolated install --index-url https://pypi.org/simple --only-binary=:all: -c .\constraints-py312.txt $Wheel
& $Py -m pip check
```

每步出现错误就停，不要为试用修改系统 Python。这个包不包含 Linux 或 Windows 二进制依赖。Linux 环境用 Python 3.12 创建独立 venv，并将以下解释器路径换为 `.trial/bin/python`；macOS 并未在此版本上验收。

## 2. 看看它真正返回什么

```powershell
& $Py -I -B .\scripts\try_mcp_local_evidence.py --query 'amber' --select 1
```

会列出虚构候选、取回该段原文，并给出页码、定位、版次和 ID。**这不是聊天回答。** 问一个未收录的 DOI 应显示未找到。如果希望只验证工具，不必继续下一步。

## 3. 可选：生成自己桌面客户端的配置片段

```powershell
& $Py -I -B .\scripts\print_mcp_local_config_v2.py
```

它只把启动方式打印到终端，不会查找或修改任何 AI 客户端设置。请把包内两个 `print_mcp_local_config*.py` 放在同一目录。仅当你的桌面客户端明确支持本地 stdio 时，才按该客户端的官方方法录入；不支持这种方式的网页不能用这段配置。生成的本地路径可能带有你的用户名，不必分享。试用包不授权向外部 AI 提供真实文章。

想做真正的远端试用，请先选一个实际宿主、一个测试读者、获准的具体材料，以及负责登录的身份方。若对外传范围或身份来源不确定，先留在本机试用。
