"""Loopback-only browser interface to the shared downloader."""
import argparse
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor, wait
from contextlib import nullcontext
import gzip
from html import escape
from html.parser import HTMLParser
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from io import BufferedReader
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sys
from time import monotonic
from threading import Event, Lock
from urllib.error import URLError
from urllib.parse import parse_qs, quote, urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4
import zlib
import webbrowser

from .download import clean_cache, download
from .marketplace import _readme, NoPackage, PLATFORMS, VERSION, detail, package_url, project_stat, search, select_version, validate_id


logger = logging.getLogger(__name__)
STATIC_TYPES = {
    "index.html": "text/html",
    "brand-preview.html": "text/html",
    "brand-preview.css": "text/css",
    "app.css": "text/css",
    "app.js": "text/javascript",
    "marketplace-browser.js": "text/javascript",
    "vendor/marked.min.js": "text/javascript",
    "vendor/purify.min.js": "text/javascript",
    "health.js": "text/javascript",
    "icon.svg": "image/svg+xml",
    "icon-b1.png": "image/png",
    "icon-transparent.png": "image/png",
    "icon-lightning.png": "image/png",
    "icon-c1.png": "image/png",
    "extension-placeholder.png": "image/png",
}


def diagnostic_text(value, limit=2048):
    """Drop URL queries and fragments before recording browser diagnostics."""
    return re.sub(r"[?#][^\s]*", "", value)[:limit]


LEVEL_COLORS = {
    logging.INFO: "32",
    logging.WARNING: "33",
    logging.ERROR: "31",
    logging.CRITICAL: "31",
}


def _enable_windows_ansi(stream):
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        handle_id = -11 if stream is sys.stdout else -12
        handle = kernel32.GetStdHandle(handle_id)
        if not handle or handle == -1:
            return False
        mode = wintypes.DWORD()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        if mode.value & 0x0004:
            return True
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


def _supports_color(stream):
    if stream is None or not callable(getattr(stream, "isatty", None)) or not stream.isatty():
        return False
    if "NO_COLOR" in os.environ or os.environ.get("TERM") == "dumb":
        return False
    if sys.platform == "win32":
        return _enable_windows_ansi(stream)
    return True


class DiagnosticFormatter(logging.Formatter):
    def __init__(self, fmt=None, datefmt=None, *, use_color=False):
        super().__init__(fmt, datefmt)
        self.use_color = use_color

    def format(self, record):
        rendered = super().format(record)
        if self.use_color and (code := LEVEL_COLORS.get(record.levelno)):
            if hasattr(record, "asctime") and rendered.startswith(record.asctime):
                rest = rendered[len(record.asctime):]
                idx = rest.find(record.levelname)
                if idx != -1 and not rest[:idx].strip():
                    end = len(record.asctime) + idx + len(record.levelname)
                    return f"\033[{code}m{rendered[:end]}\033[0m{rendered[end:]}"
            elif rendered.startswith(record.levelname):
                end = len(record.levelname)
                return f"\033[{code}m{rendered[:end]}\033[0m{rendered[end:]}"
        return rendered

    def formatException(self, exc_info):
        trace = super().formatException(exc_info)
        return re.sub(r"(https?://[^\s?#]+)[?#][^\s]*", r"\1", trace)


class ReadmeBlocks(HTMLParser):
    """Emit whole top-level elements from the already sanitized README."""

    def __init__(self, emit):
        super().__init__()
        self.emit = emit
        self.depth = 0
        self.parts = []

    def flush_block(self):
        if not self.depth and self.parts:
            self.emit("".join(self.parts))
            self.parts.clear()

    def handle_starttag(self, tag, attrs):
        self.parts.append(self.get_starttag_text())
        if tag not in {"br", "hr", "img"}:
            self.depth += 1
        self.flush_block()

    def handle_startendtag(self, tag, attrs):
        self.parts.append(self.get_starttag_text())
        self.flush_block()

    def handle_endtag(self, tag):
        if self.depth:
            self.depth -= 1
            self.parts.append(f"</{tag}>")
            self.flush_block()

    def handle_data(self, data):
        if self.depth or data.strip():
            self.parts.append(escape(data, quote=False))
            self.flush_block()


