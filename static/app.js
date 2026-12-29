'use strict';
const $ = id => document.getElementById(id);
const STATIC_MODE=document.documentElement.dataset.runtime!=='local';
const asset=name=>new URL('./'+name,document.baseURI).href;
const messages = {
  zh: {
    headline:'Visual Studio Code 扩展',featured:'精选',mostPopular:'最受欢迎',recentlyAdded:'最新上架',seeMore:'查看更多',filterByCategory:'按分类 / 合集筛选',backHome:'← 返回首页',categoryTitle:c=>'分类：'+c,prevSlide:'上一页',nextSlide:'下一页',
    getDownloadCommand:'获取下载命令',downloadCommandTitle:'Linux 下载命令',downloadCommandHint:'在远程 Linux 终端运行，使用当前选择的版本和平台。',commandPreparing:'正在获取下载命令…',commandCopied:'✅ 下载命令已复制。',commandCopyFailed:'复制失败，请选中命令手动复制。',commandFailed:'❌ 无法获取下载命令：',
    staticBrowserHint:'浏览器直接从官方商店下载，进度和保存位置由浏览器管理。',cors_error:'浏览器无法访问 Marketplace，请检查网络，或使用本地 Python 模式。',
    downloadDestination:'下载到',browserDestination:'浏览器设备',serverDestination:'服务器',browserModeHint:'浏览器管理下载进度，文件通过服务流式传输，服务器不保存文件。',browserPreparing:'正在获取下载地址…', 
    universalPackage:platform=>'所选平台：'+platform+'。发布者为此版本提供通用包（Universal），文件名和安装命令使用实际包名。',
    worksWith:'兼容平台',resources:'资源',projectDetails:'项目详情',released:'发布日期',publisher:'发布者',identifier:'唯一标识',loadingFacts:'正在加载扩展信息…',support:'支持',issues:'问题反馈',repository:'代码仓库',homepage:'主页',license:'许可证',changelog:'更新日志',lastCommit:d=>'最近提交：'+d,pullRequests:n=>n+' 个拉取请求',openIssues:n=>n+' 个未解决问题',
    ratingLabel:(rating,count)=>rating+' / 5，'+count+' 个评分',categories:'分类',tags:'标签',moreInfo:'更多信息',lastUpdated:'更新时间',marketplace:'Marketplace ↗',eyebrow:'VISUAL STUDIO CODE 扩展',
    searchPlaceholder:'搜索 Visual Studio Code 扩展、发布者.扩展名或链接',search:'搜索扩展',try:'试试',
    explore:'探索扩展',source:'来源 Microsoft Marketplace',loadMore:'加载更多',back:'← 返回搜索结果',
    loadingReadme:'正在加载扩展介绍…',loadingDetail:'正在加载扩展信息…',overview:'扩展介绍',viewMarketplace:'在 Marketplace 查看 ↗',
    task:'下载任务',downloadTitle:'下载 VSIX',downloadIntro:'选择版本和平台，保存到本地。',platform:'目标平台',version:'版本',
    latest:'最新稳定版',latestPreview:'最新版本（含预发布版）',preview:'包含预发布版本',output:'保存路径',
    outputPlaceholder:'downloads/',outputHint:'保存到运行服务的机器，可填目录或 .vsix 文件路径。',
    redownload:'重新下载并替换已有文件',download:'下载 VSIX',cancel:'停止下载',saveFile:'保存到浏览器设备',
    install:'VS Code 安装命令',copy:'复制',copied:'已复制',cache:'缓存管理',
    cacheHint:'清理所选目录的断点缓存，正在下载的包会跳过。',cleanCache:'清理下载缓存',
    footerRights:'扩展介绍、图标及安装包归各权利人所有。',footerTerms:'下载与使用请遵守相应许可证及商店条款。',footerVerify:'安装前请核验发布者和兼容性。',searching:'正在搜索 Marketplace…',
    resultCount:(shown,total)=>'已显示 '+shown+' / '+total+' 个扩展',noResults:'没有找到扩展，试试其他关键词或完整扩展 ID。',
    installs:n=>n+' 次安装',updated:d=>'更新于 '+d,readmeMissing:'该扩展暂未提供介绍。请前往 Marketplace 查看。',
    upstream_error:'Marketplace 请求失败，请检查网络或代理后重试。',not_found:'未找到资源。',invalid_request:'请求参数无效，请检查扩展 ID、版本和平台。',local_only:'仅允许从本地页面访问服务。',no_package:'该版本没有对应平台的安装包。',download_failed:'下载失败，请检查网络和保存路径后重试。',networkError:'请求失败，请检查网络后重试。',query:'正在查询版本…',connect:'正在等待下载服务器响应…',verify:'正在校验 VSIX…',queued:'排队中…',running:'正在下载…',done:'✅ 下载完成，VSIX 已校验。',
    cancelled:'下载已停止，下次可从断点继续。',error:'❌ 下载失败',stopping:'正在停止…',cacheDone:(r,l,s)=>'已清理 '+r+' 个断点文件、'+l+' 个锁文件，跳过 '+s+' 个使用中的包。',
    loading:'加载中…',previewLabel:'预发布',unknown:'等待文件大小',queryTitle:q=>'“'+q+'” 的搜索结果',
    retryPoll:'暂时无法获取进度，正在重连…',cannotCopy:'请选中命令并复制。'
  },
  en: {
    headline:'Extensions for Visual Studio Code',featured:'Featured',mostPopular:'Most Popular',recentlyAdded:'Recently Added',seeMore:'See more',filterByCategory:'Filter by category / collection',backHome:'← Back to home',categoryTitle:c=>c,prevSlide:'Previous',nextSlide:'Next',
    getDownloadCommand:'Get download command',downloadCommandTitle:'Linux download command',downloadCommandHint:'Run in a remote Linux terminal using the selected version and platform.',commandPreparing:'Preparing download command…',commandCopied:'✅ Download command copied.',commandCopyFailed:'Copy failed. Select and copy the command manually.',commandFailed:'❌ Could not get download command: ',
    staticBrowserHint:'Your browser downloads directly from the official Marketplace and manages the progress and save location.',cors_error:'Your browser could not reach the Marketplace. Check your connection or use the local Python mode.',
    downloadDestination:'Download to',browserDestination:'Browser device',serverDestination:'Server',browserModeHint:'Your browser manages download progress. The service streams the file without saving it on the server.',browserPreparing:'Preparing download…', 
    universalPackage:platform=>'Selected platform: '+platform+'. This version is provided as a universal package. The filename and install command use the actual package name.',
    worksWith:'Works with',resources:'Resources',projectDetails:'Project details',released:'Released on',publisher:'Publisher',identifier:'Unique identifier',loadingFacts:'Loading extension information…',support:'Support',issues:'Issues',repository:'Repository',homepage:'Homepage',license:'License',changelog:'Changelog',lastCommit:d=>'Last commit: '+d,pullRequests:n=>n+' pull requests',openIssues:n=>n+' open issues',
    ratingLabel:(rating,count)=>rating+' out of 5, '+count+' ratings',categories:'Categories',tags:'Tags',moreInfo:'More information',lastUpdated:'Last updated',marketplace:'Marketplace ↗',eyebrow:'VISUAL STUDIO CODE EXTENSIONS',
    searchPlaceholder:'Search Visual Studio Code extensions',search:'Search',try:'Try',
    explore:'Explore extensions',source:'From Microsoft Marketplace',loadMore:'Load more',back:'← Back to results',
    loadingReadme:'Loading the overview…',loadingDetail:'Loading extension details…',overview:'Overview',viewMarketplace:'View on Marketplace ↗',
    task:'Download task',downloadTitle:'Download VSIX',downloadIntro:'Choose a version and platform. Save it locally.',platform:'Target platform',version:'Version',
    latest:'Latest stable version',latestPreview:'Latest version (including pre-release)',preview:'Include pre-releases',output:'Save to',
    outputPlaceholder:'downloads/',outputHint:'Saved on the machine running this service. Enter a folder or .vsix file path.',
    redownload:'Download again and replace the existing file',download:'Download VSIX',cancel:'Stop download',saveFile:'Save to browser device',
    install:'Install in VS Code',copy:'Copy',copied:'Copied',cache:'Cache management',
    cacheHint:'Remove partial downloads from this location. Active packages are skipped.',cleanCache:'Clear download cache',
    footerRights:'Extension descriptions, icons, and packages belong to their respective rights holders.',footerTerms:'Downloads and use are subject to the applicable licenses and marketplace terms.',footerVerify:'Verify the publisher and compatibility before installing.',searching:'Searching the Marketplace…',
    resultCount:(shown,total)=>'Showing '+shown+' of '+total+' extensions',noResults:'No extensions found. Try another keyword or an exact extension ID.',
    installs:n=>n+' installs',updated:d=>'Updated '+d,readmeMissing:'No overview is available. Visit the Marketplace for more information.',
    upstream_error:'Marketplace request failed. Check your connection or proxy and try again.',not_found:'Resource not found.',invalid_request:'Invalid request. Check the extension ID, version and platform.',local_only:'Access this service from its local page.',no_package:'No compatible package exists for this version and platform.',download_failed:'Download failed. Check your connection and output path, then retry.',networkError:'Request failed. Check your connection and try again.',query:'Looking up the version…',connect:'Waiting for download server response…',verify:'Verifying VSIX…',queued:'Queued…',running:'Downloading…',done:'✅ Download complete. VSIX verified.',
    cancelled:'Download stopped. Partial data is kept for resuming.',error:'❌ Download failed',stopping:'Stopping…',cacheDone:(r,l,s)=>'Cleared '+r+' partial files and '+l+' lock files. Skipped '+s+' packages in use.',
    loading:'Loading…',previewLabel:'Pre-release',unknown:'Waiting for file size',queryTitle:q=>'Results for “'+q+'”',
    retryPoll:'Unable to get progress. Reconnecting…',cannotCopy:'Select and copy the command.'
  }
};
// TODO: Use the browser's first preferred language as the default while preserving manual language switching.
let language;
try { language = localStorage.getItem('vsix-language'); } catch {}
if (!['zh','en'].includes(language)) language = navigator.language.startsWith('zh') ? 'zh' : 'en';
const MARKETPLACE_CATEGORIES=['AI','Azure','Chat','Data Science','Databases','Debuggers','Education','Extension Packs','Formatters','Keymaps','Language Model Tools','Language Packs','Linters','Machine Learning','Notebooks','Programming Languages','SCM Providers','Snippets','Testing','Themes','Visualization','Other'];
const SHELF_CACHE_KEY='vsix-home-shelves-v1', SHELF_CACHE_MAX_AGE=86400000;
const SHELF_CONFIG={featured:{initial:6,full:12},popular:{initial:6,full:24},recent:{initial:6,full:24}};
let items=[], total=0, page=0, query='', activeSort='popular', activeCategory='', browseMode='home', shelvesInitialized=false;
const shelves={
  featured:{items:[],offset:0,hasMore:false,loaded:false,fullLoaded:false,loading:false,prefetchPromise:null},
  popular:{items:[],offset:0,hasMore:false,loaded:false,fullLoaded:false,loading:false,prefetchPromise:null},
  recent:{items:[],offset:0,hasMore:false,loaded:false,fullLoaded:false,loading:false,prefetchPromise:null},
};
let detail=null, searchSerial=0, detailSerial=0, job=null, timer=null, previousSample=null;
let browserResolving=false, browserError=null;
let commandResult=null, commandBusy=false, commandSerial=0, commandMessage='', commandError='';
let pendingSearch=false, cachedCleanup=null, overviewController=null, factsController=null, factsData={};
const t = (key,...args) => typeof messages[language][key] === 'function' ? messages[language][key](...args) : messages[language][key] || key;
const number = value => new Intl.NumberFormat(language === 'zh' ? 'zh-CN' : 'en-US').format(value);
const setText = (id,key,...args) => $(id).textContent=t(key,...args);
function size(value) {
  let amount=Number(value)||0;
  for (const unit of ['B','kB','MB','GB','TB']) {
    if (amount<1000 || unit==='TB') return amount.toFixed(1)+' '+unit;
    amount/=1000;
  }
}
function diagnosticError(data,path,requestId){
  const summary=t(data.code||'networkError');
  const reason=data.error||data.message||'';
  const id=data.requestId||data.errorId||requestId||'';
  const message=[summary,reason!==summary?reason:'',id?'Request ID: '+id:'',path].filter(Boolean).join('\n');
  const error=new Error(message);
  error.code=data.code;error.requestId=id;
  window.VsixDiagnostics?.report({kind:'request',message,path,requestId:id},{send:!id});
  return error;
}
async function request(path, body) {
  if(STATIC_MODE){
    const parsed=new URL(path,location.origin),params=parsed.searchParams;
    try{
      if(parsed.pathname==='/api/search')return await window.VsixMarketplace.search(params.get('q')||'',Number(params.get('page')||1),Number(params.get('pageSize')||24),undefined,{sort:params.get('sort')||'',category:params.get('category')||''});
      if(parsed.pathname==='/api/detail')return await window.VsixMarketplace.detail(params.get('id'));
      if(['/api/browser-download','/api/download-link'].includes(parsed.pathname))return await window.VsixMarketplace.resolveDownload(body);
      throw new Error('This operation requires the local Python service.');
    }catch(error){throw diagnosticError({code:error.code||'upstream_error',error:error.message},parsed.pathname);}
  }

  let response;
  const route=new URL(path,location.origin).pathname;
  try{
    response=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  }catch(error){
    throw diagnosticError({code:'networkError',error:error.message},route);
  }
  let data;
  try{data=await response.json();}
  catch(error){throw diagnosticError({code:'networkError',error:'Invalid JSON response: '+error.message},route,response.headers.get('X-Request-ID'));}
  if(!response.ok)throw diagnosticError({...data,code:data.code||(response.status===502?'upstream_error':response.status===404?'not_found':'invalid_request')},route,response.headers.get('X-Request-ID'));
  return data;
}

