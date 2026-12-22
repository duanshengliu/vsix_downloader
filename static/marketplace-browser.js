// Standalone GitHub Pages adapter. Only the public Marketplace and GitHub APIs
// are queried. The local Python application keeps its own download pipeline.
// Vendored npm browser builds, with upstream licenses in ./vendor:
// marked@18.4.2/lib/marked.umd.js (renamed marked.min.js), MIT
// dompurify@3.5.1/dist/purify.min.js, Apache-2.0
(() => {
  'use strict';
  const gallery = 'https://marketplace.visualstudio.com/_apis/public/gallery';
  const services = 'Microsoft.VisualStudio.Services.';
  const idPattern = /^[\w-]+\.[\w-]+$/;
  const versionPattern = /^\d+\.\d+\.\d+$/;
  const cache = new Map();
  const platforms = new Set(['universal', 'linux-x64', 'linux-arm64', 'linux-armhf',
    'alpine-x64', 'alpine-arm64', 'darwin-x64', 'darwin-arm64', 'win32-x64', 'win32-arm64', 'win32-ia32', 'web']);

  function failure(code, message) {
    return Object.assign(new Error(message), {code});
  }
  function https(value, base) {
    if (!value) return null;
    try {
      const url = new URL(value, base);
      return url.protocol === 'https:' && !url.username && !url.password ? url.href : null;
    } catch { return null; }
  }
  function asset(entry, name) {
    return https(entry?.files?.find(file => file.assetType === services + name)?.source);
  }
  async function request(url, options = {}, timeout = 30000, read = response => response.json()) {
    const {signal} = options;
    signal?.throwIfAborted();
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);
    const cancel = () => controller.abort();
    signal?.addEventListener('abort', cancel, {once:true});
    try {
      const response = await fetch(url, {...options, credentials:'omit', referrerPolicy:'no-referrer', signal:controller.signal});
      if (!response.ok) throw failure('upstream_error', 'HTTP ' + response.status);
      return await read(response);
    } catch (error) {
      signal?.throwIfAborted();
      throw failure('upstream_error', error.message);
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener('abort', cancel);
    }
  }
  const sortModes = {popular:4, recent:10, featured:12};
  async function query(term, pageNumber, pageSize, flags, signal, options = {}) {
    const criteria = [{filterType:8, value:'Microsoft.VisualStudio.Code'}];
    const filter = {criteria, pageNumber, pageSize};
    const category = (options.category || '').trim();
    if (category) criteria.push({filterType:5, value:category});
    if (term) criteria.push({filterType:idPattern.test(term) ? 7 : 10, value:term});
    else filter.sortBy = sortModes[options.sort] || 4;
    const data = await request(gallery + '/extensionquery', {
      method:'POST', signal,
      headers:{Accept:'application/json;api-version=7.2-preview.1', 'Content-Type':'application/json'},
      body:JSON.stringify({filters:[filter], flags})
    });
    return data.results[0] || {};
  }
  function verifiedDomain(publisher) {
    if (!publisher?.isDomainVerified || !publisher.domain) return null;
    try {
      const raw = String(publisher.domain).trim();
      return new URL(raw.includes('://') ? raw : 'https://' + raw).hostname.toLowerCase().replace(/^www\./, '') || null;
    } catch { return null; }
  }
  function pricingOf(item) {
    const flags = new Set(String(item.flags || '').split(',').map(f => f.trim().toLowerCase()).filter(Boolean));
    if (flags.has('paid')) return 'PAID';
    if (flags.has('trial')) return 'TRIAL';
    return 'FREE';
  }
  function summary(item) {
    const publisherId = item.publisher.publisherName;
    const id = publisherId + '.' + item.extensionName;
    const stat = name => item.statistics?.find(s => s.statisticName === name)?.value ?? null;
    const publisherDomain = verifiedDomain(item.publisher);
    return {id, name:item.displayName || id, publisherId, publisher:item.publisher.displayName || publisherId,
      publisherDomain, isDomainVerified:Boolean(publisherDomain), pricing:pricingOf(item),
      description:item.shortDescription || '', installs:stat('install'), rating:stat('averagerating'),
      ratingCount:stat('ratingcount'), icon:asset(item.versions?.[0], 'Icons.Default')};
  }
  async function search(term = '', page = 1, size = 24, signal, options = {}) {
    term = term.trim();
    if (/^https?:\/\//i.test(term)) {
      const link = new URL(term);
      term = link.searchParams.get('itemName') || '';
      if (link.hostname !== 'marketplace.visualstudio.com' || !idPattern.test(term))
        throw failure('invalid_request', 'Invalid Marketplace URL');
    }
    if (!Number.isInteger(page) || page < 1 || page > 100000 || !Number.isInteger(size) || size < 1 || size > 100)
      throw failure('invalid_request', 'Invalid page');
    const result = await query(term, page, size, 1 | 2 | 128 | 256 | 512, signal, options);
    const items = (result.extensions || []).map(summary);
    const count = result.resultMetadata?.flatMap(m => m.metadataItems || []).find(m => m.name === 'TotalCount')?.count;
    const total = count == null ? null : Number(count);
    return {items, page, pageSize:size, total, hasMore:total == null ? items.length === size : page * size < total};
  }
  function resources(entry) {
    const properties = Object.fromEntries((entry?.properties || []).map(p => [p.key, p.value]));
    const link = name => https(properties[services + 'Links.' + name]);
    let support = link('Support'), issues = link('Issues'), repository = link('Source') || link('GitHub');
    if (/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/issues\/?$/i.test(support)) {
      issues ||= support;
      repository ||= support.replace(/\/issues\/?$/i, '');
      support = null;
    }
    const values = {support, issues, repository:repository?.replace(/\.git$/, ''),
      homepage:link('Homepage') || link('Learn'), license:asset(entry, 'Content.License'),
      changelog:asset(entry, 'Content.Changelog')};
    return Object.entries(values).filter(([,url]) => url).map(([key,url]) => ({key,url}));
  }
  function newest(a, b) {
    const parts = a.version.split('.'), other = b.version.split('.');
    return other[0]-parts[0] || other[1]-parts[1] || other[2]-parts[2];
  }
  async function lookup(id) {
    const result = await query(id, 1, 1, 1 | 2 | 4 | 16 | 256);
    const item = result.extensions?.[0];
    if (!item || summary(item).id.toLowerCase() !== id) throw failure('not_found', 'Extension not found');
    const entries = (item.versions || []).filter(v => versionPattern.test(v.version)).map(entry => ({
      entry, version:entry.version, platform:entry.targetPlatform || 'universal',
      preview:!!entry.properties?.some(p => p.key === 'Microsoft.VisualStudio.Code.PreRelease' && String(p.value).toLowerCase() === 'true')
    })).sort(newest);
    const latest = (entries.find(v => !v.preview) || entries[0])?.entry;
    return {...summary(item), updated:item.lastUpdated, released:item.releaseDate,
      categories:item.categories || [], tags:(item.tags || []).filter(t => !t.startsWith('__')),
      resources:resources(latest), latestVersion:latest?.version,
      listing:'https://marketplace.visualstudio.com/items?itemName=' + encodeURIComponent(id),
      readme:'', readmeUrl:asset(latest, 'Content.Details'),
      versions:entries.map(({entry, ...v}) => ({...v, cdnUrl:asset(entry, 'VSIXPackage')}))};
  }
  async function detail(id, signal) {
    signal?.throwIfAborted();
    if (!idPattern.test(id)) throw failure('invalid_request', 'Invalid extension ID');
    id = id.toLowerCase();
    // Navigation, overview and facts share the lookup. Aborting one consumer
    // must not cancel the other two.
    const now = Date.now();
    if (!cache.has(id) || cache.get(id).expires <= now) {
      cache.delete(id);
      if (cache.size >= 12) cache.delete(cache.keys().next().value);
      const promise = lookup(id);
      cache.set(id, {expires:now + 120000, promise});
      promise.catch(() => { if (cache.get(id)?.promise === promise) cache.delete(id); });
    }
    const result = await cache.get(id).promise;
    signal?.throwIfAborted();
    return result;
  }
  async function resolveDownload({id, version = '', platform = 'linux-x64', preview = false}, signal) {
    if (!platforms.has(platform) || (version && !versionPattern.test(version)))
      throw failure('invalid_request', 'Invalid platform or version');
    const item = await detail(id, signal);
    const matches = item.versions.filter(v => (v.platform === platform || v.platform === 'universal')
      && (version ? v.version === version : preview || !v.preview));
    if (!matches.length) throw failure('no_package', 'No matching package');
    const choice = matches.find(v => v.version === matches[0].version && v.platform === platform) || matches[0];
    const [publisher, name] = item.id.toLowerCase().split('.');
    // The CDN asset has no Content-Disposition. Gallery supplies the VSIX
    // filename for cross-origin navigation without buffering the file in a Blob.
    const url = gallery + '/publishers/' + publisher + '/vsextensions/' + name + '/' + choice.version + '/vspackage'
      + (choice.platform === 'universal' ? '' : '?targetPlatform=' + encodeURIComponent(choice.platform));
    return {url, cdnUrl:choice.cdnUrl, filename:item.id.toLowerCase() + '-' + choice.version + '-' + choice.platform + '.vsix',
      version:choice.version, platform:choice.platform, requestedPlatform:platform};
  }
  async function readMarkdown(response) {
    const reader = response.body.getReader(), decoder = new TextDecoder();
    let source = '', size = 0;
    try {
      while (true) {
        const {value, done} = await reader.read();
        if (done) break;
        size += value.byteLength;
        if (size > 1024 * 1024) throw failure('upstream_error', 'README exceeds 1 MiB');
        source += decoder.decode(value, {stream:true});
      }
    } finally { await reader.cancel().catch(() => {}); }
    return source + decoder.decode();
  }
  async function* overview(id, signal) {
    const {readmeUrl} = await detail(id, signal);
    if (!readmeUrl) return;
    const source = await request(readmeUrl, {signal}, 15000, readMarkdown);
    const html = window.marked.parse(source);
    const fragment = window.DOMPurify.sanitize(html, {
      RETURN_DOM_FRAGMENT:true,
      ALLOWED_TAGS:'p h1 h2 h3 h4 h5 h6 a img ul ol li pre code br hr em strong blockquote table thead tbody tr th td b i s del details summary kbd'.split(' '),
      ALLOWED_ATTR:['href','src','title','alt'], ALLOW_DATA_ATTR:false, ALLOW_ARIA_ATTR:false
    });
    for (const el of fragment.querySelectorAll('[href],[src]')) {
      for (const attr of ['href','src']) {
        if (!el.hasAttribute(attr)) continue;
        const value = el.getAttribute(attr);
        if (attr === 'href' && value.startsWith('#')) continue;
        const safe = https(value, readmeUrl);
        if (safe) el.setAttribute(attr, safe);
        else el.removeAttribute(attr);
      }
    }
    const anchors = new Set();
    for (const heading of fragment.querySelectorAll('h1,h2,h3,h4,h5,h6')) {
      const slug = heading.textContent.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}_\s-]/gu,'').trim().replace(/[-\s]+/g,'-');
      let key = slug, i = 1;
      while (!key || anchors.has(key)) key = slug + '_' + i++;
      anchors.add(key);
      heading.id = key;
    }
    const section = document.createElement('template');
    while (fragment.firstChild) {
      signal?.throwIfAborted();
      if (/^H[12]$/.test(fragment.firstChild.nodeName) && section.content.hasChildNodes()) {
        const value = section.innerHTML;
        section.content.replaceChildren();
        if (value.trim()) yield value;
      }
      section.content.append(fragment.firstChild);
    }
    if (section.innerHTML.trim()) yield section.innerHTML;
  }
  async function* facts(id, signal) {
    const item = await detail(id, signal);
    const {categories, tags, resources, latestVersion, released, updated, publisher, listing} = item;
    const worksWith = [...new Set(item.versions.filter(v => v.version === latestVersion).map(v => v.platform))].sort();
    const moreInfo = {version:latestVersion, released, updated, publisher, id:item.id, listing};
    const repository = resources.find(r => r.key === 'repository')?.url;
    const project = repository ? {repository} : {};
    for (const [section,data] of Object.entries({categories, tags, worksWith, resources, moreInfo, project})) {
      signal?.throwIfAborted();
      yield {section,data};
    }
    const slug = repository?.match(/^https:\/\/github\.com\/([\w.-]+\/[\w.-]+)\/?$/i)?.[1];
    if (!slug) return;
    const api = path => request('https://api.github.com/' + path, {signal}, 2500);
    const count = kind => api('search/issues?' + new URLSearchParams({q:'repo:' + slug + ' is:' + kind + ' is:open', per_page:1}))
      .then(data => data.incomplete_results ? null : data.total_count);
    const fields = {
      lastCommit:api('repos/' + slug + '/commits?per_page=1').then(data => data[0]?.commit?.committer?.date),
      pullRequests:count('pr'), issues:count('issue')
    };
    const extra = {};
    await Promise.allSettled(Object.entries(fields).map(async ([key,promise]) => {
      const value = await promise;
      if (value != null) extra[key] = value;
    }));
    signal?.throwIfAborted();
    if (Object.keys(extra).length) yield {section:'project', data:{repository, ...extra}};
  }

  window.VsixMarketplace = Object.freeze({search, detail, overview, facts, resolveDownload});
})();