class ReadmeSections(ReadmeBlocks):
    """Keep each level-one or level-two heading with its following content."""

    def __init__(self, emit):
        self.emit_section = emit
        self.section = []
        super().__init__(self.collect_block)

    def collect_block(self, block):
        if re.match(r"<h[12](?:\s|>)", block) and self.section:
            self.emit_section("".join(self.section))
            self.section.clear()
        self.section.append(block)

    def close(self):
        super().close()
        self.flush_block()
        if self.section:
            self.emit_section("".join(self.section))
            self.section.clear()


class Job:
    def __init__(self):
        self.job = uuid4().hex
        self.stop = Event()
        self.lock = Lock()
        self.data = dict(job=self.job, status="queued", phase="queued", received=0, total=None, message="正在排队")

    def update(self, **changes):
        with self.lock:
            if changes.get("status") in {"done", "error", "cancelled"}:
                changes["phase"] = changes["status"]
            self.data.update(changes)

    def snapshot(self):
        with self.lock:
            return self.data.copy()

    def checkpoint(self):
        if self.stop.is_set():
            raise CancelledError()

    def progress(self, received, total):
        self.checkpoint()
        self.update(received=received, total=total, phase="verify" if received == total else "download",
                    message="正在校验" if received == total else "正在下载")

    def run(self, extension, requested, target, preview, output, redownload):
        try:
            self.checkpoint()
            self.update(status="running", phase="query", requestedPlatform=target, message="正在查询版本")
            version, platform, asset = select_version(extension, requested, target, preview)
            self.checkpoint()
            self.update(version=version, platform=platform, phase="connect", message="正在连接下载服务器")
            path = download(extension, version, platform, asset, output, redownload=redownload,
                            progress=self.progress, checkpoint=self.checkpoint,
                            on_verify=lambda: self.update(phase="verify", message="正在校验"))
            size = path.stat().st_size
            self.update(status="done", filename=path.name, output=str(path.absolute()),
                        url=f"/api/jobs/{self.job}/file", message="下载完成，已校验",
                        received=size, total=size)
        except CancelledError:
            self.update(status="cancelled", message="已取消")
        except Exception as error:
            if self.stop.is_set():
                self.update(status="cancelled", message="已取消")
                return
            code = "no_package" if isinstance(error, NoPackage) else "download_failed"
            if isinstance(error, (HTTPException, URLError, TimeoutError)):
                code = "upstream_error"
            error_id = uuid4().hex
            logger.exception("Download failed errorId=%s job=%s extension=%s", error_id, self.job, extension)
            self.update(status="error", error_code=code, errorId=error_id,
                        message=str(error) or type(error).__name__)


