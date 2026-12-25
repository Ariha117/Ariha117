"""Render profile cards from GitHub's public GraphQL data."""
import datetime as dt
import html
import hashlib
import json
import math
import os
import re
from collections import Counter
from pathlib import Path
from urllib.request import Request, urlopen

LOGIN = os.environ.get("PROFILE_USER", "Ariha117")
OUT = Path("assets")
IMG = Path("img")
W = 900
BG = "#0b1110"
FG = "#d6e6db"
ACCENT = "#80e0a7"
MUTED = "#91a69a"
LEVELS = ["#20312a", "#145b3c", "#248858", "#4abb77", "#89e5a6"]


def graphql(query, variables):
    req = Request("https://api.github.com/graphql",
                  data=json.dumps({"query": query, "variables": variables}).encode(),
                  headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"],
                           "Content-Type": "application/json", "User-Agent": "ariha-profile"})
    with urlopen(req, timeout=45) as response:
        result = json.load(response)
    if result.get("errors"):
        raise RuntimeError(json.dumps(result["errors"]))
    return result["data"]["user"]


def get_calendar():
    return graphql("""
      query($login: String!) {
        user(login: $login) { contributionsCollection {
          contributionCalendar { totalContributions weeks {
            firstDay contributionDays { date weekday contributionCount }
          } }
        } }
      }
    """, {"login": LOGIN})["contributionsCollection"]["contributionCalendar"]


def get_languages():
    counts, colors = Counter(), {}
    cursor = None
    while True:
        result = graphql("""
          query($login: String!, $cursor: String) {
            user(login: $login) {
              repositories(first: 50, after: $cursor, ownerAffiliations: [OWNER], privacy: PUBLIC) {
                pageInfo { hasNextPage endCursor }
                nodes { name isFork languages(first: 100) {
                  edges { size node { name color } }
                } }
              }
            }
          }
        """, {"login": LOGIN, "cursor": cursor})["repositories"]
        for repo in result["nodes"]:
            if repo["isFork"] or repo["name"].casefold() == LOGIN.casefold():
                continue
            for edge in repo["languages"]["edges"]:
                name = edge["node"]["name"]
                color = edge["node"]["color"] or "#91a69a"
                colors[name] = color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else MUTED
                counts[name] += edge["size"]
        if not result["pageInfo"]["hasNextPage"]:
            return counts, colors
        cursor = result["pageInfo"]["endCursor"]


def svg(height, title):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" role="img">',
            f'<title>{html.escape(title)}</title>',
            f'<rect x="1" y="1" width="{W-2}" height="{height-2}" rx="14" fill="{BG}" stroke="#2a4736"/>',
            '<g font-family="ui-monospace, SFMono-Regular, Consolas, Liberation Mono, monospace">']


def text(x, y, value, size=14, color=FG, weight="normal"):
    return f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}">{html.escape(str(value))}</text>'


def rect(x, y, w, h, color, radius=0):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{color}"/>'


def polygon(points, color):
    return f'<polygon points="{" ".join(f"{x:g},{y:g}" for x,y in points)}" fill="{color}"/>'


def save(filename, elements, folder=OUT):
    folder.mkdir(exist_ok=True)
    (folder / filename).write_text("\n".join(elements + ["</g></svg>"]), encoding="utf-8")


def streaks(days):
    vals = [d["contributionCount"] for d in sorted(days, key=lambda x: x["date"])]
    best = run = 0
    for val in vals:
        run = run + 1 if val else 0
        best = max(best, run)
    if vals and not vals[-1]:
        vals = vals[:-1]
    current = 0
    for val in reversed(vals):
        if not val:
            break
        current += 1
    return current, best


def streak_card(calendar):
    days = [d for week in calendar["weeks"] for d in week["contributionDays"]]
    current, longest = streaks(days)
    parts = svg(142, "GitHub contribution streaks")
    parts += [text(23, 30, "GitHub Streak", 18, ACCENT, "bold"),
              text(23, 51, "Contribution calendar / trailing year", 12, MUTED)]
    stats = [("CONTRIBUTIONS", calendar["totalContributions"]),
             ("CURRENT STREAK", f"{current} {'day' if current == 1 else 'days'}"),
             ("LONGEST STREAK", f"{longest} {'day' if longest == 1 else 'days'}")]
    for i, (label, value) in enumerate(stats):
        x = 23 + i * 285
        parts += [rect(x, 65, 274, 60, "#14221b", 6),
                  text(x + 12, 84, label, 11, MUTED),
                  text(x + 12, 111, value, 22, ACCENT, "bold")]
    save("streak.svg", parts, IMG)


