"""Build the published reader using only public records and allow-listed assets."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from datetime import date,timedelta
from hashlib import sha256
from pathlib import Path
import tempfile

from archive import ROOT,AREAS,TOPICS,connect,local_day
from briefing import (CHANGE,FOLLOW,HEADLINE_NAMES,SELECT,TERMS,current,
                      describe,rank,readings)
from edition import STYLE
from hosted.ledger import restore,update,serialize
from hosted.transfer import DETAILS,fingerprint
from notices import CHECKED,NOTICES
from sources import FEEDS,LENSES,matches
from watch import INDICATORS,GUIDES,metric,mentioned_dates


def story(raw,groups):
    r=describe(raw)
    day=date.fromisoformat(r["day"])
    group=groups.setdefault(raw["signature"],len(groups)+1)
    ranks=[rank(r,t,day,day+timedelta(days=1),day)[0] for t in TOPICS]
    score=bool(CHANGE.search(r["title"]))
    lens=[i for i,name in enumerate(LENSES) if matches(name,r)]
    names=sorted({m.casefold() for m in HEADLINE_NAMES.findall(r["title"])})
    full=r["title"]+"。"+r["summary"]
    hints=sorted(set(mentioned_dates(full,day)+mentioned_dates(full,day+timedelta(days=366))))
    result=metric(r)
    point=None if not result else [result[0],str(result[1])[:7],str(result[2])]
    return [r["id"],r["batch"],r["published"],r["day"],r["source"],r["title"],r["summary"],
            raw["topics"],r["area"],group,r["url"],r["first_batch"],r["label"],ranks,score,lens,names,hints,point]


def hashed(folder,label,value,extension="json"):
    body=value if isinstance(value,bytes) else serialize(value)
    file=f"{label}-{sha256(body).hexdigest()[:16]}.{extension}"
    (folder/file).write_bytes(body)
    return file


def archive_directory(db):
    # Count merged articles rather than raw URLs. A single page can span two months.
    data=readings(db,{"mode":"archive"},archive_days=True)
    fields=("batch","count","counts","total","sources","pages","coverage",
            "earliest","latest","terms","months","days")
    if sum(data["months"].values())!=data["count"] or sum(data["days"].values())!=data["count"]:
        raise ValueError("archive index does not match the published records")
    return {key:data[key] for key in fields}


def catalogue(db,folder):
    folder.mkdir(parents=True,exist_ok=True)
    channels=[{k:getattr(s,k) for k in ("key","name","kind","lang","category")} for s in FEEDS]
    groups,origins,latest={}, {}, {}
    periods=defaultdict(list)
    spans=defaultdict(set)
    index=defaultdict(set)
    counts=Counter()
    iterator=iter(db.execute(SELECT+"1 ORDER BY r.batch,r.article"))
    row=next(iterator,None)
    snapshots=[]
    receipts=defaultdict(dict)
    last_ok={}
    for b in db.execute("SELECT * FROM batch ORDER BY id"):
        number=b["id"]
        while row and row["batch"]==number:
            item=story(row,groups)
            key=item[0]
            month=origins.setdefault(key,item[3][:7])
            periods[month].append(item)
            spans[month].add(item[3][:7])
            index[month].add(number)
            if key in latest:
                old=latest.pop(key)
                counts[old]-=1
                if not counts[old]:
                    del counts[old]
            if item[7]:
                latest[key]=item[3]
                counts[item[3]]+=1
            row=next(iterator,None)
        sources=[list(r) for r in db.execute("SELECT source,outcome,total,latest FROM receipt WHERE batch=? ORDER BY source",(number,))]
        ok=sum(r[1]!="error" for r in sources)
        for source in sources:
            key,outcome=source[:2]
            if outcome!="error":
                last_ok[key]=b["finished"]
            source.append(last_ok.get(key))
        collected=str(local_day(b["finished"]))
        receipts[collected[:7]][number]=sources
        snapshots.append(dict(b,day=collected,available=ok,total=len(sources),days=len(counts),last_ok=max(last_ok.values(),default=None),
                              stored=len(latest),min=min(counts,default=None),max=max(counts,default=None)))
    if row is not None or not snapshots:
        raise ValueError("invalid archive")
    parts=[dict(file=hashed(folder,"news-"+k,rows),months=sorted(spans[k]),updates=sorted(index[k]),
                firstID=min(x[0] for x in rows),lastID=max(x[0] for x in rows))
           for k,rows in sorted(periods.items())]
    checks={k:hashed(folder,"checks-"+k,v) for k,v in receipts.items()}
    return dict(schema=1,topics=TOPICS,areas=AREAS,terms=TERMS,follow=FOLLOW,channels=channels,
                notices=NOTICES,checked=CHECKED,indicators=INDICATORS,lenses=LENSES,guides=GUIDES,
                directory=archive_directory(db),outcomes=DETAILS,snapshots=snapshots,
                parts=parts,checks=checks,editionStyle=STYLE)


def render_public(db,dest):
    target=Path(dest)
    if target.is_symlink() or (target.exists() and any(target.iterdir())):
        raise ValueError("build into an empty directory")
    data=target/"data"
    catalog=catalogue(db,data)
    file=hashed(data,"catalog",catalog)
    (data/"current.json").write_bytes(serialize(dict(schema=1,file=file,latest=current(db))))
    app=(ROOT/"web"/"app.js").read_bytes()
    adapter=(ROOT/"hosted"/"reader.js").read_bytes()
    css=(ROOT/"web"/"style.css").read_bytes()
    icon=(ROOT/"web"/"mark.svg").read_bytes()
    template=(ROOT/"web"/"index.html").read_text("utf-8")
    replacements={
        '<html lang="zh-CN">':'<html lang="zh-CN" data-public-reader>',
        '"/mark.svg"':f'"./{hashed(target,"mark",icon,"svg")}"',
        'href="/style.css"':f'href="./{hashed(target,"style",css,"css")}"',
        '<script defer src="/app.js"></script>':
            f'<script defer src="./{hashed(target,"reader",adapter,"js")}"></script>\n'
            f'<script defer src="./{hashed(target,"app",app,"js")}"></script>',
        '<head>':"""<head>
