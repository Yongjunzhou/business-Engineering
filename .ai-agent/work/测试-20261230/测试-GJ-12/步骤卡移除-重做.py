# -*- coding: utf-8 -*-
"""TC-GJ-12-14 夹具动作：从 样例-重做/步骤卡/ 移除 4-7.md 并记 sha256。"""
import os, json, hashlib

JOB = os.path.join(r"e:\mywork\business-engineering\.ai-agent\work\测试-20261230", "测试-GJ-12")
D = os.path.join(JOB, "样例-重做", "步骤卡")
OUT = os.path.join(JOB, "样例-重做", "步骤卡移除记录-重做.json")

def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()

before = {f: sha(os.path.join(D, f)) for f in sorted(os.listdir(D))}
rec = {"移除前": before}
tgt = os.path.join(D, "4-7.md")
if os.path.isfile(tgt):
    rec["移除目标"] = "4-7.md"
    rec["移除目标_sha256"] = sha(tgt)
    os.remove(tgt)
else:
    rec["移除目标"] = "4-7.md（已移除，此前已办）"
after = sorted(os.listdir(D))
rec["移除后"] = after
rec["缺卡清单"] = [f"4-{i}" for i in range(1, 8) if f"4-{i}.md" not in after]
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(rec, f, ensure_ascii=False, indent=2)
print(json.dumps(rec, ensure_ascii=False, indent=2))