def activity(calendar):
    weeks = calendar["weeks"]
    days = [d for week in weeks for d in week["contributionDays"]]
    current, longest = streaks(days)
    most = max((d["contributionCount"] for d in days), default=0)
    parts = svg(334, "GitHub contribution activity and 3D calendar")
    parts += [text(23, 30, "$ git activity --last-year", 18, ACCENT, "bold"),
              text(23, 51, "GitHub calendar / trailing year", 12, MUTED)]
    for i, (label, value) in enumerate([("CONTRIBUTIONS", calendar["totalContributions"]),
                                       ("CURRENT STREAK", f"{current} {'day' if current == 1 else 'days'}"),
                                       ("LONGEST STREAK", f"{longest} {'day' if longest == 1 else 'days'}")]):
        x = 23 + i * 285
        parts += [rect(x, 65, 274, 60, "#14221b", 6),
                  text(x+12, 84, label, 11, MUTED),
                  text(x+12, 111, value, 22, ACCENT, "bold")]
    for row in range(7):
        for col, week in enumerate(weeks):
            for d in week["contributionDays"]:
                if d["weekday"] != row:
                    continue
                count = d["contributionCount"]
                height = 0 if not count else max(5, round(45 * math.sqrt(count / max(1, most))))
                level = 0 if not count else min(4, max(1, math.ceil(4 * math.sqrt(count / max(1, most)))))
                x, y = 28 + col * 15 + row * 4, 189 + row * 13
                a,b,c,e = (x,y-height),(x+12,y+4-height),(x+6,y+10-height),(x-6,y+6-height)
                if height:
                    parts.append(polygon([b,c,(c[0],c[1]+height),(b[0],b[1]+height)], "#12462d"))
                    parts.append(polygon([e,c,(c[0],c[1]+height),(e[0],e[1]+height)], "#256a43"))
                parts.append(f'<g><title>{d["date"]}: {count} contributions</title>{polygon([a,b,c,e], LEVELS[level])}</g>')
    last_month = None
    for col, week in enumerate(weeks):
        date = dt.date.fromisoformat(week["firstDay"])
        if date.month != last_month:
            parts.append(text(28 + col*15, 294, date.strftime("%b"), 10, MUTED))
            last_month = date.month
    parts.append(text(23, 317, "LESS", 10, MUTED))
    for n, color in enumerate(LEVELS):
        parts.append(rect(59+n*13, 308, 10, 10, color, 2))
    parts += [text(128, 317, "MORE", 10, MUTED), text(648, 317, "Source: GitHub GraphQL API", 11, MUTED)]
    save("activity.svg", parts)


def languages(counts, colors):
    total = sum(counts.values())
    rows = counts.most_common(6)
    remainder = total - sum(n for _, n in rows)
    if remainder:
        rows.append(("Other", remainder))
    parts = svg(114 + max(len(rows), 1)*28, "Language distribution by bytes")
    parts += [text(23, 30, "$ analyze --languages", 18, ACCENT, "bold"),
              text(23, 52, "Public owned repositories / non-forks / bytes", 12, MUTED)]
    if not total:
        parts.append(text(23, 94, "No language data in selected public repositories yet.", 14, MUTED))
    else:
        x = 23
        for i,(name,n) in enumerate(rows):
            width = 854 * n / total
            parts.append(rect(round(x,2), 65, round(width,2), 13, colors.get(name, MUTED)))
            x += width
        for i,(name,n) in enumerate(rows):
            y = 104+i*28
            parts += [rect(23,y-12,10,10,colors.get(name,MUTED),2),
                      text(43,y,name,14), text(229,y,f"{n/total:.1%}",13,ACCENT),
                      rect(310,y-10,567,7,"#20312a",3),
                      rect(310,y-10,round(567*n/total,2),7,colors.get(name,MUTED),3)]
    save("languages.svg", parts)
    save("languages.svg", parts, IMG)



def refresh_readme():
    """Use content-addressed image paths so a cached SVG cannot hide an update."""
    readme = Path("README.md")
    content = readme.read_text(encoding="utf-8")
    versions = {}
    for stem in ("streak", "languages"):
        data = (IMG / f"{stem}.svg").read_bytes()
        digest = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()[:12]
        version = IMG / f"{stem}-{digest}.svg"
        pattern = rf"(?<=\()img/{stem}(?:-[0-9a-f]{{12}})?\.svg(?=\))"
        content, count = re.subn(pattern, version.as_posix(), content)
        if count == 0:
            continue
        versions[stem] = (version, data)
    for stem, (version, data) in versions.items():
        version.write_bytes(data)
        for path in IMG.glob(f"{stem}-*.svg"):
            if path != version and re.fullmatch(rf"{stem}-[0-9a-f]{{12}}\.svg", path.name):
                path.unlink()
    readme.write_text(content, encoding="utf-8")



def refresh_snake():
    """Publish versioned light/dark Snake SVGs and update the picture sources."""
    readme = Path("README.md")
    original = readme.read_text(encoding="utf-8")
    content = original
    for stem in ("snake-dark", "snake"):
        source = IMG / f"{stem}.svg"
        if not source.exists():
            continue
        data = source.read_bytes()
        digest = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()[:12]
        version = IMG / f"{stem}-{digest}.svg"
        pattern = rf'((?:srcset|src)=")(?:https://raw\.githubusercontent\.com/obregonia1/obregonia1/master/img/|img/){stem}(?:-[0-9a-f]{{12}})?\.svg(")'
        content, count = re.subn(pattern, lambda m: m.group(1) + version.as_posix() + m.group(2), content)
        if count == 0:
            continue
        version.write_bytes(data)
        for path in IMG.glob(f"{stem}-*.svg"):
            if path != version and re.fullmatch(rf"{stem}-[0-9a-f]{{12}}\.svg", path.name):
                path.unlink()
    if 'github.com/Platane/snk' not in content and 'img/snake-dark-' in content:
        content = content.replace("Language data measures bytes, not skill level.", 'Snake animation: <a href="https://github.com/Platane/snk">Platane/snk</a>. Language data measures bytes, not skill level.')
    if content != original:
        readme.write_text(content, encoding="utf-8")


if __name__ == "__main__":
    calendar = get_calendar()
    counts, colors = get_languages()
    activity(calendar)
    streak_card(calendar)
    languages(counts, colors)
    refresh_readme()
    refresh_snake()
