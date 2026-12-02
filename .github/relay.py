"""接力定时器（relay）：GitHub 自己的定时触发（cron）2026-11-27 起常晚 5–13 小时、有时完全不触发，
但「Run workflow」（workflow_dispatch）都是马上跑。所以用一个一直接力的工作：

  每一棒跑约 5 小时 40 分，每分钟看一次时间表（SCHEDULE）；到了时间、而且那个工作流还没跑过，就用内建的
  GITHUB_TOKEN 按它的「Run workflow」（带 source=timer，按排程规则跑）。快结束时再按自己的「Run workflow」交棒。
  GitHub 自己的 cron 只用来在接力断掉时重新起跑（relay.yml）。不需要外部服务，也不需要个人 token。

GitHub 文件：用 GITHUB_TOKEN 触发的事件不会再启动工作流，但 workflow_dispatch 和 repository_dispatch 例外。
用法：python .github/relay.py            （在 GitHub 上跑）
      python .github/relay.py --dry-run  （本机看现在会做什么，不按任何按钮；不用 token）
每个仓库的 SCHEDULE 不同，其余部分都一样。
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.request
from zoneinfo import ZoneInfo

REPO = os.environ.get("GITHUB_REPOSITORY", "yeohkj-dev/daily-stock-brief")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
DRY = "--dry-run" in sys.argv
RUN_MIN = 340            # 每一棒最多跑几分钟（GitHub 单一工作最多 6 小时）
MYT, ET = ZoneInfo("Asia/Kuala_Lumpur"), ZoneInfo("America/New_York")
MON_FRI, TUE_SAT, MON, EVERY = (0, 1, 2, 3, 4), (1, 2, 3, 4, 5), (0,), tuple(range(7))

# (工作流文件, 时区, 星期几（0 = 周一）, ["HH:MM"…], 到时间后多久内还会补按（分钟）, 往回看多久内跑过就算已跑（分钟）)
SCHEDULE = [
    ("brief.yml", ET, MON_FRI, ["08:15"], 60, 30),               # 观察清单 盘前版
    ("brief.yml", ET, MON_FRI, ["16:50"], 60, 30),               # 观察清单 收盘版
]


def api(method, path, body=None):
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                                          "User-Agent": "relay", **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        txt = r.read().decode()
        return json.loads(txt) if txt else {}


def ran_since(wf, since_utc, until_utc=None):
    """这个工作流在 since_utc 到现在之间有没有建立过运行（任何方式：排程、手动、接力）。"""
    until_utc = until_utc or dt.datetime.now(dt.timezone.utc)
    rng = f"{since_utc:%Y-%m-%dT%H:%M:%SZ}..{until_utc:%Y-%m-%dT%H:%M:%SZ}"
    d = api("GET", f"/actions/workflows/{wf}/runs?per_page=5&created={rng}")
    return d.get("total_count", 0) > 0


def dispatch(wf, inputs=None):
    if DRY:
        print(f"    [dry-run] 会按 {wf} 的 Run workflow", flush=True)
        return
    api("POST", f"/actions/workflows/{wf}/dispatches", {"ref": "main", **({"inputs": inputs} if inputs else {})})
    print(f"    已按 {wf} 的 Run workflow", flush=True)


def due_slots(now_utc):
    """现在应该已经跑、还在补按时间内的排程：[(工作流, 排程时间 UTC, 往回看分钟)]。"""
    out = []
    for wf, tz, days, times, window, lookback in SCHEDULE:
        local = now_utc.astimezone(tz)
        for back in (0, 1):                                   # 今天和昨天（跨午夜的补按时间）
            day = local.date() - dt.timedelta(days=back)
            if day.weekday() not in days:
                continue
            for t in times:
                hh, mm = map(int, t.split(":"))
                slot = dt.datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz).astimezone(dt.timezone.utc)
                if slot <= now_utc <= slot + dt.timedelta(minutes=window):
                    out.append((wf, slot, lookback))
    return out


def tick(now_utc, done):
    for wf, slot, lookback in due_slots(now_utc):
        key = (wf, slot)
        if key in done:
            continue
        try:
            if ran_since(wf, slot - dt.timedelta(minutes=lookback), now_utc + dt.timedelta(minutes=1)):
                print(f"{now_utc:%H:%M}Z {wf} 的 {slot.astimezone(MYT):%m-%d %H:%M} MYT 排程：已经跑过，不用按", flush=True)
            else:
                print(f"{now_utc:%H:%M}Z {wf} 的 {slot.astimezone(MYT):%m-%d %H:%M} MYT 排程：还没跑，按 Run workflow", flush=True)
                dispatch(wf, {"source": "timer"})
            done.add(key)
        except Exception as e:                               # 一时连不上 GitHub API：下一分钟再试
            print(f"{now_utc:%H:%M}Z {wf}：GitHub API 错误 {type(e).__name__} {e}，下一分钟再试", flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    start, done = time.time(), set()
    print(f"接力开始：{REPO}，最多 {RUN_MIN} 分钟" + ("（dry-run）" if DRY else ""), flush=True)
    while True:
        tick(dt.datetime.now(dt.timezone.utc).replace(second=0, microsecond=0), done)
        if DRY or (time.time() - start) / 60 >= RUN_MIN:
            break
        time.sleep(60 - time.time() % 60 + 1)                # 下一分钟的第 1 秒
    if not DRY:
        try:
            dispatch("relay.yml")                             # 交棒：下一棒马上开始（同组排队，不会重叠）
        except Exception as e:
            print("交棒失败：", e, "（GitHub 自己的 cron 会再起跑）", flush=True)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
