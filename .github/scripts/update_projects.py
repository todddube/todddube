#!/usr/bin/env python3
"""Build projects.json and refresh the README project sections from GitHub.

Reads curation from key-projects.json, pulls live data for every public repo
(recent commits, weekly activity, latest release, whether it's built with
Claude Code), plus account metrics (stars, followers, forks and, when TRAFFIC_TOKEN
is set, repo traffic), then writes:
  - projects.json            consumed by index.html (www.thedubes.com)
  - weekly.json, metrics.json  growing history behind the HI-SCORE and the metrics strip
  - assets/profile/*.svg     retro cards that give the profile README the site's look
  - README.md                sections between <!-- NAME:START/END --> markers

Run locally with:  GITHUB_TOKEN=$(gh auth token) python3 .github/scripts/update_projects.py

The Actions GITHUB_TOKEN can't read traffic (views). To include repo views, add a
TRAFFIC_TOKEN secret: a fine-grained token with read-only "Administration" access to
your public repos. Without it the views figures are simply left out.
"""
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

sys.path.insert(0, str(Path(__file__).resolve().parent))
import profile_cards  # noqa: E402

# A commit counts as Claude-assisted when Claude Code left its co-author or "generated with" trailer
CLAUDE_RE = re.compile(r"co-authored-by:\s*claude|generated with \[?claude", re.I)

ROOT = Path(__file__).resolve().parents[2]
API = "https://api.github.com"
NOW = datetime.now(timezone.utc)

session = requests.Session()
session.headers["Accept"] = "application/vnd.github+json"
if os.environ.get("GITHUB_TOKEN"):
    session.headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
# Retry transient GitHub errors so one blip doesn't fail the whole daily run
session.mount("https://", HTTPAdapter(max_retries=Retry(
    total=4, backoff_factor=2, status_forcelist=(500, 502, 503, 504), allowed_methods=("GET",),
)))


def get(path, **params):
    """GET an API path; returns parsed JSON, or None on 404/409 (empty repo)."""
    r = session.get(f"{API}{path}", params=params, timeout=20)
    if r.status_code in (404, 409):
        return None
    r.raise_for_status()
    return r.json()


def all_repos(owner):
    """Every public repo for the owner, following pagination."""
    repos, page = [], 1
    while True:
        batch = get(f"/users/{owner}/repos", type="owner", per_page=100, page=page) or []
        repos += batch
        if len(batch) < 100:
            return repos
        page += 1


