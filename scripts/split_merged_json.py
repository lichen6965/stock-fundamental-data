# -*- coding: utf-8 -*-
"""
Split a large merged JSON into one file per symbol so IDEs can open them.

Run: python scripts/split_merged_json.py
     python scripts/split_merged_json.py --input data/cninfo_probe/merged_10symbols_cninfo_baostock.json
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def safe_name(s: str) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", s)
    return s[:50] if s else "x"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--input",
        type=Path,
        default=ROOT / "data" / "cninfo_probe" / "merged_10symbols_cninfo_baostock.json",
    )
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=ROOT / "data" / "cninfo_probe" / "merged_split",
    )
    args = ap.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8"))
    args.out_dir.mkdir(parents=True, exist_ok=True)
    idx: list[dict] = []
    for sym in data.get("symbols", []):
        code = sym.get("code", "unknown")
        name = sym.get("name_cn") or ""
        fn = f"{code}_{safe_name(name)}.json"
        path = args.out_dir / fn
        path.write_text(json.dumps(sym, ensure_ascii=False, indent=2), encoding="utf-8")
        idx.append({"code": code, "name_cn": name, "file": str(path.relative_to(ROOT))})
    (args.out_dir / "index.json").write_text(
        json.dumps({"parts": idx, "source_merged": str(args.input.relative_to(ROOT))}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Wrote {len(idx)} files under {args.out_dir}")


if __name__ == "__main__":
    main()
