import datetime
import json
import os
import sys
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "state.json"
START_DATE = datetime.date(2026, 12, 28)
# Day 1（2026-12-28）收盤匯率，台幣成本的固定基準；來源 Investing.com
BASE_FX = {"TWD": 1.0, "USD": 33.073, "HKD": 4.2193}
DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK", "")

SEED_ENTRIES: list[dict[str, Any]] = [
    {"id": "mal", "picker": "Mal", "receiver": "Moonlit", "symbol": "PEPE", "market": "crypto", "ticker": "PEPEUSDT", "qty": 82732852, "base_price": 0.000003747, "currency": "USD"},
    {"id": "moonlit", "picker": "Moonlit", "receiver": "Kay", "symbol": "SEI", "market": "crypto", "ticker": "SEIUSDT", "qty": 10447.87, "base_price": 0.029158, "currency": "USD"},
    {"id": "kay", "picker": "Kay", "receiver": "Daniel", "symbol": "MRNA", "market": "tokenized_us", "ticker": "MRNA", "qty": 1.171, "base_price": 264.56, "currency": "USD"},
    {"id": "daniel", "picker": "Daniel", "receiver": "Benson一波", "symbol": "世芯", "market": "tw", "ticker": "3661.TW", "qty": 3.0, "base_price": 4090.00, "currency": "TWD"},
    {"id": "benson", "picker": "Benson一波", "receiver": "weiweitata", "symbol": "台燿", "market": "tw", "ticker": "6274.TWO", "qty": 18.0, "base_price": 553.00, "currency": "TWD"},
    {"id": "weiweitata", "picker": "weiweitata", "receiver": "howard", "symbol": "聚賢研發-創", "market": "tw", "ticker": "7631.TW", "qty": 100.0, "base_price": 99.1, "currency": "TWD"},
    {"id": "howard", "picker": "howard", "receiver": "AAAAAA", "symbol": "PUMP", "market": "crypto", "ticker": "PUMPUSDT", "qty": 96965.0, "base_price": 0.003197, "currency": "USD"},
    {"id": "aaaaaa", "picker": "AAAAAA", "receiver": "fc89", "symbol": "MARVEL", "market": "us", "ticker": "MRVL", "qty": 1.977, "base_price": 156.77, "currency": "USD"},
    {"id": "fc89", "picker": "fc89", "receiver": "LL", "symbol": "SOL", "market": "crypto", "ticker": "SOLUSDT", "qty": 5.296, "base_price": 58.534, "currency": "USD"},
    {"id": "ll", "picker": "LL", "receiver": "lonelyramanboi", "symbol": "RKLB", "market": "us", "ticker": "RKLB", "qty": 5.56, "base_price": 55.68, "currency": "USD"},
    {"id": "lonelyramanboi", "picker": "lonelyramanboi", "receiver": "e-凱文", "symbol": "美團外賣", "market": "hk", "ticker": "3690.HK", "qty": 35.2, "base_price": 69.80, "currency": "HKD"},
    {"id": "e-kevin", "picker": "e-凱文", "receiver": "Mal", "symbol": "達興材料", "market": "tw", "ticker": "5234.TW", "qty": 50.0, "base_price": 214.77, "currency": "TWD"},
]


def build_initial_state() -> dict[str, Any]:
    entries = [
        {
            **item,
            "latest_price": item["base_price"],
            "return_pct": 0.0,
            "peak_return_pct": 0.0,
            "mdd_pct": 0.0,
            "value_twd": 0.0,
            "avatar": f"./avatars/{item['id']}.png",
        }
        for item in SEED_ENTRIES
    ]
    return {
        "start_date": START_DATE.isoformat(),
        "day": 1,
        "usd_twd": BASE_FX["USD"],
        "hkd_twd": BASE_FX["HKD"],
        "last_updated": "2026-12-28 04:00:00",
        "entries": entries,
        "history": [{"date": START_DATE.isoformat(), "day": 1, "returns": {e["id"]: 0.0 for e in entries}, "pnl_twd": {e["id"]: 0.0 for e in entries}}],
    }


def load_state() -> dict[str, Any]:
    if not DATA_PATH.exists():
        state = build_initial_state()
        save_state(state)
        return state
    with DATA_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_state(state: dict[str, Any]) -> None:
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATA_PATH.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    tmp.replace(DATA_PATH)


