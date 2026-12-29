"""Rebuild only public records. Neither copy SQLite pages nor export a user table."""
from argparse import ArgumentParser
from contextlib import contextmanager
from hashlib import file_digest, sha256
from pathlib import Path
from urllib.parse import urlsplit
import json
import os
import sqlite3
import tempfile

from archive import APP_ID, VERSION, AREAS, TOPICS, connect, local_day
from collect import Item, canonical
from sources import BY_KEY

TABLES = (
    ("batch", "id,started,finished,added,revised", "id"),
    ("article", "id,url,source,first_batch", "id"),
    ("revision", "article,batch,published,day,title,summary,topics,area,signature", "batch,article"),
    ("receipt", "batch,source,outcome,detail,total,latest", "batch,source"),
)
DETAILS = {"ok":"","partial":"该次订阅部分可用","error":"该次未能读取此来源"}
PUBLIC_HOSTS = {
    "bbc":{"www.bbc.co.uk","www.bbc.com"}, "flash":{"36kr.com","www.36kr.com"},
    "kr":{"36kr.com","www.36kr.com"},
}


@contextmanager
def reading(path):
    db = sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True,timeout=12)
    db.row_factory=sqlite3.Row
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA temp_store=MEMORY")
        if (db.execute("PRAGMA application_id").fetchone()[0],
                db.execute("PRAGMA user_version").fetchone()[0]) != (APP_ID,VERSION):
            raise RuntimeError("档案标识不匹配")
        yield db
    finally:
        db.close()


def ensure_public(source,url):
    query=urlsplit(url).query
    blank_flag=source=="ifanr" and query=="utm_campaign"
    if source not in BY_KEY or canonical(url)!=url or (query and not blank_flag):
        raise ValueError("发现需单独核对的来源或参数，未导出")
    host=urlsplit(url).hostname
    if source.startswith("em-"):
        allowed=host.endswith(".eastmoney.com")
    elif source.startswith("cw-"):
        allowed=host=="www.chwang.com"
    else:
        allowed=host in PUBLIC_HOSTS.get(source,{urlsplit(BY_KEY[source].url).hostname})
    if not allowed:
        raise ValueError(f"订阅 {source} 的文章域名需重新核对，未导出")


def safe_rows(db,table,fields,order,through):
    selector={"batch":"id","article":"first_batch"}.get(table,"batch")
    for row in db.execute(f"SELECT {fields} FROM {table} WHERE {selector}<=? ORDER BY {order}",(through,)):
        if table=="article":
            ensure_public(row["source"],row["url"])
        elif table=="revision":
            tags=tuple(row["topics"].split("|")) if row["topics"] else ()
            if set(tags)-set(TOPICS) or row["area"] not in AREAS:
                raise ValueError("档案分类无效")
            if str(local_day(row["published"]))!=row["day"]:
                raise ValueError("发布时间和归档日期不一致")
            if not 1<=len(row["title"])<=240 or len(row["summary"])>256:
                raise ValueError("超出公开短摘大小限制")
            url=db.execute("SELECT url FROM article WHERE id=?",(row["article"],)).fetchone()[0]
            item=Item(url,row["published"],row["title"],row["summary"],tags,row["area"])
            if item.fields()!=tuple(row)[2:]:
                raise ValueError("原文与归档签名不一致")
        elif table=="receipt":
            if row["source"] not in BY_KEY or row["outcome"] not in DETAILS:
                raise ValueError("来源标识需核对")
            # Do not copy diagnostic text from the original device.
            yield (*tuple(row)[:3],DETAILS[row["outcome"]],row["total"],row["latest"])
            continue
        yield tuple(row)


def verify(db):
    if db.execute("pragma integrity_check").fetchone()[0]!="ok" or db.execute("pragma foreign_key_check").fetchone():
        raise ValueError("新闻库完整性校验失败")
    if db.execute("SELECT 1 FROM main.bookmark LIMIT 1").fetchone():
        raise ValueError("新闻库不能含任何私人收藏")
    if db.execute("""SELECT 1 FROM article a LEFT JOIN revision r ON r.article=a.id
        GROUP BY a.id HAVING count(r.article)=0 OR min(r.batch)<>a.first_batch LIMIT 1""").fetchone():
        raise ValueError("缺少历史版本")
    counts=batch_counts(db)
    for b in db.execute("SELECT id,added,revised FROM batch"):
        if (b["added"], b["added"]+b["revised"])!=counts.get(b["id"],(0,0)):
            raise ValueError("批次记录条数不一致")


def batch_counts(db):
    return {r[0]:(r[1],r[2]) for r in db.execute("""SELECT r.batch,sum(r.batch=a.first_batch),count(*)
        FROM revision r JOIN article a ON r.article=a.id GROUP BY r.batch""")}


def fingerprint(db):
    combined=sha256()
    counts={}
    for table,fields,order in TABLES:
        counts[table]=0
        combined.update(table.encode())
        for row in db.execute(f"SELECT {fields} FROM {table} ORDER BY {order}"):
            combined.update(json.dumps(list(row),ensure_ascii=False,separators=(",",":")).encode()+b"\n")
            counts[table]+=1
    return dict(rows=counts,digest=combined.hexdigest())


def file_hash(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def rebuild(source,target,through=None):
    """Only create a new file. Historical IDs survive, even when several links share a title."""
    target=Path(target)
    if target.exists() or target.is_symlink():
        raise FileExistsError("目标已存在，拒绝覆盖")
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent,prefix=".building-") as staging:
        fresh=Path(staging)/"public.sqlite3"
        with reading(source) as src, connect(fresh,create=True) as dest:
            src.execute("BEGIN")
            latest=src.execute("SELECT max(id) FROM batch").fetchone()[0]
            through=latest if through is None else through
            if not through or not src.execute("SELECT 1 FROM batch WHERE id=?",(through,)).fetchone():
                raise ValueError("可迁移批次不存在")
            expected=sha256()
            with dest:
                dest.execute("BEGIN IMMEDIATE")
                for table,fields,order in TABLES:
                    marks=",".join("?" for _ in fields.split(","))
                    expected.update(table.encode())
                    for row in safe_rows(src,table,fields,order,through):
                        dest.execute(f"INSERT INTO {table}({fields}) VALUES ({marks})",row)
                        expected.update(json.dumps(row,ensure_ascii=False,separators=(",",":")).encode()+b"\n")
            verify(dest)
            report=fingerprint(dest)
            if report["digest"]!=expected.hexdigest():
                raise ValueError("公开数据迁移前后不一致")
            report.update(last=through)
        report["sha256"]=file_hash(fresh)
        os.link(fresh,target)
    return report


if __name__=="__main__":
    parser=ArgumentParser(description="生成全新的公开新闻档案，不含收藏、日志和用户信息。")
    parser.add_argument("source",type=Path)
    parser.add_argument("target",type=Path)
    parser.add_argument("--through",type=int)
    args=parser.parse_args()
    print(json.dumps(rebuild(args.source,args.target,args.through),ensure_ascii=False))
