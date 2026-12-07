#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回合门：本步五查不过，不许收工。

连续三轮不过则冻结、放行，留给人工处置。无活动批次时放行。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _hook_common import active_state, ensure_stdio, run_checks  # noqa: E402


def save(path: Path, st: dict) -> None:
    path.write_text(json.dumps(st, ensure_ascii=False, indent=2),
                    encoding="utf-8")


def main() -> int:
    ensure_stdio()
    state_path, st = active_state()
    if not st:
        return 0

    r = run_checks(
        st["step_dir"], mode="strict", ledger=True,
        role="writer", batch=st.get("batch", ""),
        profile=st.get("profile", "doc-authoring"),
    )

    if r.returncode == 0:
        st["passed"] = True
        st["stop_attempts"] = 0
        save(state_path, st)
        return 0

    st["stop_attempts"] = int(st.get("stop_attempts", 0)) + 1
    if st["stop_attempts"] >= 3:
        st["frozen"] = True
        save(state_path, st)
        print("本步连续三轮五查未过，已冻结，等人工处置。", file=sys.stderr)
        return 0

    save(state_path, st)
    fails = [x for x in (r.stdout or "").splitlines() if "[FAIL]" in x][:10]
    print("本步五查未过，先改再收工：\n" + "\n".join(fails), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
