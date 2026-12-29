"use strict";
// Exercise the data adapter directly. No browser, network, model or personal records.
const fs=require("node:fs"), path=require("node:path"), assert=require("node:assert/strict");
const site=path.resolve(process.argv[2]||"_site");
global.window={};
global.location={href:"https://example.org/daily/"};
const state=new Map();
global.localStorage={getItem:id=>state.get(id),setItem:(id,value)=>state.set(id,value)};
global.fetch=async url=>{
  const name=url.split("?")[0];
  assert.match(name,/^\.\/data\/[\w-]+\.json$/);
  return {ok:true,json:()=>JSON.parse(fs.readFileSync(path.join(site,name),"utf-8"))};
};
const html=fs.readFileSync(path.join(site,"index.html"),"utf8");
assert.match(html,/<html lang="zh-CN" data-public-reader>/);
for(const match of html.matchAll(/(?:src|href)="([^"]+)"/g)){
  const url=match[1];
  if(url.startsWith("#"))continue;
  assert.match(url,/^\.\/[\w-]+\.(js|css|svg)$/);
  assert.ok(fs.existsSync(path.join(site,url)));
}
require(path.join(site,html.match(/src="\.\/(reader-[0-9a-f]+\.js)"/)[1]));
const api=window.Guanlan;
const read=(key,args={})=>api.request("/api/"+key+"?"+new URLSearchParams(args));
(async()=>{
  const s=await read("status");
  assert(s.latest>=1&&s.total>0&&s.days>0&&s.stored>0);
  const anchor=s.max;
  const day=await read("read",{day:anchor});
  assert.equal(day.count,day.calendar[anchor]);
  assert(day.count>0);
  assert(day.items.length<=24);
  const online=global.fetch;
  const clock=Date.now;
  try{
    let time=clock()+360000;
    Date.now=()=>time;
    global.fetch=async()=>{throw Error("offline")};
    assert.match((await read("status")).error,/上次打开/);
    assert.equal((await read("read",{day:anchor})).count,day.count);
    await assert.rejects(()=>api.check(true));
    const doc=await api.file("edition",{day:anchor});
    assert.equal((doc.text.match(/<article>/g)||[]).length,day.count);
    time+=61000;
    global.fetch=online;
    assert.doesNotMatch((await read("status")).error,/上次打开/);
    global.fetch=async()=>({ok:true,json:()=>({latest:s.latest-1,file:"old-file.json"})});
    await assert.rejects(()=>api.check(true),/保留较新版本/);
    assert.equal((await read("status")).latest,s.latest);
  }finally{
    global.fetch=online;
    Date.now=clock;
    await api.check(true);
  }
  const saved=day.items[0];
  await api.request("/api/mark",{id:saved.id,saved:true});
  assert.equal((await read("read",{mode:"archive",only_saved:"1"})).count,1);
  await api.request("/api/mark",{id:saved.id,saved:false});
  const week=await read("read",{day:anchor,mode:"week"});
  assert(week.count>=day.count);
  const month=await read("read",{day:anchor,mode:"month"});
  assert.equal(Object.values(month.calendar).reduce((a,b)=>a+b,0),month.count);
  assert.equal(month.overview.length,5);
  const dates=await read("versions",{day:s.batch.day});
  assert.equal(dates[0].id,s.latest);
  const old=await read("status",{batch:1});
  assert.equal(old.batch.id,1);
  const back=await read("read",{batch:1,day:old.max});
  assert(back.count>0&&back.items.every(r=>r.batch===1));
  const delta=await read("changes");
  assert.equal(Object.values(delta.totals).reduce((a,b)=>a+b,0),s.batch.added+s.batch.revised);
  const business=await read("watch",{day:anchor,mode:"week"});
  assert.equal(business.sections.length,5);
  const doc=await api.file("edition",{day:anchor,mode:"day"});
  assert(!doc.text.includes("<script"));
  assert.equal((doc.text.match(/<article>/g)||[]).length,day.count);
  console.log("verified",s.latest,s.available+"/"+s.total,"days",s.days,"stories",day.count,week.count,month.count);
})().catch(e=>{console.error(e);process.exitCode=1});