def cost_twd(entry: dict[str, Any]) -> float:
    return float(entry["qty"]) * float(entry["base_price"]) * BASE_FX[entry["currency"]]


def migrate_history_to_twd(state: dict[str, Any]) -> None:
    """舊快照的 returns 是原幣報酬率；以該次快照匯率（仍存在 state 內）換算成台幣，只會執行一次。"""
    fx = {"TWD": 1.0, "USD": float(state["usd_twd"]), "HKD": float(state["hkd_twd"])}
    for row in state.get("history", []):
        if "pnl_twd" in row:
            continue
        is_base = row["date"] == START_DATE.isoformat()
        row["pnl_twd"] = {}
        for e in state["entries"]:
            ratio = 1.0 if is_base else fx[e["currency"]] / BASE_FX[e["currency"]]
            ret = ((1 + row["returns"].get(e["id"], 0.0) / 100) * ratio - 1) * 100
            row["returns"][e["id"]] = round(ret, 2)
            row["pnl_twd"][e["id"]] = round(cost_twd(e) * ret / 100, 2)
            e["peak_return_pct"] = round(max(0.0, ret), 2)
            e["mdd_pct"] = round(min(0.0, ret), 2)


def sync_seed_fields(state: dict[str, Any]) -> None:
    """SEED_ENTRIES 是 ticker / base_price / qty 等靜態欄位的唯一來源，每次執行都蓋回 state。"""
    seeds = {item["id"]: item for item in SEED_ENTRIES}
    for entry in state["entries"]:
        seed = seeds.get(entry["id"])
        if seed is None:
            continue
        if float(entry["base_price"]) != float(seed["base_price"]):
            print(f"[WARN] {entry['id']} base_price {entry['base_price']} -> {seed['base_price']}，重置 peak / mdd")
            entry["peak_return_pct"] = 0.0
            entry["mdd_pct"] = 0.0
        entry.update(seed)


def fetch_binance_price(symbol: str) -> float | None:
    # api.binance.com 對美國 IP（GitHub runner）回 451；data-api.binance.vision 是官方公開行情站
    for host in ("https://data-api.binance.vision", "https://api.binance.com"):
        try:
            r = requests.get(f"{host}/api/v3/ticker/price", params={"symbol": symbol}, timeout=10)
            r.raise_for_status()
            return float(r.json()["price"])
        except Exception as exc:
            print(f"[WARN] {symbol} @ {host}: {exc}")
    return None


def fetch_yahoo_price(ticker: str) -> float | None:
    for host in ("https://query1.finance.yahoo.com", "https://query2.finance.yahoo.com"):
        try:
            r = requests.get(
                f"{host}/v8/finance/chart/{ticker}",
                params={"interval": "1d", "range": "5d"},
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=10,
            )
            r.raise_for_status()
            closes = r.json()["chart"]["result"][0]["indicators"]["quote"][0]["close"]
            valid = [float(x) for x in closes if x is not None]
            if valid:
                return valid[-1]
            print(f"[WARN] {ticker} @ {host}: 無有效收盤價")
        except Exception as exc:
            print(f"[WARN] {ticker} @ {host}: {exc}")
    return None


def fetch_price(entry: dict[str, Any]) -> float | None:
    if entry["market"] == "crypto":
        return fetch_binance_price(entry["ticker"])
    # tokenized_us 以對應美股正股價格計算
    if entry["market"] in {"tw", "us", "hk", "tokenized_us"}:
        return fetch_yahoo_price(entry["ticker"])
    return None


def find_philanthropist(state: dict[str, Any]) -> tuple[str, float] | None:
    # 送收差（台幣）= 自己送出的標的損益 - 自己收到的標的損益
    received = {e["receiver"]: e["pnl_twd"] for e in state["entries"]}
    spreads = [
        (e["picker"], e["pnl_twd"] - received[e["picker"]])
        for e in state["entries"]
        if e["picker"] in received
    ]
    return max(spreads, key=lambda x: x[1]) if spreads else None


def fmt_result(entry: dict[str, Any]) -> str:
    return f"NT$ {entry['pnl_twd']:+,.0f}，{entry['return_pct']:+.2f}%"


