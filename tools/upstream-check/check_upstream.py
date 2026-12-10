#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""What changed upstream since the last check: the research check for Omarchy on the J716c.

  python3 -I -B tools/upstream-check/check_upstream.py            report changes since the baseline
  python3 -I -B tools/upstream-check/check_upstream.py --since 2026-12-01
  python3 -I -B tools/upstream-check/check_upstream.py --issues   also issues and pull requests (slower)
  python3 -I -B tools/upstream-check/check_upstream.py --save     also keep the report and move the baseline

It reads the repositories in research/m5-upstream-check/watch.json through GitHub's API (`gh api`,
read-only), and lists for each one the new releases and the commits on its default branch since the
baseline in research/m5-upstream-check/baseline.json, marking those whose message matches a watched
keyword (sleep, HDMI, T6050 and so on). With --save it writes the report to
research/m5-upstream-check/reports/<date>.md and records each branch head as the new baseline.

It prints no author names or e-mail addresses: commit subjects, short hashes, dates and links only.
The reasoning and the first check are in research/omarchy-m5-upstream-check-2026-12-10.md.
"""
import argparse
import datetime
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.parse

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
WATCH = REPO / "research/m5-upstream-check/watch.json"
BASELINE = REPO / "research/m5-upstream-check/baseline.json"
REPORTS = REPO / "research/m5-upstream-check/reports"
NAME = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
COMMIT_PAGES = 3
SEARCH_PAUSE = 2.2  # GitHub's search API allows 30 requests a minute


def gh(path):
    """One read-only GitHub API call through the gh CLI: parsed JSON, or None if it failed."""
    try:
        done = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github+json", path],
                              capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    try:
        return json.loads(done.stdout)
    except ValueError:
        return None


def matcher(keywords):
    return re.compile("|".join(f"(?:{k})" for k in keywords), re.I) if keywords else None


def subject(message):
    return (message or "").strip().splitlines()[0][:140] if (message or "").strip() else "(no message)"


def check_repo(api, name, since, keywords, issues=False, pause=time.sleep):
    """The changes in one repository since SINCE (an ISO time), as a dict."""
    if not NAME.fullmatch(name):
        return {"repo": name, "error": "not an owner/name"}
    info = api(f"repos/{name}")
    if not isinstance(info, dict) or "default_branch" not in info:
        return {"repo": name, "error": "not reachable (renamed, private or removed?)"}
    branch = info["default_branch"]
    result = {"repo": name, "url": info.get("html_url", f"https://github.com/{name}"), "branch": branch,
              "pushed_at": info.get("pushed_at"), "archived": bool(info.get("archived")), "commits": [],
              "releases": [], "issues": [], "head": None, "truncated": False}
    quoted = urllib.parse.quote(branch, safe="")
    for page in range(1, COMMIT_PAGES + 1):
        commits = api(f"repos/{name}/commits?sha={quoted}&since={since}&per_page=100&page={page}")
        if not isinstance(commits, list):
            break
        for commit in commits:
            sha = commit.get("sha") or ""
            data = commit.get("commit") or {}
            date = ((data.get("committer") or {}).get("date") or (data.get("author") or {}).get("date") or "")[:10]
            text = subject(data.get("message"))
            result["commits"].append({"sha": sha[:12], "date": date, "subject": text,
                                      "match": bool(keywords and keywords.search(data.get("message") or "")),
                                      "url": f"https://github.com/{name}/commit/{sha}"})
        if len(commits) < 100:
            break
        if page == COMMIT_PAGES:
            result["truncated"] = True
    head = api(f"repos/{name}/commits/{quoted}")
    if isinstance(head, dict):
        result["head"] = (head.get("sha") or "")[:40] or None
    releases = api(f"repos/{name}/releases?per_page=10")
    for release in releases if isinstance(releases, list) else []:
        published = release.get("published_at") or release.get("created_at") or ""
        if published >= since:
            result["releases"].append({"tag": release.get("tag_name"), "name": (release.get("name") or "")[:100],
                                       "date": published[:10], "prerelease": bool(release.get("prerelease")),
                                       "url": release.get("html_url")})
    if issues:
        pause(SEARCH_PAUSE)
        query = urllib.parse.quote(f"repo:{name} updated:>={since[:10]}")
        found = api(f"search/issues?q={query}&sort=updated&order=desc&per_page=50")
        for item in (found or {}).get("items", []) if isinstance(found, dict) else []:
            result["issues"].append({"number": item.get("number"), "title": (item.get("title") or "")[:140],
                                     "state": item.get("state"), "pull": "pull_request" in item,
                                     "updated": (item.get("updated_at") or "")[:10], "url": item.get("html_url"),
                                     "match": bool(keywords and keywords.search(item.get("title") or ""))})
    return result


def render(results, since, now, watch):
    why = {entry["repo"]: entry.get("why", "") for entry in watch.get("repos", [])}
    lines = [f"# Upstream check, {now[:10]}", "",
             f"Changes since {since[:10]} in {len(results)} watched repositories "
             f"(`tools/upstream-check/check_upstream.py`). ★ marks a watched keyword.", ""]
    quiet = []
    for result in results:
        name = result["repo"]
        if result.get("error"):
            lines += [f"## {name}", "", f"- {result['error']}", ""]
            continue
        if not (result["commits"] or result["releases"] or result["issues"]):
            quiet.append(name)
            continue
        matched = sum(1 for c in result["commits"] if c["match"])
        lines += [f"## [{name}]({result['url']})", "", f"{why.get(name, '')}".strip(), "",
                  f"- Branch `{result['branch']}`, last push {str(result['pushed_at'])[:10]}"
                  + (" (archived)" if result["archived"] else "")]
        for release in result["releases"]:
            lines.append(f"- **Release {release['tag']}** {release['date']}"
                         + (" (pre-release)" if release["prerelease"] else "")
                         + (f": {release['name']}" if release["name"] and release["name"] != release["tag"] else "")
                         + f" ([link]({release['url']}))")
        if result["commits"]:
            lines.append(f"- {len(result['commits'])}{'+' if result['truncated'] else ''} commits, {matched} with a "
                         f"watched keyword:")
            shown = [c for c in result["commits"] if c["match"]] or result["commits"][:5]
            for commit in shown[:25]:
                lines.append(f"  - {commit['date']} [`{commit['sha'][:9]}`]({commit['url']}) "
                             f"{'★ ' if commit['match'] else ''}{commit['subject']}")
            if len(shown) > 25:
                lines.append(f"  - … {len(shown) - 25} more")
        for item in [i for i in result["issues"] if i["match"]][:15]:
            lines.append(f"- {'PR' if item['pull'] else 'Issue'} [#{item['number']}]({item['url']}) "
                         f"({item['state']}, {item['updated']}) ★ {item['title']}")
        lines.append("")
    if quiet:
        lines += ["## Quiet", "", ", ".join(quiet), ""]
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None, api=gh, now=None, pause=time.sleep):
    parser = argparse.ArgumentParser(description="Changes upstream since the last research check.")
    parser.add_argument("--since", help="YYYY-MM-DD; default: the baseline's date, or 14 days ago")
    parser.add_argument("--issues", action="store_true", help="also list matching issues and pull requests")
    parser.add_argument("--save", action="store_true", help="keep the report and move the baseline forward")
    parser.add_argument("--watch", default=str(WATCH), help=argparse.SUPPRESS)
    parser.add_argument("--baseline", default=str(BASELINE), help=argparse.SUPPRESS)
    parser.add_argument("--reports", default=str(REPORTS), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    now = now or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    watch = json.loads(Path(args.watch).read_text(encoding="utf-8"))
    baseline_path = Path(args.baseline)
    baseline = json.loads(baseline_path.read_text(encoding="utf-8")) if baseline_path.exists() else {}
    if args.since:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.since):
            parser.error("--since takes YYYY-MM-DD")
        since = f"{args.since}T00:00:00Z"
    elif baseline.get("checked"):
        since = baseline["checked"]
    else:
        since = f"{datetime.date.fromisoformat(now[:10]) - datetime.timedelta(days=14)}T00:00:00Z"
    keywords = matcher(watch.get("keywords", []))
    results = [check_repo(api, entry["repo"], since, keywords, args.issues, pause) for entry in watch.get("repos", [])]
    report = render(results, since, now, watch)
    print(report, end="")
    if args.save:
        reports = Path(args.reports)
        reports.mkdir(parents=True, exist_ok=True)
        path = reports / f"{now[:10]}.md"
        if path.exists():
            path = reports / f"{now[:10]}-{now[11:19].replace(':', '')}.md"
        path.write_text(report, encoding="utf-8")
        record = {"checked": now, "repos": {r["repo"]: {"branch": r.get("branch"), "head": r.get("head"),
                                                        "pushed_at": r.get("pushed_at")}
                                            for r in results if not r.get("error")}}
        baseline_path.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"\nSaved {path.relative_to(REPO) if path.is_relative_to(REPO) else path}; baseline moved to {now}.")
    unreachable = [r["repo"] for r in results if r.get("error")]
    return 2 if unreachable and len(unreachable) == len(results) else 0


if __name__ == "__main__":
    sys.exit(main())
