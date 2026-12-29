"use strict";
const publishedReader = window.Guanlan;
if(document.documentElement.hasAttribute("data-public-reader")&&!publishedReader){
  document.getElementById("stories").textContent="阅读器加载失败，请刷新页面重试。";
  document.getElementById("sourceinfo").textContent="暂时无法打开公开档案";
  document.getElementById("main").setAttribute("aria-busy","false");
  throw Error("公开阅读器未加载");
}
const $ = id => document.getElementById(id);
const esc = value => String(value??"").replace(/[&<>"']/g,s=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[s]));
const shapes = {
  search:'<circle cx="10.5" cy="10.5" r="6.8"/><path d="m16 16 5 5"/>',
  mark:'<path d="M6 3h12a1 1 0 0 1 1 1v17l-7-5-7 5V4a1 1 0 0 1 1-1Z"/>',
  settings:'<path d="M4 7h7m4 0h5M4 17h4m4 0h8"/><circle cx="13" cy="7" r="2.4"/><circle cx="10" cy="17" r="2.4"/>',
  refresh:'<path d="M20 11a8 8 0 0 0-14-5L3 9m0-6v6h6m-5 4a8 8 0 0 0 14 5l3-3m0 6v-6h-6"/>',
  left:'<path d="m14.5 5-7 7 7 7"/>', right:'<path d="m9 5 7 7-7 7"/>',
  down:'<path d="m5 9 7 7 7-7"/>',close:'<path d="m5 5 14 14M19 5 5 19"/>',
  arrow:'<path d="M4 12h16m-7-7 7 7-7 7"/>',
  out:'<path d="M7 17 18 6M7 6h11v11"/>',
  date:'<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4m8-4v4M8 15h2m4 0h2"/>',
  download:'<path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  folder:'<path d="M3 10h18l-2 10H5L3 10V5h7l2 2h7v3"/>',
  tick:'<path d="m4 12 5 5L20 6"/>',
};
const icon = n=>`<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">${shapes[n]}</svg>`;
document.querySelectorAll("[data-icon]").forEach(s=>s.outerHTML=icon(s.dataset.icon));
const categories = ["AI","电商","政治","科技","经济"];
const format = (stamp,long=false)=> {
  const value = new Date(stamp*1000+28800000).toISOString();
  return (long?value.slice(0,10)+" ":"")+value.slice(11,16);
};
const md = day=>`${Number(day.slice(5,7))}月${Number(day.slice(8))}日`;
const ymd = day=>day.slice(0,4)+"年"+md(day);
const wk = day=>"星期"+"日一二三四五六"[new Date(day+"T00:00Z").getUTCDay()];
const timeFor = row=>state.mode==="day"?format(row.published):format(row.published,true);
const monthShift = (day,n)=>new Date(Date.UTC(+day.slice(0,4),+day.slice(5,7)-1+n,1)).toISOString().slice(0,10);
const api = async (url,data)=>{
  if(publishedReader)return publishedReader.request(url,data);
  const res = await fetch(url, data===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json","X-Daybook":"1"},body:JSON.stringify(data)});
  const result = await res.json();
  if(!res.ok) throw Error(result.error||"本地服务暂时无法访问");
  return result;
};
let S, D, channels={}, stories=new Map(), epoch=0, toastTimer, polling, wasBusy=false, stopped=false;
let state, activeTrack="", reloadNeeded=false;
const initial = ()=>({mode:"day",day:"",topic:"",area:"",q:"",batch:"",page:1,source:"",order:"",only_saved:"",month:"",lens:"",lang:""});
function fromURL(){
  let obj=initial();
  const query=publishedReader&&location.hash.startsWith("#?")?location.hash.slice(2):location.search;
  for(const [key,value] of new URLSearchParams(query)) if(Object.hasOwn(obj,key)) obj[key]=value;
  if(!["day","week","month","archive"].includes(obj.mode)) obj.mode="day";
  if(obj.only_saved!=="1") obj.only_saved="";
  return obj;
}
const params = obj=>new URLSearchParams(Object.entries(obj).filter(([k,v])=>v!==""&&v!=null&&!(k==="page"&&v==1)));
const isArchive=()=>state.mode==="archive";
function toast(message){
  clearTimeout(toastTimer);
  $("toast").textContent=message;
  $("toast").hidden=false;
  toastTimer=setTimeout(()=>$("toast").hidden=true,3200);
}
function fail(error){
  reloadNeeded=true;
  const fallback=publishedReader?"暂时无法连接到公开站点，请检查网络。":"无法连接。请用“打开观澜”快捷方式启动本机服务。";
  $("notice").innerHTML=`<div class="notice warning">${esc(error.message==="Failed to fetch"?fallback:error.message)} <button data-action="home">重新打开首页</button></div>`;
}
function go(patch, pos="top"){
  ++watchTicket;
  ++deltaTicket;
  if($("dialog").open) $("dialog").close();
  state={...state,page:1,...patch};
  const q=params(state).toString();
  const base=publishedReader?new URL(".",location.href).pathname:"/";
  history.pushState(null,"",base+(q?(publishedReader?"#?":"?")+q:""));
  load(pos);
}
function setMode(mode){
  const isSaved=mode==="saved";
  go({mode:isSaved?"archive":mode,only_saved:isSaved?"1":"",
      day:state.day||"",month:"",order:"",
      ...(isSaved?{q:"",topic:"",area:"",source:"",lang:"",lens:""}:{})});
}
function openDay(day){go({mode:"day",day,month:"",only_saved:"",q:"",topic:"",area:"",source:"",order:"",lens:"",lang:""});}
function openSheet(content){
  $("sheet").innerHTML=content;
  if(!$("dialog").open) $("dialog").showModal();
  $("dialog").scrollTop=0;
}
const closeBtn=()=>`<button aria-label="关闭" class="square" data-action="close">${icon("close")}</button>`;
const button=(label,attr,cls="",title="")=>`<button class="${cls}" ${attr} ${title?`title="${esc(title)}" aria-label="${esc(title)}"`:""}>${label}</button>`;
const selected=(a,b)=>a===b?' aria-pressed="true"':' aria-pressed="false"';
function switchBtn(text,key,value) {
  return button(text,`data-${key}="${value}"${selected(state[key],value)}`);
}
function tag(topic){return `<span class="tag t${categories.indexOf(topic)}">${esc(topic)}</span>`;}
const outlet=row=>esc(channels[row.source]?.name||row.source);
const meta=row=>`${outlet(row)}<span>·</span>${esc(timeFor(row))}${channels[row.source]?.lang==="en"?"<span>英文</span>":""}`;
const label=row=> row.label?`<span class="caution">${row.label}</span>`:"";
const viewTitle=row=>esc(row.intact?.title||row.title);
const viewBrief=row=>esc(row.intact?.summary||row.summary);
const qualityNote=row=>row.intact?`<span class="qualityNote">本版文字异常，下方内容取自版本 #${row.intact.batch}</span>`:"";
const bookmark=row=>button(icon("mark"),`data-mark="${row.id}" aria-pressed="${row.saved}"`,"save square",row.saved?"取消收藏":"收藏这条报道");
function link(row,caption="查看原文"){
  return `<a class="orig" href="${esc(row.url)}" target="_blank" rel="noopener noreferrer">${caption} ${icon("out")}</a>`;
}
function showHeader(){
  const tab=state.only_saved?"saved":state.mode;
  const v=S.batch;
  const anchor=D.day;
  const n=Number(anchor.slice(5,7));
  const current=D.start<=S.today&&D.end>=S.today;
  const dayName = state.mode==="day"?ymd(anchor)+"　"+wk(anchor)
      :state.mode==="week"?ymd(D.start)+" 至 "+(D.start.slice(0,4)===D.end.slice(0,4)?md(D.end):ymd(D.end))
      :state.mode==="month"?anchor.slice(0,4)+"年"+n+"月"
      :S.min?S.min+"　—　"+S.max:"暂无档案";
  const titles={day:current?"今日简报":"每日简报",week:current?"本周回顾":"每周回顾",month:current?"本月回顾":"每月回顾",archive:state.q?"搜索结果":"历史档案",saved:"我的收藏"};
  document.querySelectorAll("nav button").forEach(b=>{
    if(b.dataset.mode===tab)b.setAttribute("aria-current","page");
    else b.removeAttribute("aria-current");
  });
  document.title=titles[tab]+" · 观澜";
  $("eyebrow").textContent=dayName;
  $("tracking").innerHTML=D.lens?`<div class="tracking">${button("经营观察"+icon("right"),'data-action="watch"')}<b>${esc(D.lens)}</b>
    <span>按标题和短摘匹配</span>${button(icon("close")+'取消专题','data-lens=""',"text")}</div>`:"";
  $("heading").innerHTML=esc(titles[tab])+`<span class="headcount">${D.count.toLocaleString()} 条报道${state.mode!=="day"?`<i></i>覆盖 ${D.coverage} 天`:""}</span>`;
  const fullTime=v?format(v.finished,true):"";
  const otherDay=!!v&&fullTime.slice(0,10)!==S.today;
  const timeLabel=state.batch?"版本":S.available?"更新于":"检查于";
  const sourceCount=`${S.available}/${S.total} 个频道可用`;
  $("sourceinfo").innerHTML=`<span class="lamp ${(!v||S.available!==S.total)?"warn":""}"></span>${v?
    `<span class="channelCount">${sourceCount} <i></i> </span><span class="channelTime">${timeLabel} ${otherDay?`<span class="updateYear">${fullTime.slice(0,5)}</span>${fullTime.slice(5)}`:fullTime.slice(11)}</span>`:"等待首次收录"}`;
  $("sourceinfo").setAttribute("aria-label",v?`${sourceCount} ${timeLabel} ${otherDay?fullTime:fullTime.slice(11)}`:"等待首次收录");
  $("refresh").disabled=S.busy;
  $("refresh").lastElementChild.textContent=S.busy?"更新中":publishedReader?"检查新版":"更新";
  if(document.activeElement!==$("term")) $("term").value=state.q;
  $("notice").innerHTML=(state.batch?`<div class="notice">${icon("clock")} 正在回看 ${format(v.finished,true)} 的收录版本 #${v.id}，当前收藏状态不回退。${button("回到最新",'data-version=""')}</div>`:"")
    +(S.error?`<div class="notice warning">${esc(S.error)}</div>`:"")
    +(v&&!S.available?'<div class="notice warning">此批次没有可用来源，以下为此前保存的内容。</div>':"");
  const unit={day:"天",week:"周",month:"月"}[state.mode];
  const today={day:"今天",week:"本周",month:"本月"}[state.mode];
  const displayDay=state.mode==="month"?anchor.slice(0,7):anchor;
  const jump=`<label class="datepicker" title="选择日期">${icon("date")}<span>${isArchive()?"按日期跳转":displayDay}</span>${icon("down")}<input type="date" id="jump" aria-label="选择日期" min="1971-01-01" max="${S.today}" value="${anchor}"></label>`;
  $("period").innerHTML=`<div class="switcher">${isArchive()?jump:
    button(icon("left"),`data-period="${D.prev}"`,"square","上一"+unit)
    +jump+button(icon("right"),D.next?`data-period="${D.next}"`:"disabled","square","下一"+unit)
    +(!current?button(today,'data-period=""',"today"):"")}</div>
    <div class="periodtools">${v&&!isArchive()?button("国内外速览",'data-action="overview"',"subtle openOverview"):""}${v?button("本轮变化",'data-action="changes"',"subtle newChanges"):""}${button(icon("clock")+"收录版本",'data-action="versions"',"subtle")}${button(icon("download")+"导出",'data-action="export"',"subtle")}</div>`;
}
function globe(){
  // Orthographic wireframe; paired elliptical arcs form the illuminated meridians.
  let paths="";
  for(let k=-75;k<=75;k+=15) {
    const rad=k*Math.PI/180, y=146*Math.sin(rad), rx=Math.cos(rad)*146;
    paths+=`<ellipse cy="${y*.96}" rx="${rx}" ry="${rx*.25}"/>`;
    if(k>0)paths+=`<ellipse rx="${146*Math.sin(rad)}" ry="146"/>`;
  }
  const dots=[[46,-53],[-76,-14],[93,60],[-30,71],[75,-102],[111,-28],[-94,77],[-11,-80],[31,10],[-120,5],[67,95],[-18,-130]];
  return `<svg class="globe" viewBox="0 0 400 375" aria-hidden="true"><defs>
    <radialGradient id="sea" cx="32%" cy="25%" r="70%"><stop stop-color="#53bbae" stop-opacity=".32"/><stop offset="1" stop-color="#123e3e" stop-opacity=".02"/></radialGradient>
    <pattern id="mesh" width="5" height="5" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.1" fill="#7cd9c1" opacity=".69"/></pattern>
    </defs>
    <g transform="translate(214,192) rotate(17)"><circle r="146" fill="url(#sea)" stroke="#63c6b9" stroke-opacity=".45"/>
    <g fill="none" stroke="#76cec0" stroke-width=".7" opacity=".34">${paths}</g>
    <path d="M-136 -47L-112 -79 -88 -82 -84 -97 -63 -108 -20 -120 -4 -100 8 -103 39 -88 79 -90 98 -71 113 -61 122 -43 104 -26 82 -19 68 8 52 30 39 8 41 -5 22 -12 17 12 -3 29 -5 9 -22 -6 -31 8 -47 -6 -54 -22 -69 -28 -76 -39 -80 -15 -96 -33 -110 -26 -121 -31Z M-97 -12L-59 -13 -38 9 -33 20 -7 21 -28 43 -36 77 -57 102 -68 89 -81 47 -114 43 -129 14Z M51 66L69 54 95 54 112 73 100 93 70 88 54 96 42 85Z M58 20L70 22 82 42 69 35Z M95 -11L106 -22 101 -8 92 1Z M-120 -61L-116 -78 -104 -70Z" fill="url(#mesh)"/>
    <g fill="none" stroke="#90d5c7"><circle r="166" stroke-dasharray="1 5" opacity=".48"/><ellipse rx="207" ry="58" transform="rotate(-48)" opacity=".52"/><path d="M-149 49Q2 -157 121 -57M-99 73Q62 -92 133 8" opacity=".57" stroke-dasharray="4 5"/></g>
    ${dots.map(([x,y],i)=>`<circle cx="${x}" cy="${y}" r="${i%3===0?4:2.4}" fill="#ffdc88"/><circle cx="${x}" cy="${y}" r="${i%3===0?8:5}" stroke="#ffdc88" stroke-opacity=".5" fill="none"/>`).join("")}</g></svg>`;
}
function front(){
  const [lead,...others]=D.highlights;
  if(!lead){$("headlines").innerHTML="";return;}
  const issues={day:"每日",week:"每周",month:"每月"};
  const focus = `<button class="lead" data-story="${lead.id}">${globe()}<span class="splash">${issues[state.mode]}焦点<i></i>${esc(lead.focus)}　/　${esc(lead.area)}${lead.label?"　·　"+lead.label:""}</span>
    <strong>${viewTitle(lead)}</strong><span class="summary">${viewBrief(lead)}</span><span class="byline">${meta(lead)}</span><span class="circle">${icon("arrow")}</span></button>`;
  $("headlines").innerHTML=`<section class="cover ${others.length?"":"solo"}" aria-label="本期焦点">${focus}
    ${others.length?`<div class="sideleads">${others.map(row=>`<button data-story="${row.id}" class="sidelead">
    <span class="smallmeta">${tag(row.focus)} ${row.area} <span>·</span> ${outlet(row)} ${label(row)}</span>
    <strong>${viewTitle(row)}</strong>${icon("out")}</button>`).join("")}</div>`:""}</section>`;
}
function drawTimeline(){
  if(isArchive()){
    const groups=Object.entries(D.months||{}).sort((a,b)=>b[0].localeCompare(a[0]));
    const track=D.timeline.length?`<section class="chronicle"><h2>相关进展</h2><span>按报道时间选取不同日期的标题</span>
      <div>${D.timeline.map(t=>`<button data-story="${t.lead.id}"><b>${t.from}</b>
      <span>${viewTitle(t.lead)}</span></button>`).join("")}</div></section>`:"";
    const months=groups.length&&!state.q&&!state.only_saved?`<section class="months" aria-label="按月回看">
      ${groups.map(([ym,n])=>`<button data-readmonth="${ym}-01"><strong>${ym.slice(0,4)} 年 ${Number(ym.slice(5))} 月</strong><small>${n} 条 ${icon("arrow")}</small></button>`).join("")}</section>`:"";
    $("chronicle").innerHTML=track+months;
    return;
  }
  const tracks=D.tracks||[];
  const active=tracks.find(x=>x.name===activeTrack);
  const points=active?.points||D.timeline;
  const max=Math.max(...points.map(i=>i.count),1);
  if(!points.length||!D.count){$("chronicle").innerHTML="";return;}
  const note=active?`标题提及 ${active.count} 条，覆盖 ${active.days} 天 · 选取不同日期的代表报道`:"按发布时间分段 · 代表报道";
  const controls=tracks.length?`<div class="trackPicks" aria-label="切换时间线话题">
      ${button("按日期",`data-track=""${selected(active?.name||"","")}`)}
      <span>按话题</span>${tracks.map(t=>button(esc(t.name),`data-track="${esc(t.name)}"${selected(active?.name,t.name)}`)).join("")}
      </div>`:"";
  $("chronicle").innerHTML=`<section class="chronicle"><h2>${state.mode==="week"?"一周脉络":"月度脉络"}</h2><span>${note}</span>
    ${controls}
    <div>${points.map(t=>`<button ${t.lead?`data-story="${t.lead.id}"`:"disabled"}><b>${md(t.from)}${t.from===t.to?"":` – ${md(t.to)}`}</b><small>${t.count} 条</small>
    <progress max="${max}" value="${t.count}" aria-label="${md(t.from)} 报道量"></progress><span>${t.lead?viewTitle(t.lead):"未收录"}</span></button>`).join("")}</div>
    ${active?`<div class="trackFoot">同一关键词可能对应多件事。${button("查本期标题和短摘"+icon("arrow"),`data-term="${esc(active.name)}"`,"text")}</div>`:""}
    </section>`;
}
function showList(){
  function count(c){return `<small>${c||0}</small>`;}
  const waiting=!state.batch&&state.mode==="day"&&D.day===S.today&&S.max&&S.max<S.today;
  const emptyText=waiting
    ? (S.busy?"正在检查今天的公开来源。":S.next>S.now?"下次检查预计在 "+format(S.next,true)+"。":"即将检查公开来源。")
       +" 新报道会按发布时间归档。"
    : "未收录不代表没有事件发生。可在日历中选择有标记的日期。";
  $("topics").innerHTML=switchBtn("全部"+count(D.total),"topic","")+categories.map(t=>switchBtn(t+count(D.counts[t]),"topic",t)).join("");
  $("regions").innerHTML=["","国内","国际"].map(v=>switchBtn(v||"全部地区","area",v)).join("");
  const reset=state.q||state.topic||state.area||state.source||state.lens||state.lang;
  $("subbar").innerHTML=`<div>${state.q?button(esc(state.q)+icon("close"),'data-action="unsearch"',"query","清除关键词"):""}
    <select aria-label="来源筛选" id="source"><option value="">全部来源</option>${S.channels.map(c=>`<option value="${c.key}" ${c.key===state.source?"selected":""}>${esc(c.name)}</option>`).join("")}</select>
    <select aria-label="频道语种" id="lang">${[["","全部语种"],["zh","中文频道"],["en","英文频道"]].map(([k,n])=>`<option value="${k}" ${state.lang===k?"selected":""}>${n}</option>`).join("")}</select>
    ${reset?button("清除筛选",'data-action="clear"',"text"):""}</div>
    <div>${button((state.order?"从早到晚":"最新在前")+icon("down"),'data-action="order"',"text")}</div>`;
  $("stories").innerHTML=D.items.length?D.items.map(row=>`<article>
    <div class="smallmeta">${row.topics.map(tag).join("")} <span>${row.area}</span>${label(row)}</div>
    ${qualityNote(row)}
    <h3><button data-story="${row.id}">${viewTitle(row)}</button></h3>
    ${row.summary?`<p>${viewBrief(row)}</p>`:""}
    <div class="byline">${meta(row)}${row.bilingual?`<span class="bilingual">中英双语</span>`:row.also.length?`<span>同标题另有 ${row.also.length} 条</span>`:""}
    ${row.batch!==row.first_batch?button("修订记录",`data-revisions="${row.id}"`,"historyLink"):""} ${link(row,"原文")}</div>
    ${bookmark(row)}</article>`).join(""):`<div class="empty">${icon("folder")}
      <h3>${state.only_saved?"暂无匹配的收藏":reset?"没有符合条件的报道":S.busy?"正在收录报道…":!S.batch?"还没有收录记录":"这一期暂无收录"}</h3>
      <p>${reset?"换个关键词或取消筛选后重试。":state.only_saved?"点击报道右侧的书签，方便下次继续阅读。":emptyText}</p>
      ${reset?button("清除筛选",'data-action="clear"',"primary"):waiting?button("回看 "+md(S.max)+" 的简报",`data-date="${S.max}"`,"primary"):button("查看历史档案",'data-mode="archive"',"primary")}</div>`;
  $("pages").innerHTML=D.pages<=1?"":button(icon("left")+"上一页",D.page>1?`data-page="${D.page-1}"`:"disabled","subtle")+`<span>${D.page} / ${D.pages}</span>`+button("下一页"+icon("right"),D.page<D.pages?`data-page="${D.page+1}"`:"disabled","subtle");
}
function sidebar(){
  const note=!state.batch&&!isArchive()&&D.start<=S.today&&S.today<=D.end?S.next_notice:null;
  $("observe").innerHTML=`<div class="observeTop"><h2>经营观察</h2>${button("看线索"+icon("arrow"),'data-action="watch"',"text")}</div>
    ${note?`<button class="previewRule" data-action="rules"><span>${esc(md(note.date))} · ${esc(note.kind)}</span>
      <b>${esc(note.platform)} · ${esc(note.title)}</b></button>`:""}
    <div class="observeLinks">${button("规则日历"+icon("right"),'data-action="rules"')+button("经济指标"+icon("right"),'data-action="metrics"')}</div>`;
  const m=D.month,prev=monthShift(m,-1),next=monthShift(m,1);
  const from=(new Date(m+"T00:00Z").getUTCDay()+6)%7;
  let cells="<span></span>".repeat(from);
  for(let i=1;i<=Math.round((Date.parse(next)-Date.parse(m))/86400000);i++){
    const item=m.slice(0,8)+String(i).padStart(2,"0");
    const total=D.calendar[item]||0;
    const classes= [total?"has":"",!isArchive()&&D.start<=item&&D.end>=item?"range":"",
                   !isArchive()&&item===D.day?"chosen":"",item===S.today?"now":""].join(" ");
    cells+=button(String(i),item>S.today?"disabled":`data-date="${item}"`,classes,`${ymd(item)} · ${total} 条报道`);
  }
  $("calendar").innerHTML=`<div class="calhead"><h2>${m.slice(0,4)}年${Number(m.slice(5,7))}月</h2>
    ${button(icon("left"),`data-month="${prev}"`,"square","日历上个月")}${button("今",'data-action="home"',"today","回到今日简报")}${button(icon("right"),next>S.today?"disabled":`data-month="${next}"`,"square","日历下个月")}</div>
    <div class="calgrid">${[..."一二三四五六日"].map(v=>`<small>${v}</small>`).join("")}${cells}</div>
    <div class="calnote"><span class="lamp"></span>有收录的日期 <button data-readmonth="${m}">看本月 ${icon("arrow")}</button></div>`;
  $("terms").hidden=!D.terms.length;
  $("terms").innerHTML=`<h2>${isArchive()?"档案关键词":"本期关键词"}</h2><div>${D.terms.map(([term,n])=>button(esc(term)+`<small>${n}</small>`,`data-term="${esc(term)}"`,"keyword")).join("")}</div><small>按标题提及次数统计，点击筛选</small>`;
  $("overview").innerHTML=`<h2>收录说明</h2><p>${S.min?`从 ${S.min} 起，共 ${S.days} 天有记录。`:""}各频道提供的历史长度不同，早期内容可能不完整。</p>
    <p>同日同标题、OpenAI 同日同路径的中英文稿合并展示。主题允许交叉，栏目数量不可相加。语种按频道划分，主题、地区与焦点由规则初选。</p>
    ${button("查看来源与更新"+icon("arrow"),'data-action="sources"',"text") }`;
}
async function load(pos="stay"){
  const ticket=++epoch;
  $("main").setAttribute("aria-busy","true");
  try{
    const snapshot=await api("/api/status?"+params({batch:state.batch}));
    if(ticket!==epoch)return;
    const day=state.day||(state.batch&&snapshot.batch?format(snapshot.batch.finished,true).slice(0,10):"");
    const report=await api("/api/read?"+params({...state,day,batch:snapshot.batch?.id||""}));
    if(ticket!==epoch)return;
    S=snapshot;D=report;
    wasBusy=S.busy;
    channels=Object.fromEntries(S.channels.map(s=>[s.key,s]));
    stories=new Map([...D.items,...D.highlights,...D.timeline.map(t=>t.lead).filter(Boolean),
      ...(D.tracks||[]).flatMap(t=>t.points.map(p=>p.lead))].map(r=>[r.id,r]));
    showHeader();front();drawTimeline();showList();sidebar();
    reloadNeeded=false;
    if(pos==="top")scrollTo({top:0,behavior:"instant"});
    if(pos==="feed")$("feed").scrollIntoView();
    if(pos==="cal"&&innerWidth<920)$("calendar").scrollIntoView();
    schedule();
  }catch(e){if(ticket===epoch){fail(e);schedule();}}
  finally{if(ticket===epoch)$("main").setAttribute("aria-busy","false");}
}
function detail(row){
  if(!row)return;
  const items=D.items, i=items.findIndex(x=>x.id===row.id);
  openSheet(`<div class="dtop"><div class="smallmeta">${row.topics.map(tag).join("")} ${row.area} ${label(row)}</div>${closeBtn()}</div>
    ${qualityNote(row)}
    <h2 id="dialogTitle" class="storytitle">${viewTitle(row)}</h2>
    <div class="byline">${outlet(row)} <span>·</span> ${channels[row.source].kind} <span>·</span> ${format(row.published,true)} 北京时间</div>
    <div class="excerpt"><b>${channels[row.source].lang==="en"?"英文来源摘录":"来源摘录"}</b>
    <p>${viewBrief(row)||"该频道只提供了标题。请打开原文阅读详情。"}</p>
    ${link(row,"前往原文")}</div>
    ${row.bilingual?row.also.filter(r=>r.language).map(alt=>{
      const lang=alt.language==="en"?"英文":"中文";
      return `<details class="otherLanguage"><summary>查看官方${lang}版 ${icon("down")}</summary><strong lang="${alt.language}">${esc(alt.title)}</strong><p lang="${alt.language}">${esc(alt.summary)}</p>${link(alt,"前往"+lang+"原文")}</details>`;
    }).join(""):
      row.also.length?`<div class="same"><b>同日同标题</b>${row.also.map(r=>link(r,outlet(r))).join("")}</div>`:""}
    ${row.batch!==row.first_batch?button("查看这篇的修订记录"+icon("arrow"),`data-revisions="${row.id}"`,"follow"):""}
    ${[...new Set([...D.terms.map(t=>t[0]),"拼多多","京东","淘宝","抖音","亚马逊","OpenAI","ChatGPT","Claude","谷歌","英伟达","DeepSeek","微软","外交部","华为","国务院","人工智能","跨境电商","芯片"])].filter(k=>row.title.toLowerCase().includes(k.toLowerCase())).slice(0,3).map(k=>button("追踪「"+esc(k)+"」"+icon("arrow"),`data-follow="${esc(k)}"`,"follow")).join("")}
    <div class="dbottom"><button data-mark="${row.id}" class="subtle" aria-pressed="${row.saved}">${icon("mark")} ${row.saved?"已收藏":"收藏"}</button>
      ${button(icon("date")+"当日日报",`data-date="${row.day}"`,"subtle")}
      <div class="grow"></div>${i<0?"":button(icon("left"),i>0?`data-story="${items[i-1].id}"`:"disabled","square","上一条")+button(icon("right"),i+1<items.length?`data-story="${items[i+1].id}"`:"disabled","square","下一条")}</div>
    <small class="disclaimer">初次收录于版本 #${row.first_batch} · ${row.intact?"展示较早的完整文字，异常记录见修订记录":"当前内容来自版本 #"+row.batch}。摘录可能截短，以原文为准。</small>`);
}
function showSources(){
  const b=S.batch;
  const help=publishedReader
    ?"云端程序计划每小时检查一次公开来源。电脑关机也能采集，实际发布可能有延迟。收藏只保存在本设备的这个浏览器里，清除网站数据会移除收藏。"
    :"运行时每 "+(S.interval/60)+" 分钟检查一次。关闭页面后继续更新，退出服务或关机后暂停。重新打开时检查是否需要更新。";
  openSheet(`<div class="dtop"><h2 id="dialogTitle">来源与设置</h2>${closeBtn()}</div>
    <div class="info"><b>${state.batch?`收录版本 #${b.id}`:publishedReader?"观澜 · 公开阅读站":"本机阅读服务"}</b>
    <p>${help}</p>
    <p>${S.busy?"正在更新…":S.next?(publishedReader?"下次计划 ":"下次检查 ")+format(S.next,true):"正在等待首次检查"}　·　北京时间</p>
    ${publishedReader&&b?.last_ok?`<p>最近有频道成功的时间　${format(b.last_ok,true)}</p>`:""}</div>
    <h3>${S.available} / ${S.total} 个频道获取成功</h3>
    <p class="note">${b?`${format(b.finished,true)} 检查，新增 ${b.added} 条，修订 ${b.revised} 条。`:""}绿色表示订阅可读，不保证频道当天发布新内容。点击来源可查其全部历史。</p>
    <div class="sources">${S.channels.map(c=>{
      const r=c.receipt;
      const stamp=r?.latest?format(r.latest,true):"—";
      return `<button data-source="${c.key}"><span class="lamp ${r?.outcome==="ok"?"":"warn"}"></span><span><strong>${esc(c.name)}</strong><small>${r?`最新发布 ${stamp}${r.outcome==="error"&&r.last_ok?` · 上次成功 ${format(r.last_ok,true)}`:""}`:"此版本尚未接入"}</small>
          ${r?.detail?`<small class="${r.outcome==="ok"?"":"caution"}">${esc(r.detail)}</small>`:""}</span>
          <small>${c.kind} · ${c.lang==="en"?"英文":"中文"}</small>${icon("right")}</button>`;
    }).join("")}</div>
    <p class="note">订阅源提供标题和有限摘要。系统优先选择含发布、调整等变化词的标题，兼顾领域、地区和时效。标签为自动提示，可能误分。点击原文会在新标签页访问发布方。</p>
    <div class="dbottom">${button("回看收录版本",'data-action="versions"',"subtle")}<div class="grow"></div>${publishedReader?"":button("退出本机服务",'data-action="askstop"',"subtle danger")}</div>`);
}
let versionTicket=0;
async function showVersions(before="",day=""){
  const ticket=++versionTicket, context=epoch;
  const rows=await api("/api/versions?"+params({before,day}));
  if(ticket!==versionTicket||epoch!==context)return;
  const currentDay=S.batch?format(S.batch.finished,true).slice(0,10):S.today;
  const pick=day||(S.since&&D.day>=S.since&&D.day<=S.today?D.day:currentDay);
  const recovery=before||day?button("最近版本",'data-action="versions"',"text"):"";
  const earlier=rows.at(-1)?.has_more?button("更早版本",`data-before="${rows.at(-1).id}" data-collected="${esc(day)}"`,"subtle"):"";
  openSheet(`<div class="dtop"><h2 id="dialogTitle">回看收录版本</h2>${closeBtn()}</div>
   <p class="note">${S.since?"从 "+esc(S.since)+" 起保存每次收录。":""}这里按北京时间查更新完成的日期。查更早发布的报道，请用首页日历。旧版本不含后来补录的内容。</p>
   ${S.since?`<div class="versionPick"><label>收录日期<input type="date" id="versionDay" required min="${S.since}" max="${S.today}" value="${esc(pick)}"></label>
      ${button("查看当天",'data-action="versionDay"',"subtle")}${button("回到最新版本",'data-version=""',"primary")}</div>`:""}
   <div class="versionScope"><strong>${day?esc(ymd(day)):"全部日期"}${before?" · 较早批次":""}</strong>${recovery}</div>
   <div class="sources versions">${rows.length?rows.map(r=>`<button data-version="${r.id}"><small>#${r.id}</small><span><strong>${format(r.finished,true)}</strong>
    <small>新增 ${r.added} · 修订 ${r.revised} · ${r.available}/${r.total} 个频道可用</small></span>${icon(S.batch?.id===r.id?"tick":"right")}</button>`).join(""):'<p class="note">没有找到这一日期的收录记录，可换个日期查看。</p>'}</div>
    ${earlier?`<div class="dbottom">${earlier}</div>`:""}`);
}
function schedule(){
  clearTimeout(polling);
  if(!stopped)polling=setTimeout(check,wasBusy?1800:45000);
}
async function check(){
  try{
    const p=await api("/api/ping");
    if(!p.busy&&wasBusy){
      wasBusy=false;await load();
      toast(p.error||"已检查更新，历史记录已保存");
    }else if(reloadNeeded||!S||p.latest!==S.latest||p.busy!==S.busy||p.error!==S.error||S.today!==format(p.now,true).slice(0,10)){
      await load();
    }
  }catch(e){fail(e);}
  schedule();
}
async function refresh(){
  if(publishedReader){
    const prior=S?.latest;
    $("refresh").disabled=true;
    try{
      await publishedReader.check(true);
      await load();
      if(!reloadNeeded)toast(state.batch?"当前仍是历史版本":prior===S?.latest?"当前已是最新发布版":"已读取最新发布版");
    }catch(error){
      if(S){const p=await api("/api/ping");S.error=p.error;showHeader();}
      throw error;
    }finally{$("refresh").disabled=false;}
    return;
  }
  const res=await api("/api/sync",{});
  if(res.state==="wait"){toast("刚刚已检查，两次手动更新至少间隔 2 分钟。");return;}
  if(res.state==="stopping"){toast("本机服务正在退出。");return;}
  wasBusy=true;
  S.busy=true;showHeader();
  toast(state.batch?"正在更新最新档案，当前仍显示旧版本":"正在检查公开来源…");
  schedule();
}
async function toggle(row){
  const next=!row.saved;
  await api("/api/mark",{id:row.bookmark_id,saved:next});
  if($("dialog").open&&state.only_saved&&!next)$("dialog").close();
  const oldId=row.id;
  const showing=$("dialog").open;
  await load();
  if(showing&&$("dialog").open&&stories.has(oldId))detail(stories.get(oldId));
  toast(next?"已加入收藏":"已取消收藏");
}
function glanceCell(topic,cell){
  const row=cell.lead;
  if(!row)return `<div class="glanceBlank"><small>${esc(cell.area)}</small>暂无收录</div>`;
  const stamp=state.mode==="day"?format(row.published):md(row.day);
  const scope=`data-readtopic="${esc(topic)}" data-readarea="${esc(cell.area)}"`;
  return `<div class="glanceCell">
      <div class="glanceMeta"><span>${esc(cell.area)} · ${outlet(row)} · ${esc(stamp)}</span>
        ${button("共 "+cell.count+" 条"+icon("right"),scope,"text","查看"+cell.area+topic+"全部 "+cell.count+" 条")}</div>
      <details><summary>${label(row)}${viewTitle(row)}${icon("down")}</summary>
        <div>${qualityNote(row)}<p>${viewBrief(row)||"该来源仅提供标题。"}</p>${link(row,"前往原文")}</div>
      </details>
    </div>`;
}
async function showOverview(){
  if(!D||isArchive())return;
  const edition=D;
  const data=D.overview?.length?D:await api("/api/read?"+params({day:D.day,mode:D.mode,batch:D.batch}));
  if(D!==edition||$("dialog").open)return;
  if(!data.overview?.length){toast("速览暂不可用，请稍后刷新。");return;}
  const stamp=data.mode==="day"?ymd(data.day):data.start+" 至 "+data.end;
  openSheet(`<section class="glanceDesk"><div class="dtop"><h2 id="dialogTitle">国内外速览</h2>${closeBtn()}</div>
    <p class="glanceStamp">${esc(stamp)}　·　版本 #${data.batch}　·　本期全部来源</p>
    <p class="glanceHelp">点标题读短摘，点条数进入相应栏目。每栏选取一条代表报道，跨领域报道会重复计入。</p>
    ${data.overview.map(group=>`<div class="glanceRow"><h3>${tag(group.topic)}</h3>${group.cells.map(c=>glanceCell(group.topic,c)).join("")}</div>`).join("")}
    </section>`);
}
let watchData, watchTicket=0;
const scopeName={day:"日报",week:"周报",month:"月报"};
const paneNames={signals:"经营线索",dates:"规则日历",metrics:"经济指标"};
function ruleEntry(row,open){
  const provisional=row.kind==="公示预计";
  const dateHint=row.days>0?("还有 "+row.days+" 天"):row.days===0?"今天":provisional?"待查正式版":"";
  return `<details class="ruleItem" ${open?"open":""}>
    <summary><span class="ruleDate">${esc(row.date)}<em class="${provisional?"tentative":""}">${esc(row.kind)}</em></span>
    <span><span class="ruleBy">${esc(row.platform)}${dateHint?"　·　"+dateHint:""}</span><b>${esc(row.title)}</b></span>${icon("down")}</summary>
    <div class="ruleBody"><div class="evidence">${esc(row.issued)}　·　${esc(row.checked)} 核对</div>
    ${[["适用范围",row.scope],["此前情况",row.before],["公告内容",row.change],["建议核对",row.action]].map(([label,content])=>`<div class="ruleLine"><b>${label}</b><span>${esc(content)}</span></div>`).join("")}
    <div class="ruleLinks">${row.links.map(([caption,url])=>link({url},esc(caption))).join("")}</div></div>
    </details>`;
}
function leadEntry(row,open){
  return `<details class="ruleItem" ${open?"open":""}>
    <summary><span class="ruleDate">${esc(row.date)}<em class="tentative">待核对</em></span>
    <span><span class="ruleBy">${esc(row.source)} · ${esc(row.kind)} · ${esc(row.published)} 刊发</span><b>${esc(row.title)}</b></span>${icon("down")}</summary>
    <div class="ruleBody"><p class="leadBrief">${esc(row.summary||"仅标题中提供了日期。")}</p>
    <div class="ruleLinks">${link(row,"查看这条来源")}<span class="evidence">请另查适用范围和最新公告</span></div></div>
    </details>`;
}
function ruleList(data,showLeads){
  const picker=`<div class="watchPeriod calendarPicker"><div>
    ${button("公告摘记 "+(data.upcoming.length+data.past.length),`data-ruleview="notes"${selected(showLeads,false)}`)}
    ${button("订阅线索 "+data.leads.length,`data-ruleview="leads"${selected(showLeads,true)}`)}
    </div>${showLeads?"版本 #"+data.batch+" · "+esc(data.asof):"核对至 "+esc(data.checked)}</div>`;
  if(showLeads)return picker+`<p class="deskNote">从该版本近 120 天的标题和短摘中查找带年月日的规则、费用和政策变动。仅列出收录当日起一年内的日期。日期含义和后续变更需查原文，多家报道可能指向同一件事。</p>
    ${data.leads.length?data.leads.map((r,i)=>leadEntry(r,i===0)).join(""):'<div class="empty">这个版本没有找到符合条件的日期。</div>'}`;
  return picker+`<p class="deskNote">以下公告已单独核对原文，不随新闻版本回退。日期按公告当地口径显示，公示到期后仍需查看正式条文。</p>
  ${data.upcoming.length?`<h3 class="watchHeading">接下来的日期 <span>${data.upcoming.length} 项</span></h3>${data.upcoming.map((r,i)=>ruleEntry(r,i===0)).join("")}`:""}
  <h3 class="watchHeading">过往公告 <span>${data.past.length} 项</span></h3>
  ${data.past.map((r,i)=>ruleEntry(r,i===0&&!data.upcoming.length)).join("")}
  <p class="note">此处保留核对时的摘要和原文链接。具体适用资格、费率及后续修订请以平台或主管部门原文为准。建议仅供排查。</p>`;
}
function indicators(data){
  const prefix=n=>Number(n)>0?"+":"";
  return `<p class="deskNote">截至 ${esc(data.until)} 公开的国家统计局数据 · 版本 #${data.batch}。显示统计月份，展开查看前期数值和发布日期。社零只取单月，缺月不推算。</p>
    <div class="indicatorGrid">${data.indicators.map(s=>{
      const current=s.points[0],diff=s.diff;
      return `<details class="indicator">
      <summary><span class="metricName">${esc(s.name)}${icon("down")}</span>
      <strong>${s.key==="pmi"?"":prefix(current.value)}${esc(current.value)}<small>%</small></strong>
      <span>${esc(current.period)}　·　${diff==null?"无相邻月":Number(diff)===0?"与上月持平":"较上月 "+prefix(diff)+esc(diff)+" 个百分点"}</span></summary>
      <div class="metricDetail">${s.points.map(p=>`<div><span>${esc(p.period)}</span><b>${esc(p.value)}%</b>${link(p,esc(md(p.published))+"发布")}</div>`).join("")}</div>
      </details>`;
    }).join("")}</div>
    ${data.indicators.length?`<p class="note">社零指社会消费品零售总额。同比与上年同月对比，变化值比较连续两个月的指标读数，单位是百分点。点击发布日期可查国家统计局原文。</p>`:`<div class="empty">这一日期和版本下还没有可核实的指标。</div>`}`;
}
function businessSignals(data){
  return `<p class="deskNote">按所选周期的全量报道筛选 · 版本 #${data.batch}。相同报道可出现在多个专题，标题按日期抽选。各条建议只供核对。</p>
    <div class="signals">${data.sections.map(s=>`<section class="signal">
      <div><h3>${esc(s.name)} <small>${s.count} 条</small></h3>
      ${s.count?button("看全部"+icon("arrow"),`data-lens="${esc(s.name)}"`,"text"):""}</div>
      ${s.items.length?s.items.slice().reverse().map(r=>`<a class="signalLink" target="_blank" rel="noreferrer noopener" href="${esc(r.url)}">
          <span>${esc(r.day.slice(5))}</span><span>${esc(r.title)} <small>${outlet(r)}${r.label?"　·　"+esc(r.label):""}</small></span>${icon("out")}</a>`).join(""):`<p class="note">本期未收录相关报道。关注${esc(s.scope)}。</p>`}
      ${s.count?`<p class="checkGuide"><b>建议核对</b>${esc(s.guide)}</p>`:""}
      </section>`).join("")}</div>`;
}
function renderWatch(pane,showLeads=false){
  const data=watchData;
  if(!data||!Object.hasOwn(paneNames,pane))return;
  const stamp=data.mode==="day"?ymd(data.anchor):ymd(data.start)+" 至 "+(data.start.slice(0,4)===data.end.slice(0,4)?md(data.end):ymd(data.end));
  const period=`<div class="watchPeriod"><div>${Object.entries(scopeName).map(([k,label])=>button(label,`data-watchmode="${k}" data-pane="${pane}"${selected(data.mode,k)}`)).join("")}</div>${esc(stamp)}</div>`;
  const tabs=Object.entries(paneNames).map(([key,label])=>button(label,`data-pane="${key}"${selected(pane,key)}`)).join("");
  openSheet(`<section class="watchDesk"><div class="dtop"><h2 id="dialogTitle">经营观察</h2>${closeBtn()}</div>
    <div class="watchTabs" aria-label="观察栏目">${tabs}</div>
    ${pane==="dates"?ruleList(data.rules,showLeads):period+(pane==="metrics"?indicators(data):businessSignals(data))}
    </section>`);
}
async function showWatch(pane="signals",mode=isArchive()?"month":state.mode){
  if(!D)return;
  const ticket=++watchTicket;
  const wasOpen=$("dialog").open;
  const day=watchData&&$("dialog").open&&document.querySelector(".watchDesk")?watchData.anchor:D.day;
  const data=await api("/api/watch?"+params({mode,day,batch:D.batch}));
  if(ticket!==watchTicket||($("dialog").open!==wasOpen))return;
  watchData=data;
  renderWatch(pane);
}
let deltaTicket=0, deltaData;
const deltaKinds={new:"新增链接",content:"内容修订",locale:"补入中文",labels:"分类调整",quality:"文本校验"};
const fieldNames={title:"标题",summary:"短摘",published:"发布时间",area:"地区",topics:"主题"};
function changedText(before,after){
  // Highlight the differing middle, leaving a shared prefix and suffix in context.
  const a=Array.from(before),b=Array.from(after);
  let left=0,right=0;
  while(left<Math.min(a.length,b.length)&&a[left]===b[left])left++;
  while(right<Math.min(a.length,b.length)-left&&a[a.length-right-1]===b[b.length-right-1])right++;
  return [a,b].map(v=>{
    if(!v.length)return "（空）";
    const middle=v.slice(left,v.length-right).join("");
    return esc(v.slice(0,left).join(""))+(middle?`<mark>${esc(middle)}</mark>`:"")+esc(v.slice(v.length-right).join(""));
  });
}
function changeCard(item,history){
  const old=item.previous;
  const changed=(row,key)=>key==="published"?format(row[key],true):key==="topics"?(row[key]||"未列入主题").replaceAll("|"," · "):row[key];
  const lines=old?item.fields.map(key=>{
    const [before,after]=changedText(changed(old,key),changed(item,key));
    return `<div class="fieldDiff"><b>${fieldNames[key]}</b><div><small>前</small><span>${before}</span></div><div><small>后</small><span>${after}</span></div></div>`;
  }).join(""):"";
  return `<section class="changeCard">
    <div class="deltaMeta"><span>${outlet(item)} · ${format(item.published,true)} 发布</span>${link(item,"原文")}</div>
    <h3>${esc(item.title)}</h3>
    ${item.kind==="quality"?'<p class="qualityNote">版本中存在异常字符。此处保留原始差异，不能据此判断报道事实发生变化。</p>':""}
    ${history?`<div class="deltaStamp">${format(item.finished,true)} 收录 · #${item.batch} · ${deltaKinds[item.kind]}</div>`:""}
    ${lines||(item.summary?`<p>${esc(item.summary)}</p>`:"")}
    ${old?`<small class="deltaVersions">内容版本 #${old.batch} → #${item.batch}</small>`:""}</section>`;
}
async function showChanges({batch=D?.batch,section="",page=1,article=""}={}){
  if(!batch)return;
  const ticket=++deltaTicket;
  const data=await api("/api/changes?"+params({batch,section,page,article}));
  if(ticket!==deltaTicket)return;
  if(!article&&!section&&!data.items.length){
    const alt=Object.keys(deltaKinds).find(k=>data.totals[k]>0);
    if(alt)return showChanges({batch,section:alt});
  }
  deltaData=data;
  const b=data.batch;
  const prev=button(icon("left"),b.prev?`data-cycle="${b.prev}"`:"disabled","square","上一轮");
  const next=button(icon("right"),b.next&&b.next<=D.batch?`data-cycle="${b.next}"`:"disabled","square","下一轮");
  const choose=article?`<p class="deskNote">截至收录版本 #${b.id}，同一链接有 ${data.totals.all} 个版本。下方按最近修订优先排列。</p>`:`<div class="deltaNav"><div>${prev}<b>第 ${b.id} 轮 · ${format(b.finished,true)}</b>${next}</div>
    ${button("回看这一版"+icon("arrow"),`data-version="${b.id}"`,"text")}</div>
    <p class="deskNote">列出本轮收录的全部链接，不受简报日期和筛选条件影响。新增包括补收的旧报道，修订反映短摘、标题或发布时间的差异。</p>
    <div class="deltaTabs">${Object.entries(deltaKinds).filter(([k])=>k!=="quality"||data.totals[k]).map(([k,label])=>button(label+`<span>${data.totals[k]}</span>`,`data-delta="${k}"${selected(data.section,k)}`)).join("")}</div>`;
  const pager=data.pages>1?`<div class="deltaPaging">${button("上一页",data.page>1?`data-deltapage="${data.page-1}"`:"disabled","subtle")}<span>${data.page} / ${data.pages}</span>
    ${button("下一页",data.page<data.pages?`data-deltapage="${data.page+1}"`:"disabled","subtle")}</div>`:"";
  openSheet(`<div class="watchDesk"><div class="dtop"><h2 id="dialogTitle">${article?"修订记录":"本轮变化"}</h2>${closeBtn()}</div>
    ${choose}${data.items.length?data.items.map(item=>changeCard(item,article)).join(""):`<div class="empty">本轮没有${deltaKinds[data.section]}。</div>`}${pager}
    ${article&&stories.has(+article)?button(icon("left")+"返回报道",`data-story="${+article}"`,"subtle"):""}</div>`);
}
const actions={
  overview:showOverview,
  changes:()=>showChanges(),
  watch:()=>showWatch(),rules:()=>showWatch("dates"),metrics:()=>showWatch("metrics"),
  home:()=>{state=initial();go({});},sources:showSources,sync:refresh,
  clear:()=>go({topic:"",area:"",source:"",q:"",lens:"",lang:""}),close:()=>$("dialog").close(),
  unsearch:()=>go({q:""}),order:()=>go({order:state.order?"":"old"},"feed"),
  versions:()=>showVersions(),
  versionDay:()=>{const input=$("versionDay");if(input?.reportValidity())return showVersions("",input.value);},
  export:()=>openSheet(`<div class="dtop"><h2 id="dialogTitle">导出当前结果</h2>${closeBtn()}</div>
    <p>共 ${D.count} 条，包含当前筛选下所有分页的报道。保留标题、来源、发布时间、短摘和原文链接。</p>
    <div class="dbottom">${button(icon("download")+"离线网页（HTML）",'data-format="edition"',"primary")}${button("数据文件（JSON）",'data-format="export"',"subtle")}</div>
    <small class="disclaimer">离线网页可反复打开，也可以从 Chrome 打印。文件导出后不会随站点更新。</small>`),
  askstop:()=>openSheet(`<div class="dtop"><h2 id="dialogTitle">退出本机服务？</h2>${closeBtn()}</div><p>关闭后不再自动更新，已收录内容和收藏都会保留。下次可用“打开观澜”快捷方式启动。</p><div class="dbottom">${button("取消",'data-action="close"',"subtle")}${button("确认退出",'data-action="stop"',"primary")}</div>`),
  stop:async()=>{try{await api("/api/stop",{confirm:true});}catch(e){toast(e.message);return;}
    stopped=true;clearTimeout(polling);$("dialog").close();$("main").innerHTML='<div class="empty"><h2>已退出观澜</h2><p>档案已保留。请使用“打开观澜”重新进入。</p></div>';}
};
document.addEventListener("click",async e=>{
 const target=e.target.closest("button");
 if(!target||target.disabled||stopped)return;
 const d=target.dataset;
 try{
  if(d.action){await actions[d.action]();return;}
  if(d.mode){setMode(d.mode);return;}
  if(!D)return;
  if(d.watchmode)await showWatch(d.pane,d.watchmode);
  else if(d.cycle)await showChanges({batch:d.cycle});
  else if(d.revisions)await showChanges({article:d.revisions});
  else if(d.delta)await showChanges({batch:deltaData.batch.id,section:d.delta});
  else if(d.deltapage)await showChanges({batch:deltaData.batch.id,section:deltaData.section,page:d.deltapage,article:deltaData.article||""});
  else if(d.ruleview)renderWatch("dates",d.ruleview==="leads");
  else if(d.pane)renderWatch(d.pane);
  else if(d.readtopic)go({topic:d.readtopic,area:d.readarea,lens:"",q:"",only_saved:"",source:"",lang:"",order:""},"feed");
  else if("lens" in d)go(d.lens?{mode:watchData.mode,day:watchData.anchor,lens:d.lens,topic:"",area:"",q:"",source:"",lang:"",only_saved:"",order:"",month:""}:{lens:""});
  else if("topic" in d)go({topic:d.topic},"feed");
  else if("area" in d)go({area:d.area},"feed");
  else if("period" in d)go({day:d.period,month:""});
  else if(d.month)go({month:d.month,page:D.page},"cal");
  else if(d.readmonth)go({mode:"month",day:d.readmonth,month:"",only_saved:"",q:""});
  else if(d.follow)go({mode:"archive",q:d.follow,only_saved:"",topic:"",area:"",source:"",order:"",lens:"",lang:""});
  else if(d.format){
    const filters={...state,day:D.day,batch:D.batch};
    if(publishedReader)await publishedReader.download(d.format,filters);
    else location.href="/api/"+d.format+"?"+params(filters);
    $("dialog").close();
  }
  else if("track" in d){activeTrack=d.track;drawTimeline();Array.from($("chronicle").querySelectorAll("[data-track]")).find(x=>x.dataset.track===activeTrack)?.focus({preventScroll:true});}
  else if(d.page)go({page:d.page},"feed");
  else if(d.date)openDay(d.date);
  else if(d.story)detail(stories.get(+d.story));
  else if(d.mark)await toggle(stories.get(+d.mark));
  else if(d.source)go({mode:"archive",source:d.source,only_saved:"",topic:"",area:"",q:"",lens:"",lang:""});
  else if(d.before)await showVersions(d.before,d.collected||"");
  else if(d.term)go({q:d.term},"feed");
  else if("version" in d)go({batch:d.version});
 }catch(err){toast(err.message==="Failed to fetch"?"连接已中断，请稍后重试。":err.message);}
});
document.addEventListener("change",e=>{
 if(e.target.id==="source")go({source:e.target.value},"feed");
 if(e.target.id==="lang")go({lang:e.target.value},"feed");
 if(e.target.id==="jump"&&e.target.value&&e.target.validity.valid){
   if(isArchive())openDay(e.target.value);else go({day:e.target.value,month:""});
 }
});
$("search").addEventListener("submit",e=>{
  e.preventDefault();
  const q=$("term").value.trim();
  $("term").blur();
  go({mode:"archive",q,only_saved:"",topic:"",area:"",source:"",order:"",lens:"",lang:""});
});
$("term").addEventListener("search",()=>{if(!$("term").value&&state.q)go({q:""});});
$("dialog").addEventListener("click",e=>{if(e.target===$("dialog"))$("dialog").close();});
$("dialog").addEventListener("close",()=>{++watchTicket;++deltaTicket;++versionTicket;});
document.addEventListener("keydown",e=>{
 if(e.target.matches("input,textarea,select")||e.altKey||e.ctrlKey||e.metaKey||$("dialog").open)return;
 if(e.key==="/"){e.preventDefault();$("term").focus();}
});
window.addEventListener("popstate",()=>{if($("dialog").open)$("dialog").close();state=fromURL();load();});
if(publishedReader)document.querySelector(".skip").addEventListener("click",event=>{
  event.preventDefault();
  $("feed").tabIndex=-1;
  $("feed").focus({preventScroll:true});
  $("feed").scrollIntoView();
});
document.addEventListener("visibilitychange",()=>{if(!document.hidden&&!stopped)check();});
state=fromURL();
load();
