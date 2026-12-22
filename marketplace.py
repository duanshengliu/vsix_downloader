"""Marketplace queries, version selection, and presentation-safe extension data."""
import gzip
import json
import re
import unicodedata
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen

import bleach
from markdown_it import MarkdownIt

EXTENSIONS = {
    "claude": "anthropic.claude-code",
    "codex": "openai.chatgpt",
    "agy": "google.google-antigravity",
}
PLATFORMS = (
    "universal", "alpine-arm64", "alpine-x64", "linux-x64", "linux-arm64",
    "darwin-x64", "darwin-arm64", "win32-x64", "win32-arm64", "web",
    "linux-armhf", "win32-ia32",
)
GALLERY = "https://marketplace.visualstudio.com/_apis/public/gallery"
PRE_RELEASE = "Microsoft.VisualStudio.Code.PreRelease"
VSIX_ASSET = "Microsoft.VisualStudio.Services.VSIXPackage"
ICON_ASSET = "Microsoft.VisualStudio.Services.Icons.Default"
README_ASSET = "Microsoft.VisualStudio.Services.Content.Details"
EXTENSION_ID = re.compile(r"[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+")
VERSION = re.compile(r"[0-9]+(?:\.[0-9]+){2}")


class NoPackage(ValueError):
    """No extension or no build for the requested version and target."""


def _term(value):
    value = value.strip()
    if value.startswith(("https://", "http://")):
        link = urlsplit(value)
        if link.hostname != "marketplace.visualstudio.com":
            raise ValueError("请提供 Marketplace 链接。")
        value = parse_qs(link.query).get("itemName", [""])[0]
        if not EXTENSION_ID.fullmatch(value):
            raise ValueError("Marketplace 链接缺少有效的扩展 ID。")
    if not value:
        raise ValueError("请输入扩展名称或 Marketplace 扩展 ID。")
    return value


def resolve_id(term):
    term = _term(term).lower()
    return validate_id(EXTENSIONS.get(term, term))


def validate_id(extension):
    if not EXTENSION_ID.fullmatch(extension):
        raise ValueError("扩展 ID 应为 publisher.extension。")
    return extension.lower()


def query(payload):
    request = Request(
        f"{GALLERY}/extensionquery",
        data=json.dumps(payload).encode(),
        headers={"Accept": "application/json;api-version=7.2-preview.1",
                 "Content-Type": "application/json"},
    )
    with urlopen(request, timeout=30) as response:
        data = response.read()
    if data.startswith(b"\x1f\x8b"):
        data = gzip.decompress(data)
    return json.loads(data)


SORT_BY = {"popular": 4, "recent": 10, "featured": 12}


def _results(term, page, size, flags, sort="popular", category=""):
    criteria = [{"filterType": 8, "value": "Microsoft.VisualStudio.Code"}]
    filters = {"criteria": criteria, "pageSize": size, "pageNumber": page}
    if category:
        criteria.append({"filterType": 5, "value": category})
    if term:
        criteria.append({"filterType": 7 if EXTENSION_ID.fullmatch(term) else 10, "value": term})
    else:
        filters["sortBy"] = SORT_BY.get(sort, 4)
    return query({"filters": [filters], "flags": flags})["results"]


def _asset(entry, kind):
    return next((file["source"] for file in entry.get("files") or []
                 if file.get("assetType") == kind and file.get("source")), None)


def _verified_domain(publisher):
    if not publisher.get("isDomainVerified"):
        return None
    raw = (publisher.get("domain") or "").strip()
    if not raw:
        return None
    parsed = urlsplit(raw if "://" in raw else f"https://{raw}")
    return parsed.netloc.lower().removeprefix("www.") or None


def _pricing(item):
    flags = {flag.strip().lower() for flag in str(item.get("flags") or "").split(",") if flag.strip()}
    if "paid" in flags:
        return "PAID"
    if "trial" in flags:
        return "TRIAL"
    return "FREE"