def star_times(repo, token=None):
    """When each current star on a repo was given (the star+json media type adds starred_at).

    The Actions GITHUB_TOKEN is refused (403) on other repos' stargazer lists, so this uses
    TRAFFIC_TOKEN when there is one and returns None when GitHub says no; star gains then
    come from the daily snapshots instead, and the run carries on.
    """
    headers = {"Accept": "application/vnd.github.star+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    times, page = [], 1
    while page <= 10:
        r = session.get(f"{API}/repos/{repo}/stargazers", params={"per_page": 100, "page": page},
                        headers=headers, timeout=20)
        if r.status_code in (404, 409):
            break
        if r.status_code in (401, 403):
            return None
        r.raise_for_status()
        batch = r.json()
        times += [parse_date(s["starred_at"]) for s in batch if s.get("starred_at")]
        if len(batch) < 100:
            break
        page += 1
    return times


def repo_views(repos, token):
    """Daily views summed across repos, as {date: {"count", "uniques"}} for the last 14 days.

    Needs a token with Administration read access; returns None when there isn't one or
    GitHub refuses it, so a missing secret never fails the daily run.
    """
    if not token:
        return None
    headers = {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}"}
    by_day = {}
    for full in repos:
        r = session.get(f"{API}/repos/{full}/traffic/views", headers=headers, timeout=20)
        if r.status_code in (401, 403):
            print(f"::warning::TRAFFIC_TOKEN can't read traffic for {full} ({r.status_code}); repo views skipped")
            return None
        if r.status_code != 200:
            continue
        for v in r.json().get("views", []):
            day = by_day.setdefault(v["timestamp"][:10], {"count": 0, "uniques": 0})
            day["count"] += v["count"]
            day["uniques"] += v["uniques"]
    return by_day


def parse_date(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def is_bot(commit):
    login = (commit.get("author") or {}).get("login") or ""
    return login.endswith("[bot]")


def recent_commits(repo, branch, since):
    commits, page = [], 1
    while page <= 5:
        batch = get(f"/repos/{repo}/commits", sha=branch, since=since.isoformat(), per_page=100, page=page)
        if not batch:
            break
        commits += batch
        if len(batch) < 100:
            break
        page += 1
    return commits


def status_for(days):
    if days <= 30:
        return "active"
    if days <= 120:
        return "recent"
    return "quiet"


def build_project(r, cfg, curation):
    full = r["full_name"]
    branch = r["default_branch"]
    weeks = cfg.get("activity_weeks", 12)
    since = NOW - timedelta(weeks=weeks)

    commits = recent_commits(full, branch, since)
    human = [c for c in commits if not is_bot(c)]
    latest = commits[0] if commits else ((get(f"/repos/{full}/commits", sha=branch, per_page=1) or [None])[0])

    # Weekly commit counts, oldest week first
    activity = [0] * weeks
    for c in human:
        age = (NOW - parse_date(c["commit"]["author"]["date"])).days
        idx = weeks - 1 - age // 7
        if 0 <= idx < weeks:
            activity[idx] += 1

    release = get(f"/repos/{full}/releases/latest")
    has_claude = get(f"/repos/{full}/contents/CLAUDE.md", ref=branch) is not None

    last_date = parse_date(latest["commit"]["committer"]["date"]) if latest else parse_date(r["pushed_at"])
    days_since = (NOW - last_date).days

    image = curation.get("image")
    if image:
        image = f"https://raw.githubusercontent.com/{full}/{branch}/{requests.utils.quote(image)}"

    project = {
        "name": r["name"],
        "title": curation.get("title") or r["name"],
        "tagline": curation.get("tagline") or r.get("description") or "",
        "description": r.get("description") or "",
        "platform": curation.get("platform"),
        "why": curation.get("why"),
        "image": image,
        # `path` in key-projects.json deep-links to a folder (e.g. one demo inside a multi-project repo)
        "url": r["html_url"] + (f"/tree/{branch}/{curation['path']}" if curation.get("path") else ""),
        "homepage": r.get("homepage") or None,
        "language": r.get("language"),
        "topics": r.get("topics", []),
        "stars": r["stargazers_count"],
        "forks": r["forks_count"],
        "open_issues": r["open_issues_count"],
        "created_at": r["created_at"],
        "last_commit": {
            "date": last_date.isoformat(),
            "message": latest["commit"]["message"].split("\n")[0] if latest else None,
            "sha": latest["sha"][:7] if latest else None,
            "url": latest["html_url"] if latest else None,
        },
        "days_since_commit": days_since,
        "status": status_for(days_since),
        "commits_30d": sum(1 for c in human if (NOW - parse_date(c["commit"]["author"]["date"])).days < 30),
        "activity": activity,
        "release": {
            "tag": release["tag_name"],
            "name": release.get("name") or release["tag_name"],
            "date": release["published_at"],
            "url": release["html_url"],
        } if release else None,
        "built_with_claude": has_claude,
    }
    records = [
        {
            "when": parse_date(c["commit"]["author"]["date"]),
            "repo": r["name"],
            "title": project["title"],
            "language": r.get("language"),
            "claude": bool(CLAUDE_RE.search(c["commit"]["message"])),
        }
        for c in human
        if len(c.get("parents", [])) < 2  # skip merge commits
    ]
    feed = [
        {
            "repo": r["name"],
            "title": project["title"],
            "message": c["commit"]["message"].split("\n")[0],
            "sha": c["sha"][:7],
            "url": c["html_url"],
            "date": c["commit"]["author"]["date"],
        }
        for c in human
        if len(c.get("parents", [])) < 2  # skip merge commits
    ]
    return project, feed, records


# ---------- Co-op: other people's projects I contribute to ----------

def build_coop(entry, owner, cfg):
    """One project owned by someone else, counting only `owner`'s work in it. None if it's gone.

    `branch` also counts commits on a not-yet-released branch; `image_ref` pins the screenshot to
    a branch or commit, so it keeps loading after that branch is deleted.
    """
    full = entry["repo"]
    r = get(f"/repos/{full}")
    if r is None:
        return None
    default = r["default_branch"]
    weeks = cfg.get("activity_weeks", 12)
    since = (NOW - timedelta(weeks=weeks)).isoformat()
    mine = {}
    for branch in dict.fromkeys([default, entry.get("branch") or default]):
        for page in range(1, 6):
            batch = get(f"/repos/{full}/commits", sha=branch, author=owner, since=since, per_page=100, page=page) or []
            mine.update((c["sha"], c) for c in batch)
            if len(batch) < 100:
                break
    commits = [c for c in mine.values() if len(c.get("parents", [])) < 2]  # skip merge commits

    activity = [0] * weeks
    for c in commits:
        idx = weeks - 1 - (NOW - parse_date(c["commit"]["author"]["date"])).days // 7
        if 0 <= idx < weeks:
            activity[idx] += 1

    prs = get("/search/issues", q=f"repo:{full} is:pr is:merged author:{owner}", per_page=1) or {}
    release = get(f"/repos/{full}/releases/latest")
    latest = max(commits, key=lambda c: c["commit"]["author"]["date"], default=None)
    image = entry.get("image")
    if image:
        image = f"https://raw.githubusercontent.com/{full}/{entry.get('image_ref') or default}/{requests.utils.quote(image)}"
    return {
        "name": r["name"],
        "maintainer": r["owner"]["login"],
        "title": entry.get("title") or r["name"],
        "tagline": entry.get("tagline") or r.get("description") or "",
        "why": entry.get("why"),
        "my_part": entry.get("my_part"),
        "platform": entry.get("platform"),
        "language": r.get("language"),
        "url": r["html_url"],
        "image": image,
        "links": entry.get("links", []),
        "stars": r["stargazers_count"],
        "merged_prs": prs.get("total_count", 0),
        "prs_url": f"{r['html_url']}/pulls?q=is%3Apr+is%3Amerged+author%3A{owner}",
        "activity": activity,
        "commits_30d": sum(1 for c in commits if (NOW - parse_date(c["commit"]["author"]["date"])).days < 30),
        "last_commit": {
            "date": latest["commit"]["author"]["date"] if latest else None,
            "message": latest["commit"]["message"].split("\n")[0] if latest else None,
            "sha": latest["sha"][:7] if latest else None,
            "url": latest["html_url"] if latest else None,
        },
        "release": {"tag": release["tag_name"], "url": release["html_url"]} if release else None,
    }


# ---------- Weekly high score ----------

def week_label(start):
    return f"WK {start.isocalendar().week:02d}"


def weekly_stats(records, now, tz, history, window_weeks=12):
    """Arcade-style weekly numbers from per-commit records (one point per commit).

    Weeks run Monday to Sunday in `tz`. Returns (week, history): `week` is what the
    site renders; `history` maps week-start dates to that week's result and keeps
    growing, so the HI-SCORE survives beyond the commit window the API gives us.
    """
    today = now.astimezone(tz).date()
    this_start = today - timedelta(days=today.weekday())

    by_day = {}
    for rec in records:
        by_day.setdefault(rec["when"].astimezone(tz).date(), []).append(rec)

    def summarize(start):
        days = [by_day.get(start + timedelta(days=i), []) for i in range(7)]
        recs = [x for day in days for x in day]
        top = Counter(x["title"] for x in recs).most_common(1)
        return {
            "commits": len(recs),
            "projects": len({x["repo"] for x in recs}),
            "active_days": sum(1 for day in days if day),
            "claude_commits": sum(1 for x in recs if x["claude"]),
            "top_project": {"title": top[0][0], "commits": top[0][1]} if top else None,
            "days": [len(day) for day in days],
            "languages": sorted({x["language"] for x in recs if x["language"]}),
        }

    # Only weeks fully inside the fetched commit window are safe to (over)write
    since_day = (now - timedelta(weeks=window_weeks)).astimezone(tz).date()
    history = dict(history)
    start = this_start
    while start > since_day:
        s = summarize(start)
        history[start.isoformat()] = {k: s[k] for k in ("commits", "projects", "active_days", "claude_commits", "top_project")}
        start -= timedelta(days=7)

    def pct(entry):
        return round(100 * entry["claude_commits"] / entry["commits"]) if entry["commits"] else None

    cur = summarize(this_start)
    last_start = this_start - timedelta(days=7)
    last = history.get(last_start.isoformat()) or {k: v for k, v in summarize(last_start).items() if k != "days"}

    # Best week ever; ties go to the first week to set the score, like an arcade table
    best = None
    for key in sorted(history):
        if history[key]["commits"] > 0 and (best is None or history[key]["commits"] > history[best]["commits"]):
            best = key

    streak, d = 0, today if by_day.get(today) else today - timedelta(days=1)
    while by_day.get(d):
        streak, d = streak + 1, d - timedelta(days=1)

    trend = []
    for i in range(window_weeks - 1, -1, -1):
        wk = this_start - timedelta(days=7 * i)
        trend.append({"start": wk.isoformat(), "score": history.get(wk.isoformat(), {}).get("commits", 0)})

    week = {
        "timezone": getattr(tz, "key", str(tz)),
        "label": week_label(this_start),
        "start": this_start.isoformat(),
        "end": (this_start + timedelta(days=6)).isoformat(),
        "today_index": today.weekday(),
        "score": cur["commits"],
        "projects": cur["projects"],
        "active_days": cur["active_days"],
        "claude_commits": cur["claude_commits"],
        "claude_pct": pct(cur),
        "streak": streak,
        "top_project": cur["top_project"],
        "days": cur["days"],
        "languages": cur["languages"],
        "last_week": {
            "label": week_label(last_start),
            "start": last_start.isoformat(),
            "score": last["commits"],
            "projects": last["projects"],
            "active_days": last["active_days"],
            "claude_pct": pct(last),
            "top_project": last["top_project"],
        },
        "hi_score": {
            "score": history[best]["commits"],
            "start": best,
            "label": week_label(datetime.fromisoformat(best).date()),
        } if best else None,
        "trend": trend,
    }
    return week, dict(sorted(history.items()))


# ---------- Account metrics: stars, followers, forks, views ----------

def build_metrics(now, tz, totals, stars_at, views, history, weeks=12):
    """Headline numbers plus how they moved. Returns (metrics, history).

    `totals` has stars, followers and forks right now. `stars_at` holds when each current
    star was given, so star gains are exact from day one; it is None when GitHub refused
    the stargazer lists, and then stars work like followers: changes come from the daily
    snapshots kept in `history` (metrics.json) and stay null until one is old enough.
    `views` is repo_views() output or None.
    """
    today = now.astimezone(tz).date()
    days = dict(history.get("days", {}))
    days[today.isoformat()] = {k: totals[k] for k in ("stars", "followers", "forks")}
    daily_views = dict(history.get("views", {}))
    if views:
        daily_views.update(views)

    def change(key, n):
        cutoff = (today - timedelta(days=n)).isoformat()
        past = [d for d in days if d <= cutoff]
        return totals[key] - days[max(past)][key] if past else None

    def new_stars(n):
        if stars_at is None:
            return change("stars", n)
        return sum(1 for t in stars_at if now - t < timedelta(days=n))

    trend = None
    if stars_at is not None:
        trend = [0] * weeks
        for t in stars_at:
            idx = weeks - 1 - (now - t).days // 7
            if 0 <= idx < weeks:
                trend[idx] += 1

    window = [(today - timedelta(days=i)).isoformat() for i in range(14)]
    seen = [daily_views[d] for d in window if d in daily_views]
    metrics = {
        "stars": totals["stars"],
        "followers": totals["followers"],
        "forks": totals["forks"],
        "stars_7d": new_stars(7),
        "stars_30d": new_stars(30),
        "stars_trend": trend,
        "followers_7d": change("followers", 7),
        "followers_30d": change("followers", 30),
        "views_14d": sum(v["count"] for v in seen) if views is not None else None,
        "most_starred": totals.get("most_starred"),
    }
    return metrics, {"days": dict(sorted(days.items())), "views": dict(sorted(daily_views.items()))}


def render_metrics(m):
    def signed(n, what):
        return f" ({'+' if n >= 0 else ''}{n} {what})" if n else ""
    parts = [
        f"★ **{m['stars']}** star{'' if m['stars'] == 1 else 's'}{signed(m['stars_30d'] or 0, 'this month')}",
        f"**{m['followers']}** follower{'' if m['followers'] == 1 else 's'}{signed(m['followers_30d'] or 0, 'this month')}",
        f"**{m['forks']}** fork{'' if m['forks'] == 1 else 's'}",
    ]
    if m.get("views_14d") is not None:
        parts.append(f"**{m['views_14d']}** repo views in 14 days")
    return "<sub>" + " · ".join(parts) + "</sub>"


# ---------- README rendering ----------

def rel_days(days):
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    if days < 30:
        return f"{days} days ago"
    if days < 365:
        return f"{days // 30} mo ago"
    return f"{days // 365} yr ago"


def spark(activity):
    bars = "▁▂▃▄▅▆▇█"
    peak = max(activity) or 1
    return "".join(bars[0 if v == 0 else max(1, round(v / peak * 7))] for v in activity)


def md_escape(s):
    return (s or "").replace("|", "\\|")


def pick_top(projects, count, pinned=()):
    """The highlight tiles: `pinned` repos first, always, in the order listed (even in a quiet month),
    then the busiest projects by commits in the last 30 days, ties to the most recent commit, up to
    `count` tiles in all. Unpinned projects with no commits in that window never qualify."""
    by_name = {p["name"]: p for p in projects}
    top = [by_name[n] for n in dict.fromkeys(pinned) if n in by_name][:count]
    taken = {p["name"] for p in top}
    busy = [p for p in projects if p["commits_30d"] > 0 and p["name"] not in taken]
    busy.sort(key=lambda p: (p["commits_30d"], p["last_commit"]["date"]), reverse=True)
    return top + busy[: max(0, count - len(top))]


def pinned_board(top):
    """The leader board when repos are pinned: exactly one row per pinned project (its newest commit,
    even in a quiet month), newest first. Projects with no commit on record are skipped."""
    rows = [
        {"repo": p["name"], "title": p["title"], "message": p["last_commit"]["message"] or "",
         "sha": p["last_commit"]["sha"], "url": p["last_commit"]["url"] or p["url"], "date": p["last_commit"]["date"]}
        for p in top if p.get("pinned") and p["last_commit"]["sha"]
    ]
    return sorted(rows, key=lambda c: c["date"], reverse=True)


def leader_board(feed, limit):
    """The leader board: each project's newest commit, one row per project, newest first."""
    seen, board = set(), []
    for c in sorted(feed, key=lambda c: c["date"], reverse=True):
        if c["repo"] not in seen:
            seen.add(c["repo"])
            board.append(c)
    return board[:limit]


def render_top(projects):
    if not projects:
        return "_Nothing committed in the last 30 days._"
    rows = ["| Project | Commits (30 days) | Last 12 weeks |", "|---|---|---|"]
    for p in projects:
        rows.append(
            f"| **[{md_escape(p['title'])}]({p['url']})**<br><sub>{md_escape(p['tagline'])}"
            + (f" My commits only." if p.get("maintainer") else "")
            + f"</sub> "
            f"| {p['commits_30d']} | `{spark(p['activity'])}` |"
        )
    return "\n".join(rows)


def render_featured(projects):
    rows = ["| Project | What it is | Latest | Last 12 weeks |", "|---|---|---|---|"]
    for p in projects:
        tags = [t for t in (p["platform"], p["language"]) if t]
        badges = " · ".join(tags)
        if p["built_with_claude"]:
            badges += " · built with Claude Code"
        latest = f"[{p['release']['tag']}]({p['release']['url']})<br>" if p["release"] else ""
        latest += f"<sub>committed {rel_days(p['days_since_commit'])}</sub>"
        rows.append(
            f"| **[{md_escape(p['title'])}]({p['url']})**<br><sub>{badges}</sub> "
            f"| {md_escape(p['tagline'])} "
            f"| {latest} "
            f"| `{spark(p['activity'])}`"
            + (f"<br><sub>{p['commits_30d']} commits this month</sub>" if p["commits_30d"] else "")
            + " |"
        )
    return "\n".join(rows)


RANKS = ["1ST", "2ND", "3RD"]


def render_activity(feed):
    lines = []
    for i, c in enumerate(feed):
        days = (NOW - parse_date(c["date"])).days
        rank = RANKS[i] if i < len(RANKS) else f"{i + 1}TH"
        lines.append(f"- `{rank}` **{c['title']}** · [`{c['sha']}`]({c['url']}) {md_escape(c['message'])} <sub>{rel_days(days)}</sub>")
    return "\n".join(lines) or "_No commits in the last few weeks._"


def render_more(projects):
    rows = ["| Project | Description | Language | Last commit |", "|---|---|---|---|"]
    for p in projects:
        rows.append(
            f"| [{p['name']}]({p['url']}) | {md_escape(p['description']) or '—'} "
            f"| {p['language'] or '—'} | {rel_days(p['days_since_commit'])} |"
        )
    return "\n".join(rows)


def render_coop(projects):
    rows = ["| Project | My part | Merged PRs |", "|---|---|---|"]
    for p in projects:
        links = "".join(f" · [{l['label']}]({l['url']})" for l in p["links"])
        rows.append(
            f"| **[{md_escape(p['title'])}]({p['url']})**<br><sub>by {p['maintainer']}{links}</sub> "
            f"| {md_escape(p['my_part'] or p['tagline'])} "
            f"| [{p['merged_prs']}]({p['prs_url']}) |"
        )
    return "\n".join(rows)


def replace_section(content, name, body):
    pattern = re.compile(rf"(<!-- {name}:START -->).*?(<!-- {name}:END -->)", re.DOTALL)
    if not pattern.search(content):
        print(f"warning: {name} markers not found in README.md", file=sys.stderr)
        return content
    return pattern.sub(lambda m: f"{m.group(1)}\n{body}\n{m.group(2)}", content)


def main():
    cfg = json.loads((ROOT / "key-projects.json").read_text())
    owner = cfg["owner"]
    curation = {f["repo"]: f for f in cfg.get("featured", [])}
    exclude = set(cfg.get("exclude", []))
    include_forks = set(cfg.get("include_forks", []))

    everything = all_repos(owner)
    repos = [
        r for r in everything
        if not r["private"] and not r["archived"] and r["name"] not in exclude
        and (not r["fork"] or r["name"] in include_forks)
    ]

    projects, feed, records = [], [], []
    for r in repos:
        print(f"  {r['name']}")
        p, f, rec = build_project(r, cfg, curation.get(r["name"], {}))
        projects.append(p)
        feed += f
        records += rec

    # Weekly high score; weekly.json is the long-term memory behind the HI-SCORE
    weekly_path = ROOT / "weekly.json"
    history = json.loads(weekly_path.read_text()).get("weeks", {}) if weekly_path.exists() else {}
    week, history = weekly_stats(
        records, NOW, ZoneInfo(cfg.get("timezone", "America/New_York")), history, cfg.get("activity_weeks", 12),
    )
    weekly_path.write_text(json.dumps({
        "_comment": "Written by .github/scripts/update_projects.py. One entry per week (Monday start); never edit by hand.",
        "weeks": history,
    }, indent=2, ensure_ascii=False) + "\n")

    # Stars, followers and forks across every public repo you own (excluded ones still count)
    mine = [r for r in everything if not r["private"] and not r["fork"]]
    user = get(f"/users/{owner}") or {}
    traffic_token = os.environ.get("TRAFFIC_TOKEN")
    stars_at = []
    for r in (r for r in mine if r["stargazers_count"]):
        got = star_times(r["full_name"], traffic_token)
        if got is None:
            print("::notice::GitHub refused the stargazer lists; star gains come from daily snapshots "
                  "(add a TRAFFIC_TOKEN secret for exact gains and repo views)")
            stars_at = None
            break
        stars_at += got
    titles = {f["repo"]: f.get("title") for f in cfg.get("featured", [])}
    # Ties go to a featured repo, then the most recently pushed
    top_starred = max(mine, key=lambda r: (r["stargazers_count"], r["name"] in titles, r["pushed_at"]), default=None)
    totals = {
        "stars": sum(r["stargazers_count"] for r in mine),
        "forks": sum(r["forks_count"] for r in mine),
        "followers": user.get("followers", 0),
        "most_starred": {
            "title": titles.get(top_starred["name"]) or top_starred["name"],
            "stars": top_starred["stargazers_count"],
            "url": top_starred["html_url"],
        } if top_starred and top_starred["stargazers_count"] else None,
    }
    metrics_path = ROOT / "metrics.json"
    metrics_history = json.loads(metrics_path.read_text()) if metrics_path.exists() else {}
    metrics, metrics_history = build_metrics(
        NOW, ZoneInfo(cfg.get("timezone", "America/New_York")), totals, stars_at,
        repo_views([r["full_name"] for r in mine], traffic_token), metrics_history,
        cfg.get("activity_weeks", 12),
    )
    metrics["goatcounter"] = cfg.get("goatcounter") or None
    metrics_path.write_text(json.dumps({
        "_comment": "Written by .github/scripts/update_projects.py. Daily stars/followers/forks snapshots and daily repo views; never edit by hand.",
        **metrics_history,
    }, indent=2, ensure_ascii=False) + "\n")

    coop = []
    for entry in cfg.get("coop", []):
        p = build_coop(entry, owner, cfg)
        if p:
            coop.append(p)
        else:
            print(f"::warning::Co-op repo '{entry['repo']}' in key-projects.json was not found")

    by_name = {p["name"]: p for p in projects}
    featured = [by_name[f["repo"]] for f in cfg.get("featured", []) if f["repo"] in by_name]
    for f in cfg.get("featured", []):
        if f["repo"] not in by_name:
            # Renamed, made private, archived or a fork: surfaces as an annotation on the Actions run
            print(f"::warning::Featured repo '{f['repo']}' in key-projects.json was not found among public repos")
    # The most active projects (commits in the last 30 days) become highlight tiles at the top
    pinned = cfg.get("pinned", [])
    site_pinned = cfg.get("site_pinned", [])  # pinned on the website only; the profile README skips them
    # A co-op project can be pinned by its repo name; unpinned ones never compete for a tile
    pinned_coop = [p for p in coop if p["name"] in pinned + site_pinned and p["name"] not in by_name]
    for n in pinned + site_pinned:
        if n not in by_name and n not in {p["name"] for p in pinned_coop}:
            print(f"::warning::Pinned repo '{n}' in key-projects.json was not found among public repos")
    top = pick_top(projects + pinned_coop, cfg.get("top_count", 4), pinned + site_pinned)
    for p in top:
        p["pinned"] = p["name"] in pinned or p["name"] in site_pinned
        p["site_only"] = p["name"] in site_pinned
    top_names = {p["name"] for p in top}
    featured = [p for p in featured if p["name"] not in top_names]
    others = sorted(
        (p for p in projects if p["name"] not in curation and p["name"] not in top_names),
        key=lambda p: p["last_commit"]["date"], reverse=True,
    )
    feed = pinned_board(top) if pinned or site_pinned else leader_board(feed, cfg.get("activity_items", 8))

    data = {
        "generated_at": NOW.isoformat(timespec="seconds"),
        "owner": owner,
        "totals": {
            "projects": len(projects),
            "active": sum(1 for p in projects if p["status"] == "active"),
            "commits_30d": sum(p["commits_30d"] for p in projects),
            "built_with_claude": sum(1 for p in projects if p["built_with_claude"]),
        },
        "metrics": metrics,
        "week": week,
        "activity": feed,
        "top": top,
        "coop": coop,
        "featured": featured,
        "others": others,
    }
    (ROOT / "projects.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(f"projects.json: {len(top)} top, {len(featured)} featured, {len(others)} others, {len(feed)} activity items")

    # Retro SVG cards so the profile README matches the site (GitHub strips CSS and fonts)
    version = json.loads((ROOT / "versions.json").read_text()).get("current")
    site_only = {p["name"] for p in top if p.get("site_only")}
    readme_top = [p for p in top if p["name"] not in site_only]
    readme_feed = [c for c in feed if c["repo"] not in site_only]
    profile_cards.write_cards({**data, "top": readme_top, "activity": readme_feed}, ROOT / "assets" / "profile", version)
    gh = f"https://github.com/{owner}"

    readme = ROOT / "README.md"
    content = readme.read_text()
    content = replace_section(content, "TOPBAR", profile_cards.picture(
        owner, "top", f"{owner} / projects · data updated {NOW:%b %-d, %Y} · site v{version}", "https://www.thedubes.com"))
    content = replace_section(content, "METRICS", profile_cards.picture(
        owner, "stats", profile_cards.stats_alt(metrics), f"{gh}?tab=followers"))
    content = replace_section(content, "TICKER", profile_cards.picture(
        owner, "ticker", "Latest commits: " + "; ".join(f"{c['title']}: {c['message']}" for c in readme_feed[:3]), "https://www.thedubes.com"))
    content = replace_section(content, "SCORE", profile_cards.picture(owner, "score", profile_cards.score_alt(week)))
    content = replace_section(content, "TOP", render_top(readme_top))
    content = replace_section(content, "COOP", render_coop(coop))
    content = replace_section(content, "FEATURED", render_featured(featured))
    content = replace_section(content, "ACTIVITY", render_activity(readme_feed))
    content = replace_section(content, "MORE", render_more(others))
    content = replace_section(content, "UPDATED", f"<sub>Updated {NOW:%b %-d, %Y} from the GitHub API · {data['totals']['active']} projects active in the last 30 days · {week['label']}: {week['score']} commit{'s' if week['score'] != 1 else ''}</sub>")
    readme.write_text(content)


if __name__ == "__main__":
    main()
