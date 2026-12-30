# -*- coding: utf-8 -*-
"""构建系统测试用例改写分路数据：读系统需求 v3.1、定值总表与现行 11 册用例，输出全量数据与分路 JSON。"""
import re, json, glob, os
from pathlib import Path
ROOT = Path(r"E:/mywork/business-engineering")
REQ = ROOT / "00-文档编制工具-pro/03-系统需求/01-文档编制工具系统需求.md"
CASES_DIR = ROOT / "00-文档编制工具-pro/10-实现之测试/20-系统测试作业规程/10-系统测试用例"
VAL = ROOT / ".ai-agent/work/测试-20261230/测试-系统测试/定值/定值总表-20261230.json"
OUT = ROOT / ".ai-agent/work/测试-20261230/测试-系统测试/用例改写"
CMD = ROOT / "00-文档编制工具-pro/08-构件生成/20-构件/GJ-04 判据参数与登记表/30-运行约定/02-命令映射.json"

t = REQ.read_text(encoding="utf-8")
sec = t.split("## 3 功能性需求与功能点")[1].split("## 6 指标表")[0]
reqs = {}
for l in sec.splitlines():
    if re.match(r'^\|\s*(SF|SR-[FQE])-\d+', l):
        c = [x.strip() for x in l.strip().strip('|').split('|')]
        reqs[c[0]] = dict(id=c[0], name=c[1], cat=c[2], sub=c[3], src=c[4], desc=c[5], metric=c[6], accept=c[7])

val = json.load(open(VAL, encoding="utf-8"))
mm = {m["metric_id"]: m for m in val["metrics"]}
req2m = {}
for m in val["metrics"]:
    for rid in m["requirements"]:
        req2m.setdefault(rid, []).append(m["metric_id"])

def cases_of(f):
    txt = f.read_text(encoding="utf-8")
    out = []
    for b in re.split(r"(?=^### \d+\.\d+ )", txt, flags=re.M)[1:]:
        d = {}
        m = re.match(r"^### (\d+\.\d+) (.+)$", b, flags=re.M)
        d["段号"] = m.group(1) if m else ""
        for k in ["用例编号", "系统需求编号", "用例名称", "测试输入", "操作步骤", "期望结果", "判定方式", "对应记录"]:
            mm2 = re.search(r"^" + k + r"：(.+)$", b, flags=re.M)
            d[k] = mm2.group(1).strip() if mm2 else ""
        out.append(d)
    return out

files = sorted(CASES_DIR.glob("*.md"))
routes = []
book_chunks = {"01": [66,66,66,66,65,65], "02":[42,42], "03":[40,40], "04":[51,51,50], "05":[38,38],
               "06":[37,37], "07":[36], "08":[61,61,60], "09":[48], "10":[44], "11":[28]}
route_no = 0
book_meta = []
for fi, f in enumerate(files, 1):
    bid = f.name[:2]
    cs = cases_of(f)
    assert len(cs) == sum(book_chunks[bid]), (f.name, len(cs))
    idx = 0
    cuts = []
    acc = 0
    for n in book_chunks[bid][:-1]:
        acc += n
        if acc < len(cs) and cs[acc]["系统需求编号"] == cs[acc-1]["系统需求编号"]:
            acc += 1
        cuts.append(acc)
    bounds = [0] + cuts + [len(cs)]
    for ci in range(len(book_chunks[bid])):
        route_no += 1
        chunk = cs[bounds[ci]:bounds[ci+1]]
        rid = f"R{route_no:02d}"
        rc = []
        for pos, c in enumerate(chunk, 1):
            rq = reqs[c["系统需求编号"]]
            mids = []
            seen = set()
            for mid in re.findall(r'M-[A-Za-z0-9\-]+', rq["metric"]):
                if mid not in seen:
                    seen.add(mid); mids.append(mid)
            for mid in req2m.get(c["系统需求编号"], []):
                if mid not in seen:
                    seen.add(mid); mids.append(mid)
            metrics = []
            for mid in mids:
                if mid in mm:
                    m = mm[mid]
                    metrics.append(dict(metric_id=mid, name=m["name"], decision=m["decision"],
                        final_value=m["final_value"], sample_size=m["sample_size"][:50],
                        statistical_scope=m["statistical_scope"][:70], calculation=m["calculation"][:70],
                        data_source=m["data_source"][:90], judgment_mode=m["judgment_mode"]))
                else:
                    metrics.append(dict(metric_id=mid, name="", decision="数值", final_value="", data_source="", judgment_mode=""))
            m = re.search(r"业务场景(异常)?\s*([^；;]+)", rq["src"])
            uc = re.search(r"系统用例(异常)?\s*([^；;]+)", rq["src"])
            rc.append(dict(
                段号=c["段号"], 用例编号=c["用例编号"], 系统需求编号=c["系统需求编号"], 用例名称=c["用例名称"],
                测试输入=c["测试输入"], 原判定方式=c["判定方式"],
                需求名称=rq["name"], 类别=rq["cat"], 需求说明=rq["desc"],
                系统用例=(uc.group(2).strip() if uc else ""),
                性能指标=rq["metric"], 验收标准=rq["accept"], 指标项=metrics))
        # 指标口径提到路级指标表，用例只带指标编号，避免同指标重复撑大输入
        mtable = {}
        for c in rc:
            mids = []
            for m in c.pop("指标项"):
                mtable.setdefault(m["metric_id"], m)
                mids.append(m["metric_id"])
            c["指标编号"] = mids
        routes.append(dict(路由=rid, 册编号=int(bid), 册文件=f.name, 册内块序号=ci, 块数=len(book_chunks[bid]),
                           用例数=len(rc), 指标表=mtable, 用例=rc))
        book_meta.append((rid, f.name, ci, len(rc)))
        print(rid, f.name, f"块{ci}/{len(book_chunks[bid])}", len(rc), chunk[0]["用例编号"], "~", chunk[-1]["用例编号"])

for r in routes:
    p = OUT / "输入" / f"{r['路由']}.json"
    p.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
# commands
cmds = json.load(open(CMD, encoding="utf-8"))
(OUT / "输入" / "命令清单.json").write_text(json.dumps(cmds, ensure_ascii=False, indent=1), encoding="utf-8")
print("routes:", len(routes), "cases:", sum(r["用例数"] for r in routes))