def _summary(item):
    publisher = item["publisher"]
    extension = publisher["publisherName"] + "." + item["extensionName"]
    stats = {s["statisticName"]: s["value"] for s in item.get("statistics") or []}
    latest = next(iter(item.get("versions") or []), {})
    domain = _verified_domain(publisher)
    return dict(id=extension, name=item.get("displayName") or extension,
                publisher=publisher.get("displayName") or publisher["publisherName"],
                publisherDomain=domain, isDomainVerified=bool(domain), pricing=_pricing(item),
                description=item.get("shortDescription") or "", installs=stats.get("install"),
                rating=stats.get("averagerating"), ratingCount=stats.get("ratingcount"),
                publisherId=publisher["publisherName"], icon=_asset(latest, ICON_ASSET))


def search(term, page=1, page_size=24, sort="popular", category=""):
    if not 1 <= page <= 100000 or not 1 <= page_size <= 100:
        raise ValueError("页码或每页数量超出范围。")
    # Latest version only on list pages. Fetch full version histories on demand.
    results = _results(_term(term) if term.strip() else "", page, page_size, 1 | 2 | 128 | 256 | 512,
                       sort=sort, category=category.strip())
    items = [_summary(item) for result in results for item in result.get("extensions") or []]
    total = next((int(value["count"]) for result in results
                  for meta in result.get("resultMetadata") or []
                  for value in meta.get("metadataItems") or []
                  if value.get("name") == "TotalCount"), None)
    more = page * page_size < total if total is not None else len(items) == page_size
    return dict(items=items, total=total, page=page, pageSize=page_size, hasMore=more)


def _lookup(extension):
    results = _results(validate_id(extension), 1, 1, 1 | 2 | 4 | 16 | 256)
    for result in results:
        for item in result.get("extensions") or []:
            return item
    raise NoPackage(f"未找到扩展 {extension}")


def _preview(entry):
    return any(p.get("key") == PRE_RELEASE and str(p.get("value")).lower() == "true"
               for p in entry.get("properties") or [])


def _version_key(version):
    return tuple(int(part) for part in version.split("."))


def select_version(extension, requested, target, allow_prerelease):
    if target not in PLATFORMS or (requested and not VERSION.fullmatch(requested)):
        raise ValueError("无效的平台或版本号。")
    candidates = []
    for entry in _lookup(extension)["versions"]:
        version = entry["version"]
        package_target = entry.get("targetPlatform") or "universal"
        if package_target not in {target, "universal"} or not VERSION.fullmatch(version):
            continue
        if requested:
            if version != requested:
                continue
        elif not allow_prerelease and _preview(entry):
            continue
        candidates.append((version, package_target, _asset(entry, VSIX_ASSET)))
    if not candidates:
        raise NoPackage(f"No package for {extension} {requested or '(latest)'} on {target}")
    return max(candidates, key=lambda item: (_version_key(item[0]), item[1] == target))


def package_url(extension, version, target, asset_url):
    if asset_url:
        return asset_url
    publisher, name = extension.split(".", 1)
    url = f"{GALLERY}/publishers/{publisher}/vsextensions/{name}/{version}/vspackage"
    if target != "universal":
        url += "?" + urlencode({"targetPlatform": target})
    return url


def render_readme(source, base_url="https://marketplace.visualstudio.com/"):
    # Resolve both Markdown and embedded HTML URLs after sanitization. Never
    # allow a relative README URL to become a request to the local API.
    def resolve_links(source):
        for token in source:
            if token["type"] in ("StartTag", "EmptyTag"):
                attrs = token["data"]
                for key in ((None, "href"), (None, "src")):
                    if key == (None, "href") and attrs.get(key, "").startswith("#"):
                        continue
                    if key in attrs:
                        url = urljoin(base_url, attrs[key])
                        if urlsplit(url).scheme == "https":
                            attrs[key] = url
                        else:
                            del attrs[key]
            yield token

    renderer = MarkdownIt("commonmark", {"html": True}).enable("table").enable("strikethrough")
    tokens = renderer.parse(source)
    anchors = set()
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            title = tokens[index + 1].content
            title = unicodedata.normalize("NFKC", title).lower()
            title = re.sub(r"<[^>]+>", "", title)
            anchor = re.sub(r"[^\w\s-]", "", title).strip()
            anchor = re.sub(r"[-\s]+", "-", anchor)
            candidate = anchor
            suffix = 1
            while candidate in anchors or not candidate:
                candidate = f"{anchor}_{suffix}"
                suffix += 1
            anchors.add(candidate)
            token.attrSet("id", candidate)
    html = renderer.renderer.render(tokens, renderer.options, {})
    return bleach.Cleaner(
        strip=True, protocols=["http", "https"], filters=[resolve_links],
        tags="p h1 h2 h3 h4 h5 h6 a img ul ol li pre code br hr em strong blockquote table thead tbody tr th td b i s del details summary kbd".split(),
        attributes={"a": ["href", "title"], "img": ["src", "title", "alt"],
                    **{f"h{level}": ["id"] for level in range(1, 7)}},
    ).clean(html)


