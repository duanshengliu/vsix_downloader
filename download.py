#!/usr/bin/env python3
"""Download a VS Code extension VSIX from Microsoft Marketplace."""

from contextlib import contextmanager, nullcontext
import portalocker
import gzip
import os
from pathlib import Path
import re
import sys
import tempfile
from threading import Event, Thread
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile


from .marketplace import package_url

MANIFEST_NS = "{http://schemas.microsoft.com/developer/vsx-schema/2011}"


def color(text, code):
    if sys.stderr.isatty() and "NO_COLOR" not in os.environ:
        return f"\033[{code}m{text}\033[0m"
    return text


def format_size(size, total=None):
    scale = 1
    for unit in ("B", "kB", "MB", "GB", "TB"):
        if (size if total is None else total) < scale * 1000 or unit == "TB":
            if total is None:
                return f"{size / scale:.1f} {unit}"
            return f"{size / scale:.1f}/{total / scale:.1f} {unit}"
        scale *= 1000


@contextmanager
def waiting(message):
    print(message, file=sys.stderr, flush=True)
    finished = Event()
    start = monotonic()
    interactive = sys.stderr.isatty()

    def update():
        while not finished.wait(1 if interactive else 10):
            elapsed = int(monotonic() - start)
            print(
                f"{message} {elapsed}s",
                end="\r" if interactive else "\n",
                file=sys.stderr,
                flush=True,
            )

    worker = Thread(target=update, daemon=True)
    worker.start()
    try:
        yield
    finally:
        finished.set()
        worker.join()
        if interactive:
            print("\r" + " " * (len(message) + 12) + "\r", end="", file=sys.stderr, flush=True)


def copy_download(response, destination, offset, total, progress=None):
    received = offset
    start = monotonic()
    last_update = start
    interactive = sys.stderr.isatty()
    line_width = 0

    def render(now):
        nonlocal line_width
        speed = (received - offset) / max(now - start, 0.001)
        size = color(format_size(received), "32")
        rate = color(f"{format_size(speed)}/s", "91")
        details = [size, rate]
        plain_width = len(f"{format_size(received)}  {format_size(speed)}/s")
        if total:
            fraction = min(received / total, 1)
            filled = int(fraction * 24)
            bar = (
                color("━" * filled, "38;2;249;38;114")
                + color("━" * (24 - filled), "38;2;58;58;58")
            )
            remaining = int(max(total - received, 0) / speed) if speed else None
            eta = f"{remaining // 3600}:{remaining // 60 % 60:02d}:{remaining % 60:02d}" if remaining is not None else "-:--:--"
            amount = format_size(received, total)
            percent = f"{fraction:6.1%}"
            details = [bar, percent, color(amount, "32"), rate, f"eta {color(eta, '36')}"]
            plain_width = 24 + len(f"  {percent}  {amount}  {format_size(speed)}/s  eta {eta}")
        if not received:
            details.append("Waiting for data...")
            plain_width += len("  Waiting for data...")
        padding = " " * max(line_width - plain_width, 0)
        print("\r" + "  ".join(details) + padding, end="", file=sys.stderr, flush=True)
        line_width = plain_width

    if progress:
        progress(offset, total)
        interactive = False
    elif interactive:
        render(start)
    else:
        print("Connected. Waiting for download data...", file=sys.stderr, flush=True)
    try:
        while chunk := response.read1(256 * 1024):
            destination.write(chunk)
            received += len(chunk)
            if progress:
                progress(received, total)
            now = monotonic()
            if interactive and now - last_update >= 0.1:
                render(now)
                last_update = now
        if total is not None and received != total:
            raise EOFError(f"Incomplete download: received {received} of {total} bytes")
        if interactive:
            render(monotonic())
    finally:
        if line_width:
            print(file=sys.stderr, flush=True)


def fetch_package(url, partial, progress=None):
    offset = partial.stat().st_size if partial.exists() else 0
    headers = {"Accept-Encoding": "identity"}
    if offset:
        headers["Range"] = f"bytes={offset}-"

    with nullcontext() if progress else waiting("Waiting for Marketplace response headers..."):
        try:
            response = urlopen(Request(url, headers=headers), timeout=60)
        except HTTPError as error:
            if not offset or error.code != 416:
                raise
            total = error.headers.get("Content-Range")
            error.close()
            if total == f"bytes */{offset}":
                return
            headers.pop("Range")
            response = urlopen(Request(url, headers=headers), timeout=60)

    with response:
        if response.status == 206:
            content_range = response.headers.get("Content-Range", "")
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", content_range)
            if not match or int(match[1]) != offset or int(match[2]) != int(match[3]) - 1:
                raise ValueError(f"Unexpected Content-Range: {content_range}")
            total = int(match[3])
            if offset:
                print(
                    f"Resuming from {format_size(offset, total)} ({offset / total:.1%})",
                    file=sys.stderr,
                    flush=True,
                )
        else:
            if offset:
                print("Server did not resume the transfer. Starting from zero.", file=sys.stderr)
            offset = 0
            total = response.length
        with partial.open("ab" if offset else "wb") as destination:
            copy_download(response, destination, offset, total, progress)


