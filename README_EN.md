<p align="center"><img src="static/icon-lightning.png" width="96" alt="VSIX Downloader logo"></p>

# VSIX Downloader

[简体中文](README.md) | **English**

A local web interface and command-line tool for finding and downloading VS Code extensions.

Browse Visual Studio Marketplace, read extension descriptions, and download VSIX packages for a specific version and platform.

## Why this project

Installing extensions across machines, preparing offline packages, and using historical versions all require choosing the right publisher, version, and target platform. This project brings search, illustrated descriptions, platform selection, and downloads into one interface, with a CLI for terminal workflows.

## Features

- Keyword search, pagination, exact extension IDs, and Marketplace links.
- Extension descriptions and images, ratings, versions, supported platforms, resource links, and available GitHub project information.
- Chinese and English interfaces, with independently streamed descriptions and sidebar information.
- Latest stable release and Linux x64 by default, with explicit version, platform, and pre-release selection.
- Browser downloads by default, streamed through the service without saving packages on the server.
- Optional server-side and CLI downloads with resuming, caching, package identity checks, and ZIP integrity verification.
- Diagnostic logs with request IDs, durations, exception traces, and browser error reports.

## GitHub Pages

The same `static/` frontend also runs on GitHub Pages. The browser connects directly to the Marketplace for search, illustrated descriptions, version and platform selection, language switching, and official downloads.

1. Commit the project directory contents to the repository root, including `static/` and `.github/workflows/deploy-pages.yml`.
2. Under **Settings → Pages → Build and deployment → Source**, select **GitHub Actions**.
3. Push to `main`, or manually run **Deploy GitHub Pages** from Actions.
4. After deployment, visit `https://duanshengliu.github.io/vsix_downloader/`. For a fork, substitute your GitHub username and repository name.

The workflow publishes `static/` directly. It requires no `docs/` directory or Python backend. Relative asset paths support repository subpaths. See the [GitHub Pages workflow documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages).

The online version downloads official files directly. Filenames are supplied by the official download response and may omit the platform suffix. Server-side saving, server caches, and full package verification are available in the local Python mode. Browser cross-origin policies, network conditions, and upstream API changes can affect online requests. Use local mode if needed. Online diagnostics go to the browser console; local mode also provides server logs.

Markdown rendering and HTML sanitization libraries are bundled with the frontend. Their licenses are included under `static/vendor/`. The page selects its runtime automatically, and the Python service marks its pages as local mode.

## Installation and startup

Requires Python 3.10 or later and network access to the Marketplace and extension resources. Run the following commands from the project directory containing this README and `pyproject.toml`.

```bash
python -m pip install -e .
vsix-downloader
```

