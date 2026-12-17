"""Builds profile/streak.svg and profile/activity.svg from the GitHub contribution calendar.

Runs inside GitHub Actions (see .github/workflows/profile-cards.yml) with GITHUB_TOKEN.
No third-party packages needed. If the API call fails, existing cards are left untouched.
"""
import datetime as dt
import json
import os
import sys
import urllib.request

USER = os.environ.get("GH_USER") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "AbdulMateen015"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = os.environ.get("OUT_DIR", "profile")

BG, BORDER, TEXT, MUTED, GRID = "#0D1117", "#30363D", "#E6EDF3", "#8B949E", "#21262D"
CYAN, VIOLET, PINK, ORANGE = "#22D3EE", "#A78BFA", "#F472B6", "#FB923C"
SANS = "'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Ubuntu, Arial, sans-serif"


# ----------------------------------------------------------------- data
def gql(query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json",
                 "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    return payload["data"]


CAL = """query($login:String!,$from:DateTime,$to:DateTime){user(login:$login){
  contributionsCollection(from:$from,to:$to){contributionYears contributionCalendar{
    totalContributions weeks{contributionDays{date contributionCount}}}}}}"""


def fetch_days():
    """Returns (all_days: {date: count}, last_year_weeks: [[(date,count)...]...])."""
    base = gql(CAL, {"login": USER, "from": None, "to": None})["user"]["contributionsCollection"]
    weeks = [[(d["date"], d["contributionCount"]) for d in w["contributionDays"]]
             for w in base["contributionCalendar"]["weeks"]]
    today = weeks[-1][-1][0]  # the default calendar ends on "today" (UTC)
    days = {}
    for year in sorted(base["contributionYears"]):
        start = f"{year}-01-01T00:00:00Z"
        end = f"{year}-12-31T23:59:59Z"
        cc = gql(CAL, {"login": USER, "from": start, "to": end})["user"]["contributionsCollection"]
        for w in cc["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                # year calendars pad with future days; keep those only if they already have
                # contributions (commits made in a timezone ahead of UTC land on "tomorrow")
                if d["date"] <= today or d["contributionCount"] > 0:
                    days[d["date"]] = d["contributionCount"]
    for w in weeks:
        for date, count in w:
            days[date] = count
    return days, weeks


def mock_days():
    import random
    random.seed(7)
    today = dt.date.today()
    days = {}
    for i in range(700, -1, -1):
        d = today - dt.timedelta(days=i)
        active = random.random() < (0.35 if i > 200 else 0.6)
        days[d.isoformat()] = random.choice([1, 2, 3, 4, 6, 9]) if active else 0
    for i in range(6):
        days[(today - dt.timedelta(days=i)).isoformat()] = random.randint(1, 5)
    start = today - dt.timedelta(days=364 + (today.weekday() + 1) % 7)
    weeks, cur = [], []
    d = start
    while d <= today:
        cur.append((d.isoformat(), days.get(d.isoformat(), 0)))
        if len(cur) == 7:
            weeks.append(cur)
            cur = []
        d += dt.timedelta(days=1)
    if cur:
        weeks.append(cur)
    return days, weeks


# ----------------------------------------------------------------- stats
def streaks(days):
    dates = sorted(dt.date.fromisoformat(k) for k in days)
    if not dates:
        return dict(total=0, first=None, cur=0, cur_range=None, best=0, best_range=None)
    counts = {d: days[d.isoformat()] for d in dates}
    total = sum(counts.values())
    first = next((d for d in dates if counts[d] > 0), None)
    today = dates[-1]

    best, best_range, run, run_start = 0, None, 0, None
    for d in dates:
        if counts[d] > 0:
            if run == 0:
                run_start = d
            run += 1
            if run > best:
                best, best_range = run, (run_start, d)
        else:
            run = 0

    # current streak: today counts if active; a quiet "today" doesn't break it yet
    d = today if counts.get(today, 0) > 0 else today - dt.timedelta(days=1)
    cur, end = 0, d
    while counts.get(d, 0) > 0:
        cur += 1
        d -= dt.timedelta(days=1)
    cur_range = (d + dt.timedelta(days=1), end) if cur else None
    return dict(total=total, first=first, cur=cur, cur_range=cur_range, best=best, best_range=best_range)


def fmt(d, with_year=True):
    if d is None:
        return ""
    return d.strftime("%b %-d, %Y") if with_year else d.strftime("%b %-d")


def fmt_range(r):
    if not r:
        return "No active streak"
    a, b = r
    if a == b:
        return fmt(a)
    return f"{fmt(a, a.year != b.year)} – {fmt(b)}"


# ----------------------------------------------------------------- svg: streak
def streak_svg(s):
    W, H = 900, 210
    col = W / 3
    cx = col * 1.5
    ring_r = 46
    circ = 2 * 3.14159 * ring_r
    first = f"Since {fmt(s['first'])}" if s["first"] else "Let's get started"

    def num(x, y, value, color, delay, size=44):
        return (f'<text x="{x}" y="{y}" text-anchor="middle" class="num" fill="{color}" font-size="{size}" '
                f'style="animation-delay:{delay}s">{value:,}</text>')

    def label(x, y, text, color, delay):
        return (f'<text x="{x}" y="{y}" text-anchor="middle" class="lbl" fill="{color}" '
                f'style="animation-delay:{delay}s">{text}</text>')

    def sub(x, y, text, delay):
        return (f'<text x="{x}" y="{y}" text-anchor="middle" class="sub" '
                f'style="animation-delay:{delay}s">{text}</text>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Contribution streak: {s['cur']} day current streak, {s['best']} day longest streak, {s['total']} total contributions">
<title>Contribution streak</title>
<defs>
  <linearGradient id="ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{CYAN}"/><stop offset="1" stop-color="{VIOLET}"/></linearGradient>
  <linearGradient id="flame" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{PINK}"/><stop offset="1" stop-color="{ORANGE}"/></linearGradient>
  <style>
    .num {{ font-family: {SANS}; font-weight: 800; opacity: 0; animation: up .7s ease-out forwards; }}
    .lbl {{ font-family: {SANS}; font-size: 15px; font-weight: 700; letter-spacing: .4px; opacity: 0; animation: up .7s ease-out forwards; }}
    .sub {{ font-family: {SANS}; font-size: 12.5px; fill: {MUTED}; opacity: 0; animation: up .7s ease-out forwards; }}
    .arc {{ stroke-dasharray: {circ:.1f}; stroke-dashoffset: {circ:.1f}; animation: draw 1.4s ease-out .3s forwards; }}
    .flame {{ transform-origin: {cx}px 44px; animation: flick 1.6s ease-in-out infinite; }}
    @keyframes up {{ from {{ opacity: 0; transform: translateY(8px); }} to {{ opacity: 1; transform: translateY(0); }} }}
    @keyframes draw {{ to {{ stroke-dashoffset: 0; }} }}
    @keyframes flick {{ 0%,100% {{ transform: scale(1); }} 50% {{ transform: scale(1.12) translateY(-1px); }} }}
  </style>
</defs>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="{BG}" stroke="{BORDER}"/>
<line x1="{col}" y1="36" x2="{col}" y2="{H - 36}" stroke="{BORDER}"/>
<line x1="{col * 2}" y1="36" x2="{col * 2}" y2="{H - 36}" stroke="{BORDER}"/>

{num(col / 2, 98, s['total'], CYAN, 0.1)}
{label(col / 2, 132, "Total Contributions", TEXT, 0.2)}
{sub(col / 2, 156, first, 0.3)}

<circle cx="{cx}" cy="{88}" r="{ring_r}" fill="none" stroke="{GRID}" stroke-width="7"/>
<circle class="arc" cx="{cx}" cy="{88}" r="{ring_r}" fill="none" stroke="url(#ring)" stroke-width="7" stroke-linecap="round" transform="rotate(-90 {cx} 88)"/>
<g class="flame"><rect x="{cx - 15}" y="30" width="30" height="26" fill="{BG}"/>
<path d="M{cx} 30 C{cx + 7} 38 {cx + 11} 42 {cx + 9} 50 C{cx + 7} 57 {cx - 7} 57 {cx - 9} 50 C{cx - 11} 43 {cx - 5} 40 {cx - 3} 33 C{cx - 1} 38 {cx + 2} 40 {cx} 30 Z" fill="url(#flame)"/></g>
{num(cx, 104, s['cur'], TEXT, 0.4, 38)}
{label(cx, 160, "Current Streak", VIOLET, 0.5)}
{sub(cx, 182, fmt_range(s['cur_range']), 0.6)}

{num(col * 2.5, 98, s['best'], PINK, 0.7)}
{label(col * 2.5, 132, "Longest Streak", TEXT, 0.8)}
{sub(col * 2.5, 156, fmt_range(s['best_range']), 0.9)}
</svg>
'''


# ----------------------------------------------------------------- svg: activity
def monotone_path(pts):
    """Fritsch-Carlson monotone cubic -> SVG path (no overshoot below zero)."""
    n = len(pts)
    if n < 2:
        return f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    d = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(n - 1)]
    m = [d[0]] + [0.0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2 for i in range(1, n - 1)] + [d[-1]]
    for i in range(n - 1):
        if d[i] == 0:
            m[i] = m[i + 1] = 0.0
        else:
            a, b = m[i] / d[i], m[i + 1] / d[i]
            s = a * a + b * b
            if s > 9:
                t = 3 / s ** 0.5
                m[i], m[i + 1] = t * a * d[i], t * b * d[i]
    out = f"M{xs[0]:.1f},{ys[0]:.1f}"
    for i in range(n - 1):
        h = xs[i + 1] - xs[i]
        out += (f" C{xs[i] + h / 3:.1f},{ys[i] + m[i] * h / 3:.1f} "
                f"{xs[i + 1] - h / 3:.1f},{ys[i + 1] - m[i + 1] * h / 3:.1f} {xs[i + 1]:.1f},{ys[i + 1]:.1f}")
    return out


def nice_max(v):
    for step in (4, 8, 12, 20, 40, 60, 100, 200, 400, 1000, 2000):
        if v <= step:
            return step
    return int(v * 1.2)


def activity_svg(weeks):
    W, H = 900, 300
    L, R, T, B = 56, 24, 78, 48
    pw, ph = W - L - R, H - T - B
    sums = [sum(c for _, c in w) for w in weeks]
    starts = [dt.date.fromisoformat(w[0][0]) for w in weeks]
    total = sum(sums)
    top = nice_max(max(sums) if sums else 0)
    n = len(sums)
    step = pw / max(n - 1, 1)
    pts = [(L + i * step, T + ph - (v / top) * ph) for i, v in enumerate(sums)]
    line = monotone_path(pts)
    area = f"{line} L{pts[-1][0]:.1f},{T + ph} L{pts[0][0]:.1f},{T + ph} Z"

    grid = []
    for k in range(5):
        y = T + ph - ph * k / 4
        grid.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W - R}" y2="{y:.1f}" stroke="{GRID}" '
                    f'stroke-dasharray="{"0" if k == 0 else "4 5"}"/>')
        grid.append(f'<text x="{L - 12}" y="{y + 4:.1f}" text-anchor="end" class="ax">{round(top * k / 4)}</text>')

    months, seen = [], set()
    for i, d in enumerate(starts):
        key = (d.year, d.month)
        if i > 0 and key not in seen and d.day <= 7:
            months.append(f'<text x="{L + i * step:.1f}" y="{H - 20}" text-anchor="middle" class="ax">{d.strftime("%b")}</text>')
        seen.add(key)

    best_i = max(range(n), key=lambda i: sums[i]) if n else 0
    bx, by = pts[best_i]
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" fill="{BG}" stroke="{CYAN}" stroke-width="1.6" '
                   f'class="dot" style="animation-delay:{1.2 + i * 0.012:.2f}s"/>'
                   for i, (x, y) in enumerate(pts) if sums[i] > 0)
    peak = ""
    if sums and sums[best_i] > 0:
        label = f"Peak · {sums[best_i]} in a week"
        lw = len(label) * 6.6 + 20
        lx = min(max(bx - lw / 2, L), W - R - lw)
        ly = max(by - 40, T - 34)
        peak = (f'<g class="dot" style="animation-delay:2.2s"><circle cx="{bx:.1f}" cy="{by:.1f}" r="5" fill="{PINK}"/>'
                f'<rect x="{lx:.1f}" y="{ly:.1f}" width="{lw:.1f}" height="24" rx="12" fill="#161B22" stroke="{BORDER}"/>'
                f'<text x="{lx + lw / 2:.1f}" y="{ly + 16:.1f}" text-anchor="middle" class="tip">{label}</text></g>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Weekly contributions over the last 12 months: {total} total">
<title>Contribution activity, last 12 months</title>
<defs>
  <linearGradient id="stroke" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{CYAN}"/><stop offset=".6" stop-color="{VIOLET}"/><stop offset="1" stop-color="{PINK}"/></linearGradient>
  <linearGradient id="fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{VIOLET}" stop-opacity=".35"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/></linearGradient>
  <clipPath id="reveal"><rect x="0" y="0" width="0" height="{H}"><animate attributeName="width" from="0" to="{W}" dur="2s" begin="0.2s" fill="freeze" calcMode="spline" keyTimes="0;1" keySplines=".4 0 .2 1"/></rect></clipPath>
  <style>
    .title {{ font-family: {SANS}; font-size: 20px; font-weight: 800; fill: {TEXT}; }}
    .meta {{ font-family: {SANS}; font-size: 13px; fill: {MUTED}; }}
    .ax {{ font-family: {SANS}; font-size: 11.5px; fill: {MUTED}; }}
    .tip {{ font-family: {SANS}; font-size: 12px; font-weight: 700; fill: {TEXT}; }}
    .dot {{ opacity: 0; animation: show .4s ease-out forwards; }}
    @keyframes show {{ to {{ opacity: 1; }} }}
  </style>
</defs>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="{BG}" stroke="{BORDER}"/>
<text x="28" y="42" class="title">Contribution Activity</text>
<text x="{W - 28}" y="42" text-anchor="end" class="meta">Last 12 months · {total:,} contributions · weekly</text>
{''.join(grid)}
{''.join(months)}
<g clip-path="url(#reveal)">
  <path d="{area}" fill="url(#fill)"/>
  <path d="{line}" fill="none" stroke="url(#stroke)" stroke-width="2.8" stroke-linejoin="round" stroke-linecap="round"/>
</g>
{dots}
{peak}
</svg>
'''


def main():
    os.makedirs(OUT, exist_ok=True)
    try:
        days, weeks = mock_days() if os.environ.get("MOCK") else fetch_days()
    except Exception as exc:  # keep the last good cards instead of publishing an error
        print(f"::warning::Could not fetch contributions: {exc}")
        return 0
    s = streaks(days)
    with open(os.path.join(OUT, "streak.svg"), "w", encoding="utf-8") as f:
        f.write(streak_svg(s))
    with open(os.path.join(OUT, "activity.svg"), "w", encoding="utf-8") as f:
        f.write(activity_svg(weeks))
    print(f"total={s['total']} current={s['cur']} longest={s['best']} weeks={len(weeks)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
