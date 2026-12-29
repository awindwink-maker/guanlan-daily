"""Write one immutable public delta per update and rebuild a disposable SQLite index."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import json
import os
import re
import tempfile
import time

from archive import AREAS, TOPICS, local_day
from briefing import current
from collect import Item, read_source, save
from sources import BY_KEY, FEEDS
from hosted.transfer import DETAILS, ensure_public, reading, verify


TEMPORARY={"连接超时","网络连接失败或超时","HTTP 502","HTTP 503","HTTP 504"}


def issue(reason):
    if reason in TEMPORARY:
        return "transient"
    if re.fullmatch("HTTP [45][0-9]{2}",reason):
        return "http-"+reason[-3:]
    if reason=="证书校验失败":
        return "certificate"
    if reason=="订阅地址重定向，需核对来源":
        return "redirect"
    return "format-or-content"


def clean_read(source):
    start=time.monotonic()
    result=read_source(source)
    # Retry only brief, transient failures. Leave denials and rate limits alone.
    if result.outcome=="error" and result.detail in TEMPORARY and time.monotonic()-start<16:
        time.sleep(2)
        result=read_source(source)
    if result.outcome=="error" and source.key in BY_KEY:
        print("channel",source.key,issue(result.detail),flush=True)
    kept=[]
    for item in result.items:
        try:
            ensure_public(source.key,item.url)
        except ValueError:
            continue
        kept.append(item)
    if len(kept)!=len(result.items):
        print("channel",source.key,"excluded-links",len(result.items)-len(kept),flush=True)
        result=replace(result,outcome="partial" if kept else "error",items=tuple(kept))
    return replace(result,detail=DETAILS[result.outcome])


def gather():
    def series(sources):
        results=[]
        for source in sources:
            results.append(clean_read(source))
            time.sleep(.4)
        return results
    def regular():
        with ThreadPoolExecutor(max_workers=4) as pool:
            return list(pool.map(clean_read,(s for s in FEEDS if not s.key.startswith(("em-","cw-")))))
    # Keep a single connection per search provider while other domains load.
    with ThreadPoolExecutor(max_workers=3) as pool:
        work=[pool.submit(regular)]
        for prefix in ("cw-","em-"):
            work.append(pool.submit(series,[s for s in FEEDS if s.key.startswith(prefix)]))
        results=[r for job in work for r in job.result()]
    if len(results)!=len(FEEDS) or {r.source for r in results}!=set(BY_KEY):
        raise ValueError("incomplete set of source checks")
    return results


def encode(db,batch):
    header=db.execute("SELECT id,started,finished,added,revised FROM batch WHERE id=?",(batch,)).fetchone()
    if not header:
        raise ValueError("missing edition")
    receipts=[list(r) for r in db.execute("""SELECT source,outcome,total,latest FROM receipt
         WHERE batch=? ORDER BY source""",(batch,))]
    links=[list(r) for r in db.execute("""SELECT id,source,url FROM article
         WHERE first_batch=? ORDER BY id""",(batch,))]
    changes=[list(r) for r in db.execute("""SELECT article,published,title,summary,topics,area FROM revision
         WHERE batch=? ORDER BY article""",(batch,))]
    for _,source,url in links:
        ensure_public(source,url)
    return {"v":1,"batch":list(header),"sources":receipts,"links":links,"stories":changes}


def decode(db,data):
    if set(data)!={"v","batch","sources","links","stories"} or data["v"]!=1:
        raise ValueError("unsupported format")
    batch,started,finished,added,revised=data["batch"]
    previous=db.execute("SELECT finished FROM batch ORDER BY id DESC LIMIT 1").fetchone()
    if (any(type(n) is not int for n in data["batch"]) or (previous and finished<previous[0])
            or batch!=current(db)+1 or not 0<started<=finished or added<0 or revised<0
            or not data["sources"] or len(data["links"])!=added or len(data["stories"])!=added+revised):
        raise ValueError("broken edition sequence or counts")
    db.execute("INSERT INTO batch VALUES (?,?,?,?,?)",data["batch"])
    for key,outcome,total,latest in data["sources"]:
        if (key not in BY_KEY or outcome not in DETAILS or type(total) is not int or total<0
                or (latest is not None and (type(latest) is not int or not 0<latest<=finished))):
            raise ValueError("invalid source summary")
        db.execute("INSERT INTO receipt VALUES (?,?,?,?,?,?)",(batch,key,outcome,DETAILS[outcome],total,latest))
    for article,source,url in data["links"]:
        if type(article) is not int or article<1:
            raise ValueError("invalid link identity")
        ensure_public(source,url)
        db.execute("INSERT INTO article VALUES (?,?,?,?)",(article,url,source,batch))
    for article,published,title,summary,tags,area in data["stories"]:
        if (type(article) is not int or article<1 or type(published) is not int or
                not all(isinstance(s,str) for s in (title,summary,tags,area)) or
                not 0<published<=finished or not 0<len(title)<=240 or len(summary)>256 or
                area not in AREAS or (tags and set(tags.split("|"))-set(TOPICS))):
            raise ValueError("invalid public item")
        item=Item("",published,title,summary,tuple(tags.split("|")) if tags else (),area)
        values=item.fields()
        if not values[-1]:
            values=(*values[:-1],db.execute("SELECT url FROM article WHERE id=?",(article,)).fetchone()[0])
        db.execute("INSERT INTO revision VALUES (?,?,?,?,?,?,?,?,?)",(article,batch,*values))


def serialize(data):
    return (json.dumps(data,separators=(",",":"),ensure_ascii=False)+"\n").encode()


def publish_record(root,data):
    batch,_,finished,*_=data["batch"]
    path=Path(root)/str(local_day(finished))[:7]/f"{batch:08d}.json"
    if path.is_symlink() or path.parent.is_symlink() or path.parent.parent.is_symlink():
        raise ValueError("unexpected link in archive path")
    blob=serialize(data)
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if path.read_bytes()!=blob:
            raise ValueError("refusing to rewrite a historical edition")
        return path
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged=Path(tmp)/"delta"
        staged.write_bytes(blob)
        os.link(staged,path)
    return path


def restore(root,db):
    if current(db) or db.execute("SELECT 1 FROM article LIMIT 1").fetchone():
        raise RuntimeError("replay requires an empty scratch index")
    root=Path(root)
    if root.is_symlink():
        raise ValueError("unexpected link to archive")
    paths=sorted(root.glob("????-??/*.json"),key=lambda f:f.name)
    if not paths:
        raise RuntimeError("no public editions, refusing to replace history")
    with db:
        db.execute("BEGIN IMMEDIATE")
        for path in paths:
            if path.is_symlink() or path.parent.is_symlink():
                raise ValueError("unexpected link")
            data=json.loads(path.read_bytes())
            if path.name!=f"{data['batch'][0]:08d}.json" or str(local_day(data["batch"][2]))[:7]!=path.parent.name:
                raise ValueError("edition identity mismatch")
            decode(db,data)
        verify(db)
    return current(db)


def seed(path,root):
    with reading(path) as db:
        db.execute("BEGIN")
        verify(db)
        for n in range(1,current(db)+1):
            publish_record(root,encode(db,n))
        return current(db)


def update(db,root,collector=gather,now=time.time):
    start=int(now())
    results=collector()
    if not results:
        raise RuntimeError("no reports")
    report=save(db,results,start,int(now()))
    verify(db)
    dest=publish_record(root,encode(db,report["batch"]))
    print("edition",dest.name,"available",report["available"],"of",report["total"],
          "added",report["added"],"revised",report["revised"],flush=True)
    if report["available"]<report["total"]:
        print("unavailable",",".join(s.source for s in results if s.outcome=="error"))
    return report


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("--seed",type=Path,required=True)
    parser.add_argument("--ledger",type=Path,required=True)
    args=parser.parse_args()
    print("exported",seed(args.seed,args.ledger))
