# -*- coding: utf-8 -*-
"""
Merge CNINFO window JSON + Baostock structured JSON into one file.
PDF: keeps links only (adjunctUrl / pdf_url), no text extraction.

Output: data/cninfo_probe/merged_10symbols_cninfo_baostock.json

Run: python scripts/merge_cninfo_baostock_10.py
"""
from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DAT = ROOT / "data" / "cninfo_probe"


def load_cninfo() -> dict:
    paths = sorted(DAT.glob("cninfo_10symbols_*.json"))
    if not paths:
        raise FileNotFoundError(f"No cninfo_10symbols_*.json under {DAT}")
    return json.loads(paths[-1].read_text(encoding="utf-8"))


def load_baostock() -> dict:
    p = DAT / "baostock_10symbols_structured.json"
    if not p.is_file():
        raise FileNotFoundError(p)
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> None:
    cn = load_cninfo()
    bs = load_baostock()

    by_code_cn = {x["code"]: x for x in cn["symbols"] if "code" in x}
    by_code_bs = {x["code_6"]: x for x in bs["symbols"]}

    preferred = [
        "600519",
        "300750",
        "000858",
        "601318",
        "600036",
        "000333",
        "601899",
        "300059",
        "688981",
        "002594",
    ]
    order = [c for c in preferred if c in by_code_cn or c in by_code_bs]
    rest = sorted((set(by_code_cn) | set(by_code_bs)) - set(order))
    order.extend(rest)

    symbols_out: list[dict] = []
    for code in order:
        blk: dict = {
            "code": code,
            "name_cn": (by_code_cn.get(code) or by_code_bs.get(code) or {}).get("name_cn"),
            "cninfo": {},
            "baostock": {},
        }
        if code in by_code_cn:
            c = by_code_cn[code]
            blk["cninfo"] = {
                "window_start": cn.get("window_start"),
                "window_end": cn.get("window_end"),
                "orgId": c.get("orgId"),
                "totalAnnouncement_api": c.get("totalAnnouncement_api"),
                "rows_fetched": c.get("rows_fetched"),
                "fetch_error": c.get("fetch_error"),
                "by_category_guess": c.get("by_category_guess"),
                "disclosure_records": c.get("records", []),
            }
        if code in by_code_bs:
            b = by_code_bs[code]
            blk["name_cn"] = blk["name_cn"] or b.get("name_cn")
            blk["baostock"] = {
                "code_baostock": b.get("code_baostock"),
                "query_stock_basic": b.get("query_stock_basic"),
                "quarters": b.get("quarters", []),
            }
        symbols_out.append(blk)

    merged = {
        "format_version": 1,
        "description": "合并：巨潮披露清单（近窗）+ 宝塔季频结构化指标；PDF 仅保留链接不解析正文",
        "sources": {
            "cninfo": cn.get("source"),
            "baostock": bs.get("source"),
        },
        "cninfo_disclaimer": "披露条目标题与附件路径来自巨潮接口；pdf_url 供下载，未解析",
        "baostock_note": bs.get("note"),
        "window": {"start": cn.get("window_start"), "end": cn.get("window_end")},
        "symbol_count": len(symbols_out),
        "symbols": symbols_out,
    }

    out = DAT / "merged_10symbols_cninfo_baostock.json"
    out.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out} ({len(symbols_out)} symbols)")


if __name__ == "__main__":
    main()
