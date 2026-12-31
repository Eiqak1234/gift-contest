import datetime
import json
import os
from pathlib import Path
from typing import Any

import requests
from fastapi import FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles

app = FastAPI()

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = Path(os.getenv("DATA_PATH", BASE_DIR / "data" / "state.json"))
PUBLIC_DIR = BASE_DIR / "public"
CRON_SECRET = os.getenv("CRON_SECRET", "")
DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK", "")

START_DATE = datetime.date(2026, 12, 28)

# 12 人單向循環配對與鎖定 Day 1 基準（缺量或暫估欄位依實際補齊）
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
    {"id": "lonelyramanboi", "picker": "lonelyramanboi", "receiver": "e-凱文", "symbol": "美團外賣", "market": "hk", "ticker": "3690.HK", "qty": 0.0, "base_price": 8.89, "currency": "HKD"},
    {"id": "e-kevin", "picker": "e-凱文", "receiver": "Mal", "symbol": "達興材料", "market": "tw", "ticker": "5234.TW", "qty": 0.0, "base_price": 214.77, "currency": "TWD"},
]


def build_initial_state() -> dict[str, Any]:
    entries = []
    for item in SEED_ENTRIES:
        entries.append({
            **item,
            "latest_price": item["base_price"],
            "return_pct": 0.0,
            "peak_return_pct": 0.0,
            "mdd_pct": 0.0,
            "value_twd": 0.0,
            "avatar": f"/avatars/{item['id']}.png",
        })
    return {
        "start_date": START_DATE.isoformat(),
        "day": 1,
        "usd_twd": 32.5,
        "hkd_twd": 4.18,
        "last_updated": "2026-12-28 04:00:00",
        "entries": entries,
        "history": [
            {
                "date": START_DATE.isoformat(),
                "day": 1,
                "returns": {e["id"]: 0.0 for e in entries},
            }
        ],
    }