def verify_package(package, expected, checkpoint=None):
    with ZipFile(package) as archive:
        manifest = ElementTree.fromstring(archive.read("extension.vsixmanifest"))
        identity = manifest.find(f".//{MANIFEST_NS}Identity")
        actual = None if identity is None else (
            identity.get("Publisher", "").lower(),
            identity.get("Id", "").lower(),
            identity.get("Version"),
            identity.get("TargetPlatform") or "universal",
        )
        if actual != expected:
            raise ValueError(f"VSIX identity mismatch: expected {expected}, got {actual}")
        # ZipExtFile checks CRC on reaching EOF. Check for cancellation between
        # blocks so large language-server binaries do not stall the UI.
        for member in archive.infolist():
            with archive.open(member) as stream:
                while stream.read(1024 * 1024):
                    if checkpoint:
                        checkpoint()


def output_directory(destination):
    if destination.suffix.lower() == ".vsix" and not destination.is_dir():
        return destination.parent
    return destination


@contextmanager
def cache_guard(cache_dir, mode):
    # Keep the guard inode stable even while stale package locks are removed.
    with (cache_dir / ".guard.lock").open("a+b") as guard:
        portalocker.lock(guard, mode)
        yield


@contextmanager
def package_lock(cache_dir, filename, checkpoint=None):
    lock_path = cache_dir / f"{filename}.lock"
    while True:
        with cache_guard(cache_dir, portalocker.LOCK_SH):
            lock = lock_path.open("a")
            try:
                portalocker.lock(lock, portalocker.LOCK_EX | portalocker.LOCK_NB)
            except portalocker.exceptions.AlreadyLocked:
                lock.close()
            except BaseException:
                lock.close()
                raise
            else:
                break
        if checkpoint:
            checkpoint()
        sleep(0.1)
    with lock:
        yield lock


def clean_cache(destination):
    cache_dir = output_directory(destination) / ".vsix-cache"
    removed = locks_removed = skipped = 0
    if cache_dir.is_dir():
        with cache_guard(cache_dir, portalocker.LOCK_EX):
            packages = {}
            for entry in cache_dir.iterdir():
                match = re.fullmatch(r"(.+\.vsix)(?:\.(?:cdn|gallery))?\.part(?:\.\d+\.\d+)?", entry.name)
                if match:
                    packages.setdefault(match[1], []).append(entry)
                elif entry.name.endswith(".vsix.lock"):
                    packages.setdefault(entry.name[:-5], [])
            for filename, partials in packages.items():
                lock_path = cache_dir / f"{filename}.lock"
                had_lock = lock_path.exists()
                with lock_path.open("a") as lock:
                    try:
                        portalocker.lock(lock, portalocker.LOCK_EX | portalocker.LOCK_NB)
                    except portalocker.exceptions.AlreadyLocked:
                        skipped += 1
                        continue
                    for partial in partials:
                        partial.unlink(missing_ok=True)
                        removed += 1
                lock_path.unlink()
                locks_removed += had_lock
    print(
        f"Cleared {removed} partial download(s) and {locks_removed} lock file(s) "
        f"from {cache_dir}. Skipped {skipped} package(s) in use."
    )
    return dict(removed=removed, locks_removed=locks_removed, skipped=skipped)


def download(extension, version, target, asset_url, destination, *, redownload=False,
             progress=None, checkpoint=None, on_verify=None):
    publisher, name = extension.split(".", 1)
    url = package_url(extension, version, target, asset_url)
    filename = f"{extension}-{version}-{target}.vsix"
    if destination.suffix.lower() == ".vsix" and not destination.is_dir():
        output = destination
    else:
        output = destination / filename
    output.parent.mkdir(parents=True, exist_ok=True)
    cache_dir = output.parent / ".vsix-cache"
    cache_dir.mkdir(exist_ok=True)
    # CDN and gallery responses can use different encodings for the same VSIX.
    source = "cdn" if asset_url else "gallery"
    partial = cache_dir / f"{filename}.{source}.part"
    expected = (publisher, name, version, target)
    invalid_package = (BadZipFile, EOFError, gzip.BadGzipFile, KeyError, ValueError, ElementTree.ParseError)

    with package_lock(cache_dir, filename, checkpoint):
        if checkpoint:
            checkpoint()
        if output.is_file() and not redownload:
            if on_verify:
                on_verify()
            print("Checking cached VSIX...", file=sys.stderr, flush=True)
            try:
                verify_package(output, expected, checkpoint)
            except invalid_package:
                print("Cached VSIX failed verification. Downloading again.", file=sys.stderr)
            else:
                if checkpoint:
                    checkpoint()
                print("Using cached VSIX.", file=sys.stderr)
                return output

        if checkpoint:
            checkpoint()
        if progress:
            fetch_package(url, partial, progress)
        else:
            fetch_package(url, partial)
        if checkpoint:
            checkpoint()
        if on_verify:
            on_verify()
        try:
            with tempfile.TemporaryDirectory(dir=cache_dir) as temporary:
                with partial.open("rb") as source:
                    wrapped = source.read(2) == b"\x1f\x8b"
                package = partial
                if wrapped:
                    print("Decoding gzip response...", file=sys.stderr, flush=True)
                    package = Path(temporary) / filename
                    with gzip.open(partial, "rb") as source, package.open("wb") as destination:
                        while chunk := source.read(1024 * 1024):
                            if checkpoint:
                                checkpoint()
                            destination.write(chunk)
                print("Verifying VSIX...", file=sys.stderr, flush=True)
                verify_package(package, expected, checkpoint)
                if checkpoint:
                    checkpoint()
                package.replace(output)
        except invalid_package:
            partial.unlink(missing_ok=True)
            raise
        partial.unlink(missing_ok=True)
    return output
