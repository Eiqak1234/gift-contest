import datetime
import json
import os
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "state.json"
START_DATE = datetime.date(2026, 12, 28)
DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK", "")

SEED_ENTRIES: list[dict[str, Any]] = [
    {"id": "mal", "picker": "Mal", "receiver": "Moonlit", "symbol": "PEPE", "market": "crypto", "ticker": "PEPEUSDT", "qty": 0.0, "base_price": 0.000003747, "currency": "USD"},
    {"id": "moonlit", "picker": "Moonlit", "receiver": "Kay", "symbol": "SEI", "market": "crypto", "ticker": "SEIUSDT", "qty": 0.0, "base_price": 0.029158, "currency": "USD"},
    {"id": "kay", "picker": "Kay", "receiver": "Daniel", "symbol": "MRNA", "market": "tokenized_us", "ticker": "MRNA", "qty": 1.171, "base_price": 264.56, "currency": "USD"},
    {"id": "daniel", "picker": "Daniel", "receiver": "Benson一波", "symbol": "世芯", "market": "tw", "ticker": "3661.TW", "qty": 0.0, "base_price": 4090.00, "currency": "TWD"},
    {"id": "benson", "picker": "Benson一波", "receiver": "weiweitata", "symbol": "台燿", "market": "tw", "ticker": "6274.TW", "qty": 18.0, "base_price": 553.00, "currency": "TWD"},
    {"id": "weiweitata", "picker": "weiweitata", "receiver": "howard", "symbol": "聚賢研發-創", "market": "tw", "ticker": "7631.TWO", "qty": 0.0, "base_price": 99.1, "currency": "TWD"},
    {"id": "howard", "picker": "howard", "receiver": "AAAAAA", "symbol": "PUMP", "market": "crypto", "ticker": "PUMPUSDT", "qty": 0.0, "base_price": 0.003197, "currency": "USD"},
    {"id": "aaaaaa", "picker": "AAAAAA", "receiver": "fc89", "symbol": "MARVEL", "market": "us", "ticker": "MRVL", "qty": 0.0, "base_price": 156.77, "currency": "USD"},
    {"id": "fc89", "picker": "fc89", "receiver": "LL", "symbol": "SOL", "market": "crypto", "ticker": "SOLUSDT", "qty": 5.296, "base_price": 58.534, "currency": "USD"},
    {"id": "ll", "picker": "LL", "receiver": "lonelyramanboi", "symbol": "RKLB", "market": "us", "ticker": "RKLB", "qty": 0.0, "base_price": 55.68, "currency": "USD"},
    {"id": "lonelyramanboi", "picker": "lonelyramanboi", "receiver": "e-凱文", "symbol": "美團外賣", "market": "hk", "ticker": "3690.HK", "qty": 0.0, "base_price": 69.80, "currency": "HKD"},
    {"id": "e-kevin", "picker": "e-凱文", "receiver": "Mal", "symbol": "達興材料", "market": "tw", "ticker": "5234.TW", "qty": 0.0, "base_price": 214.77, "currency": "TWD"},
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
        "usd_twd": 32.5,
        "hkd_twd": 4.18,
        "last_updated": "2026-12-28 04:00:00",
        "entries": entries,
        "history": [{"date": START_DATE.isoformat(), "day": 1, "returns": {e["id"]: 0.0 for e in entries}}],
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


def fetch_binance_price(symbol: str) -> float | None:
    try:
        r = requests.get("https://api.binance.com/api/v3/ticker/price", params={"symbol": symbol}, timeout=10)
        r.raise_for_status()
        return float(r.json()["price"])
    except Exception:
        return None


def fetch_yahoo_price(ticker: str) -> float | None:
    try:
        r = requests.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
            params={"interval": "1d", "range": "5d"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10,
        )
        r.raise_for_status()
        closes = r.json()["chart"]["result"][0]["indicators"]["quote"][0]["close"]
        valid = [float(x) for x in closes if x is not None]
        return valid[-1] if valid else None
    except Exception:
        return None


def push_discord(state: dict[str, Any], philanthropist: tuple[str, float] | None) -> None:
    if not DISCORD_WEBHOOK:
        return
    ranked = sorted(state["entries"], key=lambda e: e["return_pct"], reverse=True)
    lines = [f"**Day {state['day']} / 365 戰報**（{state['last_updated']}）"]
    for i, e in enumerate(ranked[:3], start=1):
        lines.append(f"#{i} {e['symbol']} ({e['return_pct']:+.2f}%)｜{e['picker']} → {e['receiver']}")
    bottom = ranked[-1]
    lines.append(f"毒藥王：{bottom['symbol']} ({bottom['return_pct']:+.2f}%)｜{bottom['picker']} → {bottom['receiver']}")
    if philanthropist:
        lines.append(f"最大慈善家：{philanthropist[0]} (送收差 {philanthropist[1]:+.2f}%)")
    try:
        requests.post(DISCORD_WEBHOOK, json={"content": "\n".join(lines)}, timeout=10)
    except Exception:
        pass


def main() -> None:
    state = load_state()
    usd_twd = fetch_yahoo_price("USDTWD=X") or float(state.get("usd_twd", 32.5))
    hkd_twd = fetch_yahoo_price("HKDTWD=X") or float(state.get("hkd_twd", 4.18))
    state["usd_twd"] = round(usd_twd, 4)
    state["hkd_twd"] = round(hkd_twd, 4)

    for entry in state["entries"]:
        market, ticker = entry["market"], entry["ticker"]
        price = fetch_binance_price(ticker) if market == "crypto" else (
            fetch_yahoo_price(ticker) if market in {"tw", "us", "hk"} else None
        )
        if price is not None and price > 0:
            entry["latest_price"] = price

    for entry in state["entries"]:
        base = float(entry["base_price"])
        latest = float(entry["latest_price"])
        ret = ((latest - base) / base * 100.0) if base > 0 else 0.0
        peak = max(float(entry.get("peak_return_pct", 0.0)), ret)
        dd = min(float(entry.get("mdd_pct", 0.0)), ret - peak)
        fx = 1.0 if entry.get("currency") == "TWD" else (hkd_twd if entry.get("currency") == "HKD" else usd_twd)
        entry["return_pct"] = round(ret, 2)
        entry["peak_return_pct"] = round(peak, 2)
        entry["mdd_pct"] = round(dd, 2)
        entry["value_twd"] = round(float(entry.get("qty", 0.0)) * latest * fx, 2)

    philanthropist = None
    best_spread = float("-inf")
    for entry in state["entries"]:
        rec = next((e for e in state["entries"] if e["picker"] == entry["receiver"]), None)
        if rec:
            spread = entry["return_pct"] - rec["return_pct"]
            if spread > best_spread:
                best_spread = spread
                philanthropist = (entry["picker"], spread)

    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
    state["day"] = min(365, max(1, (today - START_DATE).days + 1))
    state["last_updated"] = f"{today.isoformat()} 04:00:00"

    snap = {e["id"]: e["return_pct"] for e in state["entries"]}
    history = state.setdefault("history", [])
    if history and history[-1]["date"] == today.isoformat():
        history[-1]["returns"] = snap
        history[-1]["day"] = state["day"]
    else:
        history.append({"date": today.isoformat(), "day": state["day"], "returns": snap})

    save_state(state)
    push_discord(state, philanthropist)


if __name__ == "__main__":
    main()
