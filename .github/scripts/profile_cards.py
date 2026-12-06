#!/usr/bin/env python3
"""Generate the GitHub stats and top-languages cards for the profile README.

Runs in a GitHub Action with the default GITHUB_TOKEN (no personal token needed)
and writes two SVG files into profile/. Standard library only.

Local preview without network:  python3 profile_cards.py --sample
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from html import escape
from pathlib import Path

LOGIN = os.environ.get("PROFILE_LOGIN", "ncharles11")
OUT = Path(os.environ.get("PROFILE_OUT", "profile"))

# Palette, matching the banner and badges.
BG, BORDER, TITLE, TEXT, MUTED, ACCENT = "#0d1117", "#30363d", "#2dd4bf", "#c9d1d9", "#8b949e", "#2dd4bf"
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar { totalContributions }
    }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""

SAMPLE = {
    "followers": {"totalCount": 12},
    "pullRequests": {"totalCount": 48},
    "issues": {"totalCount": 21},
    "contributionsCollection": {
        "totalCommitContributions": 612,
        "contributionCalendar": {"totalContributions": 830},
    },
    "repositories": {
        "totalCount": 9,
        "nodes": [
            {"stargazerCount": 3, "languages": {"edges": [
                {"size": 420000, "node": {"name": "Python", "color": "#3572A5"}},
                {"size": 90000, "node": {"name": "TypeScript", "color": "#3178c6"}},
                {"size": 30000, "node": {"name": "HTML", "color": "#e34c26"}},
                {"size": 12000, "node": {"name": "Dockerfile", "color": "#384d54"}},
                {"size": 9000, "node": {"name": "Shell", "color": "#89e051"}},
                {"size": 4000, "node": {"name": "CSS", "color": "#663399"}},
            ]}},
        ],
    },
}


def fetch(token: str) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    if payload.get("errors"):
        raise SystemExit(f"GraphQL error: {payload['errors']}")
    return payload["data"]["user"]


def frame(width: int, height: int, title: str, body: str, footer: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="{BG}" stroke="{BORDER}"/>
  <rect x="24" y="22" width="4" height="20" rx="2" fill="{ACCENT}"/>
  <text x="38" y="38" fill="{TITLE}" font-family="{FONT}" font-size="17" font-weight="600">{escape(title)}</text>
{body}
  <text x="{width - 20}" y="{height - 14}" fill="{MUTED}" font-family="{FONT}" font-size="10" text-anchor="end">{escape(footer)}</text>
</svg>
"""


def stats_card(user: dict, footer: str) -> str:
    repos = user["repositories"]
    cc = user["contributionsCollection"]
    rows = [
        ("Contributions (last year)", cc["contributionCalendar"]["totalContributions"]),
        ("Commits (last year)", cc["totalCommitContributions"]),
        ("Pull requests", user["pullRequests"]["totalCount"]),
        ("Issues", user["issues"]["totalCount"]),
        ("Public repositories", repos["totalCount"]),
        ("Stars earned", sum(r["stargazerCount"] for r in repos["nodes"])),
    ]
    body = []
    for i, (label, value) in enumerate(rows):
        y = 76 + i * 27
        body.append(
            f'  <circle cx="30" cy="{y - 4}" r="3" fill="{ACCENT}"/>\n'
            f'  <text x="44" y="{y}" fill="{TEXT}" font-family="{FONT}" font-size="14">{escape(label)}</text>\n'
            f'  <text x="356" y="{y}" fill="{TEXT}" font-family="{FONT}" font-size="14" font-weight="600" text-anchor="end">{value:,}</text>'
        )
    return frame(380, 260, "GitHub stats", "\n".join(body), footer)


def langs_card(user: dict, footer: str, top: int = 8) -> str:
    totals: dict[str, list] = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name, color = edge["node"]["name"], edge["node"]["color"] or MUTED
            totals.setdefault(name, [0, color])[0] += edge["size"]
    ranked = sorted(totals.items(), key=lambda kv: kv[1][0], reverse=True)[:top]
    grand = sum(v[0] for _, v in ranked) or 1

    # Stacked bar.
    x, bar = 24.0, []
    for name, (size, color) in ranked:
        w = 332 * size / grand
        bar.append(f'    <rect x="{x:.2f}" y="58" width="{w:.2f}" height="10" fill="{color}"/>')
        x += w
    body = [
        '  <clipPath id="bar"><rect x="24" y="58" width="332" height="10" rx="5"/></clipPath>',
        '  <g clip-path="url(#bar)">', *bar, "  </g>",
    ]
    # Legend, two columns.
    for i, (name, (size, color)) in enumerate(ranked):
        col, row = i % 2, i // 2
        cx, cy = 30 + col * 170, 100 + row * 30
        body.append(
            f'  <circle cx="{cx}" cy="{cy - 4}" r="5" fill="{color}"/>\n'
            f'  <text x="{cx + 12}" y="{cy}" fill="{TEXT}" font-family="{FONT}" font-size="13">{escape(name)}'
            f' <tspan fill="{MUTED}">{100 * size / grand:.1f}%</tspan></text>'
        )
    return frame(380, 260, "Most used languages", "\n".join(body), footer)


def main() -> None:
    if "--sample" in sys.argv:
        user = SAMPLE
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("GITHUB_TOKEN is not set")
        user = fetch(token)
    footer = "Updated " + datetime.now(timezone.utc).strftime("%Y-%m-%d")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "stats.svg").write_text(stats_card(user, footer), encoding="utf-8")
    (OUT / "top-langs.svg").write_text(langs_card(user, footer), encoding="utf-8")
    print(f"Wrote {OUT / 'stats.svg'} and {OUT / 'top-langs.svg'}")


if __name__ == "__main__":
    main()