def push_discord(state: dict[str, Any]) -> None:
    if not DISCORD_WEBHOOK:
        raise SystemExit("[ERROR] 未設定 DISCORD_WEBHOOK，戰報未發送")
    philanthropist = find_philanthropist(state)
    ranked = sorted(state["entries"], key=lambda e: e["pnl_twd"], reverse=True)
    lines = [f"**Day {state['day']} / 365 戰報｜台幣損益**（{state['last_updated']}）"]
    for i, e in enumerate(ranked[:3], start=1):
        lines.append(f"#{i} {e['symbol']} ({fmt_result(e)})｜{e['picker']} → {e['receiver']}")
    bottom = ranked[-1]
    lines.append(f"毒藥王：{bottom['symbol']} ({fmt_result(bottom)})｜{bottom['picker']} → {bottom['receiver']}")
    if philanthropist:
        lines.append(f"最大慈善家：{philanthropist[0]} (送收差 NT$ {philanthropist[1]:+,.0f})")
    stale = [e["symbol"] for e in state["entries"] if e.get("stale")] + (["匯率"] if state.get("fx_stale") else [])
    if stale:
        lines.append(f"⚠ 本次抓價失敗、沿用舊價：{'、'.join(stale)}")
    try:
        r = requests.post(DISCORD_WEBHOOK, json={"content": "\n".join(lines)}, timeout=10)
        status = r.status_code
    except Exception as exc:
        # 例外訊息可能含 webhook URL，只印類型
        raise SystemExit(f"[ERROR] Discord 發送失敗：{type(exc).__name__}") from None
    print(f"[INFO] Discord HTTP {status}")
    if status >= 400:
        raise SystemExit(f"[ERROR] Discord 拒收戰報：HTTP {status}")


def main() -> None:
    state = load_state()
    sync_seed_fields(state)
    migrate_history_to_twd(state)
    usd_quote, hkd_quote = fetch_yahoo_price("USDTWD=X"), fetch_yahoo_price("HKDTWD=X")
    usd_twd = usd_quote or float(state["usd_twd"])
    hkd_twd = hkd_quote or float(state["hkd_twd"])
    state["fx_stale"] = not (usd_quote and hkd_quote)
    fx_now = {"TWD": 1.0, "USD": usd_twd, "HKD": hkd_twd}
    state["usd_twd"] = round(usd_twd, 4)
    state["hkd_twd"] = round(hkd_twd, 4)

    for entry in state["entries"]:
        price = fetch_price(entry)
        entry["stale"] = not (price is not None and price > 0)
        if not entry["stale"]:
            entry["latest_price"] = price
        print(f"[{'STALE' if entry['stale'] else 'OK'}] {entry['ticker']} {entry['latest_price']}")

    for entry in state["entries"]:
        # 成本用 Day 1 匯率、現值用當日匯率，損益同時含標的漲跌與匯差
        cost = cost_twd(entry)
        value = float(entry["qty"]) * float(entry["latest_price"]) * fx_now[entry["currency"]]
        pnl = value - cost
        ret = pnl / cost * 100.0 if cost > 0 else 0.0
        peak = max(float(entry.get("peak_return_pct", 0.0)), ret)
        dd = min(float(entry.get("mdd_pct", 0.0)), ret - peak)
        entry["return_pct"] = round(ret, 2)
        entry["peak_return_pct"] = round(peak, 2)
        entry["mdd_pct"] = round(dd, 2)
        entry["value_twd"] = round(value, 2)
        entry["cost_twd"] = round(cost, 2)
        entry["pnl_twd"] = round(pnl, 2)

    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
    today = now.date()
    state["day"] = min(365, max(1, (today - START_DATE).days + 1))
    state["last_updated"] = now.strftime("%Y-%m-%d %H:%M:%S")

    snap = {e["id"]: e["return_pct"] for e in state["entries"]}
    pnl_snap = {e["id"]: e["pnl_twd"] for e in state["entries"]}
    history = state.setdefault("history", [])
    if history and history[-1]["date"] == today.isoformat():
        history[-1]["returns"] = snap
        history[-1]["pnl_twd"] = pnl_snap
        history[-1]["day"] = state["day"]
    else:
        history.append({"date": today.isoformat(), "day": state["day"], "returns": snap, "pnl_twd": pnl_snap})

    save_state(state)


if __name__ == "__main__":
    # --notify：只依已存檔的 state.json 發戰報（workflow 在 push 成功後才呼叫）
    if "--notify" in sys.argv[1:]:
        push_discord(load_state())
    else:
        main()
