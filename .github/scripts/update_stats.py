#!/usr/bin/env python3
"""Generate GitHub Dark stats & top-languages SVGs from GitHub REST + GraphQL API."""

import html
import json
import os
import urllib.request

OWNER = os.environ.get("GITHUB_REPOSITORY_OWNER", "wsplrt")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN", "")

LANG_COLORS = {
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "HTML": "#e34c26",
    "CSS": "#663399",
    "Python": "#3572A5",
    "C++": "#f34b7d",
    "Rust": "#dea584",
    "Go": "#00ADD8",
    "Java": "#b07219",
    "C#": "#178600",
    "PowerShell": "#012456",
    "Shell": "#89e051",
    "CMake": "#DA3434",
}


def api_get(url: str):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "wsplrt-profile-stats",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def graphql(query: str):
    headers = {
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "wsplrt-profile-stats",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = json.dumps({"query": query}).encode("utf-8")
    req = urllib.request.Request("https://api.github.com/graphql", data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_metrics():
    user = api_get(f"https://api.github.com/users/{OWNER}")
    repos = api_get(f"https://api.github.com/users/{OWNER}/repos?per_page=100&type=owner")

    total_stars = sum(r.get("stargazers_count", 0) for r in repos)
    public_repos = user.get("public_repos", len(repos))

    lang_bytes = {}
    for r in repos:
        if r.get("fork"):
            continue
        name = r["name"]
        try:
            langs = api_get(f"https://api.github.com/repos/{OWNER}/{name}/languages")
            for k, v in langs.items():
                lang_bytes[k] = lang_bytes.get(k, 0) + v
        except Exception:
            pass

    commits_1y = 0
    prs = 0
    issues = 0
    total_contrib = 0
    try:
        gql = graphql(
            f"""{{
              user(login: "{OWNER}") {{
                contributionsCollection {{
                  totalCommitContributions
                  restrictedContributionsCount
                  totalPullRequestContributions
                  totalIssueContributions
                  contributionCalendar {{ totalContributions }}
                }}
              }}
            }}"""
        )
        cc = gql["data"]["user"]["contributionsCollection"]
        commits_1y = cc["totalCommitContributions"] + cc["restrictedContributionsCount"]
        prs = cc["totalPullRequestContributions"]
        issues = cc["totalIssueContributions"]
        total_contrib = cc["contributionCalendar"]["totalContributions"]
    except Exception:
        pass

    return {
        "owner": OWNER,
        "stars": total_stars,
        "commits": commits_1y,
        "prs": prs,
        "issues": issues,
        "repos": public_repos,
        "total_contrib": total_contrib,
        "langs": lang_bytes,
    }


def render_stats_svg(m: dict) -> str:
    rank = "S" if m["total_contrib"] >= 500 else ("A+" if m["total_contrib"] >= 200 else "A")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 495 195" width="495" height="195" role="img" aria-label="{html.escape(m['owner'])} GitHub Stats">
  <defs>
    <linearGradient id="ringGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#58a6ff"/>
      <stop offset="100%" stop-color="#bc8cff"/>
    </linearGradient>
    <style>
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }}
      .mono {{ font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    </style>
  </defs>

  <rect x="0.5" y="0.5" width="494" height="194" rx="6" fill="#0d1117" stroke="#30363d"/>
  <text x="25" y="34" class="sans" font-size="16" font-weight="700" fill="#58a6ff">{html.escape(m['owner'])} // GitHub Stats</text>

  <!-- Rows -->
  <g class="sans" font-size="13.5" font-weight="600" fill="#c9d1d9">
    <!-- Stars -->
    <path d="M25 56l2.4 4.9 5.4.8-3.9 3.8.9 5.4L25 68.4l-4.8 2.5.9-5.4-3.9-3.8 5.4-.8z" fill="none" stroke="#79c0ff" stroke-width="1.4" transform="translate(3,-2) scale(0.88)"/>
    <text x="48" y="62">Total Stars Earned:</text>
    <text x="275" y="62" text-anchor="end" class="mono" fill="#e6edf3">{m['stars']}</text>

    <!-- Commits -->
    <circle cx="29" cy="84" r="5" fill="none" stroke="#79c0ff" stroke-width="1.5"/>
    <line x1="21" y1="84" x2="24" y2="84" stroke="#79c0ff" stroke-width="1.5"/>
    <line x1="34" y1="84" x2="37" y2="84" stroke="#79c0ff" stroke-width="1.5"/>
    <text x="48" y="88">Total Commits (1y):</text>
    <text x="275" y="88" text-anchor="end" class="mono" fill="#e6edf3">{m['commits']}</text>

    <!-- PRs -->
    <circle cx="25" cy="107" r="2.2" fill="none" stroke="#79c0ff" stroke-width="1.4"/>
    <circle cx="25" cy="117" r="2.2" fill="none" stroke="#79c0ff" stroke-width="1.4"/>
    <circle cx="33" cy="117" r="2.2" fill="none" stroke="#79c0ff" stroke-width="1.4"/>
    <line x1="25" y1="109" x2="25" y2="115" stroke="#79c0ff" stroke-width="1.4"/>
    <path d="M27 107h4a2 2 0 0 1 2 2v6" fill="none" stroke="#79c0ff" stroke-width="1.4"/>
    <text x="48" y="114">Pull Requests:</text>
    <text x="275" y="114" text-anchor="end" class="mono" fill="#e6edf3">{m['prs']}</text>

    <!-- Issues -->
    <circle cx="29" cy="136" r="6" fill="none" stroke="#79c0ff" stroke-width="1.4"/>
    <circle cx="29" cy="136" r="1.5" fill="#79c0ff"/>
    <text x="48" y="140">Total Issues:</text>
    <text x="275" y="140" text-anchor="end" class="mono" fill="#e6edf3">{m['issues']}</text>

    <!-- Repos -->
    <rect x="23" y="156" width="12" height="14" rx="2" fill="none" stroke="#79c0ff" stroke-width="1.4"/>
    <line x1="26" y1="161" x2="32" y2="161" stroke="#79c0ff" stroke-width="1.4"/>
    <text x="48" y="166">Public Repositories:</text>
    <text x="275" y="166" text-anchor="end" class="mono" fill="#e6edf3">{m['repos']}</text>
  </g>

  <!-- Right Rank Circle -->
  <g transform="translate(392, 92)">
    <circle cx="0" cy="0" r="40" fill="none" stroke="#21262d" stroke-width="6.5"/>
    <circle cx="0" cy="0" r="40" fill="none" stroke="url(#ringGrad)" stroke-width="6.5" stroke-dasharray="198 260" stroke-linecap="round" transform="rotate(-90)"/>
    <text x="0" y="9" text-anchor="middle" class="sans" font-size="26" font-weight="800" fill="#e6edf3">{rank}</text>
    <text x="0" y="60" text-anchor="middle" class="mono" font-size="10.5" font-weight="700" fill="#8b949e">{m['total_contrib']} CONTRIBS (1Y)</text>
  </g>
</svg>
"""


def render_langs_svg(m: dict) -> str:
    langs = sorted(m["langs"].items(), key=lambda x: -x[1])
    total = sum(v for _, v in langs) or 1
    top5 = langs[:5]
    other_val = sum(v for _, v in langs[5:])
    if other_val > 0:
        top5.append(("C++ / Other", other_val))

    bar_w = 445
    x = 25.0
    bar_rects = []
    for name, val in top5:
        w = (val / total) * bar_w
        color = LANG_COLORS.get(name, "#f34b7d" if "C++" in name else "#8b949e")
        bar_rects.append(f'<rect x="{x:.1f}" y="52" width="{max(w, 2.0):.1f}" height="10" fill="{color}"/>')
        x += w

    legend_items = []
    for idx, (name, val) in enumerate(top5):
        col = idx % 2
        row = idx // 2
        lx = 25 + col * 228
        ly = 90 + row * 28
        pct = (val / total) * 100
        color = LANG_COLORS.get(name, "#f34b7d" if "C++" in name else "#8b949e")
        legend_items.append(
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5" fill="{color}"/>'
            f'<text x="{lx + 18}" y="{ly}" class="sans" font-size="13" font-weight="600" fill="#c9d1d9">{html.escape(name)}</text>'
            f'<text x="{lx + 205}" y="{ly}" text-anchor="end" class="mono" font-size="12" fill="#8b949e">{pct:.1f}%</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 495 195" width="495" height="195" role="img" aria-label="Top Languages">
  <defs>
    <clipPath id="barClip">
      <rect x="25" y="52" width="445" height="10" rx="5"/>
    </clipPath>
    <style>
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }}
      .mono {{ font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    </style>
  </defs>

  <rect x="0.5" y="0.5" width="494" height="194" rx="6" fill="#0d1117" stroke="#30363d"/>
  <text x="25" y="34" class="sans" font-size="16" font-weight="700" fill="#58a6ff">Most Used Languages</text>

  <g clip-path="url(#barClip)">
    <rect x="25" y="52" width="445" height="10" fill="#21262d"/>
    {''.join(bar_rects)}
  </g>

  {''.join(legend_items)}

  <line x1="25" y1="164" x2="470" y2="164" stroke="#21262d" stroke-width="1"/>
  <text x="25" y="180" class="mono" font-size="10.5" fill="#8b949e">Primary Weapons: <tspan fill="#79c0ff">C++20 • Rust • Go • Java</tspan>  |  Fullstack</text>
</svg>
"""


def main():
    os.makedirs("assets", exist_ok=True)
    m = fetch_metrics()
    with open("assets/gh-stats.svg", "w", encoding="utf-8") as f:
        f.write(render_stats_svg(m))
    with open("assets/gh-langs.svg", "w", encoding="utf-8") as f:
        f.write(render_langs_svg(m))
    print("Generated assets/gh-stats.svg and assets/gh-langs.svg")


if __name__ == "__main__":
    main()
