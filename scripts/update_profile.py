"""Build a public GitHub profile dashboard without third-party services."""
import argparse
import datetime as dt
import html
import json
import math
import os
from pathlib import Path
import re
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
USER = "YruLoz"
QUERY = """
query($login:String!, $merged:String!, $recent:String!) {
  user(login:$login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date weekday contributionCount } }
      }
    }
  }
  merged:search(query:$merged,type:ISSUE,first:6) {
    issueCount
    nodes { ... on PullRequest { title number url state mergedAt updatedAt repository {nameWithOwner isPrivate} } }
  }
  recent:search(query:$recent,type:ISSUE,first:6) {
    issueCount
    nodes { ... on PullRequest { title number url state mergedAt updatedAt repository {nameWithOwner isPrivate} } }
  }
}
"""


def get_data():
    token = os.environ["GITHUB_TOKEN"]
    public_query = f"author:{USER} is:pr is:public sort:updated-desc"
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({
            "query": QUERY,
            "variables": {"login": USER,
                          "merged": public_query + " is:merged",
                          "recent": public_query},
        }).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "YruLoz-profile-dashboard"},
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        result = json.load(response)
    if result.get("errors") or not result.get("data"):
        raise RuntimeError("GitHub GraphQL query failed; existing profile retained")
    return result["data"]


def calendar_rows(calendar):
    days = []
    for week, data in enumerate(calendar["weeks"]):
        for day in data["contributionDays"]:
            date = dt.date.fromisoformat(day["date"])
            weekday = int(day["weekday"])
            count = int(day["contributionCount"])
            if not 0 <= weekday <= 6 or count < 0:
                raise ValueError("Invalid contribution calendar")
            days.append((week, weekday, date, count))
    if not days or len(days) > 366 or len(calendar["weeks"]) > 54:
        raise ValueError("Unexpected calendar length")
    if any((b[2] - a[2]).days != 1 for a, b in zip(days, days[1:])):
        raise ValueError("Nonconsecutive contribution dates")
    return days


def metrics(days):
    values = [day[3] for day in days]
    best = run = 0
    for value in values:
        run = run + 1 if value else 0
        best = max(best, run)
    return sum(values), best, max(values), sum(values) / len(values), sum(v > 0 for v in values)


def landscape(calendar):
    days = calendar_rows(calendar)
    total, best, peak, average, active = metrics(days)
    top_colors = ["#24374A", "#167D80", "#22B4A4", "#67DCC5", "#B1F5DC"]
    side_a = ["#152635", "#115653", "#116F68", "#248D80", "#54A994"]
    side_b = ["#1A2B3A", "#0D4544", "#135B59", "#1C766C", "#3F8C7D"]
    labels = [("CONTRIBUTIONS", str(total)), ("BEST STREAK", f"{best} days"),
              ("PEAK DAY", str(peak)), ("DAILY AVG", f"{average:.2f}"),
              ("ACTIVE DAYS", str(active))]
    first, last = days[0][2], days[-1][2]
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="452" viewBox="0 0 1040 452" role="img" aria-labelledby="title desc">',
        '<title id="title">Contribution landscape</title>',
        f'<desc id="desc">{total} GitHub contributions, {best} day best streak, {peak} peak day, {average:.2f} per day, {active} active days. Calendar from {first} to {last}.</desc>',
        '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#101D30"/><stop offset="1" stop-color="#0A1221"/></linearGradient><pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse"><path d="M32 0H0V32" fill="none" stroke="#425C73" stroke-opacity=".12"/></pattern></defs>',
        '<rect x="1" y="1" width="1038" height="450" rx="20" fill="url(#bg)" stroke="#334C64" stroke-width="2"/>',
        '<rect x="2" y="2" width="1036" height="448" rx="19" fill="url(#grid)"/>',
        '<text x="36" y="44" fill="#F4F8FC" font-family="Segoe UI,Arial,sans-serif" font-size="29" font-weight="700">Contribution landscape</text>',
        f'<text x="1003" y="42" text-anchor="end" fill="#9DB4CA" font-family="Consolas,monospace" font-size="16">{first} to {last}</text>',
    ]
    for index, (label, value) in enumerate(labels):
        x = 36 + index * 195
        out += [
            f'<rect x="{x}" y="63" width="184" height="70" rx="9" fill="#15263B" stroke="#30465C"/>',
            f'<text x="{x+12}" y="83" fill="#9DB4CA" font-family="Consolas,monospace" font-size="13">{label}</text>',
            f'<text x="{x+12}" y="117" fill="#5EEAD4" font-family="Segoe UI,Arial,sans-serif" font-size="29" font-weight="700">{value}</text>',
        ]
    def polygon(points, fill):
        corners = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
        return f'<polygon points="{corners}" fill="{fill}"/>'

    # Shallow isometric projection: weeks recede to the right and bars rise with square-root scale.
    for week, day, date, count in sorted(days, key=lambda item: (item[0]*3.1 + item[1]*7.5, item[0])):
        x = 112 + week * 15.7 - day * 10.4
        y = 190 + week * 3.1 + day * 7.5
        z = 1 if count == 0 else 4 + 44 * math.sqrt(count / max(1, peak))
        level = 0 if count == 0 else min(4, max(1, math.ceil(4 * math.sqrt(count / max(1, peak)))))
        a, b, c, d = ((x, y), (x+13.7, y+2.7), (x+4.6, y+9.2), (x-9.1, y+6.5))
        ah, bh, ch, dh = [(p[0], p[1]-z) for p in (a,b,c,d)]
        out += [f'<g><title>{date}: {count} contribution{"s" if count != 1 else ""}</title>',
                polygon([d,c,ch,dh], side_a[level]), polygon([b,c,ch,bh], side_b[level]),
                polygon([ah,bh,ch,dh], top_colors[level]), '</g>']
    out += ['<path d="M36 413H1004" stroke="#334C64"/>',
            '<text x="36" y="437" fill="#9DB4CA" font-family="Segoe UI,Arial,sans-serif" font-size="15">GitHub-visible calendar activity · bar height scaled to peak</text>',
            '<text x="840" y="437" fill="#9DB4CA" font-family="Consolas,monospace" font-size="13">Less</text>']
    for index, color in enumerate(top_colors):
        out.append(f'<rect x="{885+19*index}" y="425" width="15" height="15" rx="2" fill="{color}"/>')
    out += ['<text x="983" y="437" fill="#9DB4CA" font-family="Consolas,monospace" font-size="13">More</text>', '</svg>']
    svg = "\n".join(out) + "\n"
    ET.fromstring(svg)
    return svg


