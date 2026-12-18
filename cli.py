"""Browse Marketplace locally or download a VSIX from the command line."""
import argparse
import json
from http.client import HTTPException
from pathlib import Path
import shlex
import sys
from xml.etree import ElementTree
from urllib.error import HTTPError
from zipfile import BadZipFile

from .download import clean_cache, color, download, waiting
from .marketplace import PLATFORMS, resolve_id, search, select_version


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] == "web" or argv[0] in ("--port", "--no-browser"):
        from .web import main as serve
        return serve(argv[1:] if argv and argv[0] == "web" else argv)
    if argv[0] == "search":
        return search_main(argv[1:])
    return download_main(argv[1:] if argv[0] == "download" else argv)


def search_main(argv):
    parser = argparse.ArgumentParser(description="Search Marketplace or list popular extensions.")
    parser.add_argument("term", nargs="?", default="", help="keyword, ID, or Marketplace URL")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--page-size", type=int, default=24)
    parser.add_argument("--json", action="store_true", help="output machine-readable results")
    args = parser.parse_args(argv)
    try:
        data = search(args.term, args.page, args.page_size)
    except (OSError, HTTPException, ValueError, KeyError) as error:
        parser.exit(1, f"Search failed: {error}\n")
    if args.json:
        print(json.dumps(data))
        return
    for item in data["items"]:
        print(item["id"], item["name"], item["installs"], sep="\t")
    print(f"Page {data['page']}, total {data['total']}", file=sys.stderr)


def download_main(argv):
    parser = argparse.ArgumentParser(description=__doc__, epilog="Run without arguments for the browser. Use search [term] for listings or web --help for server options.")
    parser.add_argument("extension", nargs="?", help="publisher.extension, Marketplace URL, or claude/codex/agy")
    parser.add_argument("-cc", "--clean-cache", action="store_true", help="remove incomplete downloads from the output directory cache")
    parser.add_argument("version", nargs="?", help="exact version (default: latest stable)")
    parser.add_argument("-v", "--version", dest="version_option", help="exact version")
    parser.add_argument(
        "-p", "--platform", choices=PLATFORMS, default="linux-x64",
        help="target platform (default: linux-x64; universal selects an all-platform package)",
    )
    parser.add_argument("-pr", "--pre-release", action="store_true", help="include pre-releases when selecting the latest version")
    parser.add_argument(
        "-o", "--output", "--output-dir", type=Path, default=Path.cwd(),
        help="destination directory or .vsix file (default: current directory)",
    )
    parser.add_argument("-rd", "--redownload", action="store_true", help="download and replace an existing VSIX after verification")
    args = parser.parse_args(argv)
    if args.version and args.version_option:
        parser.error("specify the version either as a positional argument or with --version")
    if args.clean_cache and (args.extension or args.redownload):
        parser.error("--clean-cache runs on its own. Use -o to select the output directory")
    if not args.clean_cache and not args.extension:
        parser.error("specify an extension or --clean-cache")
    try:
        if args.clean_cache:
            clean_cache(args.output)
            return
        extension = resolve_id(args.extension)
        requested = args.version_option or args.version
        with waiting(f"Querying Marketplace for {extension} ({requested or 'latest version'})..."):
            version, target, asset_url = select_version(extension, requested, args.platform, args.pre_release)
        output = download(extension, version, target, asset_url, args.output, redownload=args.redownload)
        print(color("✅ Download complete. VSIX verified.", "32"), file=sys.stderr)
        print(output)
        if args.platform.startswith(("linux-", "alpine-")):
            command = shlex.join(["code", "--install-extension", str(output.absolute())])
            print(f"Install with:\n {command}", file=sys.stderr)
    except HTTPError as error:
        parser.exit(1, color(f"❌ Download failed: HTTP {error.code} {error.reason}", "31") + "\n")
    except (OSError, EOFError, HTTPException, ValueError, KeyError, BadZipFile, ElementTree.ParseError) as error:
        parser.exit(1, color(f"❌ Download failed: {error}", "31") + "\n")
    except KeyboardInterrupt:
        parser.exit(130, color("❌ Download interrupted.", "31") + "\n")



if __name__ == "__main__":
    main()