def load_state() -> dict[str, Any]:
    if not DATA_PATH.exists():
        DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        state = build_initial_state()
        save_state(state)
        return state
    with DATA_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_state(state: dict[str, Any]) -> None:
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = DATA_PATH.with_suffix(".json.tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    tmp_path.replace(DATA_PATH)


def fetch_binance_price(symbol: str) -> float | None:
    try:
        resp = requests.get(
            "https://api.binance.com/api/v3/ticker/price",
            params={"symbol": symbol},
            timeout=10,
        )
        resp.raise_for_status()
        return float(resp.json()["price"])
    except Exception:
        return None


def fetch_yahoo_price(ticker: str) -> float | None:
    try:
        resp = requests.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
            params={"interval": "1d", "range": "5d"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10,
        )
        resp.raise_for_status()
        closes = resp.json()["chart"]["result"][0]["indicators"]["quote"][0]["close"]
        valid = [float(x) for x in closes if x is not None]
        return valid[-1] if valid else None
    except Exception:
        return None


def fetch_fx_rates(fallback_usd: float, fallback_hkd: float) -> tuple[float, float]:
    usd_twd = fetch_yahoo_price("USDTWD=X") or fallback_usd
    hkd_twd = fetch_yahoo_price("HKDTWD=X") or fallback_hkd
    return usd_twd, hkd_twd


def compute_metrics(state: dict[str, Any], usd_twd: float, hkd_twd: float) -> dict[str, Any]:
    by_id: dict[str, dict[str, Any]] = {}
    for entry in state["entries"]:
        base = float(entry["base_price"])
        latest = float(entry["latest_price"])
        ret = ((latest - base) / base * 100.0) if base > 0 else 0.0
        peak = max(float(entry.get("peak_return_pct", 0.0)), ret)
        dd = min(float(entry.get("mdd_pct", 0.0)), ret - peak)

        currency = entry.get("currency", "USD")
        fx = 1.0 if currency == "TWD" else (hkd_twd if currency == "HKD" else usd_twd)
        value_twd = round(float(entry.get("qty", 0.0)) * latest * fx, 2)

        entry["return_pct"] = round(ret, 2)
        entry["peak_return_pct"] = round(peak, 2)
        entry["mdd_pct"] = round(dd, 2)
        entry["value_twd"] = value_twd
        by_id[entry["id"]] = entry

    # 最大慈善家：送出報酬率 - 收到報酬率 差值最大者
    philanthropist = None
    best_spread = float("-inf")
    for entry in state["entries"]:
        receiver_name = entry["receiver"]
        received_entry = next((e for e in state["entries"] if e["picker"] == receiver_name), None)
        if received_entry:
            spread = entry["return_pct"] - received_entry["return_pct"]
            if spread > best_spread:
                best_spread = spread
                philanthropist = (entry["picker"], spread)

    return {"by_id": by_id, "philanthropist": philanthropist}


def push_discord_report(state: dict[str, Any], philanthropist: tuple[str, float] | None) -> None:
    if not DISCORD_WEBHOOK:
        return
    ranked = sorted(state["entries"], key=lambda e: e["return_pct"], reverse=True)
    top3 = ranked[:3]
    bottom1 = ranked[-1]

    lines = [f"**Day {state['day']} / 365 戰報**（快照：{state['last_updated']}）"]
    for idx, e in enumerate(top3, start=1):
        lines.append(f"#{idx} {e['symbol']} ({e['return_pct']:+.2f}%)｜{e['picker']} → {e['receiver']}")
    lines.append(f"毒藥王：{bottom1['symbol']} ({bottom1['return_pct']:+.2f}%)｜{bottom1['picker']} → {bottom1['receiver']}")
    if philanthropist:
        lines.append(f"最大慈善家：{philanthropist[0]} (送收差 {philanthropist[1]:+.2f}%)")

    try:
        requests.post(DISCORD_WEBHOOK, json={"content": "\n".join(lines)}, timeout=10)
    except Exception:
        pass


@app.get("/api/state")
def get_state() -> dict[str, Any]:
    return load_state()


@app.post("/api/snapshot")
def run_snapshot(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    if not CRON_SECRET or authorization != f"Bearer {CRON_SECRET}":
        raise HTTPException(status_code=401, detail="Unauthorized")

    state = load_state()
    usd_twd, hkd_twd = fetch_fx_rates(
        float(state.get("usd_twd", 32.5)),
        float(state.get("hkd_twd", 4.18)),
    )
    state["usd_twd"] = round(usd_twd, 4)
    state["hkd_twd"] = round(hkd_twd, 4)

    for entry in state["entries"]:
        market = entry["market"]
        ticker = entry["ticker"]
        price = None
        if market == "crypto":
            price = fetch_binance_price(ticker)
        elif market in {"tw", "us", "hk"}:
            price = fetch_yahoo_price(ticker)
        # tokenized_us（如 MRNA）若無公開 API，先沿用前次快照價
        if price is not None and price > 0:
            entry["latest_price"] = price

    metrics = compute_metrics(state, usd_twd, hkd_twd)
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
    day_num = max(1, (today - START_DATE).days + 1)
    state["day"] = min(365, day_num)
    state["last_updated"] = f"{today.isoformat()} 04:00:00"

    snapshot_returns = {e["id"]: e["return_pct"] for e in state["entries"]}
    history = state.setdefault("history", [])
    if history and history[-1]["date"] == today.isoformat():
        history[-1]["returns"] = snapshot_returns
        history[-1]["day"] = state["day"]
    else:
        history.append({"date": today.isoformat(), "day": state["day"], "returns": snapshot_returns})

    save_state(state)
    push_discord_report(state, metrics["philanthropist"])
    return {"status": "ok", "day": state["day"], "last_updated": state["last_updated"]}


if PUBLIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(PUBLIC_DIR), html=True), name="static")