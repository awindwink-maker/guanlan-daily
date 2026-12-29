"use strict";
(() => {
  // The published site is read-only. Only device-local bookmarks are mutable.
  const second=()=>Math.floor(Date.now()/1000);
  const stamp=n=>new Date(n*1000+28800000).toISOString().slice(0,10);
  const dateOf=s=>Date.parse(s+"T00:00:00Z");
  const plus=(s,n)=>new Date(dateOf(s)+n*86400000).toISOString().slice(0,10);
  const days=(a,b)=>Math.round((dateOf(b)-dateOf(a))/86400000);
  const ym=s=>s.slice(0,7);
  const current=()=>stamp(second());
  const valid=s=>/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(dateOf(s))&&plus(s,0)===s&&s>="1971-01-01"&&s<"9998-01-01";
  const between=(s,a,b)=>s>=a&&s<=b;
  const unique=arr=>[...new Set(arr)];
  function span(mode,day){
    if(!valid(day))throw Error("请选择有效日期");
    if(mode==="day")return [day,day];
    if(mode==="week"){
      const start=plus(day,-((new Date(dateOf(day)).getUTCDay()+6)%7));
      return [start,plus(start,6)];
    }
    if(mode==="month"){
      const start=ym(day)+"-01";
      return [start,plus(ym(plus(start,32))+"-01",-1)];
    }
    if(mode!=="archive")throw Error("未知的阅读周期");
    return ["1970-01-01","9999-12-30"];
  }
  const storedKey="guanlan.library.v1:"+new URL(".",location.href).pathname;
  const saved=()=>{
    try{
      const value=JSON.parse(localStorage.getItem(storedKey)||"[]");
      return new Set(Array.isArray(value)?value.filter(Number.isSafeInteger):[]);
    }catch{return new Set();}
  };
  const increment=(obj,k,n=1)=>{obj[k]=(obj[k]||0)+n;};
  const files=new Map(), incoming=new Map();
  let db, lastCheck=0, checking, stale=false;
  async function getJSON(file,force=false){
    if(!/^[a-zA-Z0-9-]+\.json$/.test(file))throw Error("无效的资料文件");
    const controller=new AbortController();
    const timer=setTimeout(()=>controller.abort(),15000);
    try{
      const res=await fetch("./data/"+file+(force?"?check="+Math.floor(second()/60):""),
        {cache:force?"no-store":"default",credentials:"omit",signal:controller.signal});
      if(!res.ok)throw Error("资料暂时不可用，请稍后检查新版。");
      return await res.json();
    }catch(error){
      if(error.name==="AbortError")throw Error("获取资料超时，已打开的内容仍可阅读。");
      throw error;
    }finally{clearTimeout(timer);}
  }
  async function check(force=false){
    if(checking)return checking;
    if(db&&!force&&second()-lastCheck<(stale?60:300))return;
    checking=(async()=>{
      const head=await getJSON("current.json",true);
      if(db&&head.latest<db.latest)throw Error("站点正在同步，已保留较新版本。");
      if(!db||head.file!==db.file){
        const data=await getJSON(head.file);
        if(data.schema!==1||data.snapshots.at(-1)?.id!==head.latest)throw Error("站点正在发布，请稍后刷新。");
        data.channel=Object.fromEntries(data.channels.map(s=>[s.key,s]));
        data.file=head.file;
        data.latest=head.latest;
        data.lensNames=Object.keys(data.lenses);
        // Keep a working edition until the next edition's current data can be opened.
        if(db){
          const latestMonth=ym(data.snapshots.at(-1).day);
          await Promise.all([part(data.checks[latestMonth]),
            ...data.parts.filter(p=>p.months.includes(latestMonth)).map(p=>part(p.file,unpack))]);
        }
        db=data;
        const validFiles=new Set([...data.parts.map(x=>x.file),...Object.values(data.checks)]);
        for(const file of files.keys())if(!validFiles.has(file))files.delete(file);
      }
      stale=false;
      lastCheck=second();
    })();
    try{await checking;}catch(error){
      stale=true;lastCheck=second();
      throw error;
    }finally{checking=null;}
  }
  async function useLatest(){
    try{await check();}catch(error){if(!db)throw error;}
  }
  function retain(file,value){
    files.delete(file);
    files.set(file,value);
    if(!file.startsWith("news-"))return value;
    let items=0;
    const keep=ym(db?.snapshots.at(-1)?.day||current());
    for(const [name,records] of [...files.entries()].reverse()){
      if(!name.startsWith("news-"))continue;
      items+=records.size;
      if(items>36000&&name!==file&&!name.startsWith("news-"+keep+"-"))files.delete(name);
    }
    return value;
  }
  async function part(file,convert){
    if(files.has(file))return retain(file,files.get(file));
    if(!incoming.has(file)){
      incoming.set(file,getJSON(file).then(result=>{
        const final=convert?convert(result):result;
        return retain(file,final);
      }).finally(()=>incoming.delete(file)));
    }
    return incoming.get(file);
  }
  function unpack(items){
    const revisions=new Map();
    for(const [id,batch,published,day,source,title,summary,tags,area,group,url,first_batch,label,ranks,change,lenses,names,hints,metric] of items){
      if(!/^https?:\/\/[a-zA-Z0-9.-]+\//.test(url))throw Error("存在无效来源链接");
      if(!revisions.has(id))revisions.set(id,[]);
      revisions.get(id).push({id,batch,published,day,source,title,summary,tags,topics:tags?tags.split("|"):[],area,
        group,url,first_batch,label,ranks,change,lenses,names,hints,metric});
    }
    return revisions;
  }
  async function loadGroups(catalog,accept){
    const selected=catalog.parts.filter(accept);
    const groups=[];
    for(let i=0;i<selected.length;i+=4){
      const content=await Promise.all(selected.slice(i,i+4).map(p=>part(p.file,unpack)));
      for(const chunk of content)for(const versions of chunk.values())groups.push(versions);
    }
    return groups;
  }
  const byTime=(a,b)=>b.published-a.published||b.id-a.id;
  const broken=r=>(r.title+r.summary).includes("�");
  async function rawRows(c,batch,first,end){
    const groups=await loadGroups(c,p=>p.updates[0]<=batch&&p.months.some(k=>between(k,ym(first),ym(end))));
    const rows=[];
    for(const versions of groups){
      const item=versions.findLast(v=>v.batch<=batch);
      if(!item||!item.tags||!between(item.day,first,end))continue;
      if(!broken(item)){rows.push(item);continue;}
      const prior=versions.findLast(v=>v.batch<item.batch&&v.published===item.published&&!broken(v));
      rows.push({...item,label:"文字异常",intact:prior?{batch:prior.batch,title:prior.title,summary:prior.summary}:null});
    }
    return rows.sort(byTime);
  }
  function query(c,rows,opt,marks){
    const words=(opt.q||"").trim().toLowerCase().split(/\s+/).filter(Boolean).slice(0,8);
    const groups=new Map(), companions=new Map();
    const groupKey=r=>r.day+"-"+r.group;
    for(const r of rows){
      const channel=c.channel[r.source];
      const key=groupKey(r);
      if(r.source==="oa-zh"||r.source==="openai"){
        if(!companions.has(key))companions.set(key,[]);
        companions.get(key).push(r);
      }
      if(opt.area&&r.area!==opt.area||opt.source&&r.source!==opt.source||
         opt.lang&&channel.lang!==opt.lang||opt.only_saved==="1"&&!marks.has(r.id))continue;
      if(words.length){
        const body=(r.title+" "+r.summary+" "+channel.name+" "+(r.intact?r.intact.title+" "+r.intact.summary:"")).toLowerCase();
        if(!words.every(word=>body.includes(word)))continue;
      }
      if(!groups.has(key))groups.set(key,[]);
      groups.get(key).push(r);
    }
    const output=[];
    for(const [key,list] of groups){
      const primary=list.find(x=>x.source==="oa-zh")||list[0];
      const mark=list.find(x=>marks.has(x.id));
      const top={...primary,topics:unique(list.flatMap(r=>r.topics)),also:[],saved:!!mark,bookmark_id:mark?.id||primary.id};
      for(const other of companions.get(key)||list){
        if(other.id===top.id)continue;
        const row={id:other.id,source:other.source,url:other.url};
        if(companions.has(key)){
          Object.assign(row,{title:other.title,summary:other.summary,language:c.channel[other.source].lang});
          top.bilingual=true;
        }
        top.also.push(row);
      }
      if(!opt.lens||top.lenses.includes(c.lensNames.indexOf(opt.lens)))output.push(top);
    }
    if(opt.order==="old")output.reverse();
    return output;
  }
  function version(c,batch){
    const wanted=batch?Number(batch):c.latest;
    const b=Number.isSafeInteger(wanted)&&c.snapshots[wanted-1];
    if(!b||b.id!==wanted)throw Error("该版本不可用，请回到最新版本。");
    return b;
  }
  function schedule(c){
    const latest=c.snapshots.at(-1);
    const now=second();
    const due=Math.floor(now/3600)*3600+17*60;
    return {now,latest:c.latest,interval:3600,busy:false,next:due>now?due:due+3600,
      error:stale?"暂时无法核对新版，正在显示上次打开的档案。恢复联网后可点“检查新版”。":
        !latest.last_ok||now-latest.last_ok>3*3600?"超过 3 小时未成功收录新一轮，页面保留上次的档案。":""};
  }
  function notices(c){
    const today=current(), upcoming=[], past=[];
    for(const item of c.notices){
      const row={...item,checked:item.checked||c.checked,days:days(today,item.date)};
      (row.days>=0?upcoming:past).push(row);
    }
    upcoming.sort((a,b)=>a.date.localeCompare(b.date));
    past.sort((a,b)=>b.date.localeCompare(a.date));
    return {upcoming,past,today,checked:c.checked};
  }
  async function status(c,opt){
    const b=version(c,opt.batch);
    const checks=await part(c.checks[ym(b.day)]);
    const receipts=new Map(checks[b.id].map(([key,outcome,total,latest,last_ok])=>[
      key,{outcome,total,latest,last_ok,detail:c.outcomes[outcome]}]));
    return {...schedule(c),batch:b,since:c.snapshots[0].day,today:current(),min:b.min,max:b.max,stored:b.stored,
      days:b.days,available:b.available,total:b.total,saved:saved().size,next_notice:notices(c).upcoming[0],
      channels:c.channels.map(s=>({...s,receipt:receipts.get(s.key)||null}))};
  }
  function versions(c,opt){
    const choices=c.snapshots.filter(s=>(!opt.before||s.id<+opt.before)&&(!opt.day||opt.day===s.day));
    const result=choices.slice(-40).reverse().map(s=>({...s}));
    if(choices.length>40)result.at(-1).has_more=true;
    return result;
  }
  const byDay=rows=>{
    const index=new Map();
    for(const row of rows){
      if(!index.has(row.day))index.set(row.day,[]);
      index.get(row.day).push(row);
    }
    return index;
  };
  const bank=(rows,fn)=>rows.reduce((winner,row)=>!winner||fn(row)>fn(winner)?row:winner,null);
  const score=r=>Number(!r.label)*1e12+Number(r.change)*1e11+r.published;
  function milestones(rows,counts=null){
    const dates=unique(rows.map(r=>r.day)).sort();
    if(dates.length<2)return [];
    const selected=unique([0,1,2,3].map(i=>dates[Math.round(i*(dates.length-1)/3)]));
    return selected.map(key=>({from:key,to:key,count:counts?.get(key)?.length||1,lead:rows.find(x=>x.day===key)}));
  }
  function trails(c,rows){
    const chosen=[],groups=[];
    for(const lane of c.follow){
      const options=[];
      for(const name of lane){
        const matches=rows.filter(r=>r.title.toLowerCase().includes(name.toLowerCase()));
        const dates=byDay(matches);
        if(dates.size<2)continue;
        const useful=r=>Number(!r.label)*1e14+Number(c.channel[r.source].lang==="zh")*1e13+
          Number(c.channel[r.source].kind==="官方")*1e12+Number(r.change)*1e11+r.published;
        const daily=[...dates.values()].map(list=>bank(list,useful));
        options.push({name,count:matches.length,days:dates.size,points:milestones(daily,dates)});
      }
      const top=bank(options,o=>o.days*1e8+o.count);
      if(top)chosen.push(top);
      groups.push(...options.filter(x=>x!==top));
    }
    return chosen.concat(groups.sort((a,b)=>b.days-a.days||b.count-a.count)).slice(0,9);
  }
  function grams(str){
    const s=str.toLowerCase().replace(/[^\p{L}\p{N}]/gu,"");
    return new Set(Array.from({length:Math.max(0,s.length-4)},(_,i)=>s.slice(i,i+5)));
  }
  function similar(title,previous){
    const parts=grams(title);
    return previous.some(old=>{
      let common=0;
      for(const fragment of parts)if(old.has(fragment))common++;
      return common>=Math.max(5,.45*Math.min(parts.size,old.size));
    });
  }
  function choose(c,options,topic,picked,begin,end,through,cover){
    if(!options.length)return null;
    const names=new Set(picked.flatMap(x=>x.names)), sources=new Set(picked.map(x=>x.source));
    const prior=picked.map(r=>grams(r.title));
    const period=days(begin,end)+1, cutoff=through<end?through:end;
    const weighted=options.map(r=>{
      let points=r.ranks[c.topics.indexOf(topic)]-Math.max(0,days(r.day,cutoff))*3/period;
      if(r.names.some(x=>names.has(x)))points-=5;
      if(cover){
        if(sources.has(r.source))points-=4;
        if(picked.length>=2&&picked.every(x=>x.area===r.area))points-=5;
        if(picked.some(x=>x.title.slice(0,5)===r.title.slice(0,5)))points-=7;
      }
      return [points,r];
    }).sort(([a,x],[b,y])=>b-a||y.published-x.published||x.id-y.id);
    for(const [,row] of weighted){
      if(picked.some(x=>x.id===row.id)||similar(row.title,prior))continue;
      return row;
    }
    return cover?null:weighted[0][1];
  }
  function recommend(c,rows,mode,topic,start,end,through,filtered){
    const highlights=[],overview=[],picked=[];
    for(const name of topic?[topic,topic,topic,topic]:c.topics){
      if(highlights.length===4)break;
      const lead=choose(c,rows.filter(r=>r.topics.includes(name)),name,highlights,start,end,through,true);
      if(lead)highlights.push({...lead,focus:name});
    }
    if(!filtered)for(const name of c.topics){
      const cells=c.areas.map(area=>{
        const list=rows.filter(r=>r.area===area&&r.topics.includes(name));
        const lead=choose(c,list,name,picked,start,end,through,false);
        if(lead)picked.push(lead);
        return {area,lead,count:list.length};
      });
      overview.push({topic:name,cells});
    }
    const timeline=[];
    if(mode!=="day"){
      const per=mode==="week"?1:7;
      for(let from=start;from<=end&&from<=through;){
        let to=plus(from,per-1);
        if(per===7&&days(to,end)<4)to=end;
        const segment=rows.filter(r=>between(r.day,from,to));
        const lead=bank(segment,r=>{
          const base=Math.max(...(topic?[topic]:r.topics).map(t=>r.ranks[c.topics.indexOf(t)]));
          return (base-Math.max(0,days(r.day,through<to?through:to))*3/(days(from,to)+1))*1e11+r.published;
        });
        timeline.push({from,to:to<through?to:through,lead,count:segment.length});
        from=plus(to,1);
      }
    }
    return {highlights,timeline,overview,tracks:mode==="day"?[]:trails(c,rows)};
  }
  const requestedPage=opt=>Math.max(1,parseInt(opt.page,10)||1);
  function calendarFor(index,month){
    return Object.fromEntries(Object.entries(index.days).filter(([d])=>ym(d)===ym(month)));
  }
  async function archivePage(c,opt,frame,marks){
    const idx=c.directory,page=Math.min(idx.pages,requestedPage(opt));
    const keys=Object.keys(idx.months).sort();
    if(opt.order!=="old")keys.reverse();
    let skip=(page-1)*24;
    const items=[];
    for(const k of keys){
      if(skip>=idx.months[k]){skip-=idx.months[k];continue;}
      const [a,b]=span("month",k+"-01");
      const rows=query(c,await rawRows(c,idx.batch,a,b),opt,marks);
      if(rows.length!==idx.months[k])throw Error("目录与报道数量不一致，请重新打开简报。");
      items.push(...rows.slice(skip,skip+24-items.length));
      if(items.length===24)break;
      skip=0;
    }
    return {...frame,...idx,page,items,calendar:calendarFor(idx,frame.month)};
  }
  async function scanArchive(c,opt,frame,marks){
    // Scan one publication month at a time. Keep only one page and daily highlights.
    const keys=unique(c.parts.filter(p=>p.updates[0]<=frame.batch).flatMap(p=>p.months)).sort();
    if(opt.order!=="old")keys.reverse();
    const indexed=frame.batch===c.directory?.batch;
    const calendar=indexed?calendarFor(c.directory,frame.month):{};
    const counts={},numbers={},months={},terms={},outlets=new Set(),items=[],reps=[];
    const wanted=requestedPage(opt),offset=(wanted-1)*24,summary=opt.q||opt.lens;
    let total=0,count=0,tail=[];
    for(const k of keys){
      const cal=!indexed&&k===ym(frame.month);
      if(opt.only_saved&&!marks.size&&!cal)continue;
      const [a,b]=span("month",k+"-01");
      const raw=await rawRows(c,frame.batch,a,b);
      if(cal)for(const r of query(c,raw,{},marks))increment(calendar,r.day);
      const group=query(c,raw,opt,marks);
      total+=group.length;
      for(const r of group)for(const t of r.topics)increment(counts,t);
      const rows=group.filter(r=>!opt.topic||r.topics.includes(opt.topic));
      if(summary)for(const daily of byDay(rows).values())reps.push(bank(daily,score));
      if(items.length<24&&count+rows.length>offset){
        const first=Math.max(0,offset-count);
        items.push(...rows.slice(first,first+24-items.length));
      }
      tail=tail.concat(rows.slice(-24)).slice(-24);
      count+=rows.length;
      for(const r of rows){
        increment(numbers,r.day);
        increment(months,k);
        outlets.add(r.source);
        const title=r.title.toLowerCase();
        for(const key of c.terms)if(key!=="AI"&&key!==opt.topic&&title.includes(key.toLowerCase()))increment(terms,key);
      }
    }
    const dates=Object.keys(numbers).sort(),pages=Math.max(1,Math.ceil(count/24));
    return {...frame,count,total,counts,months,days:numbers,calendar,sources:outlets.size,
      earliest:dates[0],latest:dates.at(-1),coverage:dates.length,pages,page:Math.min(wanted,pages),
      items:wanted>pages?tail.slice(-(count%24||24)):items,timeline:summary?milestones(reps):[],
      terms:Object.entries(terms).sort((a,b)=>b[1]-a[1]).slice(0,8)};
  }
  async function read(c,opt,all=false){
    const batch=version(c,opt.batch), mode=opt.mode||"day", today=current(), archive=mode==="archive";
    const day=opt.day||today, [start,end]=span(mode,day), through=today<batch.day?today:batch.day;
    const [month,last]=span("month",opt.month||day);
    const narrowed=!!(opt.topic||opt.area||opt.source||opt.only_saved||opt.lens||opt.q||opt.lang);
    if(archive&&!all){
      const frame={mode,day,start,end,today,month,batch:batch.id,lens:opt.lens||"",timeline:[],
        tracks:[],highlights:[],overview:[],prev:null,next:null};
      if(!narrowed&&batch.id===c.directory?.batch)return archivePage(c,opt,frame,saved());
      return scanArchive(c,opt,frame,saved());
    }
    const complete=start<=month&&end>=last;
    const raw=await rawRows(c,batch.id,start,end);
    const calendar={},counts={},months={},numbers={},terms={},marks=saved();
    const monthRows=complete?raw.filter(r=>between(r.day,month,last)):await rawRows(c,batch.id,month,last);
    for(const r of query(c,monthRows,{},marks))increment(calendar,r.day);
    const result=query(c,raw,opt,marks);
    for(const r of result)for(const t of r.topics)increment(counts,t);
    const rows=result.filter(r=>!opt.topic||r.topics.includes(opt.topic));
    const pages=Math.max(1,Math.ceil(rows.length/24)),page=Math.min(pages,requestedPage(opt));
    for(const r of rows){
      increment(numbers,r.day);
      increment(months,ym(r.day));
      const title=r.title.toLowerCase();
      for(const key of c.terms)if(key!=="AI"&&key!==opt.topic&&title.includes(key.toLowerCase()))increment(terms,key);
    }
    const dates=Object.keys(numbers).sort();
    const view={mode,day,start,end,today,month,calendar,batch:batch.id,counts,months,page,pages,days:numbers,
      count:rows.length,total:result.length,coverage:dates.length,sources:new Set(rows.map(r=>r.source)).size,
      earliest:dates[0],latest:dates.at(-1),lens:opt.lens||"",items:all?rows:rows.slice((page-1)*24,page*24),
      terms:Object.entries(terms).sort((a,b)=>b[1]-a[1]).slice(0,8),timeline:[],tracks:[],highlights:[],overview:[],
      prev:archive?null:plus(start,-1),next:archive||end>=today?null:plus(end,1)};
    if(archive){
      if(opt.lens||opt.q)view.timeline=milestones([...byDay(rows).values()].map(list=>bank(list,score)));
    }else Object.assign(view,recommend(c,rows,mode,opt.topic,start,end,through,narrowed));
    return view;
  }
  async function watch(c,opt){
    const b=version(c,opt.batch),mode=opt.mode||"day",anchor=opt.day||b.day;
    const [start,end]=span(mode,anchor),until=b.day<end?b.day:end;
    const period=await rawRows(c,b.id,start,until);
    const rows=query(c,period,{},new Set());
    const sections=c.lensNames.map((name,i)=>{
      const found=rows.filter(r=>r.lenses.includes(i));
      const daily=[...byDay(found).values()].map(list=>bank(list,score));
      const items=daily.length>1?milestones(daily).map(t=>t.lead):daily;
      return {name,count:found.length,days:daily.length,items,guide:c.guides[name],scope:c.lenses[name]};
    });
    const since=plus(ym(until)+"-01",-224);
    const points=await rawRows(c,b.id,since,until);
    const indicators=[];
    for(const [key,name] of Object.entries(c.indicators)){
      const series=new Map();
      for(const r of points){
        if(r.metric?.[0]!==key)continue;
        const [,period,value]=r.metric;
        if(!series.has(period)&&period+"-01">=since)series.set(period,{period,value,title:r.title,published:r.day,url:r.url,id:r.id});
      }
      if(!series.size)continue;
      const values=[...series.values()].sort((a,b)=>b.period.localeCompare(a.period)).slice(0,6);
      const prev=ym(plus(values[0].period+"-01",-1));
      const diff=series.has(prev)?String(Math.round((Number(values[0].value)-Number(series.get(prev).value))*100)/100):null;
      indicators.push({key,name,points:values,diff});
    }
    const seen=new Set(), leads=[];
    for(const r of await rawRows(c,b.id,plus(b.day,-119),b.day))for(const date of r.hints){
      if(!between(date,b.day,plus(b.day,365))||seen.has(date+"-"+r.group))continue;
      const source=c.channel[r.source];
      seen.add(date+"-"+r.group);
      leads.push({date,title:r.title,summary:r.summary,url:r.url,published:r.day,source:source.name,kind:source.kind,id:r.id});
    }
    leads.sort((a,b)=>a.date.localeCompare(b.date));
    const rules={...notices(c),batch:b.id,asof:b.day,leads};
    return {mode,anchor,start,end,until,sections,indicators,batch:b.id,rules};
  }
  async function changes(c,opt){
    const b=version(c,opt.batch),article=+opt.article||0,page=+opt.page||1;
    const records=await loadGroups(c,p=>article?(!p.firstID||between(article,p.firstID,p.lastID)):p.updates.includes(b.id));
    const section=opt.section||(article?"all":"new"),totals=article?{all:0}:{new:0,content:0,locale:0,labels:0,quality:0};
    const items=[];
    const asChange=r=>({...r,topics:r.tags,finished:version(c,r.batch).finished});
    const mates=new Map();
    for(const group of records)for(const r of group)if(r.source==="openai"){
      if(!mates.has(r.group))mates.set(r.group,[]);
      mates.get(r.group).push(r);
    }
    for(const rows of records){
      if(article&&rows[0].id!==article)continue;
      for(let i=0;i<rows.length;i++){
        const row=rows[i];
        if(row.batch>b.id||(!article&&row.batch!==b.id))continue;
        const old=rows[i-1],fields=[];
        let kind="new";
        if(old){
          for(const key of ["title","summary","published","topics","area"]){
            const field=key==="topics"?"tags":key;
            if(row[field]!==old[field])fields.push(key);
          }
          kind=fields.some(k=>["title","summary","published"].includes(k))?"content":"labels";
          for(const k of ["title","summary"])if(fields.includes(k)&&old[k].includes("�"))kind="quality";
        }else if(row.source==="oa-zh"&&mates.get(row.group)?.some(x=>x.day===row.day&&x.batch<=row.batch))kind="locale";
        if(broken(row))kind="quality";
        const bucket=article?"all":kind;
        totals[bucket]++;
        if(bucket===section)items.push({...asChange(row),kind,fields,previous:old?asChange(old):null});
      }
    }
    items.sort((a,b)=>b.batch-a.batch||byTime(a,b));
    return {batch:{...b,prev:b.id>1?b.id-1:null,next:b.id<c.latest?b.id+1:null},totals,article,section,
      items:items.slice((page-1)*15,page*15),page,pages:Math.max(1,Math.ceil(items.length/15))};
  }
  async function request(path,body){
    const url=new URL(path,location.href),opt=Object.fromEntries(url.searchParams);
    if(url.pathname==="/api/mark"){
      const marks=saved();
      if(!Number.isSafeInteger(body.id)||body.id<1)throw Error("收藏编号无效");
      if(body.saved)marks.add(body.id);else marks.delete(body.id);
      try{localStorage.setItem(storedKey,JSON.stringify([...marks]));}catch{throw Error("浏览器未允许保存此站点的收藏");}
      return body;
    }
      await useLatest();
    switch(url.pathname){
      case "/api/ping":return schedule(db);
      case "/api/status":return status(db,opt);
      case "/api/read":return read(db,opt);
      case "/api/versions":return versions(db,opt);
      case "/api/changes":return changes(db,opt);
      case "/api/watch":return watch(db,opt);
      default:throw Error("当前版本不提供此操作");
    }
  }
  function clean(r){
    const {tags,ranks,names,group,lenses,metric,change,hints,...rest}=r;
    return rest;
  }
  const safe=value=>String(value??"").replace(/[&<>"']/g,s=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[s]));
  const localTime=n=>new Date(n*1000+28800000).toISOString().slice(0,16).replace("T"," ");
  function html(c,report,options){
    const title={archive:"历史档案",day:"日报",week:"周报",month:"月报"}[report.mode];
    const scope=[options.only_saved?"我的收藏":"",options.topic,options.area,options.lens,
      options.source?c.channel[options.source]?.name:"",options.lang==="zh"?"中文频道":options.lang==="en"?"英文频道":"",options.q].filter(Boolean).map(safe).join(" · ");
    const range=report.mode==="day"?report.day:report.mode==="archive"?
      [report.earliest,report.latest].filter(Boolean).join(" 至 "):report.start+" 至 "+report.end;
    const jump=r=>`<a href="#item-${r.id}">${safe(r.intact?.title||r.title)}</a>`;
    const parts=[`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
      <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
      <meta name="referrer" content="no-referrer"><title>观澜 · ${title} ${range}</title><style>${c.editionStyle}</style></head>
      <body id="top"><header><b>观澜 · ${title} / 离线阅读</b><h1>${range}</h1><p>${scope}</p>
      <small>${report.count} 条报道 · ${report.coverage} 天 · 收录版本 #${report.batch} · ${localTime(version(c,report.batch).finished)} 北京时间</small>
      <small>标题和短摘仅供查阅，详情以原始链接为准。</small></header><nav>`];
    if(report.highlights.length){
      parts.push("<h2>本期焦点</h2>");
      for(const row of report.highlights)parts.push(`<p><b>${safe(row.focus)}</b>${jump(row)}</p>`);
    }
    if(report.overview.length)parts.push("<h2>国内外速览</h2>");
    for(const group of report.overview){
      parts.push(`<details><summary>${safe(group.topic)}</summary>`);
      for(const cell of group.cells)parts.push(`<p><b>${cell.area} · ${cell.count} 条</b>${cell.lead?jump(cell.lead):"暂无收录"}</p>`);
      parts.push("</details>");
    }
    if(report.tracks.length)parts.push("<h2>多日话题</h2>");
    for(const t of report.tracks){
      parts.push(`<details><summary>${safe(t.name)}<span>${t.count} 条 · ${t.days} 天</span></summary>`);
      for(const p of t.points)parts.push(`<p><b>${p.from}</b>${jump(p.lead)}</p>`);
      parts.push("</details>");
    }
    parts.push("</nav>");
    const groups=new Map();
    for(const r of report.items){
      const text=report.coverage>1?r.day:localTime(r.published).slice(11,13)+" 时";
      if(!groups.has(text))groups.set(text,{id:r.id,count:0});
      groups.get(text).count++;
    }
    if(groups.size>1){
      parts.push('<nav class="index"><h2>分时跳转</h2><div class="jump">');
      for(const [text,row] of groups)parts.push(`<a href="#item-${row.id}">${safe(text)}<small>${row.count} 条</small></a>`);
      parts.push("</div></nav>");
    }
    let last="";
    for(const row of report.items){
      if(last!==row.day){
        if(last)parts.push('<a href="#top" class="top">回到页首</a>');
        parts.push(`<h2>${row.day}</h2>`);
        last=row.day;
      }
      const old=row.intact?`<p>完整文字（版本 #${row.intact.batch}） ${safe(row.intact.title)} ${safe(row.intact.summary)}</p>`:"";
      const links=[row,...row.also].map(r=>`<a target="_blank" rel="noreferrer noopener" href="${safe(r.url)}">${safe(c.channel[r.source].name)}${r.language?" · "+safe(r.title):""}</a>`).join("　");
      parts.push(`<article><small>${localTime(row.published)} · ${safe(row.topics.join(" · "))} · ${row.area} ${safe(row.label)}</small><h3 id="item-${row.id}">${safe(row.title)}</h3><p>${safe(row.summary)}</p>${old}<small>${links}</small></article>`);
    }
    return parts.join("")+'<a href="#top" class="top">回到页首</a><footer>此份档案可离线查看，访问来源需联网。</footer></body></html>';
  }
  async function file(format,options){
    await useLatest();
    const c=db,report=await read(c,options,true);
    const doc=format==="edition";
    const text=doc?html(c,report,options):JSON.stringify({
      ...report,items:report.items.map(clean),finished:version(c,report.batch).finished,filters:options,
      outlets:Object.fromEntries(c.channels.map(s=>[s.key,s.name]))});
    return {text,type:doc?"text/html":"application/json",name:`观澜-${report.mode}-${report.day}-v${report.batch}.${doc?"html":"json"}`};
  }
  async function download(format,options){
    const {text,type,name}=await file(format,options);
    const url=URL.createObjectURL(new Blob([text],{type:type+";charset=utf-8"}));
    const a=document.createElement("a");
    a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  }
  window.Guanlan=Object.freeze({request,check,download,file});
})();
