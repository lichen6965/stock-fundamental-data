# -*- coding: utf-8 -*-
"""
For each of 10 well-known A-share codes: pull CNINFO (巨潮) disclosure list for a rolling window.
Output: per-symbol rows (title, time, pdf link) + summary stats. No PDF text extraction here.

Run: python scripts/cninfo_10_symbols_month_probe.py
     python scripts/cninfo_10_symbols_month_probe.py --days 30 --end 2026-05-04
"""
from __future__ import annotations

import argparse
import json
import math
import re
import time
from datetime import date, timedelta
from pathlib import Path

import requests

CNINFO_QUERY = "http://www.cninfo.com.cn/new/hisAnnouncement/query"
STOCK_JSON = "http://www.cninfo.com.cn/new/data/szse_stock.json"
UA = "cninfo-fundamental-probe/1.0 (+research)"

# 10 famous names: (CN name, 6-digit code)
SYMBOLS: list[tuple[str, str]] = [
    ("贵州茅台", "600519"),
    ("宁德时代", "300750"),
    ("五粮液", "000858"),
    ("中国平安", "601318"),
    ("招商银行", "600036"),
    ("美的集团", "000333"),
    ("紫金矿业", "601899"),
    ("东方财富", "300059"),
    ("中芯国际", "688981"),
    ("比亚迪", "002594"),
]


def load_org_map() -> dict[str, str]:
    r = requests.get(STOCK_JSON, timeout=60, headers={"User-Agent": UA})
    r.raise_for_status()
    data = r.json()
    rows = data.get("stockList") or []
    out: dict[str, str] = {}
    for it in rows:
        c, o = str(it.get("code", "")), str(it.get("orgId", ""))
        if c and o:
            out[c] = o
    return out


def categorize_title(title: str) -> str:
    t = title or ""
    if re.search(r"季报|季度报告|年度报告|年报|半年报|中期报告|半年度报告|业绩说明|业绩快报|业绩预告", t):
        return "财务/业绩相关"
    if re.search(r"股东|减持|增持|质押|回购|分红|送转|权益分派", t):
        return "股东/权益相关"
    if re.search(r"董事会|监事会|股东大会|独立董事|审计委员会", t):
        return "公司治理相关"
    if re.search(r"问询|回复|关注函|监管函|警示函", t):
        return "监管互动相关"
    if re.search(r"重大合同|对外投资|收购|重组|停牌|复牌", t):
        return "重大事项相关"
    return "其他"


def fetch_symbol_page(
    code: str,
    org_id: str,
    start_yyyymmdd: str,
    end_yyyymmdd: str,
    page_size: int = 30,
) -> tuple[list[dict], int, str]:
    d1 = f"{start_yyyymmdd[:4]}-{start_yyyymmdd[4:6]}-{start_yyyymmdd[6:8]}"
    d2 = f"{end_yyyymmdd[:4]}-{end_yyyymmdd[4:6]}-{end_yyyymmdd[6:8]}"
    se_date = f"{d1}~{d2}"
    stock_field = f"{code},{org_id}"
    base = {
        "pageNum": "1",
        "pageSize": str(page_size),
        "column": "szse",
        "tabName": "fulltext",
        "plate": "",
        "stock": stock_field,
        "searchkey": "",
        "secid": "",
        "category": "",
        "trade": "",
        "seDate": se_date,
        "sortName": "",
        "sortType": "",
        "isHLtitle": "true",
    }
    headers = {"User-Agent": UA, "Referer": "http://www.cninfo.com.cn/"}
    r = requests.post(CNINFO_QUERY, data=base, headers=headers, timeout=90)
    r.raise_for_status()
    j = r.json()
    total = int(j.get("totalAnnouncement", 0))
    rows = []
    if j.get("announcements"):
        rows.extend(j["announcements"])
    page_num = max(1, math.ceil(total / page_size))
    if total == 0:
        return rows, total, ""

    for p in range(2, page_num + 1):
        time.sleep(0.08)
        base["pageNum"] = str(p)
        rp = requests.post(CNINFO_QUERY, data=base, headers=headers, timeout=90)
        if rp.status_code != 200:
            return rows, total, f"http_{p}_{rp.status_code}"
        j2 = rp.json()
        chunk = j2.get("announcements") or []
        if not chunk:
            break
        rows.extend(chunk)
        if len(rows) >= total:
            break
    return rows, total, ""


def row_to_record(code: str, name_cn: str, raw: dict) -> dict:
    title = raw.get("announcementTitle") or ""
    ts = raw.get("announcementTime")
    adj = raw.get("adjunctUrl") or ""
    pdf_url = f"http://static.cninfo.com.cn/{adj}" if adj and ".PDF" in adj.upper() else (
        f"http://static.cninfo.com.cn/{adj}" if adj else ""
    )
    return {
        "code": code,
        "name_cn": name_cn,
        "secCode": raw.get("secCode"),
        "secName": raw.get("secName"),
        "title": title,
        "category_guess": categorize_title(title),
        "announcementTime_ms": ts,
        "adjunctUrl": adj,
        "pdf_url": pdf_url,
        "announcementId": raw.get("announcementId"),
        "orgId": raw.get("orgId"),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30, help="rolling window length (calendar days)")
    ap.add_argument(
        "--end",
        default=None,
        help="window end YYYY-MM-DD (default: today in local date)",
    )
    args = ap.parse_args()
    end = date.fromisoformat(args.end) if args.end else date.today()
    start = end - timedelta(days=args.days)
    s8 = start.strftime("%Y%m%d")
    e8 = end.strftime("%Y%m%d")

    org = load_org_map()
    report: dict = {
        "window_start": s8,
        "window_end": e8,
        "source": "cninfo hisAnnouncement/query + szse_stock.json orgId",
        "symbols": [],
        "limits": "Per-row data is disclosure metadata + PDF links — not parsed financial ratios inside PDF/XBRL.",
    }

    for name_cn, code in SYMBOLS:
        oid = org.get(code)
        if not oid:
            report["symbols"].append(
                {"code": code, "name_cn": name_cn, "error": "orgId not in szse_stock.json"}
            )
            continue
        raw_rows, total, err = fetch_symbol_page(code, oid, s8, e8)
        recs = [row_to_record(code, name_cn, x) for x in raw_rows]
        by_cat: dict[str, int] = {}
        for r in recs:
            by_cat[r["category_guess"]] = by_cat.get(r["category_guess"], 0) + 1
        report["symbols"].append(
            {
                "code": code,
                "name_cn": name_cn,
                "orgId": oid,
                "totalAnnouncement_api": total,
                "rows_fetched": len(recs),
                "fetch_error": err or None,
                "by_category_guess": by_cat,
                "records": recs,
            }
        )

    out_dir = Path(__file__).resolve().parents[1] / "data" / "cninfo_probe"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"cninfo_10symbols_{s8}_{e8}.json"
    out_file.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out_file}")
    for item in report["symbols"]:
        if "error" in item:
            print(item["code"], item.get("error"))
            continue
        print(
            f"{item['name_cn']} {item['code']}: total_api={item['totalAnnouncement_api']} "
            f"fetched={item['rows_fetched']} cats={item.get('by_category_guess')}"
        )


if __name__ == "__main__":
    main()