class Handler(BaseHTTPRequestHandler):
    def handle_one_request(self):
        self.request_id = uuid4().hex[:12]
        self.response_started = False
        self.status = None
        started = monotonic()
        try:
            super().handle_one_request()
        finally:
            elapsed = monotonic() - started
            if self.status is not None or elapsed > 3:
                level = logging.WARNING if elapsed > 3 else logging.INFO
                logger.log(level, "[%s] %s %s %s %.3fs%s", self.request_id, getattr(self, "command", None),
                           self.route, self.status, elapsed, " slow request" if elapsed > 3 else "")

    @property
    def route(self):
        path = diagnostic_text(getattr(self, "path", ""))
        return re.sub(r"^/api/browser-files/.*", "/api/browser-files/<token>", path)

    def log_request(self, code="-", size="-"):
        # BaseHTTPRequestHandler logs the full query string by default.
        self.status = code
        if isinstance(code, int) and code >= 400:
            logger.error("[%s] %s %s HTTP %s", self.request_id, self.command, self.route, code,
                         exc_info=sys.exc_info()[0] is not None)

    def log_message(self, fmt, *args):
        logger.info("[%s] %s", self.request_id, diagnostic_text(fmt % args))

    def log_error(self, fmt, *args):
        logger.error("[%s] %s", self.request_id, diagnostic_text(fmt % args),
                     exc_info=sys.exc_info()[0] is not None)

    def end_headers(self):
        self.send_header("X-Request-ID", self.request_id)
        # From this point even an interrupted write may have sent headers.
        self.response_started = True
        super().end_headers()

    def error_data(self, status, message):
        code = {403: "local_only", 404: "not_found", 500: "internal_error", 502: "upstream_error"}
        return dict(error=message, message=message, code=code.get(status, "invalid_request"),
                    requestId=self.request_id, method=self.command, path=self.route, status=status)

    def send_error(self, code, message=None, explain=None):
        self.close_connection = True
        if not self.response_started:
            self.send_json({"error": self.responses.get(code, ("HTTP error",))[0]}, code)

    def headers_for(self, status, kind, size):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        if size is not None:
            self.send_header("Content-Length", str(size))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' https: data:; style-src 'self' 'unsafe-inline'; "
                         "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")

    def send_json(self, data, status=200):
        if status >= 400:
            data = self.error_data(status, data["error"]) | data
        content = json.dumps(data).encode()
        self.headers_for(status, "application/json; charset=utf-8", len(content))
        self.end_headers()
        self.wfile.write(content)

    def stream_sections(self, extension, *, facts=False):
        self.headers_for(200, "application/x-ndjson; charset=utf-8", None)
        self.send_header("Connection", "close")
        self.send_header("X-Accel-Buffering", "no")
        self.close_connection = True
        self.end_headers()

        def send(**event):
            self.wfile.write((json.dumps(event, ensure_ascii=False) + "\n").encode())
            self.wfile.flush()

        send(status="loading")
        try:
            if facts:
                for section, data in self.server.extension_facts(extension):
                    send(section=section, data=data)
            else:
                html = self.server.extension_readme(extension)
                parser = ReadmeSections(lambda section: send(html=section))
                parser.feed(html)
                parser.close()
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as error:
            # The HTTP status is already committed. End with an NDJSON error.
            status = 404 if isinstance(error, NoPackage) else 400 if isinstance(error, ValueError) else 502
            event = self.error_data(status, str(error) or "Marketplace request failed")
            logger.exception("[%s] %s %s stream %s", self.request_id, self.command, self.route, event["code"])
            return send(**event)
        send(done=True)

    def send_browser_file(self, source, filename):
        request = Request(source, headers={"Accept-Encoding": "identity"})
        with urlopen(request, timeout=60) as upstream:
            if upstream.status != 200:
                raise HTTPException(f"Unexpected package status {upstream.status}")
            wire_length = upstream.length
            with BufferedReader(upstream) as raw:
                wrapped = raw.peek(2).startswith(b"\x1f\x8b")
                decoder = gzip.GzipFile(fileobj=raw, mode="rb") if wrapped else nullcontext(raw)
                with decoder as stream:
                    # Reject upstream error pages before committing download headers.
                    if stream.read(4) != b"PK\x03\x04":
                        raise HTTPException("Missing VSIX ZIP header")
                    size = None if wrapped else wire_length
                    chunked = size is None and self.request_version == "HTTP/1.1"
                    if chunked:
                        self.protocol_version = "HTTP/1.1"
                    self.headers_for(200, "application/octet-stream", size)
                    self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
                    self.send_header("Connection", "close")
                    self.send_header("X-Accel-Buffering", "no")
                    if chunked:
                        self.send_header("Transfer-Encoding", "chunked")
                    self.close_connection = True
                    self.end_headers()

                    # Read only after the previous write succeeded. Broken pipes
                    # unwind both contexts and immediately close the CDN stream.
                    block = b"PK\x03\x04"
                    sent = 0
                    while block:
                        if chunked:
                            self.wfile.write(f"{len(block):x}\r\n".encode())
                        self.wfile.write(block)
                        if chunked:
                            self.wfile.write(b"\r\n")
                        sent += len(block)
                        block = stream.read(1024 * 1024)
                    if upstream.length or (size is not None and sent != size):
                        raise HTTPException(f"Truncated response for {filename}, sent {sent} bytes")
                    # A failed gzip trailer/length check never gets the final
                    # chunk, so clients can distinguish failure from a clean EOF.
                    if chunked:
                        self.wfile.write(b"0\r\n\r\n")
                    self.wfile.flush()
                    self.log_message("Forwarded %s (%d bytes)", filename, sent)

    def send_package(self, data):
        start = monotonic()
        with Path(data["output"]).open("rb") as stream:
            size = stream.seek(0, 2)
            stream.seek(0)
            self.headers_for(200, "application/octet-stream", size)
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(data["filename"]))
            self.send_header("Connection", "close")
            self.close_connection = True
            try:
                self.end_headers()
                shutil.copyfileobj(stream, self.wfile, length=1024 * 1024)
                self.wfile.flush()
            except OSError as error:
                # Headers are committed. Never append a JSON error to a VSIX.
                self.log_error("VSIX %s interrupted after %.3fs: %s", data["job"], monotonic() - start, error)
                return
        self.log_message("VSIX %s sent %d bytes in %.3fs", data["job"], size, monotonic() - start)

    def do_GET(self):
        try:
            self.dispatch()
        except Exception as error:
            if self.response_started:
                self.close_connection = True
                logger.exception("[%s] %s %s response interrupted", self.request_id, self.command, self.route)
                return
            if isinstance(error, (FileNotFoundError, NoPackage)):
                status, message = 404, "未找到资源。"
            elif isinstance(error, (HTTPException, URLError, TimeoutError, gzip.BadGzipFile, EOFError, zlib.error)):
                status, message = 502, "Marketplace 请求失败，请检查网络或代理后重试。"
            elif isinstance(error, (ValueError, OSError)):
                status, message = 400, str(error)
            else:
                status, message = 500, "服务器内部错误。"
            # Discard a partially prepared header buffer before the error response.
            self._headers_buffer = []
            self.send_json({"error": message}, status)

    def dispatch(self):
        port = self.server.server_port
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        if host not in (f"localhost:{port}", f"127.0.0.1:{port}") or (
                origin and origin != f"http://{host}"):
            return self.send_json({"error": "仅允许本地同源请求。"}, 403)
        parts = urlsplit(self.path)
        if self.command == "POST":
            return self.post(parts.path)
        params = parse_qs(parts.query)

        def param(key, default=""):
            return params.get(key, [default])[0]

        if parts.path == "/api/search":
            return self.send_json(self.server.cached_search(
                param("q"), int(param("page", "1")), int(param("pageSize", "24")),
                sort=param("sort"), category=param("category"),
            ))
        if parts.path == "/api/detail":
            return self.send_json(self.server.extension_detail(param("id")))
        if parts.path == "/api/facts":
            if param("stream") == "1":
                return self.stream_sections(param("id"), facts=True)
            return self.send_json(dict(self.server.extension_facts(param("id"))))
        if parts.path == "/api/readme":
            if param("stream") == "1":
                return self.stream_sections(param("id"))
            return self.send_json({"readme": self.server.extension_readme(param("id"))})
        match = re.fullmatch(r"/api/browser-files/([a-f0-9]{32})", parts.path)
        if match:
            ticket = self.server.browser_files.get(match[1])
            if not ticket or ticket[0] <= monotonic():
                self.server.browser_files.pop(match[1], None)
                return self.send_json({"error": "下载链接不存在或已过期，请重新获取。"}, 404)
            return self.send_browser_file(ticket[1], ticket[2])
        match = re.fullmatch(r"/api/jobs/([a-f0-9]{32})(/file)?", parts.path)
        if match:
            job = self.server.jobs.get(match[1])
            if not job:
                return self.send_json({"error": "未找到任务。"}, 404)
            data = job.snapshot()
            if not match[2]:
                return self.send_json(data)
            if data["status"] != "done":
                return self.send_json({"error": "文件尚未就绪。"}, 409)
            return self.send_package(data)
        name = parts.path.removeprefix("/").removeprefix("static/") or "index.html"
        if name in STATIC_TYPES:
            content = files(__package__).joinpath("static", name).read_bytes()
            if name == "index.html":
                content = content.replace(b'data-runtime="static"', b'data-runtime="local"')
            kind = STATIC_TYPES[name]
            self.headers_for(200, kind + "; charset=utf-8", len(content))
            self.end_headers()
            return self.wfile.write(content)
        self.send_json({"error": "页面不存在。"}, 404)

    do_POST = do_GET

    def post(self, path):
        length = int(self.headers.get("Content-Length", "0"))
        limit = 65536 if path == "/api/client-error" else 16384
        if length < 0 or length > limit or (length and self.headers.get_content_type() != "application/json"):
            raise ValueError("请提交 JSON 请求。")
        body = json.loads(self.rfile.read(length)) if length else {}
        if not isinstance(body, dict):
            raise ValueError("需要 JSON 对象。")

        def field(key, default=""):
            value = body.get(key, default)
            if not isinstance(value, type(default)):
                raise ValueError(f"无效参数 {key}")
            return value.strip() if isinstance(value, str) else value

        if path == "/api/client-error":
            kind, message = field("kind"), field("message")
            if not kind or not message:
                raise ValueError("缺少错误类型或消息。")
            report = dict(kind=diagnostic_text(kind, 128), message=diagnostic_text(message),
                          path=diagnostic_text(field("path")), stack=diagnostic_text(field("stack"), 8192))
            # Escape control characters so a report cannot forge extra log lines.
            logger.error("[%s] Browser %s", self.request_id, json.dumps(report, ensure_ascii=False))
            return self.send_json({"requestId": self.request_id})

        match = re.fullmatch(r"/api/jobs/([a-f0-9]{32})/cancel", path)
        if match:
            job = self.server.jobs.get(match[1])
            if not job:
                return self.send_json({"error": "未找到任务。"}, 404)
            job.stop.set()
            if job.future.cancel():
                job.update(status="cancelled", message="已取消")
            return self.send_json(job.snapshot())
        output = Path(field("output")).expanduser() if field("output") else self.server.output
        if path == "/api/cache/clean":
            return self.send_json(clean_cache(output))
        if path in ("/api/download", "/api/browser-download", "/api/download-link"):
            extension = validate_id(field("id"))
            version = field("version")
            platform = field("platform", "linux-x64")
            if platform not in PLATFORMS or (version and not VERSION.fullmatch(version)):
                raise ValueError("平台或版本号无效。")
            preview = field("preview", False)
            if path in ("/api/browser-download", "/api/download-link"):
                try:
                    resolved, actual, asset = select_version(extension, version, platform, preview)
                except NoPackage as error:
                    return self.send_json({"error": str(error), "code": "no_package"}, 404)
                filename = f"{extension}-{resolved}-{actual}.vsix"
                if path == "/api/download-link":
                    # A command copied to another machine must use a public URL,
                    # not a loopback relay ticket or a possibly wrapped CDN asset.
                    source = package_url(extension, resolved, actual, None)
                    return self.send_json(dict(url=source, filename=filename,
                                               version=resolved, platform=actual, requestedPlatform=platform))
                source = package_url(extension, resolved, actual, asset)
                token = self.server.add_browser_file(source, filename)
                return self.send_json(dict(url=f"/api/browser-files/{token}", filename=filename,
                                           version=resolved, platform=actual, requestedPlatform=platform))
            redownload = field("redownload", False)
            job = Job()
            job.update(extension=extension)
            job.future = self.server.pool.submit(job.run, extension, version, platform, preview, output, redownload)
            self.server.jobs[job.job] = job
            return self.send_json(job.snapshot(), 202)
        self.send_json({"error": "未知操作。"}, 404)


