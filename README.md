<p align="center"><a href="https://duanshengliu.github.io/vsix_downloader/"><img src="static/icon-lightning.png" width="96" alt="VSIX Downloader logo"></a></p>

<h1 align="center"><a href="https://duanshengliu.github.io/vsix_downloader/">VSIX Downloader</a></h1>

<p align="center">
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&amp;logoColor=white" alt="Python 3.10+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-2EA44F" alt="MIT License"></a>
  <a href="https://github.com/duanshengliu/vsix_downloader/actions/workflows/ci.yml"><img src="https://github.com/duanshengliu/vsix_downloader/actions/workflows/ci.yml/badge.svg?event=pull_request" alt="CI status"></a>
  <a href="https://duanshengliu.github.io/vsix_downloader/"><img src="https://img.shields.io/badge/Web-Open%20online-2874C6" alt="在线使用"></a>
  <a href="https://duanshengliu.github.io/vsix_downloader/"><img src="https://vsix-stats.1069033158.workers.dev/badge.svg" alt="VSIX Downloads"></a>
</p>

**简体中文** | [English](README_EN.md)

浏览 Visual Studio Marketplace，查找扩展、阅读介绍，并下载指定版本与平台的 VSIX 安装包。

A local web interface and command-line tool for finding and downloading VS Code extensions.

## 💡 为什么做这个项目

