"use strict";
const $ = (s, root=document) => root.querySelector(s);
const $$ = (s, root=document) => [...root.querySelectorAll(s)];
const E = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const ID = value => encodeURIComponent(value ?? "");
const modeLabels = {strategy:"投标策略",compliance:"合规审查",selfcheck:"标书自查"};
const roles = ["超级管理员","管理员","成员"];
const categories = ["资质证书","业绩证明","人员证书","技术参数","施工方案与工法","常用文案","历史标书","荣誉奖项","企业档案","未分类"];
const positions = ["商务","资质","财务","法务","技术","项目管理","建筑","结构","机电","造价","施工技术"];
const glyphs = {
  home:'<path d="M3.5 10.5 12 4l8.5 6.5"/><path d="M5.5 9.5V20h13V9.5"/>',
  chat:'<path d="M4.5 6A1.5 1.5 0 0 1 6 4.5h12A1.5 1.5 0 0 1 19.5 6v9a1.5 1.5 0 0 1-1.5 1.5h-6.5L7 20v-3.5H6A1.5 1.5 0 0 1 4.5 15z"/>',
  news:'<path d="M6 16.5V11a6 6 0 1 1 12 0v5.5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>',
  bidnew:'<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r=".8"/>',
  selfcheck:'<path d="M4.5 12.5 9.5 17.5 19.5 7"/>',
  reports:'<path d="M9 6.5h11M9 12h11M9 17.5h11M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01"/>',
  library:'<path d="M5 5a1.5 1.5 0 0 1 1.5-1.5H19v14H6.5A1.5 1.5 0 0 0 5 19z"/><path d="M5 19a1.5 1.5 0 0 0 1.5 1.5H19"/>',
  templates:'<path d="M5.5 3.5h13v17h-13z"/><path d="M8.5 7.5h7M8.5 11h7M8.5 14.5h4"/>',
  risks:'<path d="M12 4 2.8 19.5h18.4z"/><path d="M12 10v4.5M12 17h.01"/>',
  skills:'<rect x="3.5" y="3.5" width="6" height="6" rx="1.2"/><rect x="14.5" y="14.5" width="6" height="6" rx="1.2"/><path d="M9.5 6.5h3.5a2.5 2.5 0 0 1 2.5 2.5v5.5"/>',
  org:'<circle cx="9" cy="8.5" r="3.2"/><path d="M3 19.5c.6-3.2 3-5 6-5s5.4 1.8 6 5"/><path d="M16 5.6a3.2 3.2 0 0 1 0 5.8M17.5 14.8c1.9.6 3.1 2.2 3.5 4.7"/>',
  audit:'<path d="M6.5 3.5h8l4 4v13h-12z"/><path d="M14 3.5v4.5h4.5M9.5 12.5h6M9.5 16h6"/>',
  support:'<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.8h.01"/>',
  settings:'<circle cx="12" cy="12" r="3"/><path d="M12 3v2.5M12 18.5V21M5.6 5.6l1.8 1.8M16.6 16.6l1.8 1.8M3 12h2.5M18.5 12H21M5.6 18.4l1.8-1.8M16.6 7.4l1.8-1.8"/>',
  logout:'<path d="M14.5 4.5H19v15h-4.5"/><path d="M10 8l-4 4 4 4M6 12h9.5"/>',
  upload:'<path d="M4.5 19.5h4l10-10-4-4-10 10z"/><path d="M13 7.5l3.5 3.5"/>',
  parse:'<path d="M12 4 3 8.5l9 4.5 9-4.5z"/><path d="M3 13l9 4.5 9-4.5"/>',
  tender:'<path d="M12 4v14m-4 1h8M4 8h16M6 8l-3 6h6L6 8zm12 0-3 6h6l-3-6z"/>',
  chevron:'<path d="m7 10 5 5 5-5"/>',
  arrow:'<path d="M4.5 12h14m-5.5-5 5.5 5-5.5 5"/>',
  search:'<circle cx="10.5" cy="10.5" r="6"/><path d="m15 15 4.5 4.5"/>',
  collapse:'<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M9 5v14"/>',
  plus:'<path d="M12 5v14M5 12h14"/>'
};
const icon=(key,size=15)=>`<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${glyphs[key]||""}</svg>`;
const common = [["skills","智能体"],["org","组织架构"],["audit","操作日志"],["support","能力边界"],["settings","系统设置"]];
const tenderNav = [["home","工作台"],["upload","合规审查"],["review-records","审查记录","reports"],["rules","规则库","library"],["parse","招标解析"]];
const bidNav = [["home","工作台"],["chat","智能对话"],["news","招标资讯"],["bidnew","招标文件分析"],["selfcheck","标书查漏补缺"],["reports","分析记录"],["library","企业知识库"],["templates","模板库"],["risks","风险库"]];
const nameMap = Object.fromEntries([...bidNav,...tenderNav,...common,["report","报告详情"],["office","文档工作区"]].map(([path,title]) => [path,title]));
let side = localStorage.getItem("side") || "bid";
let identity = localStorage.getItem("identity") || "root";
let lang = localStorage.getItem("locale") || "zh";
let state = {key:"",tab:"",chat:"",chatAction:"question",files:[],epoch:0,taskFilter:{},section:""};
let boot;
let poll;
const handlers = new Map();
let serial = 0;
const translate = {
  en:["Dashboard","Chat","Tender news","Tender analysis","Bid review","Analysis records","Enterprise library","Template library","Risk register","Compliance review","Review records","Rule library","Document parsing","Agents","Organization","Audit log","Capabilities","Settings"],
  ja:["ダッシュボード","チャット","入札ニュース","入札文書分析","入札書チェック","分析履歴","企業資料","テンプレート","リスク台帳","適合性審査","審査履歴","ルール","文書解析","エージェント","組織","操作ログ","対応範囲","設定"],
  ko:["대시보드","대화","입찰 뉴스","입찰 분석","입찰서 검토","분석 기록","기업 자료","템플릿","위험 관리","준수 검토","검토 기록","규칙","문서 분석","에이전트","조직","감사 로그","기능 범위","설정"]
};
const navKeys = ["home","chat","news","bidnew","selfcheck","reports","library","templates","risks","upload","review-records","rules","parse","skills","org","audit","support","settings"];
const titleOf = path => translate[lang]?.[navKeys.indexOf(path)] || nameMap[path] || "工作台";
const uiText = {
  zh:{admin:"管理中心",logout:"退出登录",langTitle:"界面语言",langHint:"切换导航与设置界面文字；业务报告与上传文件保持原语言。",svcTitle:"模型、检索与文档服务",newsTitle:"资讯来源",checkConn:"检查连接配置",editKey:"配置 API Key 与外部服务",testModel:"测试模型连接",testSearch:"测试搜索连接",editWorkspace:"编辑工作台设置",addSource:"登记来源",colService:"服务",colStatus:"部署状态",colSource:"来源",colUrl:"地址",colAction:"操作",configured:"已配置",unconfigured:"未配置",keyNotice:"密钥由本地 .env 或本页安全配置提供，不在网页明文回显。",emptySources:"暂无自定义源名称。BID_NEWS_FEEDS 中的授权源仍可采集。",rootOnly:"其他系统配置只有超级管理员可以查看和修改。",svcMap:{}},
  en:{admin:"Administration",logout:"Sign out",langTitle:"Interface Language",langHint:"Switches navigation and settings UI labels; analysis reports and uploaded documents keep their original language.",svcTitle:"Model, Search & Document Services",newsTitle:"News Feeds",checkConn:"Refresh Status",editKey:"Configure API Keys & Services",testModel:"Test Model",testSearch:"Test Search",editWorkspace:"Workspace Settings",addSource:"Add Feed",colService:"Service",colStatus:"Status",colSource:"Source",colUrl:"URL",colAction:"Action",configured:"Configured",unconfigured:"Not configured",keyNotice:"Secrets are stored locally in .env or .runtime/integrations.json and are never shown in plain text.",emptySources:"No custom feed names registered. Authorized feeds in BID_NEWS_FEEDS still run.",rootOnly:"Other system settings are restricted to Super Admins.",svcMap:{"模型网关":"Model Gateway","外部检索":"External Search","资讯源":"News Feeds","飞书":"Feishu Docs","原生 Office 服务":"Native Office","本地章节编辑":"Local Section Editor"}},
  ja:{admin:"管理センター",logout:"ログアウト",langTitle:"表示言語",langHint:"ナビゲーションと設定UIを切り替えます。分析結果や文書は原文のまま保持されます。",svcTitle:"モデル・検索・文書サービス",newsTitle:"ニュースソース",checkConn:"接続確認",editKey:"APIキー・外部サービス設定",testModel:"モデル接続テスト",testSearch:"検索接続テスト",editWorkspace:"ワークスペース設定",addSource:"ソース登録",colService:"サービス",colStatus:"状態",colSource:"ソース",colUrl:"URL",colAction:"操作",configured:"設定済",unconfigured:"未設定",keyNotice:"秘密鍵はローカルに保存され、画面には平文表示されません。",emptySources:"カスタム名未登録。BID_NEWS_FEEDS のソースは引き続き収集されます。",rootOnly:"その他のシステム設定は特権管理者のみ表示・変更できます。",svcMap:{"模型网关":"モデルゲートウェイ","外部检索":"外部検索","资讯源":"ニュースソース","飞书":"Feishu","原生 Office 服务":"Office 連携","本地章节编辑":"ローカル章編集"}},
  ko:{admin:"관리 센터",logout:"로그아웃",langTitle:"인터페이스 언어",langHint:"내비게이션과 설정 화면 언어를 전환합니다. 분석 결과와 문서는 원문을 유지합니다.",svcTitle:"모델·검색·문서 서비스",newsTitle:"뉴스 소스",checkConn:"연결 확인",editKey:"API 키 및 외부 서비스 설정",testModel:"모델 연결 테스트",testSearch:"검색 연결 테스트",editWorkspace:"워크스페이스 설정",addSource:"소스 등록",colService:"서비스",colStatus:"상태",colSource:"소스",colUrl:"URL",colAction:"작업",configured:"설정됨",unconfigured:"미설정",keyNotice:"키는 로컬에 안전하게 저장되며 화면에 평문으로 노출되지 않습니다.",emptySources:"등록된 사용자 지정 소스가 없습니다. BID_NEWS_FEEDS 소스는 계속 수집됩니다.",rootOnly:"기타 시스템 설정은 최고 관리자만 볼 수 있습니다.",svcMap:{"模型网关":"모델 게이트웨이","外部检索":"외부 검색","资讯源":"뉴스 소스","飞书":"Feishu","原生 Office 服务":"네이티브 Office","本地章节编辑":"로컬 편집"}}
};
const uiOf = key => uiText[lang]?.[key] ?? uiText.zh[key];
const effectiveVerdict = f => f.review==="误报"?"误报":f.review==="确认违规"?"确定违规":f.review==="待定"?"待人工":(f.verdict||"待人工");
const hasHttpStep = s => s?.action==="component" || (s?.steps||[]).some(st=>st==="调用已授权组件"||st?.type==="http"||st?.tool==="component");
const uuid = () => "node-" + Math.random().toString(36).slice(2,9);
function hook(fn) {const key="a"+(++serial);handlers.set(key,fn);return key;}
function attrs(action,data) {return action ? ` data-key="${hook(action)}"${data || ""}` : "";}
function btn(label,action,kind="",other="") {
  return `<button type="button" class="${kind}"${attrs(action,other)}>${E(label)}</button>`;
}
function iconBtn(label,action,kind,markup,other="") {
  return `<button type="button" class="${kind}" aria-label="${E(label)}"${attrs(action,other)}>${markup}</button>`;
}
function nav(path,label,kind="button") {return `<a class="${kind}" href="#/${E(path)}">${E(label)}</a>`;}
const badge = (s,type) => `<span class="pill ${type || (["已完成","已发布","已入库","已响应","通过","启用"].includes(s)?"good":["失败","未响应","确定违规","高","已过期"].includes(s)?"bad":["待确认","弱响应","待人工","队列中","运行中","待补充"].includes(s)?"warn":"")}">${E(s || "—")}</span>`;
const empty = message => `<div class="empty">${E(message)}</div>`;
const notice = (message,kind="") => `<div class="notice ${kind}">${E(message)}</div>`;
const field = (label,content) => `<label class="field">${E(label)}${content}</label>`;
const input = (key,value="",placeholder="",type="text") => `<input name="${key}" type="${type}" value="${E(value)}" placeholder="${E(placeholder)}">`;
const text = (key,value="",placeholder="",count=4) => `<textarea name="${key}" rows="${count}" placeholder="${E(placeholder)}">${E(value)}</textarea>`;
const check = (key,label,on=false) => `<label class="checkline"><input type="checkbox" name="${key}" ${on?"checked":""}>${E(label)}</label>`;
const options = (items,current) => items.map(i => {
  const [value,label] = Array.isArray(i)?i:[i,i];
  return `<option value="${E(value)}"${String(value)===String(current)?" selected":""}>${E(label)}</option>`;
}).join("");
const select = (key,items,current="",extra="") => `<select name="${key}" ${extra}>${options(items,current)}</select>`;
const formatTime = value => value ? new Intl.DateTimeFormat("zh-CN",{timeZone:"Asia/Shanghai",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).format(new Date(value)) : "—";
const formatSize = size => size>1024 ? (size/1024).toFixed(1)+" KB" : size+" B";
const grid = (n,content) => `<div class="grid-${n}">${content}</div>`;
function section(title,content,actions="",subtitle="",extra="") {
  return `<section class="section ${extra}">${title?`<div class="section-header"><div class="section-title">
    <h2>${E(title)}</h2>${subtitle?`<small>${E(subtitle)}</small>`:""}</div>${actions?`<div class="row">${actions}</div>`:""}</div>`:""}
    <div class="section-body">${content}</div></section>`;
}
const tools = contents => `<div class="toolbar">${contents}</div>`;
function stats(data) {
  return `<div class="stats ${data.length===4?"four":data.length===5?"five":""}">${data.map(([key,value,unit,kind])=>
    `<div class="stat ${kind||""}"><span>${E(key)}</span><strong>${E(value)}${unit?`<small>${E(unit)}</small>`:""}</strong></div>`).join("")}</div>`;
}
function table(head,body,kind="") {
  return `<div class="table-wrap" tabindex="0" aria-label="数据表格"><table class="${kind}"><thead><tr>${head.map(x=>`<th scope="col">${E(x)}</th>`).join("")}</tr></thead><tbody>${body.map(row=>`<tr>${row.map((x,i)=>`<td data-label="${E(head[i])}">${x ?? ""}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
const arrow = ' <span class="arrow" aria-hidden="true">→</span>';
const cards = items => grid(3,items.map(([title,summary,path])=>`<a class="feature" href="#/${E(path)}"><div class="feature-title"><h3>${E(title)}</h3>${arrow}</div><p>${E(summary)}</p></a>`).join(""));
const pre = value => `<div class="report-preview">${E(value || "暂无正文")}</div>`;
const escJoin = values => values.map(E).join(" · ");
const route = () => (location.hash.replace(/^#\/?/,"") || "home").split("/").map(decodeURIComponent);
function toast(value,bad=false) {
  const node=document.createElement("div");node.className="toast"+(bad?" bad":"");node.textContent=value;
  $("#toasts").append(node);
  setTimeout(()=>node.remove(),4000);
}
function go(path) {const dest="#/"+path;if(location.hash===dest)draw();else location.hash=dest;}
function swap(mode) {side=mode;localStorage.setItem("side",side);go("home");}
function isAdmin() {return roles.indexOf(boot.actor.role)<2;}
function isRoot() {return boot.actor.role===roles[0];}
async function api(path,method="GET",data) {
  const headers={"X-Bid-Actor":identity};
  let body;
  if (data instanceof FormData) body=data;
  else if(data!==undefined) {headers["Content-Type"]="application/json";body=JSON.stringify(data);}
  const res=await fetch("/api"+path,{method,headers,body});
  if(!res.ok){
    const err=await res.json().catch(()=>({detail:res.statusText}));
    const ex=new Error(typeof err.detail==="string"?err.detail:JSON.stringify(err.detail));ex.status=res.status;throw ex;
  }
  return res;
}
const get = path => api(path).then(r=>r.json());
const post = (path,data={}) => api(path,"POST",data).then(r=>r.json());
const rec = collection => get("/records/"+collection);
const save = (collection,data) => post("/records/"+collection,data);
const jobAct = (id,action,data={}) => post(`/jobs/${ID(id)}/action/${action}`,data);
function refresh(content) {
  $("#page").innerHTML=content;
}
function choiceInput(label,value,items,action) {
  return select(label,items,value,`aria-label="${E(label)}" data-change="${hook(el=>action(el.value,el))}"`);
}
function onClick(e) {
  const control=e.target.closest("[data-key]");
  if(!control) return;
  const handle=handlers.get(control.dataset.key);
  if(!handle) return;
  e.preventDefault();
  Promise.resolve().then(()=>handle(control)).catch(err=>toast(err.message,true));
}
document.addEventListener("click",onClick);
document.addEventListener("change",e=>{
  const handle=handlers.get(e.target.dataset.change);
  if(handle) Promise.resolve().then(()=>handle(e.target)).catch(err=>toast(err.message,true));
});
async function download(path, fallback) {
  const response=await api(path);
  const name=response.headers.get("content-disposition")?.split("UTF-8''")[1];
  const url=URL.createObjectURL(await response.blob());
  const link=document.createElement("a");
  link.href=url;link.download=name?decodeURIComponent(name):fallback;
  link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function localDownload(name,value,mime="text/plain;charset=utf-8") {
  const url=URL.createObjectURL(new Blob([value],{type:mime}));
  const a=document.createElement("a");a.href=url;a.download=name;a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function showDialog(title,content,onSave=null,saveLabel="保存") {
  const dialog=$("#dialog"),form=$("#dialog-form");
  if(dialog.open)dialog.close();
  form.innerHTML=`<div class="section-header"><h2 id="dialog-title">${E(title)}</h2><button type="button" id="close-dialog" aria-label="关闭">×</button></div><div class="dialog-grid">${content}</div><div class="toolbar row end" style="margin:16px 0 0"><button type="button" id="cancel-dialog">${onSave?"取消":"关闭"}</button>${onSave?`<button class="primary" type="submit">${E(saveLabel)}</button>`:""}</div><div id="modal-error" role="alert"></div>`;
  $("#close-dialog",form).onclick=$("#cancel-dialog",form).onclick=()=>dialog.close();
  form.onsubmit=async e=>{
    e.preventDefault();
    if(!onSave){dialog.close();return;}
    const submit=$("button[type=submit]",form);submit.disabled=true;
    try {
      const data=new FormData(form);
      await onSave(data,form);
      dialog.close();
    } catch(error) {
      $("#modal-error",form).innerHTML=notice(error.message,"bad");
    } finally {submit.disabled=false;}
  };
  dialog.showModal();
}
function askDelete(collection,item) {
  showDialog("确认归档",notice(item.title+" 将从当前列表移除。","warn"),async()=>{
    await api("/records/"+collection+"/"+ID(item.id),"DELETE");toast("已归档");await draw();
  },"确认归档");
}
function tabs(items,current,action) {
  return `<div class="tabs" aria-label="子导航">${items.map(i=>{
    const [value,label,count]=Array.isArray(i)?i:[i,i];
    const showCount=count===undefined?"":` <span class="pill">${E(count)}</span>`;
    return iconBtn(label,()=>action(value),current===value?"active":"",E(label)+showCount,
      ` aria-pressed="${current===value}"`);
  }).join("")}</div>`;
}
function filtered(items,q) {
  const word=q.trim().toLowerCase();
  return word?items.filter(item=>JSON.stringify(item).toLowerCase().includes(word)):items;
}
function listFilter(tableRender,items, controls="") {
  const key=uuid();
  setTimeout(()=>{
    const inp=$("#"+key), output=$("#"+key+"-out");
    if(inp&&output)inp.oninput=()=>{output.innerHTML=tableRender(filtered(items,inp.value));};
  },0);
  return tools(`<input id="${key}" aria-label="搜索" placeholder="搜索名称、内容或编号">${controls}`)+
    `<div id="${key}-out">${tableRender(items)}</div>`;
}
function menu(list,path) {
  return list.map(([p,t,key=p])=>`<a${path===p?' class="selected" aria-current="page"':""} href="#/${p}">
    <span class="nav-glyph">${icon(key)}</span>${E(titleOf(p)||t)}</a>`).join("");
}
function shell(path) {
  if(path==="chat"){
    $("#app").innerHTML='<main id="page" class="content chat-page" tabindex="-1" aria-busy="true"></main>';
    return;
  }
  const isBid=side==="bid";
  const workspace=isBid?"投标策略助手":"招标合规审查";
  const prefix=common.some(([p])=>p===path)?"管理中心":workspace;
  const innerPage=!["home","report","office"].includes(path);
  $("#app").innerHTML=`
    <a href="#page" class="skip-link button"${attrs(()=>$("#page").focus())}>跳到正文</a>
    <div class="shell">
      <aside class="sidebar" id="workspace-nav">
        <a class="brand" href="#/home"><img class="mark" src="/static/logo.jpg" alt="" width="32" height="32"><span><b>预审</b><small>${workspace}</small></span></a>
        <nav aria-label="主导航">
          ${menu(isBid?bidNav:tenderNav,path)}
          <div class="nav-sep"></div><div class="nav-label">${E(uiOf("admin"))}</div>${menu(common,path)}
          ${iconBtn(uiOf("logout"),logout,"",`<span class="nav-glyph">${icon("logout")}</span>${E(uiOf("logout"))}`)}
        </nav>
      </aside>
      <div class="surface">
        <header class="topbar">
          <div class="topbar-context">
            <div class="breadcrumb">${innerPage?`<span class="workspace-name">${prefix}</span><span class="separator" aria-hidden="true">›</span>`:""}<strong>${E(titleOf(path))}</strong></div>
          </div>
          <div class="top-actions">
            ${iconBtn("推送给我的任务",notifications,"icon-button notification-trigger",icon("news")+
              (boot.pending?`<span class="notification-count">${E(Math.min(99,boot.pending))}</span>`:""),' title="推送给我的任务"')}
            ${iconBtn("切换身份",chooseIdentity,"identity-label",`<b>${E(boot.actor.title)}</b><span class="role-chip">${E(boot.actor.role)}</span>${icon("chevron",12)}`,
              ` title="${E(boot.actor.title)}"`)}
            <details class="mode-picker"><summary class="button" aria-label="切换视角">${icon(isBid?"bidnew":"tender",14)}${workspace}${icon("chevron",12)}</summary>
              <div class="mode-menu">
                ${iconBtn("投标策略助手",()=>swap("bid"),isBid?"active":"",icon("bidnew")+" 投标策略助手")}
                ${iconBtn("招标合规审查",()=>swap("tender"),isBid?"":"active",icon("tender")+" 招标合规审查")}
              </div>
            </details>
          </div>
        </header>
        <main id="page" class="content" data-view="${E(path)}" tabindex="-1" aria-busy="true">${empty("加载中…")}</main>
      </div>
      ${btn("意见反馈",feedback,"feedback-button")}
    </div>`;
}
async function chooseIdentity() {
  if(!boot.demo){toast("当前会话使用部署管理员身份");return;}
  showDialog("切换演示身份",notice("这些身份用于本机验收；实时刷新权限。")+
    field("身份",select("identity",boot.members.filter(m=>m.status!=="停用").map(m=>[m.id,m.title+" · "+m.role]),identity)),async f=>{
      identity=String(f.get("identity"));localStorage.setItem("identity",identity);state.chat="";await draw(true);
    },"切换");
}
async function logout() {
  showDialog("退出登录",notice("退出当前会话。"),async()=>{
    await post("/logout");identity="root";localStorage.removeItem("identity");
    if(boot.demo){go("home");toast("已回到本机初始身份");}else location.reload();
  },"退出");
}
function feedback() {
  showDialog("意见反馈",field("标题",input("title","","简述问题"))+field("反馈内容",text("text","","说明问题和复现步骤")),async f=>{
    const body=Object.fromEntries(f);
    if(!body.text.trim())throw Error("请填写反馈内容");
    await save("feedback",body);toast("反馈已记录");
  },"提交反馈");
}
async function notifications() {
  const items=await rec("notifications");
  showDialog("推送给我的任务",items.length?items.map(n=>`<div class="row">${badge(n.read?"已读":"未读")}${n.job?nav("report/"+n.job,n.title,""):n.news?nav("news/"+n.news,n.title,""):E(n.title)}<small>${E(formatTime(n.time))}</small></div>`).join(""):empty("暂无消息"));
  await post("/notifications/read");
  boot.pending=0;
  $(".notification-count")?.remove();
}
function loginScreen() {
  $("#app").innerHTML=`<main class="content" style="max-width:480px;margin-top:10vh">${section("预审",`<form id="login" class="gap">${field("账号 ID",input("identity","root"))}${field("访问口令",input("token","","部署配置的口令","password"))}<button class="primary">登录</button></form>`)}</main>`;
  $("#login").onsubmit=async e=>{
    e.preventDefault();
    try{await post("/login",Object.fromEntries(new FormData(e.target)));await draw(true);}
    catch(err){toast(err.message,true);}
  };
}
function jobTable(jobs) {
  return jobs.length ? table(["检测编号","项目","文件数","提交时间","类型 / 规则集","结果","状态","操作"],jobs.map(j=>{
    const summary=j.summary||{};
    const done=j.status==="已完成";
    const report="report/"+j.id;
    const decision=summary.strategy?.decision;
    const scores=summary.strategy;
    const verdict=decision?badge(decision)+` <span class="pill blue">预计 ${E(scores.low)}–${E(scores.high)} / ${E(scores.total)}</span>`:
      summary.checks?Object.entries(summary.checks).filter(([,n])=>n).map(([label,n])=>badge(`${label} ${n}`,
        {"已响应":"good","弱响应":"warn","未响应":"bad"}[label])).join(" "):
      summary.compliance?Object.entries(summary.compliance).filter(([,n])=>n).map(([label,n])=>badge(`${label} ${n}`,label==="违规"?"bad":"warn")).join(" "):"—";
    const operation=done?nav(report,j.type==="compliance"?"查看报告":j.type==="selfcheck"?"查看清单":"查看分析","")+
      `<div class="row">${j.type==="compliance"?nav("parse/"+j.id,"解析",""):""}
      ${j.type==="strategy"?btn("Word",()=>download(`/jobs/${j.id}/export/docx`,"报告"),"small")+
        btn("任务表",()=>download(`/jobs/${j.id}/export/xlsx`,"任务表"),"small"):
        btn("下载",()=>download(`/jobs/${j.id}/export/md`,"报告"),"small")}</div>`:
      ["已中断","失败","运行中","队列中"].includes(j.status)?nav(report,"查看",""):"—";
    return [`<span class="mono">${E(j.id)}</span>`,
      (j.type==="strategy"?badge("策略","blue"):j.type==="selfcheck"?badge("自查","good"):"")+" "+E(j.title),
      E(j.file_count),`<span class="mono">${E(formatTime(j.created).replace("/","-"))}</span>`,
      escJoin([j.kind||"自动",j.rule_set||"—"]).replace(" · "," / "),verdict,badge(done?"完成":j.status,done?"good":j.status==="已中断"?"bad":null),operation];
  }),"jobs-table") : empty("暂无符合条件的任务。");
}
function capabilityGrid(items,offset=0) {
  return `<div class="cap-grid">${items.map(([title,summary,path,points=[]],i)=>`
    <a class="feature capability" href="#/${E(path)}">
      <div class="cap-meta"><span class="cap-number">${String(offset+i+1).padStart(2,"0")}</span><span class="cap-status">已支持</span></div>
      <h3>${E(title)}</h3><p>${E(summary)}</p>
      ${points.length?`<ul>${points.map(point=>`<li>${E(point)}</li>`).join("")}</ul>`:""}
      ${offset?`<span class="cap-link">进入${E(title)} →</span>`:""}
    </a>`).join("")}</div>`;
}
function homeBidStats(jobs,profiles) {
  const labels=["建议","谨慎","放弃"];
  const colors=["green","amber","red"];
  const counts=labels.map((word,i)=>jobs.filter(j=>i===0?/^建议/.test(j.summary?.strategy?.decision):j.summary?.strategy?.decision?.includes(word)).length);
  const denominator=Math.max(1,counts.reduce((a,b)=>a+b,0));
  return `<div class="stats four">
    <div class="stat"><span>分析项目</span><strong>${jobs.length}</strong></div>
    <div class="stat"><span>投标结论分布</span><div class="distribution-bar" aria-hidden="true">
      ${counts.map((n,i)=>`<i class="${colors[i]}" style="width:${n/denominator*100}%"></i>`).join("")}</div>
      <div class="distribution-labels">${labels.map((word,i)=>`<span class="${colors[i]}">${word} ${counts[i]}</span>`).join("")}</div></div>
    <div class="stat"><span>已分解任务</span><strong>${jobs.reduce((n,j)=>n+(j.summary?.task_count||0),0)}<small>项</small></strong></div>
    <div class="stat"><span>企业档案</span><strong>${profiles.length}<small>套</small></strong></div>
  </div>`;
}
async function homepage() {
  const [jobs,profiles,assets,rules]=await Promise.all([rec("jobs"),rec("profiles"),rec("assets"),rec("rules")]);
  const isBid=side==="bid";
  const analyses=jobs.filter(j=>j.type==="strategy");
  const audits=jobs.filter(j=>j.type==="compliance");
  const subset=isBid?analyses:jobs.filter(j=>j.type!=="strategy");
  const expired=assets.filter(a=>a.expires&&a.expires<new Date().toISOString().slice(0,10)).length;
  const path=isBid?"bidnew":"upload";
  const cta=isBid?"开始分析招标文件":"开始合规审查";
  const steps=isBid?["核心要求","得分重点","投标策略","大纲与分工"]:["解析文件","规则校核","语义兜底","人工复核"];
  const hero=`<section class="hero">
    <div class="hero-copy">
      <p class="eyeline">${isBid?"投标策略助手 · 乙方视角":"招标合规审查 · 甲方视角"}</p>
      <h1>${isBid?"投不投，怎么投，<em>先算清楚</em>":"招标文件发出前，<br><em>先过一遍合规</em>"}</h1>
      <p>${isBid?"把招标文件拆成硬门槛与得分项，对照企业档案估分，给出投标结论、文件大纲和倒排任务。":"对拟发的招标文件做规则与结构检查，输出违规定性、依据和整改建议，疑难问题交给人工复核。"}</p>
      <a href="#/${path}" class="button primary">${cta}${icon("arrow",14)}</a>
    </div>
    <ol class="hero-steps">${steps.map((label,i)=>`<li><i aria-hidden="true">0${i+1}</i><b>${label}</b></li>`).join("")}</ol>
  </section>`;
  const features=isBid?[
    ["核心要求提炼","拆解招标文件中的硬门槛、评分项、材料清单、响应格式和关键日期。","bidnew",
      ["资格门槛逐项核对","支持查看评分项、评审标准和材料形式","原文证据可回查"]],
    ["得分重点","逐项比对企业档案，给出预估得分区间和补救措施。","reports",
      ["识别高分区间和满分条件","标记易失分点","显示硬门槛判定"]],
    ["市场情报","搜集采购人、竞争对手和市场价格信息，支持查看来源。","news",
      ["仅搜索关键词出网","按配置的外部检索服务取数","保留来源和日期"]],
    ["投标策略","汇总得分、资格要件、企业证据及市场线索。","reports",
      ["投标建议和对应理由","优先行动可采纳","分开记录待确认项"]],
    ["投标文件大纲","按卷、章、节关联评分项与需附材料。","reports",
      ["支持关联评分项","需附材料按章节归集","人工增删改层级"]],
    ["专业任务分解","按大纲拆解任务并从递交截止日倒排。","reports",
      ["配置负责人和时间","任务状态同步甘特图","保留手工分配和状态"]]
  ]:[
    ["AI 语义兜底审查","补充规则以外的候选问题并送人工复核。","upload",["关注相似措辞","保留证据","人工确认"]],
    ["招标文件解析","定位文件、章节、页段与表格行。","parse",["支持多文件","提取重要条款","保留解析诊断"]],
    ["合规风险校核","应用词典匹配、特征规则和结构计算。","rules",["配置采购口径","按章节区分","输出规则依据"]],
    ["待人工处理","集中查看待复核线索与解析限制。","review-records",["候选对照原文","记录复核结论"]],
    ["审查报告导出","下载规则结果和修订对照表。","review-records",["Markdown、CSV、JSON","支持飞书连接"]],
    ["人工复核闭环","修订结论、备注并复查。","review-records",["确认、误报、待定","保留历史"]]
  ];
  const second=[
    ["标书查漏补缺","按招标要求清单核对投标稿中的证据。","selfcheck",["响应状态逐条判定","可回查原文和调整","支持修订稿复查"]],
    ["风险自动识别","复用风险台账识别本项目的风险。","risks",["分类、等级与专业筛选","列出应对措施","支持导入台账"]],
    ["投标资料检索","按分类与标签搜索资质、业绩、证书和技术材料。","library",["批量上传和版本回退","管理资料有效期","查看及下载原件"]],
    ["投标文件编制","按大纲分章节起草，编辑并导出。","reports",["待补项保留标记","核对章节覆盖","支持 DOCX 版式"]],
    ["权限与留痕","按项目与企业角色控制访问并记录操作。","audit",["权限分级","保留版本记录","日志支持完整性检查"]]
  ];
  const metric=isBid?homeBidStats(analyses,profiles):stats([
    ["累计审查任务",audits.length],["受审文件",audits.reduce((n,j)=>n+j.file_count,0),"份"],
    ["确定违规",audits.reduce((n,j)=>n+(j.summary?.compliance?.违规||0),0),"","high"],
    ["待人工处理",audits.reduce((n,j)=>n+(j.summary?.compliance?.待人工||0),0),"","mid"],
    ["规则库",rules.filter(r=>r.enabled).length,"条"]
  ]);
  return hero+metric+
    (isBid&&expired?nav("library",`⏰ 资料到期提醒：${expired} 份已过期，投标引用前请更新 ›`,"expiry-notice"):"")+
    section(isBid?"招标文件智能分析":"六项能力",capabilityGrid(features),nav(path,cta,"button small"),
      isBid?"六步：核心要求 → 得分重点 → 市场情报 → 投标策略 → 文件大纲 → 专业任务分解":"招标人视角：把拟发布的招标文件先审一遍")+
    (isBid?section("查漏补缺 · 风险识别 · 资料检索 · 文件编制",capabilityGrid(second,6),"","集中复查投标稿，复用风险与资料"):"")+
    section(isBid?"最近分析":"最近审查",jobTable(subset.slice(0,8)),nav(isBid?"reports":"review-records","全部记录","button small"))+
    section(isBid?"招标合规审查":"投标策略助手",`<p class="muted">${isBid?"切换招标视角，校核拟发布的招标文件。":"切换投标视角，分析收到的招标文件并分派任务。"}</p>`,
      btn(isBid?"进入招标合规审查 ›":"进入投标策略助手 ›",()=>swap(isBid?"tender":"bid")),
      isBid?"要发布的是自己写的招标文件？":"拿到的是别人发的招标文件？","cross");
}
function filePicker(id,title,sub,symbol="📦",compact=false) {
  return `<input id="${id}" type="file" multiple hidden>
    ${iconBtn("选择文件",()=>$("#"+id).click(),"drop"+(compact?" slim":""),
      `<span class="drop-icon" aria-hidden="true">${symbol}</span><strong>${E(title)}</strong>${sub?`<span class="drop-hint">${E(sub)}</span>`:""}`,
      ` data-drop="${id}" aria-describedby="${id}-list"`)}
    <div id="${id}-list" class="drop-files" aria-live="polite"></div>`;
}
function bindPicker(id,multiple=true) {
  const file=$("#"+id), region=$(`[data-drop="${id}"]`), list=$("#"+id+"-list");
  let selected=[];
  const paint=()=>{
    list.innerHTML=selected.map((f,i)=>`<div class="fileline"><div>${E(f.name)} <small class="muted">${formatSize(f.size)}</small></div>${btn("移除",()=>{selected.splice(i,1);paint();},"small")}</div>`).join("");
  };
  const add=files=>{selected=multiple?[...selected,...files].filter((f,i,a)=>a.findIndex(x=>x.name===f.name&&x.size===f.size)===i):[...files].slice(0,1);paint();};
  file.onchange=()=>{add(file.files);file.value="";};
  region.ondragover=e=>{e.preventDefault();region.classList.add("dragging");};
  region.ondragleave=()=>region.classList.remove("dragging");
  region.ondrop=e=>{e.preventDefault();region.classList.remove("dragging");add(e.dataTransfer.files);};
  return {files:()=>selected,add,clear:()=>{selected=[];paint();}};
}
function recentJobs(jobs,label,route) {
  if(!jobs.length)return "";
  return `<div class="recent-jobs"><span>${label}：</span>${jobs.slice(0,3).map(j=>
    `<a class="recent-job" href="#/report/${ID(j.id)}">${E(j.title)} <time datetime="${E(j.created)}">${E(formatTime(j.created).split(" ")[0].replace("/","-"))}</time></a>`).join("")}
    ${nav(route,"全部 ›","")}</div>`;
}
function analysisSwitch(name,label,description,checked=false) {
  return `<label class="analysis-switch"><span>${E(label)}</span><span><input type="checkbox" name="${name}" ${checked?"checked":""}><small>${E(description)}</small></span></label>`;
}
async function createForm(mode,source) {
  const jobs=await rec("jobs");
  const profiles=mode==="strategy"?await rec("profiles"):[];
  const available=jobs.filter(j=>j.type==="strategy"&&j.status==="已完成");
  const recent=jobs.filter(j=>j.type===mode);
  const isCheck=mode==="selfcheck";
  const review=mode==="compliance";
  const choose=btn("+ 选择文件",()=>$("#source-files").click(),"primary small");
  const submitLabel={strategy:"开始分析",compliance:"提交审查",selfcheck:"开始自查"}[mode];
  const submit=`<div class="row form-actions"><button class="primary" type="submit">${submitLabel}</button>
    ${review?btn("审查内置文件",button=>{
      if(!$("#reference-sample").value){toast("请先选择内置招标文件",true);$("#reference-sample").focus();return;}
      state.picker.clear();
      state.picker.add([new File(["项目名称：青鸟档案服务\n项目编号：DEMO-101\n第一章 招标公告\n预算：人民币 73,100 元。投标截止：2027年1月22日。\n第二章 资格条件\n投标人必须为本市注册的法人。不接受联合体。\n第三章 评标标准\n总分100分。服务方案40分；类似业绩30分；价格30分。\n第四章 采购需求\n★须交付青鸟清单，否则作无效投标。"],"青鸟自制样本.txt",{type:"text/plain"})]);
      button.form.requestSubmit();
    }):`<p role="status">${isCheck?"按要件逐条核对，完成后可从分析记录查看。":"提交后可离开本页，完成会通知。"}</p>`}</div>`;
  const tenderTypes=field("项目类型",select("kind",["自动","货物","工程","服务"])+`<small class="field-hint">留「自动」则按文件名判定</small>`);
  const drop=filePicker("source-files",
    isCheck?"把投标文件拖到这里":review?"把招标 / 磋商 / 谈判 / 征询文件拖到这里":"把招标 / 磋商 / 谈判文件拖到这里",
    isCheck?"支持 PDF / Word / 压缩包；扫描件会先做 OCR":"也可以点「选择文件」，或直接拖一个压缩包进来",
    isCheck?"✔":review?"📁":"📦");
  let content;
  if(review){
    const supported=["PDF（含扫描件识别）","Word .docx","Word 老格式 .doc","Excel .xlsx / .xls","txt / md","zip 压缩包","rar / 7z"];
    const fields=grid(4,field("项目名称",input("title","","用于报告抬头"))+tenderTypes+
      field("适用规则集",select("rule_set",["政府采购","依法必须招标","企业自主采购"])+`<small class="field-hint">企业自主采购的适用性问题进入人工复核。</small>`)+
      field("或选用内置招标文件",select("sample",[["","— 选择文件 —"],["demo","青鸟档案服务（示例）"]],"",'id="reference-sample"')));
    content=`<div class="upload-support"><strong>支持上传</strong><p>PDF / Word（.docx .doc）/ Excel（.xlsx .xls）/ 文本 / 压缩包。正文和附件可一次全选，单次最多 40 MB。</p>
      <div class="row">${supported.map(label=>badge(label)).join("")}</div></div>`+
      section("文件上传",drop+fields+submit+recentJobs(recent,"最近审查","review-records"),
        choose+btn("一键清除",()=>state.picker.clear(),"small"));
  }else if(isCheck){
    const control=select("source",[["","请选择已完成的分析"],...available.map(j=>[j.id,`${j.title}（${formatTime(j.created).split(" ")[0].replace("/","-")}）`])],
      source||available[0]?.id||"");
    content=section("① 要件来源",`<div class="row">${field("对照分析",control)}${btn("看这次分析 ›",()=>{
      const id=$("#job-form").elements.source.value;
      if(id)go("report/"+ID(id));else $("#job-form").elements.source.focus();
    },"plain")}</div><p class="reference-hint">清单包含资格门槛、评分项、材料、格式、实质条款、否决条款和常见形式要求。</p>`,
      "","从已完成的投标分析取招标要求清单")+
      section("② 投标文件",drop+submit+recentJobs(recent,"最近自查","reports"),choose,"上传正本、商务卷、技术卷和附件");
  }else{
    content=section("① 项目招标文件",drop+field("项目名称",input("title","","留空则取文件名")),choose,"正文 + 附件可一起拖入，支持压缩包 / 扫描件")+
      section("② 企业档案 与 ③ 本项目补充",grid(2,
        `<div><p class="reference-hint">企业档案</p><div class="profile-box">
          ${field("以此主体投标：",select("profile",profiles.map(x=>[x.id,x.title]),profiles[0]?.id))}
          ${nav("library/profile","编辑档案 ›","")}
        </div></div><div>${field("本项目补充（可选）",text("supplement","","本项目的优劣势、报价底线、联合体或分包意向，可直接填写或上传补充文件。",5))}
          ${filePicker("supplement-files","拖入补充文件（可多份）或点击选择","","",true)}</div>`),
        "","档案一次配置长期复用；补充内容仅用于当前项目")+
      section("④ 分析选项",`<div class="job-options">
        ${analysisSwitch("intel","联网收集市场情报","采购人历史中标、在位供应商、竞争对手、市场价和法规；仅搜索关键词出网。",true)}
        ${analysisSwitch("pricing","生成报价策略","涉及报价测算，默认关闭。")}
      </div>${submit}${recentJobs(recent,"最近分析","reports")}`);
  }
  return {html:`<form id="job-form" class="job-form">${content}</form>`,mount:()=>{
    const f=$("#job-form");
    state.picker=bindPicker("source-files");
    const extras=mode==="strategy"?bindPicker("supplement-files"):null;
    f.onsubmit=async event=>{
      event.preventDefault();
      const files=state.picker.files();
      const submitButton=$("button[type=submit]",f);
      if(!files.length){toast("请先选择文件",true);$("[data-drop=source-files]").focus();return;}
      if(isCheck&&!f.source.value){toast("请确认对照分析",true);f.source.focus();return;}
      submitButton.disabled=true;
      try{
        const data=new FormData(f);
        files.forEach(file=>data.append("files",file));
        extras?.files().forEach(file=>data.append("supplements",file));
        data.set("type",mode);
        data.set("intel",String(f.elements.intel?.checked||false));
        data.set("pricing",String(f.elements.pricing?.checked||false));
        const created=await post("/jobs",data);
        go("report/"+created.id);
      }catch(err){toast(err.message,true);}
      finally{submitButton.disabled=false;}
    };
  }};
}
async function recordsScreen(kind) {
  const review=kind==="review";
  const jobs=(await rec("jobs")).filter(j=>review?j.type!=="strategy":j.type!=="compliance");
  const title=review?"审查记录":"分析记录";
  let projectKind="";
  const sync=()=>{
    const status=$("#record-status")?.value || "";
    const search=$("#job-search").value;
    const shown=filtered(jobs,search).filter(j=>(!status||j.status===status)&&(!projectKind||(j.kind||"自动")===projectKind));
    $("#record-count").textContent=`${shown.length} 条`;
    $("#record-list").innerHTML=jobTable(shown);
  };
  const chips=[["","全部"],...["自动","服务","货物","工程"].map(x=>[x,x])].map(([value,label])=>
    btn(label,el=>{
      projectKind=value;
      $$(".kind-options button").forEach(button=>{
        button.classList.toggle("active",el===button);
        button.setAttribute("aria-pressed",String(el===button));
      });
      sync();
    },`pill ${value?"":"active"}`,` aria-pressed="${!value}"`)).join("");
  return {html:section(title,
    `<div class="filterbar"><input id="job-search" type="search" aria-label="搜索任务" placeholder="按项目名或编号搜索">
      <div class="kind-options">${chips}</div>
      ${select("status",[["","全部状态"],"队列中","运行中","已完成","失败","已中断"],"",
        `class="record-status-filter" id="record-status" aria-label="任务状态" data-change="${hook(sync)}"`)}
    </div><div id="record-list">${jobTable(jobs)}</div>`,
    nav(review?"upload":"bidnew",review?"新建合规审查":"新建投标分析","button primary"),`${jobs.length} 条`,"records"),
    mount:()=>{
      $("#job-search").oninput=sync;
      $(".records .section-title small").id="record-count";
      $("#record-count").setAttribute("role","status");
    }};
}
function exportButton(job,kind,label) {
  return btn(label,()=>download(`/jobs/${job.id}/export/${kind}`,job.title+"."+kind));
}
function evidence(job,ref) {
  const target=job.result.parts.find(p=>p.id===ref);
  if(!target){toast("无可定位原文",true);return;}
  showDialog("原文证据",`<p>${E(target.file)} · ${E(target.section)} · ${target.page?"第 "+target.page+" 页":target.cell?E(target.cell):"第 "+target.line+" 段"}</p>${pre(target.text)}`,
    null);
}
function refBtn(job,ref) {
  return ref?btn(ref,()=>evidence(job,ref),"small"):"—";
}
function revise(job,target,finding,initial="") {
  const file=job.result.parts.find(p=>p.id===target);
  if(!file&&!job.files.length){toast("没有可修订文件",true);return;}
  const previous=job.result.revisions?.filter(x=>x.part===(target || "")).at(-1);
  showDialog(target?"编辑原文副本":"在文件末尾补充响应",
    (file?notice(file.file+" · "+(file.page?"第 "+file.page+" 页":"段 "+file.line)):"")+
    field("修订内容",text("text",previous?.text||initial||file?.text||"","按已核实信息填写",10)),async form=>{
      if(!String(form.get("text")).trim())throw Error("请输入修订内容");
      await jobAct(job.id,"revision",{text:form.get("text"),part:target||"",file:file?.document||job.files[0].id,finding});
      toast("项目副本已保存");await draw();
    },"保存副本");
}
function reportMetric(label,value,detail="",kind="number") {
  return `<div class="report-metric"><span>${E(label)}</span>${kind==="text"?`<div class="metric-tag">${value}</div>`:`<strong>${value}</strong>`}${detail}</div>`;
}
function reportHeader(job,metrics="",note="") {
  const facts=job.result.facts;
  const exports=(job.type==="strategy"?exportButton(job,"docx","Word 报告")+exportButton(job,"pdf","PDF 报告")+exportButton(job,"xlsx","任务 Excel"):"")+
    exportButton(job,"md","Markdown")+(job.type==="strategy"?btn("写入飞书",()=>sendFeishu(job)):"");
  return `<header class="section report-heading">
    <div class="report-head-inner">
      <div class="report-head-title">${badge(modeLabels[job.type],"blue")}<h1>${E(job.title)}</h1></div>
      <div class="row report-meta">
        ${facts.buyer?`<span>采购人 <b>${E(facts.buyer)}</b></span>`:""}
        <span>${E(facts.method||"默认")}</span>
        ${facts.deadline?`<span>${facts.deadline_status?.startsWith("最早")?"最早标段截止":"递交截止"} <b>${E(facts.deadline)}</b></span>`:""}
        <span>生成 <time datetime="${E(job.created)}">${E(formatTime(job.created).replace("/","-"))}</time></span>
        ${tools(exports)}
      </div>
    </div>
    ${metrics?`<div class="section-body"><div class="report-summary">${metrics}</div>${note?`<p class="report-summary-note">${E(note)}</p>`:""}</div>`:""}
  </header>`;
}
function sendFeishu(job) {
  showDialog("写入飞书",notice("将把这份报告发布为飞书云文档。请确认当前项目内容允许发送给已配置的企业应用。"),async()=>{
    const result=await jobAct(job.id,"feishu");
    setTimeout(()=>showDialog("飞书回执",
      (result.status==="待确认"?notice(result.detail||"远端写入状态未知（待确认），请核对云文档后再决定是否补写，避免重复段落。","warn"):"")+
      (result.url?`<a target="_blank" rel="noopener" href="${E(result.url)}">打开已创建文档</a>`:"")),0);
  },"确认写入");
}
function runProgress(job) {
  const live=["运行中","队列中"].includes(job.status);
  const stage = job.type==="strategy"?["收件解析","要件提取","得分矩阵","网络情报","投标策略","大纲分工"]:
    ["收件解包","解析路由","规则校核","证据核对","汇总报告"];
  if(live)poll=setTimeout(()=>draw(),950);
  return section(job.title,badge(job.status)+notice(job.stage||job.status)+
    `<div class="flow">${stage.map((x,i)=>`<span class="${i<job.events?.length?"done":""}">${E(x)}</span>`).join(" → ")}</div>`+
    (job.error?notice(job.error,"bad"):"")+
    (job.events?.length?table(["时间","步骤"],job.events.map(x=>[E(formatTime(x.time)),E(x.label)])):""),
    btn("完整流程图",()=>showDialog("处理流程",`<div class="flow">${stage.map((step,i)=>`<span class="${i<job.events?.length?"done":""}">${E(step)}</span>`).join(" → ")}</div>`))+
    nav(job.type==="compliance"?"upload":job.type==="selfcheck"?"selfcheck":"bidnew","再提交一份","button")+
    (["失败","已中断"].includes(job.status)?btn("重试",async()=>{await jobAct(job.id,"retry");await draw();},"primary"):""));
}
function factsBlock(result) {
  const ld=result.facts.lot_details||{};
  const lotEntries=Object.entries(ld);
  const scoped=key=>{
    const read=x=>x[key]||x[key+"_status"]||"—";
    if(lotEntries.length>1 && lotEntries.some(([,v])=>v[key]||v[key+"_status"])){
      return lotEntries.map(([name,v])=>name+"："+read(v)).join(" / ");
    }
    return read(result.facts);
  };
  const labels=[
    ["项目",result.facts.project],["采购人",result.facts.buyer],["代理机构",result.facts.agency],["采购方式",result.facts.method||"默认"],
    ["预算",scoped("budget")],["最高限价",scoped("ceiling")],
    ["地点",result.facts.location],["服务期 / 工期",result.facts.duration],["保证金",scoped("deposit")],
    ["文件发出",result.facts.published],
    ["递交截止",scoped("deadline")],["开标时间",scoped("opening")],
    ["★条款数",result.requirements?.filter(x=>x.mandatory).length],
    ["评分合计",result.facts.score_status || (lotEntries.length>1?lotEntries.map(([k,v])=>`${k}:${v.score_total??"—"}`).join(" / "):result.strategy?.total)],
    ["项目编号",result.facts.number]
  ];
  return `<div class="facts-card"><dl class="document-facts">${labels.map(([label,value])=>
    `<div><dt>${E(label)}</dt><dd>${E(value ?? "—")||"—"}</dd></div>`).join("")}</dl></div>`;
}
function core(job) {
  const r=job.result;
  return factsBlock(r)+section("资格与实质性要求",r.qualifications.length?
    table(["编号","要求","判定","依据","原文"],r.qualifications.map(q=>[E(q.id),E(q.text),badge(q.status),E(q.reason),refBtn(job,q.evidence)])):empty("无已识别资格门槛。"))+
    section("核心要件",table(["编号","类别","要求","原文"],r.requirements.map(x=>[E(x.id),badge(x.kind)+(x.lot&&x.lot!=="通用"?" "+badge(x.lot,"blue"):""),E(x.text)+(x.mandatory?" "+badge("实质性","bad"):""),refBtn(job,x.evidence)])))+
    section("评分项及时间线",table(["编号","标段","评分项","分值","标准","原文"],r.scores.map(x=>[E(x.id),badge(x.lot||"通用"),E(x.text),x.points,E(x.criteria),refBtn(job,x.evidence)])))+
    section("摘录来源诊断",grid(3,r.sections.map(s=>`<div class="feature"><strong>${E(s.name)}</strong><p>${E(s.zone)} 区 · ${r.parts.filter(x=>x.section===s.name).length} 个片段</p>${refBtn(job,s.evidence)}</div>`).join(""))+
      r.notes.map(x=>notice(x,"warn")).join(""));
}
function scoreScreen(job) {
  const r=job.result;
  const order=[...r.matrix].sort((a,b)=>b.points-a.points);
  const losses=[...order].sort((a,b)=>(b.points-b.low)-(a.points-a.low)).slice(0,4);
  return grid(2,section("高分区间",order.slice(0,4).map(x=>notice(`${x.lot&&x.lot!=="通用"?"["+x.lot+"] ":""}${x.text} · ${x.points} 分`)).join("")||empty("无明确评分项。"))+
    section("易失分点",losses.map(x=>notice(`${x.lot&&x.lot!=="通用"?"["+x.lot+"] ":""}${x.text} · 最多差 ${x.points-x.low} 分`,"warn")).join("")||empty("暂无分值差额。")))+
    section("评分表与预计得分",table(["标段","评分项","分值","类型","标准","预计得分","依据 / 差距"],order.map(x=>[
      badge(x.lot||"通用"),E(x.text),x.points,badge(x.category),E(x.criteria)+" "+refBtn(job,x.evidence),E(x.low+"–"+x.high),E(x.reason)+(x.references.length?`<p>${escJoin(x.references)}</p>`:"")
    ])));
}
function safeLink(url,label) {return /^https?:\/\//i.test(url)?`<a href="${E(url)}" target="_blank" rel="noopener noreferrer">${E(label)}</a>`:E(label);}
function intelScreen(r) {
  const lanes=["全部","历史同类项目","在位供应商","竞争情报","市场价","行业与政策","公告与风险"];
  const selected=state.intelLane||"全部";
  const items=r.intel.filter(x=>selected==="全部"||x.lanes?.includes(selected));
  return section("市场情报",notice(r.intel_status,r.intel.length?"":"warn")+
    tabs(lanes,selected,lane=>{state.intelLane=lane;draw();})+
    (items.length?table(["标题","日期","来源","取得内容","分类"],items.map(x=>[
      safeLink(x.url,x.title),E(x.date),E(x.source),badge(x.level),escJoin(x.lanes||[])
    ])):empty("当前分类暂无可核实的市场来源。")));
}
function strategyScreen(job) {
  const r=job.result;
  return section("投标策略",notice(r.strategy.summary)+`<h3>${E(r.strategy.decision)}</h3>`+
    (r.strategy.model?pre(r.strategy.model):"")+
    r.strategy.actions.map((x,i)=>`<div class="fileline"><span>${E(x)} ${r.actions[i]?badge(r.actions[i]):""}</span><div class="row">${["采纳","不采纳"].map(v=>btn(v,async()=>{await jobAct(job.id,"decision",{id:i,value:v});await draw();},"small")).join("")}</div></div>`).join(""));
}
function outlineScreen(job) {
  const r=job.result;
  const nodes=r.outline;
  const form=()=>{
    const edits=nodes.map(n=>`<div class="fileline"><div style="width:68%">${input("title-"+n.id,n.title)}</div>${select("level-"+n.id,[1,2,3],n.level)}${select("role-"+n.id,positions,n.role)}${check("remove-"+n.id,"移除")}</div>`).join("");
    showDialog("编辑大纲",edits+field("新增章节",input("new","","留空则不新增"))+field("新增章节专业",select("new-role",positions)),
      async f=>{
        const updated=nodes.filter(n=>!f.has("remove-"+n.id)).map(n=>({...n,title:String(f.get("title-"+n.id)).trim()||n.title,
          level:Number(f.get("level-"+n.id)),role:f.get("role-"+n.id)}));
        if(String(f.get("new")).trim())updated.push({id:uuid(),title:f.get("new"),level:3,role:f.get("new-role"),links:[],score:0});
        await jobAct(job.id,"outline",{nodes:updated});toast("大纲已保存，任务已重算");await draw();
      });
  };
  const chapterList=`<div class="outline-cards">${nodes.map(n=>`
    <article class="outline-node depth-${Number(n.level)}">
      <div class="row">
        <span class="outline-number mono">${E(n.id)}</span><strong>${E(n.title)}</strong>
        ${badge(["","卷","章","节"][n.level])}${n.role?badge(n.role,"blue"):""}${n.score?badge(n.score+" 分","good"):""}
      </div>
      ${n.links?.length?`<p class="reference-hint">要求映射　${escJoin(n.links)}</p>`:""}
    </article>`).join("")}</div>`;
  return section("投标大纲",chapterList||empty("暂无大纲条目。"),btn("编辑大纲",form),`${nodes.length} 个条目`);
}
function taskScreen(job,gantt) {
  const r=job.result, f=state.taskFilter;
  const members=boot.members.filter(m=>m.status!=="停用").map(m=>[m.id,m.title]);
  const list=r.tasks.filter(t=>(!f.role||f.role===t.role)&&(!f.state||f.state===t.status)&&(!f.owner||f.owner===t.owner||f.owner==="unassigned"&&!t.owner));
  if(f.sort==="date")list.sort((a,b)=>b.offset-a.offset);
  if(f.sort==="id")list.sort((a,b)=>a.id.localeCompare(b.id,"zh", {numeric:true}));
  const set=key=>value=>{state.taskFilter[key]=value;draw();};
  const counts=["已完成","进行中","未开始"].map(s=>[s,r.tasks.filter(t=>t.status===s).length]);
  const change=(task,data)=>jobAct(job.id,"task",{id:task.id,...data}).then(()=>draw());
  const actions=gantt?"":tools(choiceInput("批量指派","",[["","选择负责人"],...members],value=>{state.mass=value;})+
    btn("指派筛选结果",async()=>{if(!state.mass)throw Error("请选择负责人");await jobAct(job.id,"assign",{ids:list.map(t=>t.id),owner:state.mass});await draw();})+
    btn("推送给责任人",()=>showDialog("推送任务",notice("向本项目当前责任人发送站内任务通知。"),async()=>{
      const response=await jobAct(job.id,"push");toast(`已通知 ${response.count} 名责任人`);
    },"确认推送")));
  const span=Math.max(1,...r.tasks.map(t=>t.offset+t.duration));
  return stats([["全部",r.tasks.length],...counts])+section(gantt?"进度甘特图":"任务分解",
    tools(choiceInput("责任专业",f.role,[["","全部专业"],...positions],set("role"))+
      choiceInput("负责人",f.owner,[["","全部负责人"],["unassigned","未指派"],...members],set("owner"))+
      choiceInput("状态",f.state,[["","全部状态"],"已完成","进行中","未开始"],set("state"))+
      choiceInput("排序",f.sort,[["","按大纲章节"],["date","按截止日期"],["id","按编号"]],set("sort")))+
    notice(Object.keys(r.facts.lot_details||{}).length>1?"各标段按各自截止时间倒排，未确认日期使用相对天数。":r.facts.deadline?"以 "+r.facts.deadline+" 为递交截止倒排。":"未确认递交日期，使用相对天数。")+
    r.tasks.filter(t=>t.schedule_warning).map(t=>notice(t.title+" · "+t.schedule_warning,"warn")).join("")+
    actions+(gantt?table(["任务","开始","截止","进度"],list.map(t=>[E(t.title),E(t.start),E(t.due),
      `<div class="gantt"><div class="bar ${t.status==="已完成"?"good":t.status==="进行中"?"warn":""}" aria-label="${E(t.status)}" style="margin-left:${Math.max(0,100-(t.offset+t.duration)*100/span)}%;width:${t.duration*100/span}%"></div></div>`
    ])):table(["编号","任务","专业","负责人","开始","截止","状态","依赖"],list.map(t=>[
      E(t.id),E(t.title),E(t.role),choiceInput("负责人",t.owner,[["","未指派"],...members],value=>change(t,{owner:value})),
      E(t.start),`<input type="text" size="10" value="${E(t.due)}" aria-label="截止" data-change="${hook(el=>change(t,{due:el.value}))}">`,
      choiceInput("状态",t.status,["未开始","进行中","已完成"],value=>change(t,{status:value})),escJoin(t.depends)
    ]))));
}
function riskResults(job) {
  const risks=job.result.risks;
  return section("项目风险识别",listFilter(filteredRows=>filteredRows.length?table(["风险","原文依据","类别","等级","责任专业","应对"],filteredRows.map(r=>[
    E(r.title),E(r.excerpt)+" "+refBtn(job,r.evidence),E(r.category),badge(r.severity),E(r.role),E(r.remedy)
  ])):empty("暂无匹配风险。"),risks),nav("risks","维护风险台账","button"));
}
async function recommendScreen(job) {
  const matches=job.result.recommendations;
  return section("按章节推荐投标资料",matches.length?matches.map(m=>`<div class="feature"><h3>${E(m.node)}</h3>${m.items.map(a=>`<div class="fileline"><span>${E(a.title)} · ${E(a.category)}</span>${btn("预览与引用",async()=>{
    const assets=await rec("assets"),item=assets.find(x=>x.id===a.id);
    if(!item)throw Error("当前身份无法查看此资料");
    assetPreview(item);
  },"small")}</div>`).join("")}</div>`).join(""):empty("当前企业资料中没有适用的推荐。"),nav("library","打开资料库","button"));
}
async function draftScreen(job) {
  const draft=job.result.draft;
  if(job.draft_status==="生成中")poll=setTimeout(draw,1200);
  const begin=(all=false,section="")=>jobAct(job.id,"draft",{all,section}).then(()=>draw());
  const choose=async()=>{
    const templates=await rec("templates");
    showDialog("选择客户版式模板",field("模板",select("template",[["","系统版式 / 默认模板"],...templates.map(t=>[t.id,t.title])],job.template||"")),
      async f=>{await jobAct(job.id,"template",{template:f.get("template")});toast("已保存版式");await draw();});
  };
  if(!draft.length){
    return section("投标初稿",notice(job.draft_status==="生成中"?"正在按大纲分章生成…":job.draft_status==="失败"?"生成失败，可重试":"按已确认的大纲生成逐节底稿。报价、资质和签章须提供证据。"),
      btn("生成投标初稿",()=>begin(),"primary",job.draft_status==="生成中"?" disabled":"")+chooseButton()+nav("selfcheck/"+job.id,"上传已有投标文件自查","button"));
  }
  function chooseButton(){return btn("选择客户版式模板",choose);}
  const selected=draft.find(d=>d.id===state.section)||draft[0];
  const present=new Set(draft.flatMap(d=>d.links));
  const cover=job.result.requirements.concat(job.result.scores);
  const saveDraft=async()=>{
    const value=$("#draft-body")?.value;
    if(value!==undefined){
      await jobAct(job.id,"savedraft",{sections:{[selected.id]:value}});toast("本章已保存");await draw();
    }
  };
  return section("投标初稿",notice(`${job.draft_status||"待核验"} · 已生成 ${draft.length} 章 · ${draft.filter(x=>!x.issues?.length).length} 章无待核验提示`)+
    tools(btn("继续生成未生成章节",()=>begin())+btn("重新生成全部",()=>showDialog("重新生成",notice("将用重新生成的底稿覆盖当前章节。","warn"),()=>begin(true),"确认重生成"))+
      exportButton(job,"draft","导出 Word 初稿")+nav("office/"+job.id+"/draft","打开 Office 工作区","button")+chooseButton()+
      btn("关联当前招标要求自查",async()=>{const created=await jobAct(job.id,"draftcheck");go("report/"+created.id);})+
      nav("selfcheck/"+job.id,"上传已有投标文件自查","button"))+
    `<div class="detail-grid"><div class="minor-nav"><strong>文档目录</strong>${draft.map(s=>btn(s.id+" "+s.title,()=>{state.section=s.id;draw();},s.id===selected.id?"active":"")).join("")}</div><div>
      <h3>${E(selected.id+" "+selected.title)} ${badge(selected.status)}</h3>
      ${tools(["加粗","标题","正文","编号","插入表格"].map((l,i)=>btn(l,()=>{
        const area=$("#draft-body");const a=area.selectionStart,b=area.selectionEnd;
        const wrappers=[["**","**"],["## ",""],["\n","\n"],["1. ",""],["| 项目 | 内容 |\n| --- | --- |\n| "," | |"]];
        const [p,s]=wrappers[i];area.setRangeText(p+area.value.slice(a,b)+s,a,b,"end");area.focus();
      },"small")).join("")+btn("分页预览",()=>showDialog("章节预览",pre($("#draft-body").value))))}
      <div class="office"><textarea id="draft-body" aria-label="本章正文">${E(selected.text)}</textarea></div>
      ${tools(btn("保存本章",saveDraft,"primary")+btn("保存全部修改",saveDraft)+btn("重新生成本章",()=>begin(false,selected.id)))}
      ${section("本章待补检查",selected.issues?.length?selected.issues.map(x=>notice(x,"warn")).join(""):notice("无已知检查提示。"))}
    </div></div>`+section("全稿要求覆盖",table(["要求","映射","来源"],cover.map(x=>[E(x.id+" "+x.text),badge(present.has(x.id)?"已关联":"未覆盖"),refBtn(job,x.evidence)]))));
}
const reportTabs=[["core","核心要求"],["score","得分重点"],["intel","市场情报"],["strategy","投标策略"],["outline","投标大纲"],
  ["tasks","任务分解"],["gantt","进度甘特图"],["risk","风险识别"],["recommend","资料推荐"],["draft","投标初稿"]];
async function strategyReport(job) {
  const r=job.result;
  const name=state.tab||"core";
  const map={core,score:scoreScreen,intel:j=>intelScreen(j.result),strategy:strategyScreen,outline:outlineScreen,tasks:j=>taskScreen(j,false),
    gantt:j=>taskScreen(j,true),risk:riskResults,recommend:recommendScreen,draft:draftScreen};
  const s=r.strategy;
  const scopedMatrix=s.primary_lot?r.matrix.filter(x=>(x.lot||"通用")===s.primary_lot):r.matrix;
  const groups=[
    ["档案项",scopedMatrix.filter(x=>x.category==="档案")],
    ["方案项可争取",scopedMatrix.filter(x=>x.category==="方案")]
  ];
  const gates=[
    ["✓",r.qualifications.filter(x=>x.status==="通过").length,"good"],
    ["×",r.qualifications.filter(x=>x.status==="不通过").length,"bad"],
    ["?",r.qualifications.filter(x=>x.status==="待确认").length,"warn"],
    ["承",r.qualifications.filter(x=>x.status==="需承诺").length,"blue"]
  ];
  const metrics=reportMetric("投标结论",badge(s.decision),"","text")+
    reportMetric(s.primary_lot?`预计得分（${s.primary_lot}）` :"预计得分",r.facts.score_status?"待核":`${E(s.low)} – ${E(s.high)}<small> / ${E(s.total)}</small>`,
      (s.lot_scores && Object.keys(s.lot_scores).length>1 ? `<div>分包：${Object.entries(s.lot_scores).map(([k,v])=>`${E(k)} ${E(v.low)}–${E(v.high)}/${E(v.total)}`).join(" · ")}</div>` : "")+
      groups.filter(([,items])=>items.length).map(([label,items])=>{
        const sum=key=>items.reduce((n,x)=>n+(Number(x[key])||0),0);
        return `<div>${label} ${sum("low")}–${sum("high")} / ${sum("points")}</div>`;
      }).join(""))+
    reportMetric("硬门槛",gates.map(([label,count,tone])=>badge(label+" "+count,tone)).join(" "),"","text")+
    reportMetric("情报来源",`${r.intel.length}<small> 条</small>`)+
    reportMetric("大纲 / 任务",`${r.outline.length}<small> 节 </small>${r.tasks.length}<small> 项</small>`);
  const sizes={core:r.requirements.length,score:r.matrix.length,intel:r.intel.length,outline:r.outline.length,tasks:r.tasks.length};
  return reportHeader(job,metrics,"要件可回查原文；情报附来源；得分预估与投标建议需人工确认。")+
    `<section class="section report-panel"><div class="report-tabs">
      ${tabs(reportTabs.map(([key,label])=>[key,label,sizes[key]]),name,key=>{state.tab=key;draw();})}</div>
      <div class="report-panel-body">${await (map[name]||core)(job)}</div></section>`;
}
function complianceReport(job) {
  const r=job.result;
  const high=r.findings.filter(x=>x.severity==="高" && effectiveVerdict(x)!=="误报").length;
  const definite=r.findings.filter(x=>effectiveVerdict(x)==="确定违规");
  const manual=r.findings.filter(x=>effectiveVerdict(x)==="待人工");
  const falsePos=r.findings.filter(x=>effectiveVerdict(x)==="误报");
  const tab=state.tab||"definite";
  const review = (item,status)=>showDialog("人工复核",notice(item.title+" · "+status)+field("复核意见",text("note",item.note)),async f=>{
    await jobAct(job.id,"review",{id:item.id,review:status,note:f.get("note")});toast("已记录复核");await draw();
  },"提交复核");
  const hits=list=>list.length?list.map(x=>`<article class="finding-card ${x.severity==="高"?"high":x.severity==="中"?"medium":""}">
    <div class="row"><h3>${E(x.title)} · ${E(x.id)}</h3>${x.lot&&x.lot!=="通用"?badge(x.lot,"blue"):""}${badge(x.severity)}${badge("初判:"+x.verdict)}${x.review?badge("复核:"+x.review,"good"):""}</div>
    <div class="row reference-hint"><span class="mono">${E(x.rule+" · "+x.layer)}</span>
      ${refBtn(job,x.evidence)}${btn("在线修改",()=>revise(job,x.evidence,x.id),"small")}</div>
    <p class="reference-hint">${E(x.reason)}</p>${pre(x.match)}
    <p class="finding-fix"><strong>整改建议</strong>　${E(x.remedy)}</p>
    <p class="reference-hint"><strong>规则依据</strong>　${E(x.basis)}</p>
    ${x.note?notice("复核意见："+x.note):""}${x.revision?notice("修订建议："+x.revision):""}
    <div class="row finding-review">${["确认违规","误报","待定"].map(s=>btn(s,()=>review(x,s),`small ${x.review===s?"active":""}`)).join("")}</div>
  </article>`).join(""):empty("当前分类无条目。");
  const exports = ()=>section("审查报告导出",tools(exportButton(job,"md","下载审查报告 Markdown")+exportButton(job,"csv","下载问题清单 CSV")+
    exportButton(job,"json","下载完整结果 JSON")+exportButton(job,"revision","修订对照表")+btn("批量生成合规文本",async()=>{
      await jobAct(job.id,"reviseall");toast("修订对照表已更新，可下载");await draw();
    })+btn("写入飞书",()=>sendFeishu(job)))+fileCards(job));
  const variants={definite:()=>hits(definite),manual:()=>hits(manual)+section("需人工处理的文件",r.notes.map(n=>notice(n,"warn")).join("")||empty("解析器未记录文件错误。")),
    falsepos:()=>hits(falsePos),all:()=>hits(r.findings),files:()=>section("文件与解析",fileCards(job),nav("parse/"+job.id,"查看招标解析","button")),export:exports};
  const metrics=reportMetric("风险总数",String(r.findings.length))+
    reportMetric("有效违规",String(definite.length))+reportMetric("待人工处理",String(manual.length))+
    reportMetric("已排除误报",String(falsePos.length))+reportMetric("高风险",String(high));
  return reportHeader(job,metrics,"采购规则集："+job.rule_set+" · 片段 "+r.parts.length)+
    `<section class="section report-panel">${tabs([["definite","审查结论",definite.length],["manual","待人工处理",manual.length],
      ["falsepos","误报",falsePos.length],["all","全部命中",r.findings.length],["files","文件与解析"],["export","导出"]],tab,k=>{state.tab=k;draw();})}
      <div class="report-panel-body">${(variants[tab]||variants.definite)()}</div>
    </section>`;
}
function selfcheckReport(job) {
  const r=job.result;
  const checks=r.checks;
  const category=state.tab||"全部";
  const items=checks.filter(c=>category==="全部"||c.kind===category);
  const states=["已响应","弱响应","未响应","待确认","不适用"];
  const scores=checks.filter(c=>c.kind==="评分项");
  const total=scores.reduce((s,q)=>s+q.points,0);
  const points=scores.reduce((s,q)=>s+(q.estimate||0),0);
  const work=checks.filter(q=>!["已响应","不适用"].includes(q.status));
  const link=nav("report/"+r.source,r.source_title||"查看来源分析","");
  const fix=q=>revise(job,q.response,null,q.response?"":q.text+"\n【待补：经核实的响应或材料】");
  return reportHeader(job)+section("结论",`<p>对照分析　${link}</p>${notice(`待处理 ${work.length} 项 · 已记录 ${r.revisions?.length||0} 次修改 · 已能估算 ${points} / ${total} 分`)}`+
    work.slice(0,5).map(q=>`<div class="fileline"><span>${badge(q.status)} ${E(q.kind+" · "+q.text)}</span>${btn(q.response?"去修改":"去新增",()=>fix(q),"small")}</div>`).join(""))+
    stats([["检查项",checks.length],...states.map(s=>[s,checks.filter(c=>c.status===s).length])])+
    section("逐条检查清单",tabs(["全部",...new Set(checks.map(c=>c.kind))],category,k=>{state.tab=k;draw();})+
      table(["状态","标段","类别","招标要求","预计","响应证据","处理"],items.map(q=>[
        badge(q.status),badge(q.lot||"通用"),E(q.kind),E(q.text),q.points?E((q.estimate??"—")+" / "+q.points):"—",refBtn(job,q.response),
        ["已响应","不适用"].includes(q.status)?"—":btn(q.response?"去修改":"去新增",()=>fix(q),"small")
      ])))+section("投标文件与修订副本",fileCards(job),nav("selfcheck/"+r.source,"上传修订稿复查","button"));
}
function fileCards(job) {
  return table(["项目文件","大小","工作区","下载"],job.files.map(f=>[
    E(f.name),formatSize(f.bytes),nav(`office/${job.id}/${f.id}`,"Office 编辑","button small"),
    btn("原件",()=>download(`/jobs/${job.id}/original/${f.id}`,f.name),"small")+
      (job.result.revisions?.some(x=>x.file===f.id)?btn("修订稿",()=>download(`/jobs/${job.id}/original/${f.id}?edited=true`,f.name),"small"):"")
  ]));
}
async function reportScreen(key) {
  const job=await get("/jobs/"+ID(key));
  if(job.status!=="已完成")return runProgress(job);
  if(job.type==="strategy")return strategyReport(job);
  if(job.type==="compliance")return complianceReport(job);
  return selfcheckReport(job);
}
async function parseScreen(key) {
  if(!key)return section("招标解析",jobTable((await rec("jobs")).filter(j=>j.type==="compliance")),"","选择已有项目查看章节和原文片段。");
  const job=await get("/jobs/"+ID(key));
  if(job.status!=="已完成")return runProgress(job);
  const r=job.result;
  return section("招标解析 · "+job.title,stats([["解析片段",r.parts.length],["章节",r.sections.length],["资格与材料",r.requirements.length]])+
    factsBlock(r)+r.notes.map(x=>notice(x,"warn")).join(""),nav("report/"+job.id,"返回报告","button"))+
    section("章节骨架",r.sections.length?table(["分区","章节","锚点"],r.sections.map(x=>[badge(x.zone),E(x.name),refBtn(job,x.evidence)])):empty("未识别章节标题。"))+
    section("原文片段",listFilter(items=>table(["编号","文件 / 位置","内容","操作"],items.slice(0,450).map(p=>[
      E(p.id),E(p.file)+(p.page?" 第 "+p.page+" 页":p.cell?" "+E(p.cell):" · "+p.line),`<span class="sample">${E(p.text.slice(0,500))}</span>`,refBtn(job,p.id)
    ])),r.parts));
}
async function officeScreen(key,file) {
  const job=await get("/jobs/"+ID(key));
  if(job.status!=="已完成")return runProgress(job);
  const draft=file==="draft";
  const r=job.result;
  const fileMeta=job.files.find(f=>f.id===file);
  if(!draft&&!fileMeta)throw Error("文件不存在");
  const parts=draft?r.draft:r.parts.filter(p=>p.document===file);
  if(!parts.length)return section("文档编辑",empty("此文件暂时没有可编辑的文本片段。"),nav("report/"+key,"返回分析","button"));
  const sectionId=state.section || parts[0].id;
  const item=parts.find(p=>p.id===sectionId)||parts[0];
  const latest=!draft?r.revisions?.filter(x=>x.file===file&&x.part===item.id).at(-1):null;
  const native = draft || fileMeta?.name.toLowerCase().endsWith(".docx") ? await get(`/office/${key}/${file}/config`) : null;
  async function openNative(){
    try {
      if(!window.DocsAPI){
        await new Promise((resolve,reject)=>{
          const script=document.createElement("script");
          script.src=native.script;script.onload=resolve;script.onerror=()=>reject(Error("Office 文档服务无法连接"));
          document.head.append(script);
        });
      }
      $("#office-native").classList.remove("hidden");
      if(state.officeEditor)state.officeEditor.destroyEditor?.();
      state.officeEditor=new window.DocsAPI.DocEditor("office-frame",{...native.config,events:{
        onError:()=>toast("原生 Office 打开失败，可继续使用本地编辑。",true)
      }});
    }catch(error){toast(error.message,true);}
  }
  function saveText() {
    return jobAct(key,draft?"savedraft":"revision",draft?{sections:{[item.id]:$("#office-content").value}}:
      {file,part:item.id,text:$("#office-content").value}).then(()=>toast("已保存到项目副本"));
  }
  return section(draft?"投标初稿 · Office 工作区":fileMeta.name,
    notice("本地编辑模式。原件保留，修改写入项目副本。")+
    tools((native?.configured?btn("打开原生 Office",openNative,"primary"):"")+btn("保存到项目",saveText,"primary")+btn("导出当前 Word",async()=>{
      if(!state.officeEditor)await saveText();
      await download(draft?`/jobs/${key}/export/draft`:`/jobs/${key}/original/${file}?edited=true`,(fileMeta?.name||"投标初稿.docx"));
    })+btn("字体与版式校准",()=>showDialog("字体与版式校准",notice("本地版式使用文档模板标题、正文和页边距设置。")+
      field("阅读字体",select("font",["系统","宋体","黑体"])),async f=>{$("#office-content").style.fontFamily=f.get("font")==="系统"?"inherit":f.get("font");},"应用"))+
      btn("查看分页预览",()=>showDialog("文档分页预览",`<div class="printpage" style="white-space:pre-wrap">${E($("#office-content").value)}</div>`))+
      btn("全屏编辑",()=>{const target=$("#office-area");if(!document.fullscreenElement)target.requestFullscreen?.();else document.exitFullscreen?.();})+
      nav("report/"+key,"返回分析","button"))+
    `<div id="office-native" class="hidden"><div id="office-frame"></div></div><div id="office-area" class="office"><div class="toolbar">${choiceInput("选择章节或片段",item.id,parts.slice(0,400).map(p=>[p.id,(p.title||"段 "+p.line)+" "+p.text.slice(0,20)]),v=>{state.section=v;draw();})}</div><textarea id="office-content" aria-label="文档编辑区">${E(latest?.text||item.text)}</textarea></div>`);
}
const definitions={
  risks:{label:"风险条目",fields:[["title","风险描述"],["category","类别",["废标否决","资格业绩","商务合同","报价成本","技术方案","工期进度","履约实施","法律合规","安全环保"]],["severity","等级",["高","中","低"]],["role","责任专业",positions],["scope","适用范围",["通用","工程","货物","服务"]],["pattern","识别关键词或正则"],["remedy","应对措施","textarea"]]},
  rules:{label:"规则",fields:[["title","规则名称"],["layer","判定层",["L1","L2","L3"]],["zones","适用分区，多个字母可连写"],["severity","等级",["高","中","低"]],["pattern","关键词或正则"],["basis","复核依据","textarea"],["remedy","整改提示","textarea"],["exemptions","例外字词（逗号分隔）"],["enabled","启用","checkbox"]]},
  assets:{label:"资料",fields:[["title","名称"],["category","文件夹",categories],["nature","材料性质",["证明原件","已签合同","企业档案","参考文案","历史招标要求"]],["profile","企业档案 ID"],["visibility","可见范围",["公开","内部","秘密"]],["status","入库状态",["待确认","已入库","解析失败"]],["expires","有效期","date"],["verified","已核验证明原件","checkbox"],["tags","标签（逗号分隔）"],["text","摘要与正文","textarea"]]},
  profiles:{label:"企业档案",fields:[["title","投标主体名称"],["text","企业概况、资质及优势","textarea"],["status","状态",["启用","停用"]]]},
  folders:{label:"文件夹",fields:[["title","文件夹名称"]]},
  tags:{label:"标签",fields:[["title","标签名称"],["text","使用说明","textarea"]]},
  templates:{label:"模板",fields:[["title","模板名称"],["default","设为默认","checkbox"]]},
  members:{label:"组织成员",fields:[["title","成员名称"],["department","部门"],["role","权限组",roles],["status","状态",["在职","停用"]]]},
  skills:{label:"智能体",fields:[["title","名称"],["text","描述与任务指令","textarea"],["action","内置执行能力",
      [["question","投标问答"],["reject","废标核对"],["library","资料问答"],["risk","风险识别"],["strategy","招标文件分析"],["selfcheck","标书自查"],["compliance","合规审查"],["component","已授权组件"]]],
      ["prompt","引用 Prompt 模板 ID"],["component","外部组件 ID"],["steps","依次执行的步骤（每行一项）","textarea"],["pinned","置顶","checkbox"]]},
  prompts:{label:"Prompt 模板",fields:[["title","模板名称"],["text","提示词正文","textarea"]]},
  components:{label:"组件",fields:[["title","组件名称"],["url","已授权地址"],["text","参数说明","textarea"],["severity","风险级别",["低","中","高"]]]},
  kb_rules:{label:"知识规则",fields:[["title","规则名称"],["text","知识规则","textarea"]]},
  todo:{label:"待办",fields:[["title","名称"],["text","内容或冲突说明","textarea"],["status","状态",["待处理","已完成"]]]},
  sources:{label:"资讯源",fields:[["title","来源名称"],["url","授权 RSS / Atom 地址"]]},
};
async function skillEditor(item={}) {
  const prompts=await rec("prompts");
  const toolChoices=[["library","检索资料"],["jobs","查询分析"],["profiles","查企业档案"],["todo","查我的待办"],["reject","检查废标条款"],["risk","识别项目风险"],["summary","项目摘要"],["component","调用已授权组件"]];
  const nodeNameToTool={"检索资料":"library","查询分析":"jobs","查企业档案":"profiles","查我的待办":"todo","检查废标条款":"reject","识别项目风险":"risk","项目摘要":"summary","调用已授权组件":"component"};
  let stepList=(item.steps||[]).map((s,i)=>typeof s==="string"?{id:"s"+(i+1),type:"tool",title:s,tool:nodeNameToTool[s]||"library",input:"",prompt:"",expr:"non_empty"}:{id:s.id||"s"+(i+1),type:s.type||"tool",title:s.title||"",tool:s.tool||"library",input:s.input||"",prompt:s.prompt||"",expr:s.expr||"non_empty"});
  const nextStepId=()=>{
    const used=new Set(stepList.map(s=>s.id));
    let n=stepList.reduce((m,s)=>Math.max(m,Number((String(s.id).match(/^s(\d+)$/)||[])[1]||0)),0)+1;
    while(used.has("s"+n))n++;
    return "s"+n;
  };
  const renderSteps=()=>{
    const host=$("#wf-steps");
    if(!host)return;
    host.innerHTML=stepList.length?stepList.map((s,i)=>`<div class="feature wf-step" data-idx="${i}">
      <div class="row"><strong>#${i+1} (${E(s.id)})</strong>
        <select data-wf="type" data-i="${i}">${options([["tool","内置工具"],["llm","大模型生成"],["condition","条件分支"],["http","已授权组件"]],s.type)}</select>
        <input data-wf="title" data-i="${i}" value="${E(s.title)}" placeholder="步骤名称" style="flex:1">
        ${i>0?`<button type="button" class="small" data-wf-move="${i}:-1" aria-label="上移">↑</button>`:""}
        ${i<stepList.length-1?`<button type="button" class="small" data-wf-move="${i}:1" aria-label="下移">↓</button>`:""}
        <button type="button" class="small danger" data-wf-del="${i}">移除</button>
      </div>
      <div class="row" style="margin-top:6px">
        ${s.type==="tool"?`<select data-wf="tool" data-i="${i}">${options(toolChoices,s.tool)}</select>`:""}
        ${s.type==="llm"?`<select data-wf="prompt" data-i="${i}">${options([["","默认系统提示词"],...prompts.map(p=>[p.id,p.title+" (v"+p.version+")"])],s.prompt)}</select>`:""}
        ${s.type==="condition"?`<input data-wf="expr" data-i="${i}" value="${E(s.expr||"non_empty")}" placeholder="条件：non_empty 或 contains:关键词">`:""}
        <input data-wf="input" data-i="${i}" value="${E(s.input)}" placeholder="输入模板，如 {{last.text}} 或 {{steps.s1.text}}" style="flex:1">
      </div>
    </div>`).join(""):empty("留空则运行「自主决策 / 所选内置能力」；点击下方添加多步工作流节点。");
    $$("[data-wf]",host).forEach(el=>{el.onchange=el.oninput=()=>{const idx=Number(el.dataset.i);stepList[idx][el.dataset.wf]=el.value;if(el.dataset.wf==="type")renderSteps();};});
    $$("[data-wf-move]",host).forEach(el=>{el.onclick=()=>{const [idx,dir]=el.dataset.wfMove.split(":").map(Number);const t=stepList[idx];stepList[idx]=stepList[idx+dir];stepList[idx+dir]=t;renderSteps();};});
    $$("[data-wf-del]",host).forEach(el=>{el.onclick=()=>{
      const idx=Number(el.dataset.wfDel), target=stepList[idx];
      const dep=stepList.find((x,j)=>j!==idx && String(x.input||"").includes(`{{steps.${target.id}.`));
      if(dep){toast(`步骤 ${dep.id} 引用了 ${target.id} 的输出，请先清除依赖引用`,true);return;}
      stepList.splice(idx,1);renderSteps();
    };});
  };
  const body=notice("支持变量传递：{{input.text}}、{{last.text}}、{{steps.s1.text}}。修改已发布智能体将保存为待审草稿，审批后生效。")+
    field("名称",input("title",item.title||""))+
    field("描述与任务指令",text("text",item.text||"","",3))+
    grid(2,field("内置执行能力",select("action",[["question","投标问答（自主 Tool Calling）"],["reject","废标核对"],["library","资料问答"],["risk","风险识别"],["strategy","招标文件分析"],["selfcheck","标书自查"],["compliance","合规审查"],["component","已授权组件"]],item.action||"question"))+
      field("引用 Prompt 模板",select("prompt",[["","无"],...prompts.map(p=>[p.id,p.title])],item.prompt||"")))+
    grid(2,field("外部组件 ID（选填）",input("component",item.component||""))+check("pinned","置顶",item.pinned===true))+
    `<div class="row" style="justify-content:space-between;margin-top:8px"><strong>流程编排步骤（留空走自主决策）</strong><button type="button" class="small" id="wf-add">+ 添加步骤</button></div><div id="wf-steps" class="gap" style="margin-top:6px"></div>`;
  showDialog((item.id?"流程引擎 · ":"新建智能体")+E(item.title||""),body,async f=>{
    const data={...Object.fromEntries(f),pinned:f.has("pinned"),steps:stepList.map((s,i)=>({...s,id:s.id||nextStepId(),title:s.title||s.tool||"步骤"+(i+1)}))};
    if(item.id)data.id=item.id;
    await save("skills",data);toast(item.status==="已发布"?"已保存草稿变更，请提交审批生效":"已保存");await draw();
  },"保存流程");
  renderSteps();
  $("#wf-add").onclick=()=>{stepList.push({id:nextStepId(),type:"tool",title:"新步骤",tool:"library",input:"{{last.text}}",prompt:"",expr:"non_empty"});renderSteps();};
}
function editor(collection,item={},extra={}) {
  if(collection==="skills"){skillEditor(item);return;}
  const def=definitions[collection];
  const fields=def.fields.map(([k,l,format])=>{
    const value=item[k] ?? extra[k] ?? "";
    if(format==="checkbox")return check(k,l,value===true);
    if(Array.isArray(format))return field(l,select(k,format,value||format[0]?.[0]||format[0]));
    if(format==="textarea")return field(l,text(k,Array.isArray(value)?value.join("\n"):value));
    return field(l,input(k,Array.isArray(value)?value.join("，"):value,"",format||"text"));
  }).join("");
  showDialog((item.id?"编辑":"新增")+def.label,(collection==="skills"?notice(
    "可编排：检索资料、查询分析、查企业档案、查我的待办、检查废标条款、识别项目风险、调用已授权组件。留空时运行所选内置能力。"):"")+fields,async f=>{
    const data={...extra,...Object.fromEntries(f)};
    if(item.id)data.id=item.id;
    for(const [key,,type] of def.fields)if(type==="checkbox")data[key]=f.has(key);
    for(const key of ["exemptions","tags","steps"])if(data[key]!==undefined)data[key]=String(data[key]).split(key==="steps"?/\n/:/[，,]/).map(x=>x.trim()).filter(Boolean);
    await save(collection,data);toast("已保存");await draw();
  });
}
function versionDialog(collection,item) {
  const history=[...(item.versions||[])].reverse();
  showDialog("版本记录 · "+item.title,`<p>当前版本 ${E(item.version||"最新")}</p>${history.length?history.map((row,i)=>`<div class="feature"><h3>版本 ${E(row.version||history.length-i)} · ${E(row.title)}</h3>${pre(row.text||row.pattern||row.note)}${isAdmin()?btn("恢复该版本",()=>{
    showDialog("恢复旧版本",notice("将旧内容保存为一个新的版本。"),async()=>{
      await post("/records/"+collection+"/"+item.id+"/restore",{index:history.length-1-i});toast("已恢复");await draw();
    },"确认恢复");
  }):""}</div>`).join(""):empty("暂无旧版本。")}`);
}
function importer(collection,label,extra={}) {
  showDialog(label,`<input type="file" name="upload" ${extra.versionOf?"":"multiple"} accept="${collection==="templates"?".docx":".pdf,.doc,.docx,.xlsx,.xls,.csv,.txt,.md,.zip,.rar,.7z"}">`+
    (collection==="assets"?field("分类",select("category",categories,extra.category||"未分类"))+field("企业档案 ID",input("profile",extra.profile||"default")):""),async f=>{
      const files=f.getAll("upload").filter(x=>x.size);
      if(!files.length)throw Error("请选择文件");
      const body=new FormData();
      files.forEach(x=>body.append("files",x));
      for(const key of ["category","profile","versionOf"]){if(extra[key]||f.get(key))body.set(key,f.get(key)||extra[key]);}
      const reply=await post("/upload/"+collection,body);toast(`已处理 ${reply.length} 条记录`);await draw();
    },"导入");
}
function assetPreview(x){
  showDialog("资料预览 · "+x.title,`<div class="row">${badge(x.category)}${badge(x.visibility)}${badge(x.status)}</div>${pre(x.text)}
    <div class="row">${x.file?btn("下载原件",()=>download("/files/assets/"+x.id,x.file.name)):""}
    ${btn("复制引用",async()=>{await navigator.clipboard.writeText("《"+x.title+"》["+x.id+"]");toast("已复制资料引用");})}</div>`);
}
async function riskLibrary() {
  const risks=await rec("risks");
  const levels=["高","中","低"];
  const filters=state.riskFilter||={};
  const match=r=>(!filters.severity||r.severity===filters.severity)&&(!filters.scope||r.scope===filters.scope)&&
    (!filters.role||r.role===filters.role)&&(!filters.category||r.category===filters.category);
  const set=key=>value=>{filters[key]=value;draw();};
  const toolsBar=choiceInput("风险等级",filters.severity,[["","全部等级"],...levels],set("severity"))+
    choiceInput("责任专业",filters.role,[["","全部专业"],...positions],set("role"))+
    choiceInput("适用范围",filters.scope,[["","全部范围"],"通用","工程","货物","服务"],set("scope"));
  const categories=[...new Set(risks.map(r=>r.category).filter(Boolean))];
  const categoryBar=`<div class="risk-categories">${[["","全部类别"],...categories.map(x=>[x,x+" "+risks.filter(r=>r.category===x).length])].map(([key,label])=>
    btn(label,()=>set("category")(key),`pill ${(filters.category||"")===key?"active":""}`)).join("")}</div>`;
  const origins=new Set(risks.map(r=>r.source).filter(Boolean));
  return stats([["台账条目",risks.length],["高风险",risks.filter(r=>r.severity==="高").length,"","high"],
    ["中风险",risks.filter(r=>r.severity==="中").length,"","mid"],["累计来源",origins.size,"处"]])+
    section("历史风险台账",categoryBar+listFilter(items=>`<p class="muted">筛出 ${items.length} 条</p>`+table(["风险描述","类别","等级","责任","适用","应对措施","来源","操作"],items.map(r=>[
      E(r.title)+`<div class="muted mono">${E(r.pattern)}</div>`,E(r.category),badge(r.severity),E(r.role),E(r.scope),E(r.remedy),E(r.source||"人工录入"),
      isAdmin()?btn("编辑",()=>editor("risks",r),"small")+btn("归档",()=>askDelete("risks",r),"small danger"):"—"
    ])),risks.filter(match),toolsBar),btn("下载导入模板",()=>localDownload("风险导入模板.csv","\uFEFF风险描述,识别特征,应对措施\n签章遗漏,签字|盖章,逐页核对签章","text/csv"))+
    (isAdmin()?btn("导入台账 / 复盘报告",()=>importer("risks","导入台账 / 复盘报告"))+btn("新增风险",()=>editor("risks"),"primary"):""),"复用风险台账与复盘报告，按新项目招标要件匹配");
}
async function rulesScreen() {
  const rules=await rec("rules");
  return section("章节分区与判定层",grid(3,[
    ["L1 · 词典匹配","资格、评分、技术、合同、前附表、否决和其他分区决定规则适用范围。"],
    ["L2 · 上下文复核","匹配后进入人工队列，核对措辞、必要性及例外。"],
    ["L3 · 结构计算","核对日期、分值合计、章节、大类占比和分档。"]
  ].map(([k,v])=>`<div class="feature"><h3>${k}</h3><p>${v}</p></div>`).join("")))+
    section("规则清单 · 启用 "+rules.filter(r=>r.enabled).length+" / "+rules.length,
      listFilter(items=>table(["规则号","规则","判定层","风险","适用区","关键词 / 正则","状态","操作"],items.map(r=>[
        E(r.id),E(r.title),badge(r.layer),badge(r.severity),E(r.zones),E(r.pattern||"结构计算"),isAdmin()?
        choiceInput("状态",r.enabled?"启用":"停用",["启用","停用"],async v=>{await save("rules",{id:r.id,enabled:v==="启用"});await draw();}):badge(r.enabled?"启用":"停用"),
        isAdmin()?btn("编辑",()=>editor("rules",r),"small")+btn("版本",()=>versionDialog("rules",r),"small"):"—"
      ])),rules),btn("导出 JSON",()=>localDownload("规则库.json",JSON.stringify(rules,null,2),"application/json"))+
      (isAdmin()?btn("上传文件提取规则",()=>importer("rules","上传规则材料"))+btn("新增规则",()=>editor("rules",{zones:"*",enabled:true}),"primary"):""));
}
async function templatesScreen() {
  const templates=await rec("templates");
  const upload=section("模板库",notice("上传客户的 DOCX 模板。建议留出独立封面，并核对字体、页边距和页眉页脚。")+
    (isAdmin()?`<div class="template-form">
      <input id="template-title" aria-label="模板名称" placeholder="模板名称">
      <input id="template-note" aria-label="说明（选填）" placeholder="说明（选填），如新版封面">
      <input id="template-file" type="file" accept=".docx" hidden>
      ${btn("选择 Word 文件上传",()=>$("#template-file").click(),"primary")}
    </div>`:""),"","客户的 Word 版式模板 · 生成初稿时套用");
  const list=section("已上传的模板",templates.length?table(["模板名称","使用状态","更新时间","操作"],templates.map(x=>[
      E(x.title)+(x.note?`<div class="reference-hint">${E(x.note)}</div>`:""),
      badge(x.default?"默认模板":"可选模板"),E(formatTime(x.updated)),
      btn("下载",()=>download("/files/templates/"+x.id,x.title+".docx"),"small")+(isAdmin()?btn("编辑",()=>editor("templates",x),"small")+
        btn("设为默认",async()=>{await save("templates",{id:x.id,default:true});await draw();},"small")+btn("归档",()=>askDelete("templates",x),"small danger"):"")
    ])):`<div class="empty reference-empty"><div aria-hidden="true">📄</div>暂无模板。在上方上传第一份 Word 投标文件模板。</div>`,
    "",`${templates.length} 份 · 默认模板会在投标初稿中预选`);
  return {html:upload+list,mount:()=>{
    const control=$("#template-file");
    if(!control)return;
    control.onchange=async ()=>{
      if(!control.files.length)return;
      const data=new FormData();
      data.append("files",control.files[0]);
      data.set("title",$("#template-title").value);
      data.set("note",$("#template-note").value);
      try{await post("/upload/templates",data);toast("模板已上传");await draw();}
      catch(error){toast(error.message,true);}
      finally{control.value="";}
    };
  }};
}
const kbTabs=[["assets","资料库","library"],["profile","企业档案","org"],["todo","待办","news"],["import","整理与导入","parse"],["tags","标签管理","templates"],["log","操作记录","audit"],["rules","规则与设置","settings"]];
function minor(items,key,base) {
  const groups={assets:"日常工作",import:"知识维护",rules:"企业设置"};
  return `<aside class="minor-nav knowledge-nav">${items.map(([id,label,glyph])=>
    (groups[id]?`<span class="nav-label">${groups[id]}</span>`:"")+
    `<a href="#/${base}/${id}" class="button ${id===key?"active":""}" ${id===key?'aria-current="page"':""}>${icon(glyph)}${E(label)}</a>`).join("")}</aside>`;
}
async function libraryScreen(tab="assets") {
  const [assets,folders,profiles,todo,kr,tags] = await Promise.all(["assets","folders","profiles","todo","kb_rules","tags"].map(rec));
  const view=tab||"assets";
  const folder=state.folder||"";
  const allFolders=[...new Set([...categories,...folders.map(f=>f.title)])];
  const filters=state.assetFilters||={};
  const versions=a=>versionDialog("assets",a);
  const assetBody=items=>items.length?table(["名称","内容摘要","状态","更新时间","操作"],items.map(a=>[
    `<strong>${E(a.title)}</strong><div class="row">${badge(a.category)}${a.nature?badge(a.nature,"blue"):""}${badge(a.visibility)}${a.tags?escJoin(a.tags):""}</div>`,
    E(a.text?.slice(0,160)),badge(a.status)+(a.expires?badge(a.expires<new Date().toISOString().slice(0,10)?"已过期":a.expires):""),
    E(formatTime(a.updated)),`<div class="row">${btn("预览",()=>assetPreview(a),"small")}${btn("引用",async()=>{await navigator.clipboard.writeText("《"+a.title+"》["+a.id+"]");toast("已复制引用");},"small")}
    ${isAdmin()?btn("新版本",()=>importer("assets","上传新版本",{versionOf:a.id,category:a.category,profile:a.profile}),"small")+
      btn("历史",()=>versions(a),"small")+btn("编辑",()=>editor("assets",a),"small")+btn("归档",()=>askDelete("assets",a),"small danger"):""}</div>`
  ])):empty("此范围暂无资料。");
  const bulk=()=>showDialog("批量移动资料",field("目标文件夹",select("folder",allFolders))+
    `<div>${assets.slice(0,150).map(a=>check("a-"+a.id,a.title)).join("")}</div>`,async f=>{
      const selected=assets.filter(a=>f.has("a-"+a.id));
      if(!selected.length)throw Error("未选择资料");
      for(const a of selected)await save("assets",{id:a.id,category:f.get("folder")});
      toast("资料已移动");await draw();
    },"移动");
  const work={
    assets:()=>section("资料库",`<div class="knowledge-filter">
      ${isAdmin()?btn("上传资料",()=>importer("assets","上传资料",{category:folder||"未分类"}),"primary"):""}
      <input id="asset-search" type="search" aria-label="搜索资料" placeholder="搜索资料：标题、正文、标签">
      ${choiceInput("状态",filters.status,[["","全部状态"],"待确认","已入库","解析失败"],v=>{filters.status=v;draw();})}
      ${isAdmin()?btn("批量移动",bulk):""}
    </div><div class="knowledge-content">
      <div class="folder-tree">
        <div class="row"><strong>文件夹</strong>${isAdmin()?btn("新建",()=>editor("folders"),"plain small"):""}</div>
        ${[["","全部"],...allFolders.map(f=>[f,f])].map(([key,label])=>iconBtn(label,()=>{state.folder=key;draw();},
          key===folder?"active":"",
          icon("library",13)+E(label)+`<span>${key?assets.filter(a=>a.category===key).length:assets.length}</span>`)).join("")}
      </div><div id="asset-table">${assetBody(assets.filter(a=>(!folder||a.category===folder)&&(!filters.status||a.status===filters.status)))}</div>
    </div>`,btn("历史记录",()=>go("library/log"),"small"),
      `共 ${assets.length} 份资料，${assets.filter(a=>a.category==="未分类").length} 份未分类`,"knowledge-library"),
    profile:()=>section("企业档案",listFilter(items=>table(["企业主体","摘要","状态","操作"],items.map(p=>[E(p.title),E(p.text),badge(p.status),
      btn("查看",()=>showDialog(p.title,pre(p.text)),"small")+(isAdmin()?btn("编辑",()=>editor("profiles",p),"small"):"")])),profiles),
      isAdmin()?btn("新增企业档案",()=>editor("profiles"),"primary"):""),
    todo:()=>section("知识维护待办",table(["待办","来源","状态","操作"],[
      ...assets.filter(a=>a.status==="待确认").map(a=>[E(a.title),"资料待确认",badge(a.status),isAdmin()?btn("处理",()=>editor("assets",a),"small"):"—"]),
      ...todo.map(t=>[E(t.title),E(t.text),badge(t.status),btn("编辑",()=>editor("todo",t),"small")])
    ]),btn("新建待办",()=>editor("todo"))),
    import:()=>section("整理与导入",notice("文件解析后进入待确认。核对原文和归属后可标已入库并确认是否能用作证明。")+
      table(["文件","状态","诊断"],assets.filter(a=>a.status!=="已入库").map(a=>[E(a.title),badge(a.status),E(a.note||"等待核验")])),
      isAdmin()?btn("批量导入",()=>importer("assets","整理与导入"),"primary"):""),
    tags:()=>section("标签管理",tags.length?table(["名称","说明","操作"],tags.map(t=>[E(t.title),E(t.text),isAdmin()?btn("编辑",()=>editor("tags",t),"small")+btn("归档",()=>askDelete("tags",t),"small"):"—"])):empty("暂无独立标签。"),
      isAdmin()?btn("新增标签",()=>editor("tags"),"primary"):""),
    log:()=>auditScreen(true),
    rules:()=>section("知识库规则",kr.length?kr.map(k=>`<div class="feature"><h3>${E(k.title)} ${badge("v"+k.version)}</h3>${pre(k.text)}
      <div class="row">${btn("历史版本",()=>versionDialog("kb_rules",k))}${isRoot()?btn("编辑",()=>editor("kb_rules",k)):""}</div></div>`).join(""):empty("尚未配置企业共享知识规则。"),
      isRoot()?btn("发布新规则",()=>editor("kb_rules"),"primary"):"")
  };
  return {html:`<div class="detail-grid">${minor(kbTabs,view,"library")}<div>${await (work[view]||work.assets)()}</div></div>`,
    mount:()=>{
      const search=$("#asset-search");
      if(search)search.oninput=()=>{
        $("#asset-table").innerHTML=assetBody(filtered(assets,search.value).filter(a=>
          (!folder||a.category===folder)&&(!filters.status||a.status===filters.status)));
      };
    }};
}
async function newsScreen(day) {
  const data=await rec("news");
  const selected=data.find(r=>r.id===day)||data[0];
  const sub=async()=>{
    const entries=await rec("subscriptions");
    const first=entries[0];
    showDialog("资讯订阅推送",field("关键词，逗号分隔",input("text",first?.text||"","留空则订阅全部资讯")),async f=>{
      await save("subscriptions",{id:first?.id,title:"资讯订阅",text:f.get("text")});toast("已保存订阅");
    });
  };
  return section("招标资讯日报",notice("每天 08:30、17:30（北京时间）采集已配置的 RSS / Atom，只收当日发布内容。")+
    (selected?(tools(choiceInput("日报日期",selected.id,data.map(r=>[r.id,r.id]),v=>go("news/"+v))+
      btn("下载 Markdown",()=>localDownload(selected.title+".md","# "+selected.title+"\n\n"+selected.items.map(i=>"- ["+i.title+"]("+i.url+")").join("\n"))))+
      `<h2>${E(selected.title)}</h2>`+(selected.items.length?table(["标题","日期","来源","采集结果"],selected.items.map(i=>[safeLink(i.url,i.title),E(i.date),E(i.source),badge(i.level)])):empty("当日没有采集到符合条件的条目。"))+
      section("资讯源状态",selected.sources.length?table(["来源","采集状态","条目"],selected.sources.map(s=>[E(s.title),badge(s.status),s.count])):empty("未配置资讯源。"))):
      empty("暂无归档日报。配置来源后可立即生成。")),
    btn("订阅推送",sub)+(isAdmin()?btn("立即生成今日日报",async b=>{b.disabled=true;try{const s=await post("/news");go("news/"+s.id);}finally{b.disabled=false;}},"primary"):""));
}
const skillTabs=[["list","智能体"],["runs","运行记录"],["approvals","审批"],["prompts","Prompt 模板"],["components","组件库"],["changes","变更审计"]];
async function skillsScreen(view="list") {
  const skills=await rec("skills");
  const skillCard=s=>{
    const tryRun=async ()=>{
      const jobs=(await rec("jobs")).filter(j=>j.status==="已完成");
      showDialog("试运行 · "+s.title,
        field("输入",text("text","","试运行的问题或关键字"))+
        field("引用项目",select("source",[["","无"],...jobs.map(j=>[j.id,j.title])]))+
        (hasHttpStep(s)?check("confirmed","确认将输入发给已授权组件"):""),
        async f=>{
          const reply=await post("/skills/"+s.id+"/test",{...Object.fromEntries(f),confirmed:f.has("confirmed")});
          toast("已记录试运行");setTimeout(()=>showDialog(reply.title,pre(reply.text)),0);
        },"开始试运行");
    };
    const release=()=>showDialog("申请"+(s.status==="已发布"&&!s.pending_changes?"下线":"上线"),notice(s.title+" · 版本 "+s.version+(s.pending_changes?"（包含未审批的新变更）":"")),async()=>{
      await post("/skills/"+s.id+"/publish",{action:s.status==="已发布"&&!s.pending_changes?"下线":"上线"});toast("审批已提交");go("skills/approvals");
    },"提交审批");
    const published=s.status==="已发布";
    const extras=`${published?nav("chat/"+s.id,"使用","button small"):""}${isAdmin()?btn("试运行",tryRun,"small")+
      btn("版本",()=>versionDialog("skills",s),"small")+btn(s.pending_changes?"提交变更审批":"申请"+(published?"下线":"上线"),release,"small")+
      btn(s.pinned?"取消置顶":"置顶",async()=>{await save("skills",{id:s.id,pinned:!s.pinned});await draw();},"small"):""}`;
    return `<article class="feature skill-card" data-skill-name="${E(s.title.toLowerCase())}">
      ${s.pinned?'<span class="pin-tag">置顶</span>':""}
      <div class="skill-card-head">
        <span class="feature-icon">${icon(s.action==="question"?"bidnew":"skills",21)}</span>
        <div><h3>${E(s.title)}</h3><div class="row">${badge(s.status)}${published?badge("线上 v"+(s.published_snapshot?.version||s.version||1),"blue"):""}${s.pending_changes?badge("待审变更 v"+s.version,"warn"):""}</div></div>
        ${extras?`<details class="skill-actions"><summary aria-label="智能体操作">···</summary><div class="mode-menu">${extras}</div></details>`:""}
      </div>
      <p>${E(s.text||"")}</p>
      <div class="skill-card-foot"><span>${E(s.id?.startsWith("builtin")?"系统内置":s.id)} 创建</span>
        ${isAdmin()?iconBtn("流程引擎",()=>editor("skills",s),"small secondary",icon("skills",13)+" 流程引擎"):""}</div>
    </article>`;
  };
  const tableRuns=items=>items.length?table(["时间","技能","版本","来源","发起人","状态","详情"],items.map(x=>[
    E(formatTime(x.time)),E(x.title),E(x.version||"—"),E(x.mode),E(x.actor),badge(x.status),btn("查看",()=>showDialog("运行详情",pre(x.text)+(x.steps?.length?table(["步骤","状态","输出"],x.steps.map(s=>[
      E(s.title),badge(s.status),E(s.text||"")
    ])):"")),"small")
  ])):empty("暂无执行记录。");
  const variants={
    list:async()=>`<div class="section-header"><input id="skill-search" placeholder="请输入智能体名称" aria-label="搜索智能体">
      ${isAdmin()?btn("新建智能体",()=>editor("skills"),"primary"):""}</div>`+
      grid(3,skills.sort((a,b)=>Number(!!b.pinned)-Number(!!a.pinned)).map(skillCard).join("")),
    runs:async()=>section("运行记录",listFilter(tableRuns,await rec("runs"))),
    approvals:async()=>{
      const approvals=await rec("approvals");
      const respond=(a,approve)=>showDialog(approve?"批准技能变更":"退回技能变更",field("备注",text("note")),async f=>{
        await post("/approvals/"+a.id,{approve,note:f.get("note")});toast("审批已记录");await draw();
      },"完成审批");
      return section("发布审批",approvals.length?table(["提交时间","智能体","申请","版本","申请人","状态","审批人","操作"],approvals.map(a=>[
        E(formatTime(a.time)),E(a.title),E(a.action),E(a.version),E(a.actor),badge(a.status),E(a.reviewer||"—"),
        isRoot()&&a.status==="待审批"?btn("批准",()=>respond(a,true),"small primary")+btn("退回",()=>respond(a,false),"small"):"—"
      ])):empty("没有待审批的申请。"));
    },
    prompts:async()=>{
      const prompts=await rec("prompts");
      return section("Prompt 模板",table(["名称","ID","当前版本","使用的智能体","操作"],prompts.map(p=>[
        E(p.title),E(p.id),badge("v"+p.version),escJoin(skills.filter(s=>s.prompt===p.id).map(s=>s.title)),
        btn("版本",()=>versionDialog("prompts",p),"small")+(isAdmin()?btn("编辑",()=>editor("prompts",p),"small"):"")
      ])),isAdmin()?btn("新建模板",()=>editor("prompts"),"primary"):"");
    },
    components:async()=>{
      const data=isRoot()?await rec("components"):[];
      return section("组件库",notice("组件地址由部署管理员登记在 BID_COMPONENTS，外部调用需要发起人确认。")+
        (data.length?table(["名称","ID","地址","风险","描述","操作"],data.map(c=>[
          E(c.title),E(c.id),E(c.url),badge(c.severity),E(c.text),btn("编辑",()=>editor("components",c),"small")
        ])):empty(isRoot()?"暂无已登记组件。":"组件管理需要超级管理员。")),isRoot()?btn("登记组件",()=>editor("components"),"primary"):"");
    },
    changes:async()=>section("智能体变更审计",listFilter(items=>table(["时间","操作人","对象","类型","版本"],items.map(c=>[
      E(formatTime(c.time)),E(c.actor),E(c.title),E(c.type),E(c.version||"—")
    ])),await rec("changes")))
  };
  return {html:`<div class="skills-tabs">${tabs(skillTabs,view,key=>go("skills/"+key))}</div>${await (variants[view]||variants.list)()}`,
    mount:()=>{const search=$("#skill-search");if(search)search.oninput=()=>{
      const phrase=search.value.trim().toLowerCase();
      $$(".skill-card").forEach(card=>card.hidden=!card.dataset.skillName.includes(phrase));
    };}};
}
async function chatScreen(skillId) {
  const [chats,skills,jobs]=await Promise.all([rec("chats"),rec("skills"),rec("jobs")]);
  const published=skills.filter(s=>s.status==="已发布");
  const active=chats.find(c=>c.id===state.chat);
  const selectedSkill=skillId||state.selectedSkill||"";
  const jobList=jobs.filter(j=>j.status==="已完成");
  const variants=[["library","问资料库","search"],["jobs","查分析记录","audit"],["profiles","查企业档案","org"],["risk","查风险库","risks"],["todo","我的待办","news"],["build","用对话搭技能","skills"]];
  const quick=([value,label,key])=>iconBtn(label,()=>{state.chatAction=value;state.selectedSkill="";go("chat");},
    state.chatAction===value?"active":"",icon(key)+E(label));
  const choose=()=>showDialog("选择已发布技能",published.map(s=>btn(s.title,()=>{$("#dialog").close();go("chat/"+s.id);})).join("")||empty("暂无已发布技能。"));
  const tool=published.find(s=>s.id===selectedSkill);
  const liveTool=tool?{...tool,...(tool.published_snapshot||{})}:null;
  const hasMessages=Boolean(active?.messages.length);
  const placeholder=state.chatAction==="build"?"描述你要搭建的技能":"输入问题，Enter 发送，Shift+Enter 换行";
  function collapseChat() {
    state.chatCollapsed=!state.chatCollapsed;
    $(".chat-layout").classList.toggle("collapsed",state.chatCollapsed);
    $("#chat-toggle").setAttribute("aria-expanded",String(!state.chatCollapsed));
    $("#chat-toggle").setAttribute("aria-label",state.chatCollapsed?"展开侧栏":"收起侧栏");
  }
  return {html:`<div class="chat-layout${state.chatCollapsed?" collapsed":""}">
    <aside class="chat-history" aria-label="对话历史">
      <div class="chat-history-head"><span class="chat-mark">${icon("chat",16)}</span><h2>智能对话</h2>
        ${iconBtn(state.chatCollapsed?"展开侧栏":"收起侧栏",collapseChat,"plain",icon("collapse",18),
          ` id="chat-toggle" aria-expanded="${!state.chatCollapsed}"`)}</div>
      <div class="chat-history-content">
        ${iconBtn("新对话",()=>{state.chat="";state.chatAction="question";state.selectedSkill="";go("chat");},"plain",icon("upload")+" 新对话")}
        ${iconBtn("技能",choose,"plain chat-skill",icon("parse")+" 技能")}
        ${iconBtn("用对话搭技能",()=>{state.chatAction="build";state.chat="";go("chat");},"plain",icon("skills")+" 用对话搭技能")}
        <div class="chat-history-label">历史对话</div>
        ${chats.length?chats.map(c=>iconBtn(c.title,()=>{state.chat=c.id;draw();},active?.id===c.id?"active plain":"plain",
          icon("chat")+" "+E(c.title))).join(""):empty("暂无对话。")}
      </div>
    </aside>
    <div class="chat-main${hasMessages?" has-messages":""}">
      <div class="chat-top"><span class="chat-avatar">${E(boot.actor.title.slice(-2))}</span>
        <span>以 <b>${E(boot.actor.title)}</b>（${E(boot.actor.role)}）身份访问企业数据</span>
        <a href="#/home" class="button">${icon("home")}返回工作台</a>
      </div>
      <div class="chat-center">
        <div class="messages">${hasMessages?active.messages.map(m=>`<div class="msg ${m.role==="user"?"user":"assistant"}">${m.steps?.length?`<details class="chat-steps"><summary>执行轨迹（${m.steps.length} 步）</summary><ul>${m.steps.map(s=>`<li>${badge(s.status)} <b>${E(s.title)}</b></li>`).join("")}</ul></details>`:""}${m.verification?`<div class="row">${badge("核验:"+m.verification.status,m.verification.ok?"good":"warn")}</div>`:""}${E(m.text).replace(/\[项目 ([a-f0-9]+)\]/g,(_,id)=>nav("report/"+id,"查看项目",""))}</div>`).join(""):
          `<div class="chat-welcome"><h1>智能对话</h1><p>按你的身份查资料、看分析记录、查档案和风险，也能直接调用技能办事</p>
            <div class="chat-quick">${variants.slice(0,5).map(quick).join("")}${iconBtn("调用技能",choose,"",icon("parse")+" 调用技能")}${quick(variants[5])}</div>
          </div>`}</div>
        <form id="chat-form" class="chat-compose">
          ${text("text","",placeholder,3).replace('<textarea ','<textarea aria-label="输入问题" ')}
          <div class="chat-compose-tools">
            <input id="chat-attachment" name="attachment" type="file" hidden>
            ${iconBtn("上传附件",()=>$("#chat-attachment").click(),"",icon("plus")+" <span id=\"chat-file-label\">上传附件</span>")}
            <label class="chat-select">${icon("audit")}${select("source",[["","引用分析记录"],...jobList.map(j=>[j.id,j.title])],state.chatSource||"",'aria-label="引用分析记录"')}</label>
            <label class="chat-select">${icon("parse")}${select("skill",[["","选择技能"],...published.map(s=>[s.id,s.title])],selectedSkill,
              `aria-label="选择技能" data-change="${hook(e=>{state.selectedSkill=e.value;go(e.value?"chat/"+e.value:"chat");})}"`)}</label>
            ${hasHttpStep(liveTool)?check("confirmed","确认发送给企业组件"):""}
            <button type="submit" class="chat-send primary" aria-label="发送" disabled>${icon("arrow",18)}</button>
          </div>
        </form>
        <p class="chat-disclaimer">内容由 AI 生成，仅供参考</p>
      </div>
    </div>
  </div>`,
    mount:()=>{
      const composer=$("#chat-form");
      const input=composer.elements.text;
      const submit=$("button[type=submit]",composer);
      const update=()=>{submit.disabled=!input.value.trim()&&!composer.elements.attachment.files.length;};
      input.oninput=update;
      input.onkeydown=event=>{
        if(event.key==="Enter"&&!event.shiftKey&&!event.isComposing){
          event.preventDefault();
          if(!submit.disabled)composer.requestSubmit();
        }
      };
      composer.elements.attachment.onchange=()=>{
        $("#chat-file-label").textContent=composer.elements.attachment.files[0]?.name||"上传附件";
        update();
      };
      composer.onsubmit=async e=>{
      e.preventDefault();
      const form=e.target,submit=$("button[type=submit]",form),f=new FormData(form);
      const mode=liveTool?.action;
      state.chatSource=f.get("source");
      submit.disabled=true;
      try {
        const attached=f.get("attachment");
        if(attached?.size&&["strategy","compliance","selfcheck","reject"].includes(mode)){
          const packet=new FormData();
          packet.set("type",mode==="reject"?"strategy":mode);
          packet.set("source",f.get("source"));
          packet.set("files",attached);
          packet.set("intel","false");
          const job=await post("/jobs",packet);
          const log=await post("/chat",{chat:state.chat,text:f.get("text")||"提交 "+attached.name,skill:selectedSkill,dispatched:job.id});
          state.chat=log.id;go("report/"+job.id);return;
        }
        if(attached?.size){
          const packet=new FormData();
          packet.set("file",attached);
          const content=await post("/chat/attachment",packet);
          f.set("attachmentText",content.text);
        }
        const payload={...Object.fromEntries([...f].filter(([,x])=>typeof x==="string")),chat:state.chat,
          action:state.chatAction,confirmed:f.has("confirmed")};
        const msgBox=$(".messages");
        if(msgBox&&!msgBox.querySelector(".msg"))msgBox.innerHTML="";
        const userEl=document.createElement("div");userEl.className="msg user";userEl.textContent=payload.text;msgBox?.append(userEl);
        const botEl=document.createElement("div");botEl.className="msg assistant";botEl.innerHTML='<div class="muted">思考与调用工具中…</div>';msgBox?.append(botEl);
        const res=await fetch("/api/chat/stream",{method:"POST",headers:{"X-Bid-Actor":identity,"Content-Type":"application/json"},body:JSON.stringify(payload)});
        if(!res.ok){const err=await res.json().catch(()=>({detail:res.statusText}));throw Error(err.detail||res.statusText);}
        const reader=res.body.getReader(),dec=new TextDecoder();
        let buf="",streamText="",streamSteps=[],doneChat="";
        while(true){
          const {value,done}=await reader.read();if(done)break;
          buf+=dec.decode(value,{stream:true});
          const blocks=buf.split("\n\n");buf=blocks.pop();
          for(const block of blocks){
            const ev=(block.match(/^event:\s*(.+)$/m)||[])[1];
            const dl=(block.match(/^data:\s*(.+)$/m)||[])[1];
            if(!ev||!dl)continue;
            const obj=JSON.parse(dl);
            if(ev==="state"){botEl.innerHTML=`<div class="muted">${obj.status==="generating"?"生成中（尚未完成核验）…":E(obj.status)}</div>`;}
            else if(ev==="step"){streamSteps.push(obj);botEl.innerHTML=`<div class="muted">生成中 · 步骤：${streamSteps.map(s=>E(s.title)).join(" → ")}</div>`;}
            else if(ev==="token"){streamText+=obj.text;botEl.textContent="[生成中·待核验] "+streamText;}
            else if(ev==="verify"){botEl.innerHTML=`<div class="row">${badge("核验:"+obj.status,obj.ok?"good":"warn")}</div><div>${E(streamText)}</div>`;}
            else if(ev==="done"){doneChat=obj.chat;}
            else if(ev==="error"){throw Error(obj.detail||"对话执行失败");}
          }
        }
        if(doneChat)state.chat=doneChat;
        await draw();
      }catch(err){toast(err.message,true);}finally{update();}
    };}
  };
}
async function orgScreen() {
  const [members,departments]=await Promise.all([rec("members"),rec("departments")]);
  const named=new Set(departments.map(d=>d.title));
  const tree=departments.concat([...new Set(members.map(m=>m.department))].filter(d=>!named.has(d)).map(title=>({id:title,title,parent:""})));
  const area=state.department||"";
  const status=state.orgStatus||"";
  const descendants=id=>{
    const group=tree.find(d=>d.id===id);
    return group?[group.title,...tree.filter(d=>d.parent===id).flatMap(d=>descendants(d.id))]:[];
  };
  const names=descendants(area);
  const selected=members.filter(m=>(!area||names.includes(m.department))&&(!status||m.status===status));
  const treeButton=(label,depth,count,current,onSelect)=>iconBtn(label,onSelect,`department-node ${current?"active":""}`,
    icon("library",13)+E(label)+`<span>${count}</span>`,` style="--dept-depth:${depth}"`);
  const departmentMenu=(parent,depth=0)=>tree.filter(d=>(d.parent||"")===parent).map(d=>
    treeButton(d.title,depth,members.filter(m=>descendants(d.id).includes(m.department)).length,area===d.id,
      ()=>{state.department=d.id;draw();})+departmentMenu(d.id,depth+1)).join("");
  function departmentEditor(dept={}){
    showDialog(dept.id?"编辑部门":"新增部门",field("名称",input("title",dept.title))+
      field("直属上级",select("parent",[["","无"],...departments.filter(d=>d.id!==dept.id).map(d=>[d.id,d.title])],dept.parent||"")),
      async f=>{await save("departments",{id:dept.id,...Object.fromEntries(f)});toast("部门已保存");await draw();});
  }
  const cur=departments.find(d=>d.id===area);
  const downloadOrg=()=>localDownload("组织成员.csv","\uFEFF成员,部门,权限组,状态\n"+
    selected.map(m=>[m.title,m.department,m.role,m.status].map(v=>'"'+String(v).replaceAll('"','""')+'"').join(",")).join("\n"),"text/csv");
  return `<div class="organization-layout">
    ${section("部门列表",`<div class="department-tree">${treeButton("全部部门",0,members.length,!area,()=>{state.department="";draw();})}${departmentMenu("")}</div>`,
      isRoot()?btn("新增部门",()=>departmentEditor(),"small"):"","","organization-tree")}
    <div>${section(cur?.title||tree.find(d=>d.id===area)?.title||"全部部门",listFilter(items=>table(["成员","账号 ID","所属部门","权限组","状态","操作"],items.map(m=>[
      E(m.title),E(m.id),E(m.department),E(m.role),badge(m.status),
      isRoot()?btn("编辑",()=>editor("members",m),"small")+(m.id!=="root"?btn(m.status==="停用"?"恢复":"停用",async()=>{
        await save("members",{id:m.id,status:m.status==="停用"?"在职":"停用"});await draw();
      },"small"):""):"—"
    ])),selected,choiceInput("状态",status,[["","全部状态"],"在职","停用"],v=>{state.orgStatus=v;draw();})+
      btn("重置",()=>{state.department="";state.orgStatus="";draw();})),btn("导出",downloadOrg)+(isRoot()?btn("新增成员",()=>editor("members",{}, {department:cur?.title||""}),"primary")+(cur?btn("编辑部门",()=>departmentEditor(cur)):""):""))}</div></div>`;
}
async function auditScreen(kbOnly=false) {
  if(!isAdmin())return section("操作日志",notice("当前角色没有查看操作日志的权限。","warn"));
  const a=await get("/audit");
  const rows=a.rows.filter(x=>!kbOnly||/assets|folders|tags|kb_rules/.test(x.action));
  return section(kbOnly?"资料库操作记录":"操作日志",notice((a.valid?"哈希链完整":"哈希链校验失败")+" · 共 "+a.count+" 条",a.valid?"":"bad")+
    listFilter(items=>table(["时间","操作人","角色","操作","对象","详情"],items.map(r=>[
      E(formatTime(r.time)),E(r.actor),E(r.role),E(r.action),E(r.target),E(r.detail)
    ])),rows),btn("重新校验",()=>draw()));
}
function supportScreen() {
  return section("能力边界",table(["项目","当前实现"],[
    ["解析","DOCX、DOC、PDF、XLSX、XLS、TXT、CSV、Markdown、ZIP。DOC/XLS 依赖 LibreOffice，RAR/7z 依赖 bsdtar。"],
    ["OCR","缺文字层时按页调用 Tesseract，以部署安装的语言包为准。"],
    ["资源控制","单次上传 40 MB，展开 100 MB，压缩包深度 3，最多 80 个文件，PDF 解析前 200 页。"],
    ["甲方规则","按采购口径分类。模型可补人工候选。规则依据与实际适用性由业务人员复核。"],
    ["乙方处理","解析、证据回查、基于已核验同类证明估分、查缺、排期、文档生成和导出。"],
    ["联网与集成","模型、外部搜索、资讯源及飞书使用部署配置。关闭联网时分析不会调用外部搜索。"],
    ["文档定位","PDF 显示物理页，Word 默认段落锚点，Excel 显示工作表与行。"],
    ["交易动作","不连接开评标交易、签章、报价提交和专家抽取。"]
  ].map(([k,v])=>[k,v])))+
  section("处理流程",`<div class="flow">${["S1 要件回查","S2 得分矩阵","S3 市场情报","S4 投标策略","S5 文件大纲","S6 任务排期"].map(s=>`<span>${s}</span>`).join(" → ")}</div>`)+
  section("数据边界",notice("当前工作台按部署配置读写本地项目和企业数据。模型已配置时，其输入可含当前操作所需的文档证据；外部市场检索只提交关键词。"));
}
async function settingsScreen() {
  let integration="";
  if(isRoot()){
    const [health,settings,sources,cfgMap]=await Promise.all([get("/health"),rec("settings"),rec("sources"),get("/integrations")]);
    const main=settings[0];
    const secretField=(key,label)=>{
      const info=cfgMap[key]||{};
      return field(label+(info.configured?`（已配置 ${info.masked}）`:""),input(key,"",info.configured?"留空保持现有密钥；输入新密钥覆盖":"填入 API Key / Secret","password"));
    };
    const openKeys=()=>showDialog(uiOf("editKey"),
      notice("密钥保存在本地 .runtime/integrations.json（权限 600），界面不回显明文。也可写在项目根目录 .env 中。")+
      grid(2,field("模型网关 URL (BID_MODEL_URL)",input("BID_MODEL_URL",cfgMap.BID_MODEL_URL?.value||"","https://api.deepseek.com/v1"))+
        field("模型名称 (BID_MODEL_NAME)",input("BID_MODEL_NAME",cfgMap.BID_MODEL_NAME?.value||"","deepseek-chat")))+
      secretField("BID_MODEL_KEY","模型 API Key (BID_MODEL_KEY)")+
      grid(2,field("外部检索 URL (BID_SEARCH_URL)",input("BID_SEARCH_URL",cfgMap.BID_SEARCH_URL?.value||"","可选，接收 ?q= 参数"))+
        secretField("BID_SEARCH_KEY","外部检索 Key (BID_SEARCH_KEY)"))+
      field("授权资讯 RSS/Atom 地址，空格分隔 (BID_NEWS_FEEDS)",input("BID_NEWS_FEEDS",cfgMap.BID_NEWS_FEEDS?.value||""))+
      grid(2,field("飞书 App ID (BID_FEISHU_APP)",input("BID_FEISHU_APP",cfgMap.BID_FEISHU_APP?.value||""))+
        secretField("BID_FEISHU_SECRET","飞书 App Secret (BID_FEISHU_SECRET)"))+
      grid(2,field("ONLYOFFICE URL (BID_OFFICE_URL)",input("BID_OFFICE_URL",cfgMap.BID_OFFICE_URL?.value||""))+
        field("回调基址 (BID_OFFICE_CALLBACK_BASE)",input("BID_OFFICE_CALLBACK_BASE",cfgMap.BID_OFFICE_CALLBACK_BASE?.value||"")))+
      secretField("BID_OFFICE_SECRET","ONLYOFFICE JWT Secret (BID_OFFICE_SECRET)")+
      field("已授权 HTTP 组件白名单，空格分隔 (BID_COMPONENTS)",input("BID_COMPONENTS",cfgMap.BID_COMPONENTS?.value||"")),
      async f=>{
        const out={};
        for(const [k,v] of f.entries()){
          const isSec=["BID_MODEL_KEY","BID_SEARCH_KEY","BID_FEISHU_SECRET","BID_OFFICE_SECRET"].includes(k);
          out[k]=isSec&&!String(v).trim()&&cfgMap[k]?.configured?"__KEEP__":String(v).trim();
        }
        await post("/integrations",out);toast("集成配置已保存");await draw();
      },"保存配置");
    const testTarget=async (target,label)=>{
      const res=await post("/integrations/test/"+target);
      toast(label+"："+res.detail,!res.ok);
    };
    const svcLabel=k=>uiOf("svcMap")[k]||k;
    integration=section(uiOf("svcTitle"),table([uiOf("colService"),uiOf("colStatus")],Object.entries(health).map(([key,value])=>[E(svcLabel(key)),typeof value==="boolean"?badge(value?uiOf("configured"):uiOf("unconfigured"),value?"good":""):E(value)]))+
      notice(uiOf("keyNotice"))+
      tools(btn(uiOf("editKey"),openKeys,"primary")+
        btn(uiOf("testModel"),()=>testTarget("model",svcLabel("模型网关")))+
        btn(uiOf("testSearch"),()=>testTarget("search",svcLabel("外部检索")))+
        btn(uiOf("editWorkspace"),()=>showDialog(uiOf("editWorkspace"),field("工作台名称",input("title",main?.title||"预审"))+
          field("网关说明",text("text",main?.text||"")),async f=>{
            await save("settings",{id:main?.id,...Object.fromEntries(f)});toast("设置已保存");await draw();
          }))),btn(uiOf("checkConn"),()=>draw()))+
      section(uiOf("newsTitle"),sources.length?table([uiOf("colSource"),uiOf("colUrl"),uiOf("colAction")],sources.map(s=>[
        E(s.title),E(s.url),btn("编辑",()=>editor("sources",s),"small")
      ])):empty(uiOf("emptySources")),btn(uiOf("addSource"),()=>editor("sources")));
  }
  return section(uiOf("langTitle"),`<div class="language-options">${[["zh","中文"],["en","English"],["ja","日本語"],["ko","한국어"]].map(([value,label])=>
    btn(label,()=>{lang=value;localStorage.setItem("locale",value);draw();},value===lang?"active":"",` aria-pressed="${value===lang}"`)).join("")}
    </div><p class="reference-hint">${E(uiOf("langHint"))}</p>`,"","Language · 言語 · 언어")+
    (integration||section("",uiOf("rootOnly")));
}
async function draw(reload=false) {
  clearTimeout(poll);
  if(state.officeEditor){state.officeEditor.destroyEditor?.();state.officeEditor=null;}
  const drawID=++state.epoch;
  const [path,id,third]=route();
  const key=path+":"+String(id||"")+":"+String(third||"");
  const navigating=key!==state.key;
  const scrollY=navigating?0:window.scrollY;
  const tabLabel=navigating?null:document.activeElement?.closest(".tabs button")?.getAttribute("aria-label");
  if(navigating){state.key=key;state.tab="";state.section="";state.taskFilter={};state.intelLane="";}
  handlers.clear();
  try{
    if(!boot||reload)boot=await get("/bootstrap");
    if(drawID!==state.epoch)return;
    if(path==="report" && id){
      const modeHint=(await get("/jobs/"+ID(id))).type;
      side=modeHint==="compliance"?"tender":"bid";
    }
    shell(path);
    const screens={home:homepage,bidnew:()=>createForm("strategy"),selfcheck:()=>createForm("selfcheck",id),upload:()=>createForm("compliance"),
      report:()=>reportScreen(id),reports:()=>recordsScreen("bid"),"review-records":()=>recordsScreen("review"),parse:()=>parseScreen(id),
      office:()=>officeScreen(id,third),rules:rulesScreen,risks:riskLibrary,templates:templatesScreen,library:()=>libraryScreen(id),
      news:()=>newsScreen(id),chat:()=>chatScreen(id),skills:()=>skillsScreen(id),org:orgScreen,audit:()=>auditScreen(),
      support:supportScreen,settings:settingsScreen};
    const output=await(screens[path]||homepage)();
    if(drawID!==state.epoch)return;
    const page=$("#page");
    if(typeof output==="string")refresh(output);else{refresh(output.html);output.mount?.();}
    page.setAttribute("aria-busy","false");
    if(tabLabel){
      const tab=$$(".tabs button",page).find(button=>button.getAttribute("aria-label")===tabLabel && button.classList.contains("active"));
      tab?.focus({preventScroll:true});
    }
    window.scrollTo(0,scrollY);
  }catch(e){
    if(drawID!==state.epoch)return;
    if(e.status===401){loginScreen();return;}
    if(!$("#page"))$("#app").innerHTML='<main id="page" class="content"></main>';
    refresh(section("页面加载失败",notice(e.message,"bad"),btn("重试",()=>draw(true))+nav("home","返回工作台","button")));
  }
}
window.addEventListener("hashchange",()=>draw());
draw(true);
