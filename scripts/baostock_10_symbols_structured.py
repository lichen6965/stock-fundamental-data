# -*- coding: utf-8 -*-
"""
Pull Baostock structured quarterly metrics for the same 10 symbols as cninfo probe.
Outputs JSON: profit / balance (ratios) / cash flow ratios / dupont — not full line-item statements.

Run: python scripts/baostock_10_symbols_structured.py
"""
from __future__ import annotations

import json
from pathlib import Path

import baostock as bs


SYMBOLS: list[tuple[str, str, str]] = [
    ("贵州茅台", "600519", "sh.600519"),
    ("宁德时代", "300750", "sz.300750"),
    ("五粮液", "000858", "sz.000858"),
    ("中国平安", "601318", "sh.601318"),
    ("招商银行", "600036", "sh.600036"),
    ("美的集团", "000333", "sz.000333"),
    ("紫金矿业", "601899", "sh.601899"),
    ("东方财富", "300059", "sz.300059"),
    ("中芯国际", "688981", "sh.688981"),
    ("比亚迪", "002594", "sz.002594"),
]


def rows_for(rs) -> tuple[list[list[str]], list[str]]:
    out: list[list[str]] = []
    fields = list(rs.fields) if getattr(rs, "fields", None) else []
    while rs.error_code == "0" and rs.next():
        out.append(rs.get_row_data())
    return out, fields


def pull_panel(code_bs: str, year: int, quarter: int) -> dict:
    panel: dict = {"year": year, "quarter": quarter}
    rs = bs.query_profit_data(code_bs, year, quarter)
    rows, f = rows_for(rs)
    panel["query_profit_data"] = {
        "error": (rs.error_code, rs.error_msg),
        "fields": f,
        "row": rows[0] if rows else None,
    }
    rs2 = bs.query_balance_data(code_bs, year, quarter)
    rows2, f2 = rows_for(rs2)
    panel["query_balance_data"] = {
        "error": (rs2.error_code, rs2.error_msg),
        "fields": f2,
        "row": rows2[0] if rows2 else None,
    }
    rs3 = bs.query_cash_flow_data(code_bs, year, quarter)
    rows3, f3 = rows_for(rs3)
    panel["query_cash_flow_data"] = {
        "error": (rs3.error_code, rs3.error_msg),
        "fields": f3,
        "row": rows3[0] if rows3 else None,
    }
    rs4 = bs.query_dupont_data(code_bs, year, quarter)
    rows4, f4 = rows_for(rs4)
    panel["query_dupont_data"] = {
        "error": (rs4.error_code, rs4.error_msg),
        "fields": f4,
        "row": rows4[0] if rows4 else None,
    }
    return panel


def main() -> None:
    lg = bs.login()
    if lg.error_code != "0":
        raise SystemExit(f"login failed {lg.error_code} {lg.error_msg}")

    report: dict = {
        "source": "baostock.com official Python SDK (query_* quarterly panels)",
        "note": "Structured summary ratios + key aggregates; not replacement for full financial statements or XBRL.",
        "symbols": [],
    }

    years_quarters = [
        (2024, 3),
        (2024, 4),
        (2025, 1),
        (2025, 2),
        (2025, 3),
        (2025, 4),
        (2026, 1),
    ]

    for name_cn, code6, code_bs in SYMBOLS:
        rsb = bs.query_stock_basic(code_bs)
        basic: list = []
        while rsb.error_code == "0" and rsb.next():
            basic.append(rsb.get_row_data())
        basic_fields = list(rsb.fields) if getattr(rsb, "fields", None) else []

        sym_out = {
            "name_cn": name_cn,
            "code_6": code6,
            "code_baostock": code_bs,
            "query_stock_basic": {"fields": basic_fields, "rows": basic},
            "quarters": [],
        }
        for y, q in years_quarters:
            p = pull_panel(code_bs, y, q)
            has_row = any(
                p[k].get("row") is not None
                for k in ("query_profit_data", "query_balance_data", "query_cash_flow_data", "query_dupont_data")
            )
            if has_row:
                sym_out["quarters"].append(p)
        report["symbols"].append(sym_out)

    bs.logout()

    out_dir = Path(__file__).resolve().parents[1] / "data" / "cninfo_probe"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "baostock_10symbols_structured.json"
    out_file.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out_file}")
    for s in report["symbols"]:
        print(f"{s['name_cn']} {s['code_6']}: quarters_with_data={len(s['quarters'])}")


if __name__ == "__main__":
    main()