想从 [Visual Studio Marketplace](https://marketplace.visualstudio.com/vscode) 下载 VSIX，却找不到直接下载的入口？😅

某天，在 VS Code 插件市场点击下载 VSIX，看不到下载进度，等了半天，最后居然下载失败了（偶现）。😭

于是做了这个小工具，让搜索扩展、选择版本和下载 VSIX 更方便一些。😄

## 🚀 快速开始

### 🌐 在线使用（推荐）

> **💡 提示**
>
> 点击 [**在线使用 →**](https://duanshengliu.github.io/vsix_downloader/)，无需安装，即可搜索和下载扩展。

[![在线使用演示：搜索扩展、下载 VSIX 并复制 Linux 下载命令](docs/images/online-demo.gif)](https://duanshengliu.github.io/vsix_downloader/#/)

### 💻 本地安装

需要 Python 3.10 或更高版本，以及访问 Marketplace 和扩展资源的网络连接。在包含本 README 和 `pyproject.toml` 的项目目录执行安装。

```bash
python -m pip install -e .
vsix-downloader
```

默认会尝试打开浏览器，地址为 [http://127.0.0.1:8765](http://127.0.0.1:8765)。也可以通过 Python 模块启动。

```bash
python -m vsix_downloader
```

指定端口、关闭自动打开浏览器，并设置服务器保存目录。

```bash
vsix-downloader web --port 8766 --no-browser -o ./packages
```

程序仅监听本机回环地址。远程使用可通过 SSH 转发对应端口。网页使用随包提供的静态资源，无需 Node.js 构建；Python 依赖由安装命令自动处理。

## ✨ 功能

- 关键词搜索、分页、完整扩展 ID 和 Marketplace 链接查询。
- 图文介绍、评分、版本、兼容平台、资源链接及可获取的 GitHub 项目信息。
- 中英文界面，介绍与右侧信息分别流式加载。
- 默认最新稳定版、Linux x64，可指定版本、平台及预发布版本。
- 默认保存到浏览器设备，服务端流式转发且不保存安装包。
- 复制当前版本和平台的 `curl` / `wget` 下载命令，在远程 Linux 机器上直接下载。
- 可选服务器保存及 CLI 下载，支持续传、缓存、包身份与 ZIP 完整性校验。
- 请求编号、耗时、错误堆栈及浏览器故障回传日志。

## 🖥️ 网页使用

1. 输入关键词、完整扩展 ID，例如 `ms-python.python`，或 Marketplace 扩展链接。
2. 点击结果并核对发布者，查看介绍和版本。
3. 选择平台、版本及下载位置，然后点击“下载 VSIX”。

在远程 Linux 机器上下载时，点击下载按钮下方的“获取下载命令”，复制 `curl` 或 `wget` 命令到远程终端运行即可。

### 浏览器设备

本地网页的默认下载方式。服务端解析官方安装包地址后将数据流式转发给浏览器，不在服务器落盘。浏览器管理保存位置和进度。GitHub Pages 在线版由浏览器直接访问官方下载地址。

此模式检查 ZIP 文件头及传输长度，并按需解开外层 GZIP；不会对整个安装包执行完整 CRC 或包身份校验。

### 服务器保存

保存到运行服务的机器，默认目录为服务启动位置下的 `downloads/`。可以指定目录或 `.vsix` 文件路径，缺失的父目录自动创建。

包内扩展 ID、版本、平台和 ZIP 完整性校验通过后才写入目标文件。已有有效包会复用，“重新下载”会重新获取并在校验通过后替换。可将服务器已保存的包再次发送给浏览器。

## ⌨️ 命令行

CLI 将文件保存到运行命令的机器，默认输出到当前目录。

### 搜索

```bash
vsix-downloader search claude
vsix-downloader search python --page 2 --page-size 24
vsix-downloader search ms-python.python --json
vsix-downloader search
```

最后一条命令列出热门扩展。搜索保留原始关键词。

### 下载

```bash
# 最新稳定版，默认 Linux x64
vsix-downloader download openai.chatgpt

# 指定版本
vsix-downloader download openai.chatgpt --version 26.1209.32027

# 指定平台和目录
vsix-downloader download anthropic.claude-code -p darwin-arm64 -o ./packages

# 指定输出文件名
vsix-downloader download ms-python.python -o ./packages/python.vsix

# 选择最新版本时包含预发布版
vsix-downloader download openai.chatgpt -pr

# 重新下载，成功校验后替换已有文件
vsix-downloader download openai.chatgpt -rd

# 使用 Marketplace 链接
vsix-downloader download "https://marketplace.visualstudio.com/items?itemName=ms-python.python"
```

下载支持快捷别名 `claude`、`codex`、`agy`，分别对应 `anthropic.claude-code`、`openai.chatgpt`、`google.google-antigravity`。也支持任意有效的完整扩展 ID。

| 参数 | 用途 |
| --- | --- |
| `-v`、`--version` | 精确版本，也可放在扩展 ID 后作为位置参数 |
| `-p`、`--platform` | 目标平台，默认 `linux-x64` |
| `-pr`、`--pre-release` | 最新版本选择包含预发布版 |
| `-o`、`--output`、`--output-dir` | 输出目录或 `.vsix` 文件 |
| `-rd`、`--redownload` | 重新下载并替换已有文件 |
| `-cc`、`--clean-cache` | 清理指定目录的断点和闲置锁文件 |
| `-h`、`--help` | 查看帮助 |

平台选项包括 `linux-x64`、`linux-arm64`、`alpine-x64`、`alpine-arm64`、`darwin-x64`、`darwin-arm64`、`win32-x64`、`win32-arm64`、`web`、`linux-armhf`、`win32-ia32` 和 `universal`。

实际可用平台取决于发布者。匹配到通用包时，文件名保留实际平台 `universal`，即使用户选择了 Linux x64。

## 💾 缓存、续传与安装

服务器保存和 CLI 下载的断点文件位于目标文件旁的 `.vsix-cache/`。中断后使用相同版本、平台和输出目录重跑，可尝试续传；服务器忽略 Range 时从头下载。

清理缓存会跳过正在下载的包。

```bash
vsix-downloader --clean-cache -o ./packages
```

通过 VS Code 的“Extensions: Install from VSIX…”选择文件，或执行安装命令。

```bash
code --install-extension ./packages/python.vsix
```

## 🔧 网络与排查

Python 网络请求遵循环境代理配置。macOS 或 Linux shell 示例为当前进程设置代理。

```bash
HTTP_PROXY=http://127.0.0.1:7890 HTTPS_PROXY=http://127.0.0.1:7890 vsix-downloader
```

本地模式的网络请求由运行服务或 CLI 的机器发起，GitHub Pages 在线模式由用户浏览器发起。可选的 GitHub 统计在超时或受限时会降级，其他信息仍可显示。

服务端日志包含请求编号、耗时、HTTP 错误及异常堆栈。浏览器会回传样式失效、必要资源加载失败和脚本异常，方便关联排查。

修改 Python 代码后重启服务。修改静态网页资源后刷新页面。设置 `NO_COLOR=1` 可关闭 CLI 下载输出颜色。

## 🧪 开发与测试

安装后在项目目录运行测试。

```bash
python -m unittest discover -s tests -v
```

可选的浏览器验收包含真实 Marketplace 跨域请求。在已安装 Playwright 与 Chromium 的环境中运行。

```bash
python -m pip install playwright
python -m playwright install chromium
VSIX_BROWSER_TESTS=1 VSIX_LIVE_TESTS=1 python tests/ci_runner.py --pattern test_static_browser.py
```

## 📄 许可证与第三方内容

本项目原创代码采用 [MIT License](LICENSE)，标准文本见 [Open Source Initiative](https://opensource.org/license/mit)。

扩展介绍、图标及安装包归各权利人所有。下载与使用请遵守相应许可证及商店条款，安装前请核验发布者和兼容性。MIT 授权范围不覆盖这些第三方内容。