class Server(ThreadingHTTPServer):
    def __init__(self, address, output=Path("downloads")):
        super().__init__(address, Handler)
        self.output = output
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.jobs = {}
        self.browser_files = {}
        self.next_ticket_cleanup = 0
        self.project_pool = ThreadPoolExecutor(max_workers=3)
        self.project_cache = {}
        self.detail_lock = Lock()
        self.pending_detail = {}
        self.detail_cache = {}
        self.readme_cache = {}
        self.shelf_cache = {}
        self.shelf_cache_lock = Lock()

    def cached_search(self, term, page=1, page_size=24, *, sort="", category=""):
        cache_key = None
        if not term.strip() and not category.strip() and page == 1 and sort in ("featured", "popular", "recent"):
            cache_key = (sort, page_size)
            now = monotonic()
            with self.shelf_cache_lock:
                entry = self.shelf_cache.get(cache_key)
                if entry and entry[0] > now:
                    return entry[1]
        kwargs = {}
        if sort:
            kwargs["sort"] = sort
        if category:
            kwargs["category"] = category
        result = search(term, page, page_size, **kwargs)
        if cache_key is not None:
            with self.shelf_cache_lock:
                self.shelf_cache[cache_key] = (monotonic() + 300, result)
        return result

    def add_browser_file(self, source, filename):
        now = monotonic()
        self.expire_browser_files(now)
        token = uuid4().hex
        self.browser_files[token] = (now + 1800, source, filename)
        return token

    def expire_browser_files(self, now):
        for token, ticket in self.browser_files.copy().items():
            if ticket[0] <= now:
                self.browser_files.pop(token, None)

    def service_actions(self):
        super().service_actions()
        now = monotonic()
        if now >= self.next_ticket_cleanup:
            self.next_ticket_cleanup = now + 60
            self.expire_browser_files(now)

    def extension_detail(self, extension):
        extension = validate_id(extension)
        # Only dictionary operations are serialized. Other IDs can fetch in
        # parallel, while detail, README and facts share this ID's result.
        with self.detail_lock:
            cached = self.detail_cache.get(extension)
            if cached and monotonic() - cached[0] < 120:
                return cached[1]
            pending = self.pending_detail.get(extension)
            owner = pending is None
            if owner:
                pending = self.pending_detail[extension] = Future()
        if not owner:
            return pending.result()
        try:
            result = detail(extension, include_readme=False)
            with self.detail_lock:
                self.detail_cache[extension] = (monotonic(), result)
            pending.set_result(result)
            return result
        except BaseException as error:
            pending.set_exception(error)
            raise
        finally:
            with self.detail_lock:
                self.pending_detail.pop(extension, None)

    def extension_facts(self, extension):
        item = self.extension_detail(extension)
        yield "categories", item.get("categories", [])
        yield "tags", item.get("tags", [])
        yield "worksWith", sorted({v["platform"] for v in item["versions"]
                                   if v["version"] == item.get("latestVersion")})
        resources = item.get("resources", [])
        yield "resources", resources
        yield "moreInfo", dict(version=item.get("latestVersion"),
                               **{k: item.get(k) for k in ("released", "updated", "publisher", "id", "listing")})
        repository = next((r["url"] for r in resources if r["key"] == "repository"), None)
        yield "project", {"repository": repository} if repository else {}
        if repository:
            enriched = self.project_info(repository)
            if len(enriched) > 1:
                yield "project", enriched

    def project_info(self, repository):
        cached = self.project_cache.get(repository)
        if cached and monotonic() - cached[0] < 300:
            return cached[1]
        project = {"repository": repository}
        # Bound the entire optional enrichment step independently of downloads.
        tasks = {self.project_pool.submit(project_stat, repository, key): key
                 for key in ("lastCommit", "pullRequests", "issues")}
        ready, pending = wait(tasks, timeout=2.5)
        for future in pending:
            future.cancel()
        for future in ready:
            if not future.cancelled() and not future.exception():
                value = future.result()
                if value is not None:
                    project[tasks[future]] = value
        self.project_cache[repository] = (monotonic(), project)
        return project

    def extension_readme(self, extension):
        metadata = self.extension_detail(extension)
        url = metadata.get("readmeUrl")
        if not url:
            return ""
        cached = self.readme_cache.get(url)
        if cached and monotonic() - cached[0] < 300:
            return cached[1]
        result = _readme(url)
        if result:
            self.readme_cache[url] = (monotonic(), result)
        return result


    def server_close(self):
        super().server_close()
        if hasattr(self, "pool"):
            for job in list(self.jobs.values()):
                job.stop.set()
            self.pool.shutdown(wait=False, cancel_futures=True)
            self.project_pool.shutdown(wait=False, cancel_futures=True)


def main(argv=None):
    handler = logging.StreamHandler()
    handler.setFormatter(DiagnosticFormatter("%(asctime)s %(levelname)7s %(message)s", use_color=_supports_color(handler.stream)))
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-p", "--port", type=int, default=8765)
    parser.add_argument("-o", "--output", type=Path, default=Path("downloads"))
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    with Server(("127.0.0.1", args.port), args.output.expanduser()) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"VSIX 下载器已启动  {url}", flush=True)
        try:
            if not args.no_browser:
                webbrowser.open(url)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
