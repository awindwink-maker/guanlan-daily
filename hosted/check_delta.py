"""A publish job must have a single new history file and no other staged files."""
from pathlib import Path
import json
import re
import subprocess


def check():
    output=subprocess.check_output(["git","diff","--cached","--name-status","-z"]).decode("utf-8")
    parts=output.split("\0")
    if len(parts)!=3 or parts[0]!="A" or parts[-1]!="" or not re.fullmatch(
            r"history/[0-9]{4}-[0-9]{2}/[0-9]{8}\.json",parts[1]):
        raise RuntimeError("expected exactly one new public edition")
    path=Path(parts[1])
    if path.is_symlink() or path.resolve().parent.parent!=Path("history").resolve():
        raise RuntimeError("not a regular edition")
    data=json.loads(path.read_bytes())
    if set(data)!={"v","batch","sources","links","stories"} or data["batch"][0]!=int(path.stem):
        raise RuntimeError("bad public edition")
    print("checked",path)


if __name__=="__main__":
    check()