The application attempts to open your browser at [http://127.0.0.1:8765](http://127.0.0.1:8765). You can also launch it as a Python module.

```bash
python -m vsix_downloader
```

Choose a port, disable automatic browser opening, and set the server-side download directory.

```bash
vsix-downloader web --port 8766 --no-browser -o ./packages
```

The server listens on the local loopback interface. For remote use, forward the port over SSH. The web interface uses bundled static assets and requires no Node.js build. Python dependencies are installed automatically.

## Web interface

1. Enter a keyword, an exact extension ID such as `ms-python.python`, or a Marketplace extension URL.
2. Select a result, verify the publisher, and review the description and versions.
3. Choose a platform, version, and download destination, then click **Download VSIX**.

### Browser device

This is the default destination in local web mode. The service resolves the official package URL and streams the data to your browser without saving it on the server. Your browser manages the save location and download progress. On GitHub Pages, the browser accesses the official download URL directly.

This mode checks the ZIP header and transfer length, and decodes an outer GZIP wrapper when needed. It does not perform a full package CRC or package identity check.

### Server

Files are saved on the machine running the service. The default destination is `downloads/` under the directory from which the service was started. You can specify a directory or a `.vsix` file path. Missing parent directories are created automatically.

The extension ID, version, platform, and ZIP integrity are verified before the package is moved to its destination. Valid existing packages are reused. Selecting **Download again** fetches the package again and replaces the existing file after successful verification. A saved server-side package can also be sent to your browser.

## Command line

CLI downloads are saved on the machine running the command, in the current directory by default.

### Search

```bash
vsix-downloader search claude
vsix-downloader search python --page 2 --page-size 24
vsix-downloader search ms-python.python --json
vsix-downloader search
```

The last command lists popular extensions. Search uses your original query.

### Download

```bash
# Latest stable release, Linux x64 by default
vsix-downloader download openai.chatgpt

# Exact version
vsix-downloader download openai.chatgpt --version 26.1209.32027

# Target platform and output directory
vsix-downloader download anthropic.claude-code -p darwin-arm64 -o ./packages

# Custom output filename
vsix-downloader download ms-python.python -o ./packages/python.vsix

# Include pre-releases when selecting the latest version
vsix-downloader download openai.chatgpt -pr

# Download again and replace the existing file after verification
vsix-downloader download openai.chatgpt -rd

# Marketplace URL
vsix-downloader download "https://marketplace.visualstudio.com/items?itemName=ms-python.python"
```

Downloads accept the aliases `claude`, `codex`, and `agy`, which resolve to `anthropic.claude-code`, `openai.chatgpt`, and `google.google-antigravity`. Any valid exact extension ID is also supported.

| Option | Purpose |
| --- | --- |
| `-v`, `--version` | Exact version, also accepted as a positional argument after the extension ID |
| `-p`, `--platform` | Target platform, defaults to `linux-x64` |
| `-pr`, `--pre-release` | Include pre-releases when selecting the latest version |
| `-o`, `--output`, `--output-dir` | Output directory or `.vsix` file path |
| `-rd`, `--redownload` | Download again and replace an existing file |
| `-cc`, `--clean-cache` | Remove partial downloads and idle lock files from the selected directory |
| `-h`, `--help` | Show help |

Platform options include `linux-x64`, `linux-arm64`, `alpine-x64`, `alpine-arm64`, `darwin-x64`, `darwin-arm64`, `win32-x64`, `win32-arm64`, `web`, `linux-armhf`, `win32-ia32`, and `universal`.

Available packages depend on the publisher. When a universal package is selected, the filename retains the actual platform, `universal`, even if Linux x64 was requested.

## Cache, resuming, and installation

Server-side and CLI downloads keep partial files in `.vsix-cache/` next to the destination file. Run the command again with the same version, platform, and output directory to attempt resuming. If the upstream server ignores Range requests, the transfer starts again from the beginning.

Cache cleanup skips packages that are currently downloading.

```bash
vsix-downloader --clean-cache -o ./packages
```

In VS Code, run **Extensions: Install from VSIX…** and select the file, or use the command line.

```bash
code --install-extension ./packages/python.vsix
```

## Network and troubleshooting

Python network requests follow the environment proxy configuration. For example, on macOS or Linux, set a proxy for the current process.

```bash
HTTP_PROXY=http://127.0.0.1:7890 HTTPS_PROXY=http://127.0.0.1:7890 vsix-downloader
```

In local mode, network requests originate from the machine running the service or CLI. On GitHub Pages, requests originate from the user’s browser. Optional GitHub statistics degrade gracefully when requests time out or are rate-limited, allowing other information to remain available.

Server logs include request IDs, durations, HTTP errors, and exception traces. The browser also reports missing styles, required resource failures, and script errors to help correlate problems.

Restart the service after changing Python code. Refresh the page after changing static web assets. Set `NO_COLOR=1` to disable colors in CLI download output.

## Development and tests

After installation, run the tests from the project directory.

```bash
python -m unittest discover -s tests -v
```

Optional browser acceptance tests include real Marketplace CORS requests. Run them with Playwright and Chromium installed.

```bash
python -m pip install playwright
python -m playwright install chromium
VSIX_BROWSER_TESTS=1 python -m unittest discover -s tests -p test_static_browser.py -v
```

Tests and browser downloads have been verified on Linux. Windows and macOS use a cross-platform file-lock implementation but have not yet been tested on actual machines.

## License and third-party content

Original project code is distributed under the [MIT License](LICENSE). The standard license text is available from the [Open Source Initiative](https://opensource.org/license/mit).

Extension descriptions, icons, and packages belong to their respective rights holders. Downloads and use are subject to the applicable licenses and marketplace terms. Verify the publisher and compatibility before installing. The MIT license grant does not cover this third-party content.