def escape_cell(value):
    # Use entities before Markdown escaping so titles cannot inject markup or break a table.
    value = html.escape(" ".join(str(value).split()), quote=False)
    return "".join("\\" + ch if ch in "\\|[]*`_~" else ch for ch in value)


def pr_table(nodes):
    result = ["| Repository | Pull request | Status | Updated (UTC) |", "| :--- | :--- | :--- | :--- |"]
    for pr in nodes:
        if not pr or pr["repository"]["isPrivate"]:
            continue
        url = pr["url"]
        repo = pr["repository"]["nameWithOwner"]
        if url != f"https://github.com/{repo}/pull/{pr['number']}":
            raise ValueError("Unexpected pull request URL")
        state = {"OPEN": "🟡 Open", "MERGED": "🟢 Merged", "CLOSED": "⚪ Closed"}[pr["state"]]
        title = escape_cell(pr["title"])
        result.append(f"| {escape_cell(repo)} | [#{pr['number']} {title}]({url}) | {state} | {pr['updatedAt'][:10]} |")
    if len(result) == 2:
        return "_No public pull requests found._"
    return "\n".join(result)


def replace_section(readme, name, contents):
    start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    if readme.count(start) != 1 or readme.count(end) != 1:
        raise ValueError(f"Missing or duplicate section: {name}")
    before, rest = readme.split(start)
    _, after = rest.split(end)
    return before + start + "\n" + contents.strip() + "\n" + end + after


def update(data, root=ROOT):
    calendar = data["user"]["contributionsCollection"]["contributionCalendar"]
    svg = landscape(calendar)
    summary = f"**{data['merged']['issueCount']} merged public PRs · {data['recent']['issueCount']} public PRs in total**"
    chart = (
        "## Contribution landscape\n\n"
        "![Isometric chart of GitHub-visible contributions, with contribution totals, best streak, peak day and daily average.](./assets/contribution-landscape.svg)\n"
    )
    activity = (
        "## Open-source activity\n\n"
        "### Recently updated merged PRs\n\n" + pr_table(data["merged"]["nodes"]) +
        "\n\n### Latest public PR activity\n\n" + pr_table(data["recent"]["nodes"]) +
        "\n\n[See all public pull requests](https://github.com/search?q=author%3AYruLoz+is%3Apr+is%3Apublic&type=pullrequests)\n"
        "\n<sub>Automatically refreshed by GitHub Actions from public PR data; dates reflect PR updates, which can include maintainer activity.</sub>"
    )
    path = root / "README.md"
    original = path.read_text(encoding="utf-8")
    final = replace_section(original, "live-summary", summary)
    final = replace_section(final, "live-calendar", chart)
    final = replace_section(final, "live-activity", activity)
    # Both outputs are computed and validated before writing either.
    (root / "assets" / "contribution-landscape.svg").write_text(svg, encoding="utf-8", newline="\n")
    path.write_text(final, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, help="Render verified local test data without network access")
    args = parser.parse_args()
    data = json.loads(args.fixture.read_text(encoding="utf-8")) if args.fixture else get_data()
    update(data)