def _readme(url):
    if not url:
        return ""
    try:
        with urlopen(url, timeout=10) as response:
            data = response.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            return ""
        return render_readme(data.decode("utf-8-sig", errors="replace"), url)
    except (OSError, ValueError, RecursionError):
        # A missing README must not prevent package selection.
        return ""


def _resources(entry):
    prefix = "Microsoft.VisualStudio.Services.Links."
    links = {p["key"][len(prefix):].lower(): p.get("value") for p in entry.get("properties") or []
             if p.get("key", "").startswith(prefix)}
    support = links.get("support")
    repository = links.get("source") or links.get("github")
    issues = links.get("issues")
    if support and re.fullmatch(r"https://github[.]com/[\w.-]+/[\w.-]+/issues/?", support, re.I):
        issues = issues or support
        repository = repository or support.rstrip("/").removesuffix("/issues")
        support = None
    if repository:
        repository = repository.removesuffix(".git")
    resources = {
        "support": support, "issues": issues, "repository": repository,
        "homepage": links.get("homepage") or links.get("learn"),
        "license": _asset(entry, "Microsoft.VisualStudio.Services.Content.License"),
        "changelog": _asset(entry, "Microsoft.VisualStudio.Services.Content.Changelog"),
    }
    return [{"key": key, "url": url} for key, url in resources.items()
            if url and re.fullmatch(r"https://[^/\s?#]+(?:[/?#][^\s]*)?", url)]


def project_stat(repository, key):
    """Query only the public GitHub API for a validated owner/repository."""
    match = re.fullmatch(r"https://github[.]com/([\w.-]+/[\w.-]+)/?", repository, re.I | re.ASCII)
    if not match or any(part in {".", ".."} for part in match[1].split("/")):
        return None
    slug = match[1]
    if key == "lastCommit":
        path = f"/repos/{slug}/commits?per_page=1"
    else:
        kind = "pr" if key == "pullRequests" else "issue"
        path = "/search/issues?" + urlencode({"q": f"repo:{slug} is:{kind} is:open", "per_page": 1})
    request = Request("https://api.github.com" + path, headers={"Accept": "application/vnd.github+json",
                                                               "User-Agent": "vsix-downloader"})
    with urlopen(request, timeout=2) as response:
        result = json.loads(response.read(1024 * 1024))
    if key == "lastCommit":
        return result[0]["commit"]["committer"]["date"]
    return None if result.get("incomplete_results") else result["total_count"]


def detail(extension, *, include_readme=True):
    item = _lookup(extension)
    versions = sorted((v for v in item["versions"] if VERSION.fullmatch(v["version"])),
                      key=lambda v: _version_key(v["version"]), reverse=True)
    latest = next((v for v in versions if not _preview(v)), versions[0] if versions else {})
    return dict(**_summary(item), updated=item.get("lastUpdated"), categories=item.get("categories") or [],
                tags=[tag for tag in item.get("tags") or [] if not tag.startswith("__")],
                resources=_resources(latest), latestVersion=latest.get("version"),
                released=item.get("releaseDate"),
                listing="https://marketplace.visualstudio.com/items?" + urlencode({"itemName": extension}),
                readme=_readme(_asset(latest, README_ASSET)) if include_readme else "",
                readmeUrl=_asset(latest, README_ASSET),
                versions=[dict(version=v["version"], platform=v.get("targetPlatform") or "universal",
                               preview=_preview(v)) for v in versions])
