# -*- coding: utf-8 -*-
"""
One-shot probe: CNINFO single-calendar-day full-market disclosure crawl (paginated until complete)
and Baostock full-universe daily K snapshot for the same calendar day.

Run:
  python scripts/probe_cninfo_baostock_fullday.py cninfo --date 20260429
  python scripts/probe_cninfo_baostock_fullday.py baostock --date 2026-04-29
  python scripts/probe_cninfo_baostock_fullday.py both --date 20260429
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time

import requests

CNINFO_QUERY = "http://www.cninfo.com.cn/new/hisAnnouncement/query"
USER_AGENT = "Mozilla/5.0 probe-cninfo-fullday"


def cninfo_pull_full_day(day_yyyymmdd: str, page_size: int = 30) -> dict:
    """day_yyyymmdd: eight digits e.g. 20260429. Market column szse covers 沪深京 per cninfo UX."""
    d = f"{day_yyyymmdd[:4]}-{day_yyyymmdd[4:6]}-{day_yyyymmdd[6:8]}"
    se_date = f"{d}~{d}"
    base = {
        "pageNum": "1",
        "pageSize": str(page_size),
        "column": "szse",
        "tabName": "fulltext",
        "plate": "",
        "stock": "",
        "searchkey": "",
        "secid": "",
        "category": "",
        "trade": "",
        "seDate": se_date,
        "sortName": "",
        "sortType": "",
        "isHLtitle": "true",
    }
    headers = {"User-Agent": USER_AGENT, "Referer": "http://www.cninfo.com.cn/"}
    t0 = time.perf_counter()
    r = requests.post(CNINFO_QUERY, data=base, headers=headers, timeout=60)
    r.raise_for_status()
    meta = r.json()
    total = int(meta["totalAnnouncement"])
    elapsed_first = time.perf_counter() - t0

    collected: list = []
    if meta.get("announcements"):
        collected.extend(meta["announcements"])

    http_codes = [r.status_code]
    errs: list[str] = []

    page = 2
    t_loop = time.perf_counter()
    backoff_base = 0.35

    def post_page(pnum: str) -> tuple[int, dict | None]:
        base["pageNum"] = str(pnum)
        last_resp = None
        for attempt in range(10):
            try:
                rp = requests.post(CNINFO_QUERY, data=base, headers=headers, timeout=90)
                last_resp = rp
                http_codes.append(rp.status_code)
                if rp.status_code in (429, 500, 502, 503, 504):
                    sleep_s = min(35.0, backoff_base * (2**attempt)) + random.random()
                    errs.append(f"page{pnum}:{rp.status_code}_retry_sleep_{sleep_s:.1f}s_attempt{attempt}")
                    time.sleep(sleep_s)
                    continue
                if rp.status_code != 200:
                    return rp.status_code, None
                return rp.status_code, rp.json()
            except Exception as e:
                sleep_s = min(35.0, backoff_base * (2**attempt)) + random.random()
                errs.append(f"page{pnum}:{type(e).__name__}_{sleep_s:.1f}s_a{attempt}")
                time.sleep(sleep_s)
        return (last_resp.status_code if last_resp else 599), None

    while len(collected) < total:
        time.sleep(random.uniform(0.04, 0.12))
        _, pj = post_page(str(page))
        if pj is None:
            break
        chunk = pj.get("announcements") or []
        if not chunk:
            errs.append(f"page{page}:empty_break")
            break
        collected.extend(chunk)
        if len(chunk) < page_size:
            break
        if len(collected) >= total:
            break
        if page % 50 == 0:
            sys.stderr.write(f"cninfo page {page} rows={len(collected)}/{total}\n")
        page += 1
        if page > 5000:
            errs.append("page_safety_abort")
            break

    wall = time.perf_counter() - t0
    return {
        "date": day_yyyymmdd,
        "page_size": page_size,
        "totalAnnouncement_api": total,
        "http_pages_finished": page - 1,
        "pages_planned_estimate": max(1, (total + page_size - 1) // page_size),
        "rows_collected": len(collected),
        "pages_first_hit_ms": int(elapsed_first * 1000),
        "wall_ms": int(wall * 1000),
        "loop_only_ms": int((time.perf_counter() - t_loop) * 1000),
        "http_max": max(http_codes),
        "errors_sample": errs[-22:],
        "sample_secCodes": sorted({str(x.get("secCode")) for x in collected if x.get("secCode")})[:8],
        "uniq_secCodes_est": len({str(x.get("secCode")) for x in collected if x.get("secCode")}),
    }


def _cn_a_share_stock_code(code: str) -> bool:
    if "." not in code:
        return False
    mk, _, tail = code.partition(".")
    n = tail
    if mk == "sh" and re.match(r"^(60\d{4}|688\d{3})$", n):
        return True
    if mk == "sz" and re.match(r"^(00[0123]\d{3}|30[013]\d{3})$", n):
        return True
    if mk == "bj":
        return n.startswith(("83", "87", "88", "43", "92"))
    return False


def baostock_fulluniverse_one_day(cal_day: str) -> dict:
    import baostock as bs

    lg = bs.login()
    if lg.error_code != "0":
        return {"login_error": (lg.error_code, lg.error_msg)}

    t0 = time.perf_counter()
    rs = bs.query_all_stock(day=cal_day)
    symbols: list[str] = []
    dropped_tradable_nonstock = 0
    dropped_not_trading = 0
    while rs.error_code == "0" and rs.next():
        row = rs.get_row_data()
        if not row:
            continue
        if row[1] != "1":
            dropped_not_trading += 1
            continue
        code = row[0]
        if _cn_a_share_stock_code(code):
            symbols.append(code)
        else:
            dropped_tradable_nonstock += 1
    if rs.error_code != "0":
        bs.logout()
        return {"universe_error": (rs.error_code, rs.error_msg)}

    n_sym = len(symbols)
    bar_ok = 0
    bar_err = 0
    err_hist: dict[str, int] = {}

    freq = "d"
    fields = "date,code,open,high,low,close,volume,amount"

    api_ms: list[int] = []
    t_batch = time.perf_counter()

    for i, code in enumerate(symbols):
        ta = time.perf_counter()
        k = bs.query_history_k_data_plus(
            code, fields, start_date=cal_day, end_date=cal_day, frequency=freq, adjustflag="3"
        )
        while k.error_code == "0" and k.next():
            pass
        api_ms.append(int((time.perf_counter() - ta) * 1000))
        if k.error_code == "0":
            bar_ok += 1
        else:
            bar_err += 1
            msg = str(k.error_msg or k.error_code)
            err_hist[msg] = err_hist.get(msg, 0) + 1

        if (i + 1) % 500 == 0:
            sys.stderr.write(f"baostock {i+1}/{n_sym} ok={bar_ok} err={bar_err}\n")

    bs.logout()
    api_ms_sorted = sorted(api_ms)
    pct = lambda p: api_ms_sorted[int(len(api_ms_sorted) * p)] if api_ms_sorted else 0

    return {
        "day": cal_day,
        "universe_symbols_a_share_est": n_sym,
        "dropped_not_trade_status_1": dropped_not_trading,
        "dropped_tradable_non_a_equity_lookup": dropped_tradable_nonstock,
        "k_queries": n_sym,
        "k_ok": bar_ok,
        "k_err": bar_err,
        "error_msg_hist_top5": sorted(err_hist.items(), key=lambda x: -x[1])[:5],
        "wall_ms_total": int((time.perf_counter() - t0) * 1000),
        "per_call_ms_median": pct(0.5),
        "per_call_ms_p90": pct(0.90),
        "per_call_ms_p99": pct(0.99),
        "throughput_symbols_per_sec": round(n_sym / max(1e-6, (time.perf_counter() - t_batch)), 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["cninfo", "baostock", "both"])
    ap.add_argument("--date", required=True, help="YYYYMMDD cninfo; YYYY-MM-DD or YYYYMMDD for baostock/both")
    args = ap.parse_args()

    if args.mode == "cninfo":
        d8 = "".join(filter(str.isdigit, args.date))[:8]
        if len(d8) != 8:
            sys.stderr.write("cninfo expects YYYYMMDD\n")
            return 2
        out = cninfo_pull_full_day(d8)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if out["rows_collected"] > 0 else 1

    if args.mode == "baostock":
        iso = args.date.strip()
        if len(iso) == 8 and iso.isdigit():
            iso = f"{iso[:4]}-{iso[4:6]}-{iso[6:8]}"
        out = baostock_fulluniverse_one_day(iso)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    d8 = "".join(filter(str.isdigit, args.date))[:8]
    iso = f"{d8[:4]}-{d8[4:6]}-{d8[6:8]}"
    c = cninfo_pull_full_day(d8)
    print("=== CNINFO ===")
    print(json.dumps(c, ensure_ascii=False, indent=2))
    b = baostock_fulluniverse_one_day(iso)
    print("=== BAOSTOCK ===")
    print(json.dumps(b, ensure_ascii=False, indent=2))
    print("=== SUMMARY_LINE ===")
    print(
        f"cninfo_row_match={c['rows_collected']}/{c['totalAnnouncement_api']} "
        f"cninfo_wall_s={round(c['wall_ms']/1000,1)} "
        f"baostock_k_err_pct={round(100*b['k_err']/max(b['k_queries'],1),2)}%"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
