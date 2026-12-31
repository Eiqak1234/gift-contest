"""檢查最近一次 04:00 排程是否有更新 state.json；結果寫到 GITHUB_OUTPUT 的 stale。"""
import datetime
import json
import os
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "state.json"
TAIPEI = datetime.timezone(datetime.timedelta(hours=8))
END_DATE = datetime.date(2027, 12, 28)


def is_stale(last_updated: str, now: datetime.datetime) -> bool:
    updated = datetime.datetime.strptime(last_updated, "%Y-%m-%d %H:%M:%S").replace(tzinfo=TAIPEI)
    if updated.date() >= END_DATE:  # 比賽已結束，不再補跑
        return False
    expected = now.replace(hour=4, minute=0, second=0, microsecond=0)
    if now < expected:
        expected -= datetime.timedelta(days=1)
    return updated < expected


def main() -> None:
    last_updated = json.loads(DATA_PATH.read_text(encoding="utf-8"))["last_updated"]
    now = datetime.datetime.now(TAIPEI)
    stale = is_stale(last_updated, now)
    print(f"最後快照 {last_updated}，現在 {now:%Y-%m-%d %H:%M:%S}，需補跑：{stale}")
    if output := os.getenv("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as f:
            f.write(f"stale={str(stale).lower()}\n")


if __name__ == "__main__":
    main()