function imageFallback(image) {
  image.onerror=()=>{
    const placeholder=asset('extension-placeholder.png');
    if(image.getAttribute('src')!==placeholder)image.src=placeholder;
  };
}
function applyLanguage() {
  document.documentElement.lang=language==='zh'?'zh-CN':'en';
  for(const element of document.querySelectorAll('[data-i18n]')) element.textContent=t(element.dataset.i18n);
  for(const element of document.querySelectorAll('[data-placeholder]')) element.placeholder=t(element.dataset.placeholder);
  $('query').setAttribute('aria-label',t('search'));
  $('language').textContent=language==='zh'?'English':'中文';
  $('platform').querySelector('[value=universal]').textContent=language==='zh'?'所有平台（通用包）':'All platforms (universal)';
  renderCategories();
  renderShelves();
  renderCards();
  renderSearchState();
  if(detail){ renderStats(); renderVersions(); if(!detail.readme&&!detail.readmeLoading)$('readme').textContent=t('readmeMissing'); }
  if(cachedCleanup)$('cache-message').textContent=t('cacheDone',cachedCleanup.removed,cachedCleanup.locks_removed,cachedCleanup.skipped);
  renderFacts();
  renderBrowser();
  renderDownloadCommand();
  if(STATIC_MODE)$('browser-mode-hint').textContent=t('staticBrowserHint');
  if(job) renderJob(job);

}
$('language').addEventListener('click',()=>{
  language=language==='zh'?'en':'zh';
  try{localStorage.setItem('vsix-language',language);}catch{}
  applyLanguage();
});
function compactNumber(value){
  const n=Number(value)||0;
  if(n>=1e9)return (n/1e9).toFixed(1).replace(/\.0$/,'')+'B';
  if(n>=1e6)return (n>=1e7?String(Math.round(n/1e6)):(n/1e6).toFixed(1).replace(/\.0$/,''))+'M';
  if(n>=1e3)return (n>=1e5?String(Math.round(n/1e3)):(n/1e3).toFixed(1).replace(/\.0$/,''))+'K';
  return String(Math.round(n));
}
function svgEl(viewBox,w,h,markup){
  const ns='http://www.w3.org/2000/svg';
  const svg=document.createElementNS(ns,'svg');
  svg.setAttribute('viewBox',viewBox);svg.setAttribute('width',String(w));svg.setAttribute('height',String(h));
  svg.setAttribute('aria-hidden','true');svg.setAttribute('focusable','false');
  svg.innerHTML=markup;
  return svg;
}
function createRating(ratingValue,ratingCount,showCount=true){
  const rating=Math.min(5,Math.max(0,Number(ratingValue)||0));
  const group=document.createElement('span');group.className='rating-group';
  group.setAttribute('role','img');
  const count=ratingCount!=null?number(ratingCount):'—';
  group.setAttribute('aria-label',t('ratingLabel',rating.toFixed(1),count));
  group.title=group.getAttribute('aria-label');
  const stars=document.createElement('span');stars.className='rating-stars';stars.setAttribute('aria-hidden','true');
  const empty=document.createElement('span');empty.textContent='★★★★★';empty.className='stars-empty';
  const filled=document.createElement('span');filled.textContent='★★★★★';filled.className='stars-filled';filled.style.width=(rating/5*100)+'%';
  stars.append(empty,filled);
  group.append(stars);
  if(showCount){
    const votes=document.createElement('span');votes.textContent=ratingCount!=null?' ('+count+')':' '+rating.toFixed(1);
    group.append(votes);
  }
  return group;
}
function createCard(item){
  const card=document.createElement('button');card.className='card';card.type='button';
  card.title=[item.id,item.description].filter(Boolean).join(' — ');
  const iconWrap=document.createElement('div');iconWrap.className='card-icon-wrap';
  const image=document.createElement('img');image.src=item.icon||asset('extension-placeholder.png');image.alt='';image.loading='lazy';imageFallback(image);
  iconWrap.append(image);
  const name=document.createElement('h3');name.textContent=item.name;
  const meta=document.createElement('div');meta.className='card-meta';
  const pubCol=document.createElement('div');pubCol.className='card-publisher-col';
  const publisher=document.createElement('div');publisher.className='card-publisher';publisher.textContent=item.publisher;
  pubCol.append(publisher);
  if(item.publisherDomain){
    const verified=document.createElement('div');verified.className='card-verified';
    const domain=document.createElement('span');domain.className='card-domain';domain.textContent=item.publisherDomain;
    const badge=svgEl('0 0 16 16',13,13,'<path fill="#1f78c1" d="M8 .75 9.88 2.1l2.31-.28.88 2.16 2.16.88-.28 2.31L15.25 8l-1.35 1.88.28 2.31-2.16.88-.88 2.16-2.31-.28L8 15.25l-1.88-1.35-2.31.28-.88-2.16-2.16-.88.28-2.31L.75 8 2.1 6.12l-.28-2.31 2.16-.88.88-2.16 2.31.28L8 .75Z"/><path fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" d="m5.2 8.1 1.9 1.9 3.8-4"/>');
    badge.classList.add('verified-badge');
    verified.append(domain,badge);
    pubCol.append(verified);
  }
  meta.append(pubCol);
  if(item.installs!=null){
    const installs=document.createElement('span');installs.className='card-installs';
    installs.title=t('installs',number(item.installs));
    const dlIcon=svgEl('0 0 16 16',13,13,'<path fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round" d="M8 2.2v7.3M5.3 7 8 9.7 10.7 7M2.5 11.2v2.1h11v-2.1"/>');
    const countText=document.createElement('span');countText.textContent=compactNumber(item.installs);
    installs.append(dlIcon,countText);
    meta.append(installs);
  }
  const footer=document.createElement('div');footer.className='card-stats';
  if(item.rating!=null){
    footer.append(createRating(item.rating,item.ratingCount,false));
  }else{
    const spacer=document.createElement('span');footer.append(spacer);
  }
  const price=document.createElement('span');price.className='card-price';price.textContent=item.pricing||'FREE';
  footer.append(price);
  card.append(iconWrap,name,meta,footer);
  card.addEventListener('click',()=>{location.hash='/extension/'+encodeURIComponent(item.id);});
  return card;
}
function shelfPageSize(){
  if(window.innerWidth<=650)return 2;
  if(window.innerWidth<=820)return 3;
  if(window.innerWidth<=1120)return 4;
  return 6;
}
function createSkeletonCard(){
  const card=document.createElement('div');card.className='card card-skeleton';card.setAttribute('aria-hidden','true');
  card.innerHTML='<div class="skel skel-icon"></div><div class="skel skel-title"></div><div class="skel-meta"><div class="skel skel-pub"></div><div class="skel skel-dl"></div></div><div class="skel-footer"><div class="skel skel-stars"></div><div class="skel skel-price"></div></div>';
  return card;
}
function renderShelfSkeleton(key){
  const container=$('shelf-'+key);
  if(!container)return;
  const count=shelfPageSize();
  container.style.transform='translate3d(0, 0, 0)';
  container.replaceChildren(...Array.from({length:count},createSkeletonCard));
  const section=container.closest('.shelf');
  section.querySelector('.carousel-arrow.prev').hidden=true;
  section.querySelector('.carousel-arrow.next').hidden=true;
}
function shelfSignature(list){
  return list.map(item=>[item.id,item.name??'',item.publisher??'',item.publisherDomain??'',item.pricing??'',item.installs??'',item.rating??'',item.ratingCount??''].join(':')).join('|');
}
function readShelfCache(){
  try{
    const raw=localStorage.getItem(SHELF_CACHE_KEY);
    if(!raw)return null;
    const parsed=JSON.parse(raw);
    if(!parsed||typeof parsed!=='object'||!parsed.shelves)return null;
    if(Date.now()-(Number(parsed.ts)||0)>SHELF_CACHE_MAX_AGE)return null;
    return parsed.shelves;
  }catch{return null;}
}
function saveShelfCache(){
  try{
    const payload={ts:Date.now(),shelves:{}};
    for(const key of ['featured','popular','recent']){
      if(shelves[key].items.length)payload.shelves[key]=shelves[key].items;
    }
    if(Object.keys(payload.shelves).length)localStorage.setItem(SHELF_CACHE_KEY,JSON.stringify(payload));
  }catch{}
}
function updateShelfPosition(key){
  const perPage=shelfPageSize();
  const shelf=shelves[key];
  const container=$('shelf-'+key);
  if(!container)return;
  const section=container.closest('.shelf');
  const prev=section.querySelector('.carousel-arrow.prev');
  const next=section.querySelector('.carousel-arrow.next');
  prev.setAttribute('aria-label',t('prevSlide'));
  next.setAttribute('aria-label',t('nextSlide'));
  const maxOffset=Math.max(0,shelf.items.length-perPage);
  if(shelf.offset>maxOffset)shelf.offset=maxOffset;
  container.style.transform=shelf.offset?`translate3d(calc(-${shelf.offset} * ((100% + var(--shelf-gap)) / var(--shelf-cols))), 0, 0)`:'translate3d(0, 0, 0)';
  const canGrow=!shelf.fullLoaded&&shelf.hasMore;
  const showArrows=shelf.items.length>perPage||canGrow;
  prev.hidden=!showArrows;next.hidden=!showArrows;
  prev.disabled=shelf.offset<=0;
  next.disabled=shelf.offset>=maxOffset&&!canGrow;
}
function renderShelf(key){
  const shelf=shelves[key];
  const container=$('shelf-'+key);
  if(!container)return;
  if(!shelf.items.length&&shelf.loading){renderShelfSkeleton(key);return;}
  container.replaceChildren(...shelf.items.map(createCard));
  updateShelfPosition(key);
}
function renderShelves(){
  for(const key of ['featured','popular','recent'])renderShelf(key);
}
function renderCategories(){
  const grid=$('category-grid');
  if(!grid)return;
  grid.replaceChildren(...MARKETPLACE_CATEGORIES.map(cat=>{
    const btn=document.createElement('button');
    btn.type='button';btn.className='category-tile';btn.textContent=cat;
    btn.addEventListener('click',()=>openListView({category:cat,sort:'popular'}));
    return btn;
  }));
}
function syncBrowseMode(){
  const isHome=browseMode==='home';
  $('home-shelves').hidden=!isHome;
  $('list-view').hidden=isHome;
}
function prefetchShelfFull(key){
  const shelf=shelves[key];
  const {full}=SHELF_CONFIG[key];
  if(shelf.fullLoaded||!shelf.hasMore)return Promise.resolve();
  if(shelf.prefetchPromise)return shelf.prefetchPromise;
  shelf.prefetchPromise=request('/api/search?'+new URLSearchParams({q:'',page:1,pageSize:full,sort:key}))
    .then(result=>{
      const nextItems=result.items||[];
      shelf.fullLoaded=true;
      shelf.hasMore=Boolean(result.hasMore);
      if(nextItems.length&&shelfSignature(nextItems)!==shelfSignature(shelf.items)){
        shelf.items=nextItems;
        renderShelf(key);
      }else{
        updateShelfPosition(key);
      }
      saveShelfCache();
    })
    .catch(()=>{})
    .finally(()=>{shelf.prefetchPromise=null;});
  return shelf.prefetchPromise;
}
async function loadShelf(key,hasCache){
  const shelf=shelves[key];
  const {initial,full}=SHELF_CONFIG[key];
  shelf.loading=true;
  if(!hasCache)renderShelfSkeleton(key);
  const size=hasCache?full:initial;
  try{
    const result=await request('/api/search?'+new URLSearchParams({q:'',page:1,pageSize:size,sort:key}));
    const nextItems=result.items||[];
    shelf.loaded=true;
    shelf.loading=false;
    shelf.hasMore=Boolean(result.hasMore);
    if(size>=full||!shelf.hasMore)shelf.fullLoaded=true;
    if(!hasCache||shelfSignature(nextItems)!==shelfSignature(shelf.items)){
      shelf.items=nextItems;
      renderShelf(key);
    }else{
      updateShelfPosition(key);
    }
    saveShelfCache();
    if(!shelf.fullLoaded&&shelf.hasMore)prefetchShelfFull(key);
  }catch(error){
    shelf.loading=false;
    if(!shelf.items.length){
      renderShelf(key);
      if(!$('search-error').textContent){
        $('search-error').textContent=error.message;$('search-error').hidden=false;
      }
    }
  }
}
function loadHomeShelves(){
  if(shelvesInitialized)return;
  shelvesInitialized=true;$('search-error').hidden=true;$('search-error').textContent='';
  const cached=readShelfCache();
  for(const key of ['featured','popular','recent']){
    const cachedItems=Array.isArray(cached?.[key])&&cached[key].length?cached[key]:null;
    if(cachedItems){
      shelves[key].items=cachedItems;
      shelves[key].loaded=true;
      shelves[key].hasMore=cachedItems.length>=SHELF_CONFIG[key].initial;
      renderShelf(key);
    }
    loadShelf(key,Boolean(cachedItems));
  }
}
function showHome(){
  browseMode='home';query='';activeCategory='';activeSort='popular';$('query').value='';
  $('search-error').hidden=true;
  syncBrowseMode();
  if(shelvesInitialized)renderShelves();else loadHomeShelves();
}
function openListView({q='',sort='popular',category=''}={}){
  browseMode='list';
  query=q.trim();activeSort=sort||'popular';activeCategory=category||'';
  $('query').value=query;
  syncBrowseMode();
  search(false);
}
function renderSearchState(){
  let heading=t('explore');
  if(query)heading=t('queryTitle',query);
  else if(activeCategory)heading=t('categoryTitle',activeCategory);
  else if(activeSort==='popular')heading=t('mostPopular');
  else if(activeSort==='recent')heading=t('recentlyAdded');
  else if(activeSort==='featured')heading=t('featured');
  $('results-title').textContent=heading;
  $('result-status').textContent=pendingSearch?t('searching'):page?(items.length?t('resultCount',number(items.length),number(total)):t('noResults')):'';
  $('more').textContent=t(pendingSearch?'loading':'loadMore');
}
function renderCards(){
  $('results').replaceChildren(...items.map(createCard));
}
async function search(more=false){
  const serial=++searchSerial;
  if(!more){items=[];page=0;total=0;$('more').hidden=true;renderCards();}
  pendingSearch=true;renderSearchState();$('search-error').hidden=true;$('more').disabled=true;
  try{
    const qs=new URLSearchParams({q:query,page:page+1,pageSize:24});
    if(activeSort)qs.set('sort',activeSort);
    if(activeCategory)qs.set('category',activeCategory);
    const result=await request('/api/search?'+qs);
    if(serial!==searchSerial)return;
    const seen=new Set(items.map(x=>x.id.toLowerCase()));
    items.push(...result.items.filter(x=>!seen.has(x.id.toLowerCase())));
    total=result.total;page=result.page;
    $('more').hidden=!result.hasMore;
    renderCards();
  }catch(error){
    if(serial!==searchSerial)return;
    $('search-error').textContent=error.message;$('search-error').hidden=false;
  }finally{
    if(serial===searchSerial){pendingSearch=false;$('more').disabled=false;renderSearchState();}
  }
}
$('search-form').addEventListener('submit',e=>{
  e.preventDefault();
  const term=$('query').value.trim();
  if(!term){showHome();return;}
  openListView({q:term,sort:'popular',category:''});
});
$('more').addEventListener('click',()=>search(true));
$('back-home').addEventListener('click',()=>showHome());
for(const button of document.querySelectorAll('[data-query]'))button.addEventListener('click',()=>openListView({q:button.dataset.query}));
for(const button of document.querySelectorAll('[data-see-more]'))button.addEventListener('click',()=>openListView({sort:button.dataset.seeMore}));
for(const button of document.querySelectorAll('.carousel-arrow'))button.addEventListener('click',async()=>{
  const key=button.closest('.shelf').dataset.shelf;
  const shelf=shelves[key];
  const dir=Number(button.dataset.dir);
  const step=shelfPageSize();
  if(dir>0&&!shelf.fullLoaded&&shelf.hasMore&&shelf.offset+step>=shelf.items.length){
    await prefetchShelfFull(key);
  }
  const maxOffset=Math.max(0,shelf.items.length-step);
  shelf.offset=Math.min(maxOffset,Math.max(0,shelf.offset+dir*step));
  updateShelfPosition(key);
});
window.addEventListener('resize',()=>{if(browseMode==='home'&&shelvesInitialized)for(const key of ['featured','popular','recent'])updateShelfPosition(key);});
document.querySelector('.brand')?.addEventListener('click',()=>{if(!location.hash||location.hash==='#/'||location.hash==='#')showHome();});
$('back').addEventListener('click',()=>{location.hash='/';});
function renderStats(){
  const stats=[];
  if(detail.installs!=null){
    const installs=document.createElement('span');
    installs.className='install-count';
    installs.textContent='↓ '+t('installs',number(detail.installs));
    stats.push(installs);
  }
  if(detail.rating!=null)stats.push(createRating(detail.rating,detail.ratingCount,true));
  $('detail-stats').replaceChildren(...stats);
}
function renderVersions(){
  const selected=$('version').value;
  const unique=new Map();
  for(const version of detail.versions||[]){
    if(!['universal',$('platform').value].includes(version.platform||'universal'))continue;
    if(version.preview&&!$('preview').checked)continue;
    if(!unique.has(version.version))unique.set(version.version,version);
  }
  const latest=document.createElement('option');latest.value='';latest.textContent=t($('preview').checked?'latestPreview':'latest');
  $('version').replaceChildren(latest);
  for(const version of unique.values()){
    const option=document.createElement('option');option.value=version.version;
    option.textContent=version.version+(version.preview?' · '+t('previewLabel'):'');$('version').append(option);
  }
  if(unique.has(selected))$('version').value=selected;
}
$('platform').addEventListener('change',()=>{resetDownloadCommand();if(detail)renderVersions();});
$('preview').addEventListener('change',()=>{resetDownloadCommand();if(detail)renderVersions();});
$('version').addEventListener('change',resetDownloadCommand);
function decorateOverview(root){
  for(const link of root.querySelectorAll('a')){
    if((link.getAttribute('href')||'').startsWith('#')){
      link.addEventListener('click',event=>{
        event.preventDefault();
        const target=document.getElementById(decodeURIComponent(link.getAttribute('href').slice(1)));
        if(target&&$('readme').contains(target))target.scrollIntoView({behavior:'smooth'});
      });
    }else{link.target='_blank';link.rel='noopener noreferrer';}
  }
  for(const image of root.querySelectorAll('img')){
    image.loading='lazy';
    const wrapper=document.createElement('span');wrapper.className='readme-media is-loading';
    const loader=document.createElement('span');loader.className='media-loader';
    loader.setAttribute('aria-hidden','true');
    const spinner=document.createElement('span');spinner.className='spinner';loader.append(spinner);
    image.replaceWith(wrapper);wrapper.append(image,loader);
    function finished(){wrapper.classList.remove('is-loading');loader.remove();}
    image.addEventListener('load',finished,{once:true});
    image.addEventListener('error',()=>{image.alt=image.alt||'Image unavailable';finished();},{once:true});
    if(image.complete)finished();
  }
}
async function* streamEvents(path,signal){
  const parsed=new URL(path,location.origin);
  if(STATIC_MODE){
    const id=parsed.searchParams.get('id');
    if(parsed.pathname==='/api/readme'){
      for await(const html of window.VsixMarketplace.overview(id,signal))yield {html};
    }else{
      for await(const event of window.VsixMarketplace.facts(id,signal))yield event;
    }
    yield {done:true};
    return;
  }
  const response=await fetch(path,{signal});
  if(!response.ok||!response.body){
    let error={code:'upstream_error',error:'Stream unavailable (HTTP '+response.status+')'};
    try{error=await response.json();}catch{}
    throw diagnosticError(error,parsed.pathname,response.headers.get('X-Request-ID'));
  }
  const reader=response.body.getReader(),decoder=new TextDecoder();
  let buffer='',finished=false;
  try{
    while(true){
      const {value,done}=await reader.read();
      buffer+=decoder.decode(value||new Uint8Array(),{stream:!done});
      const lines=buffer.split('\n');buffer=lines.pop();
      if(done&&buffer.trim()){lines.push(buffer);buffer='';}
      for(const line of lines){
        if(!line.trim())continue;
        const event=JSON.parse(line);
        if(event.error)throw diagnosticError(event,parsed.pathname);
        if(event.done)finished=true;
        yield event;
      }
      if(done)break;
    }
    if(!finished)throw diagnosticError({code:'networkError',error:'Stream ended before completion.'},parsed.pathname);
  }finally{await reader.cancel().catch(()=>{});}
}
async function streamOverview(result,serial){
  overviewController=new AbortController();
  const controller=overviewController;
  try{
    for await(const event of streamEvents('/api/readme?'+new URLSearchParams({id:result.id,stream:'1'}),controller.signal)){
      if(serial!==detailSerial)return;
      if(event.html){
        const template=document.createElement('template');template.innerHTML=event.html;
        decorateOverview(template.content);
        const section=document.createElement('section');section.className='readme-section';section.append(template.content);
        $('readme').append(section);result.readme+=event.html;
        await new Promise(resolve=>requestAnimationFrame(resolve));
      }
    }
  }catch(error){
    if(serial!==detailSerial||error.name==='AbortError')return;
    window.VsixDiagnostics?.report({kind:'overview',message:error.message,path:'/api/readme',requestId:error.requestId},{send:!error.requestId});
    const notice=document.createElement('p');notice.className='notice error';notice.textContent=error.message;$('readme').append(notice);
  }finally{
    if(serial===detailSerial){
      result.readmeLoading=false;
      $('readme-loading').hidden=true;
      $('readme').removeAttribute('aria-busy');
      if(!result.readme&&!$('readme').textContent)$('readme').textContent=t('readmeMissing');
    }
  }
}
function renderDetailFields(result){
  $('detail-name').textContent=result.name||result.id;
  $('detail-publisher').textContent=result.publisher||'';
  $('detail-id').textContent=result.id;
  $('detail-publisher').href='https://marketplace.visualstudio.com/publishers/'+encodeURIComponent(result.publisherId||result.id.split('.')[0]);
  $('detail-description').textContent=result.description||'';
  $('detail-icon').src=result.icon||asset('extension-placeholder.png');
  $('listing').href=result.listing||'https://marketplace.visualstudio.com/items?itemName='+encodeURIComponent(result.id);
  renderStats();renderVersions();
}
function factLink(url,label){
  const link=document.createElement('a');
  try{if(new URL(url).protocol!=='https:')return document.createTextNode(label);}catch{return document.createTextNode(label);}
  link.href=url;link.textContent=label;link.target='_blank';link.rel='noopener noreferrer';
  return link;
}
function factDate(value){
  const date=new Date(value);
  return value&&!Number.isNaN(date.valueOf())?date.toLocaleString(language==='zh'?'zh-CN':'en-US'):'—';
}
function renderFacts(){
  for(const [key,section] of [['categories','category-section'],['tags','tags-section']]){
    const values=factsData[key]||[];
    $(section).hidden=!values.length;
    $('detail-'+key).replaceChildren(...values.map(value=>{
      const tag=document.createElement('span');tag.textContent=value;return tag;
    }));
  }
  const platforms=factsData.worksWith||[];
  $('works-section').hidden=!platforms.length;
  const labels={'universal':language==='zh'?'通用包':'Universal','win32-x64':'Windows x64','win32-arm64':'Windows ARM','darwin-x64':'Mac (Intel)','darwin-arm64':'Mac Silicon','linux-x64':'Linux x64','linux-arm64':'Linux ARM64','alpine-x64':'Alpine x64','alpine-arm64':'Alpine ARM64','web':'Web'};
  $('detail-works').textContent=platforms.map(value=>labels[value]||value).join(', ');
  const resources=factsData.resources||[];
  $('resources-section').hidden=!resources.length;
  $('detail-resources').replaceChildren(...resources.map(item=>{
    const row=document.createElement('li');row.append(factLink(item.url,t(item.key)));return row;
  }));
  const project=factsData.project||{};
  $('project-section').hidden=!project.repository;
  const rows=[];
  if(project.repository){
    const row=document.createElement('li');row.append(factLink(project.repository,project.repository.replace('https://github.com/','')));rows.push(row);
    if(project.lastCommit){const row=document.createElement('li');row.append(factLink(project.repository.replace(/\/$/,'')+'/commits',t('lastCommit',factDate(project.lastCommit))));rows.push(row);}
    for(const [key,path,label] of [['pullRequests','pulls','pullRequests'],['issues','issues','openIssues']]){
      if(project[key]!=null){const row=document.createElement('li');row.append(factLink(project.repository.replace(/\/$/,'')+'/'+path,t(label,number(project[key]))));rows.push(row);}
    }
  }
  $('detail-project').replaceChildren(...rows);
  const info=factsData.moreInfo;
  $('more-info-section').hidden=!info;
  if(info){
    $('latest-version').textContent=info.version||'—';
    $('released-date').textContent=factDate(info.released);
    $('updated-date').textContent=factDate(info.updated);
    $('facts-publisher').textContent=info.publisher||'—';
    $('facts-id').textContent=info.id||'—';
  }
}
async function streamFacts(id,serial){
  factsController=new AbortController();
  const controller=factsController;
  try{
    for await(const event of streamEvents('/api/facts?'+new URLSearchParams({id,stream:'1'}),controller.signal)){
      if(serial!==detailSerial)return;
      if(event.section){factsData[event.section]=event.data;renderFacts();}
      await new Promise(resolve=>requestAnimationFrame(resolve));
    }
  }catch(error){
    if(serial!==detailSerial||error.name==='AbortError')return;
    window.VsixDiagnostics?.report({kind:'facts',message:error.message,path:'/api/facts',requestId:error.requestId},{send:!error.requestId});
    $('facts-error').textContent=error.message;$('facts-error').hidden=false;
  }finally{if(serial===detailSerial)$('facts-loading').hidden=true;}
}
async function route(){
  const match=location.hash.match(/^#\/extension\/(.+)$/);
  const serial=++detailSerial;
  resetDownloadCommand();
  if(overviewController){overviewController.abort();overviewController=null;}
  if(factsController){factsController.abort();factsController=null;}
  $('browse').hidden=Boolean(match);$('detail').hidden=!match;
  if(!match)return;
  const id=decodeURIComponent(match[1]);
  const seed=items.find(item=>item.id.toLowerCase()===id.toLowerCase());
  detail={...(seed||{}),id,versions:[],categories:[],tags:[],readme:'',readmeLoading:true};
  $('detail-error').hidden=true;
  $('detail-content').hidden=false;
  $('facts-loading').hidden=false;
  $('facts-error').hidden=true;factsData={};renderFacts();
  $('version').value='';
  renderDetailFields(detail);
  $('readme').replaceChildren();
  $('readme').setAttribute('aria-busy','true');
  $('readme-loading').hidden=false;
  $('job-panel').hidden=!job||$('download-mode').value!=='server';
  browserError=null;renderBrowser();
  $('download-button').disabled=browserResolving||Boolean($('download-mode').value==='server'&&job&&['queued','running'].includes(job.status));
  if(job)renderJob(job);
  window.scrollTo({top:0});
  streamOverview(detail,serial);
  streamFacts(id,serial);
  try{
    const result=await request('/api/detail?'+new URLSearchParams({id}));
    if(serial!==detailSerial)return;
    const {readme,readmeUrl,...fields}=result;
    Object.assign(detail,fields);
    renderDetailFields(detail);
  }catch(error){
    if(serial!==detailSerial)return;
    $('detail-error').textContent=error.message;$('detail-error').hidden=false;
  }
}
imageFallback($('detail-icon'));
window.addEventListener('hashchange',route);
function renderJob(value){
  $('job-panel').hidden=$('download-mode').value!=='server';
  if(value.status==='error')window.VsixDiagnostics?.report({kind:'download',message:value.message||t('download_failed'),path:'/api/jobs/'+value.job,requestId:value.errorId},{send:false});
  const active=['queued','running'].includes(value.status);
  $('download-button').disabled=browserResolving||(active&&$('download-mode').value==='server');$('cancel').hidden=!active;
  $('job-status').textContent=value.status==='error'?t('error')+': '+(t(value.error_code||'download_failed')+(value.message?' · '+value.message:'')+(value.errorId?' [Request ID: '+value.errorId+']':'')):t(value.status==='running'?((value.phase==='download'?'running':value.phase)||'running'):value.status);
  const received=Number(value.received)||0,totalBytes=Number(value.total)||0;
  $('progress-bar').style.width=totalBytes?Math.min(100,received/totalBytes*100)+'%':'0%';
  $('progress-size').textContent=totalBytes?(received/1e6).toFixed(1)+'/'+(totalBytes/1e6).toFixed(1)+' MB · '+Math.min(100,received/totalBytes*100).toFixed(1)+'%':received?size(received):t('unknown');
  const speed=value._speed||0;
  $('progress-speed').textContent=active&&speed>0?size(speed)+'/s'+(totalBytes?' · '+Math.ceil(Math.max(0,totalBytes-received)/speed)+'s':''):'';
  $('job-meta').textContent=[t('task'),value.extension,value.version,value.platform].filter(Boolean).join(' · ');
  const requested=value.requestedPlatform||value.platform;
  const universal=value.platform==='universal'&&requested!=='universal';
  $('job-platform-note').hidden=!universal;
  $('job-platform-note').textContent=universal?t('universalPackage',requested):'';

  $('job-path').textContent=value.output||value.filename||'';
  $('save-file').hidden=value.status!=='done';
  $('save-file').href=value.url||'/api/jobs/'+value.job+'/file';
  const linux=['linux-','alpine-'].some(prefix=>(value.requestedPlatform||value.platform||'').startsWith(prefix));
  $('install-section').hidden=value.status!=='done'||!linux;
  const path=value.output||value.filename||'';
  $('install').value='code --install-extension '+ "'"+path.replace(/'/g,"'\\''")+"'";
}
async function poll(){
  if(!job)return;
  const id=job.job;
  try{
    const value=await request('/api/jobs/'+id);
    if(!job||id!==job.job)return;
    const now=performance.now();
    if(previousSample&&value.received>=previousSample.received)value._speed=(value.received-previousSample.received)/((now-previousSample.time)/1000);
    previousSample={time:now,received:value.received||0};
    value.extension=value.extension||job.extension;value.requestedPlatform=value.requestedPlatform||job.requestedPlatform;job=value;renderJob(value);
    if(['queued','running'].includes(value.status))timer=setTimeout(poll,700);
  }catch(error){$('job-status').textContent=t('retryPoll');timer=setTimeout(poll,2500);}
}
function renderBrowser(){
  $('browser-status').hidden=$('download-mode').value!=='browser'||!browserError;
  $('browser-status').textContent=browserError||'';
  $('download-button').textContent=t(browserResolving?'browserPreparing':'download');
}
function updateDestination(){
  const browser=STATIC_MODE||$('download-mode').value==='browser';
  $('server-options').hidden=browser;
  $('server-cache').hidden=browser;
  $('browser-mode-hint').hidden=!browser;
  $('job-panel').hidden=browser||!job;
  $('download-button').disabled=browserResolving||(!browser&&Boolean(job&&['queued','running'].includes(job.status)));
  renderBrowser();
}
$('download-mode').addEventListener('change',updateDestination);
function shellQuote(value){return "'"+String(value).replace(/'/g,"'\\''")+"'";}
function resetDownloadCommand(){
  commandSerial++;commandResult=null;commandBusy=false;commandMessage='';commandError='';
  renderDownloadCommand();
}
function renderDownloadCommand(){
  $('get-download-command').disabled=commandBusy;
  $('get-download-command').textContent=t(commandBusy?'commandPreparing':'getDownloadCommand');
  $('download-command-panel').hidden=!commandResult;
  if(commandResult){
    const filename=shellQuote(commandResult.filename),url=shellQuote(commandResult.url);
    $('download-command').value=$('command-tool').value==='wget'
      ?'wget --compression=auto --output-document '+filename+' '+url
      :'curl --fail --location --compressed --retry 3 --output '+filename+' '+url;
  }else $('download-command').value='';
  $('download-command-message').hidden=!commandMessage&&!commandError;
  $('download-command-message').textContent=commandError?t('commandFailed')+commandError:commandMessage?t(commandMessage):'';
  $('download-command-message').classList.toggle('error',Boolean(commandError)||commandMessage==='commandCopyFailed');
  $('copy-download-command').textContent=t(commandMessage==='commandCopied'?'copied':'copy');
}
async function copyDownloadCommand(){
  const serial=commandSerial,value=$('download-command').value;
  if(!value)return;
  try{
    await navigator.clipboard.writeText(value);
    if(serial!==commandSerial||value!==$('download-command').value)return;
    commandMessage='commandCopied';
  }catch{
    if(serial!==commandSerial||value!==$('download-command').value)return;
    commandMessage='commandCopyFailed';
    $('download-command').focus();$('download-command').select();
  }
  renderDownloadCommand();
}
$('get-download-command').addEventListener('click',async()=>{
  if(!detail||commandBusy)return;
  const serial=++commandSerial;
  commandResult=null;commandBusy=true;commandMessage='';commandError='';renderDownloadCommand();
  try{
    const result=await request('/api/download-link',{id:detail.id,version:$('version').value,platform:$('platform').value,preview:$('preview').checked});
    if(serial!==commandSerial)return;
    const url=new URL(result.url);
    if(url.protocol!=='https:'||url.hostname!=='marketplace.visualstudio.com'||url.username||url.password)
      throw new Error('Invalid official download URL');
    commandResult=result;renderDownloadCommand();
    await copyDownloadCommand();
  }catch(error){if(serial===commandSerial)commandError=error.message;}
  finally{if(serial===commandSerial){commandBusy=false;renderDownloadCommand();}}
});
$('copy-download-command').addEventListener('click',copyDownloadCommand);
$('command-tool').addEventListener('change',()=>{commandMessage='';renderDownloadCommand();});
const STATS_HIT_URL='https://vsix-stats.1069033158.workers.dev/hit';
function reportVsixDownload(){
  if(!STATIC_MODE)return;
  try{
    if(navigator.sendBeacon)navigator.sendBeacon(STATS_HIT_URL);
    else fetch(STATS_HIT_URL,{method:'POST',mode:'cors',keepalive:true}).catch(()=>{});
  }catch{}
}
async function downloadToBrowser(){
  const serial=detailSerial;
  browserResolving=true;browserError=null;
  $('download-button').disabled=true;renderBrowser();
  try{
    const result=await request('/api/browser-download',{id:detail.id,version:$('version').value,platform:$('platform').value,preview:$('preview').checked});
    if(serial!==detailSerial)return;
    const link=document.createElement('a');
    link.href=result.url;link.download=result.filename;link.hidden=true;
    document.body.append(link);
    link.click();
    link.remove();
    reportVsixDownload();
  }catch(error){
    if(serial===detailSerial)browserError=t('error')+': '+error.message;
  }finally{browserResolving=false;updateDestination();}
}
$('download-form').addEventListener('submit',async event=>{
  event.preventDefault();if(!detail)return;
  if(STATIC_MODE||$('download-mode').value==='browser'){await downloadToBrowser();return;}
  if(job&&['queued','running'].includes(job.status))return;
  $('download-button').disabled=true;$('job-panel').hidden=false;$('save-file').hidden=true;$('install-section').hidden=true;setText('job-status','queued');
  clearTimeout(timer);job=null;
  try{
    const result=await request('/api/download',{id:detail.id,version:$('version').value,platform:$('platform').value,preview:$('preview').checked,redownload:$('redownload').checked,output:$('output').value.trim()});
    clearTimeout(timer);previousSample=null;job={...result,extension:detail.id.toLowerCase(),requestedPlatform:$('platform').value};renderJob(job);poll();
  }catch(error){$('job-status').textContent=t('error')+': '+error.message;$('download-button').disabled=false;}
});
$('cancel').addEventListener('click',async()=>{
  if(!job)return;$('cancel').disabled=true;
  try{setText('job-status','stopping');await request('/api/jobs/'+job.job+'/cancel',{});await poll();}
  catch(error){$('job-status').textContent=error.message;}
  finally{$('cancel').disabled=false;}
});
$('clean-cache').addEventListener('click',async()=>{
  $('clean-cache').disabled=true;
  try{
    const result=await request('/api/cache/clean',{output:$('output').value.trim()});
    cachedCleanup=result;$('cache-message').textContent=t('cacheDone',result.removed,result.locks_removed,result.skipped);
  }catch(error){$('cache-message').textContent=error.message;}
  finally{$('clean-cache').disabled=false;}
});
$('copy').addEventListener('click',async()=>{
  try{await navigator.clipboard.writeText($('install').value);setText('copy','copied');setTimeout(()=>setText('copy','copy'),1500);}
  catch{$('install').select();$('copy').textContent=t('cannotCopy');}
});
if(STATIC_MODE){
  $('download-mode').value='browser';
  $('download-mode').querySelector('[value=server]').remove();
  $('download-mode').hidden=true;
  document.querySelector('label[for="download-mode"]').hidden=true;
}
updateDestination();
document.documentElement.dataset.appReady='true';
applyLanguage();route();
renderCategories();showHome();