<meta name="robots" content="noindex,nofollow">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'">""",
        "正在读取本地档案":"正在读取公开档案",
        "在本机 Google Chrome 中启用":"在浏览器中启用",
        "仅收录部分公开报道":"云端自动更新 · 仅收录部分公开报道",
        '<span>更新</span>':'<span>检查新版</span>',
    }
    for old,new in replacements.items():
        if old not in template:
            raise RuntimeError("template contract changed")
        template=template.replace(old,new)
    (target/"index.html").write_text(template,encoding="utf-8",newline="\n")
    if any(p.is_symlink() for p in target.rglob("*")):
        raise ValueError("links not allowed in build")
    print("reader ready",current(db),len(catalog["parts"]),"parts",
          sum(p.stat().st_size for p in target.rglob("*") if p.is_file()),"bytes",flush=True)


def main():
    parser=ArgumentParser()
    parser.add_argument("--ledger",default="history",type=Path)
    parser.add_argument("--out",default="_site",type=Path)
    parser.add_argument("--refresh",action="store_true")
    args=parser.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        raise ValueError("output must be empty")
    with tempfile.TemporaryDirectory() as temp:
        with connect(Path(temp)/"news.sqlite",create=True) as db:
            restore(args.ledger,db)
            if args.refresh:
                update(db,args.ledger)
                # Only deploy the result of a fresh replay, after validating the new record.
                with connect(Path(temp)/"check.sqlite",create=True) as check:
                    restore(args.ledger,check)
                    if fingerprint(check)!=fingerprint(db):
                        raise RuntimeError("public archive does not reproduce the current edition")
                    render_public(check,args.out)
            else:
                render_public(db,args.out)


if __name__=="__main__":
    main()
