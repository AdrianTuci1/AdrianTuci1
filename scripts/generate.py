#!/usr/bin/env python3
"""Generate the TUCEAN GitHub profile README skin from live GitHub data.

Usage:
  python3 scripts/generate.py              # full render (assets + README)
  python3 scripts/generate.py --logs-only  # refresh only the latest-logs block

Auth: set GITHUB_TOKEN (or PROFILE_TOKEN) for higher rate limits / stats.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import urllib.request

API = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("PROFILE_TOKEN") or ""
USER = os.environ.get("PROFILE_USER", "AdrianTuci1")
SKIP_REPOS = {f"{USER}/{USER}"}

FONT = "'JetBrains Mono','SFMono-Regular',Menlo,Consolas,'Liberation Mono',monospace"
CARD = "#161b22"
BORDER = "#30363d"
TEXT = "#e6edf3"
MUTED = "#8b949e"
GREEN = "#3fb950"
BLUE = "#58a6ff"

STYLE = (
    "<style>.c{animation:b 1.05s steps(1) infinite}"
    "@keyframes b{0%,49%{opacity:1}50%,100%{opacity:0}}</style>"
)

LANG_COLORS = {
    "Rust": ("#dea584", "#2a1c14"),
    "JavaScript": ("#f1e05a", "#2a2a15"),
    "TypeScript": ("#3178c6", "#142233"),
    "Python": ("#4b8bbe", "#152230"),
    "Go": ("#00add8", "#0f2630"),
    "C": ("#8b949e", "#1a1f26"),
    "C#": ("#9b4f96", "#241528"),
    "HTML": ("#e34c26", "#2a1712"),
    "CSS": ("#563d7c", "#1c1726"),
    "Swift": ("#f05138", "#2a1512"),
}

PROJECTS = [
    "AdrianTuci1/goble",
    "AdrianTuci1/dental-chart",
    "AdrianTuci1/thunder-fast",
    "staticlabsro/parrotos",
]

LOGS_START = "<!-- LOGS:START -->"
LOGS_END = "<!-- LOGS:END -->"


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def http(url, token=TOKEN, raw=False):
    req = urllib.request.Request(url)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "tucean-profile-generator")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
    return data if raw else json.loads(data)


def graphql(query, token=TOKEN):
    req = urllib.request.Request(
        API + "/graphql",
        data=json.dumps({"query": query}).encode(),
        method="POST",
    )
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "tucean-profile-generator")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def wrap(text, n):
    words = (text or "").split()
    lines, cur = [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) <= n:
            cur = (cur + " " + w).strip()
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fmt_num(n):
    if n >= 1000:
        return f"{n / 1000:.1f}K"
    return str(n)


def svg(w, h, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f"{STYLE}{body}</svg>"
    )


# --------------------------------------------------------------------------- #
# data
# --------------------------------------------------------------------------- #
def fetch_user():
    u = http(f"{API}/users/{USER}")
    return {
        "login": u.get("login", USER),
        "name": u.get("name") or u.get("login", USER),
        "company": u.get("company") or "",
        "location": u.get("location") or "",
        "blog": u.get("blog") or "",
        "followers": u.get("followers", 0),
        "public_repos": u.get("public_repos", 0),
        "avatar_url": u.get("avatar_url", ""),
    }


def fetch_own_stars():
    stars, page = 0, 1
    while True:
        repos = http(f"{API}/users/{USER}/repos?per_page=100&page={page}&type=owner")
        if not repos:
            break
        for r in repos:
            if not r.get("fork"):
                stars += r.get("stargazers_count", 0)
        if len(repos) < 100:
            break
        page += 1
    return stars


def fetch_contrib():
    q = (
        'query{user(login:"%s"){contributionsCollection{'
        "totalCommitContributions totalPullRequestContributions "
        "contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}"
    ) % USER
    d = graphql(q)["data"]["user"]["contributionsCollection"]
    commits = d.get("totalCommitContributions", 0)
    prs = d.get("totalPullRequestContributions", 0)
    days = []
    for w in d["contributionCalendar"]["weeks"]:
        for day in w["contributionDays"]:
            days.append((day["date"], day["contributionCount"]))
    days.sort()
    best = cur = 0
    for _, c in days:
        cur = cur + 1 if c > 0 else 0
        best = max(best, cur)
    return {"commits": commits, "prs": prs, "streak": best}


def fetch_public_repo_set():
    names = set()
    page = 1
    while True:
        repos = http(f"{API}/users/{USER}/repos?per_page=100&page={page}")
        if not repos:
            break
        for r in repos:
            names.add(r["full_name"])
        if len(repos) < 100:
            break
        page += 1
    try:
        orgs = http(f"{API}/users/{USER}/orgs")
        for org in orgs:
            rp = http(f"{API}/orgs/{org['login']}/repos?per_page=100")
            for r in rp:
                names.add(r["full_name"])
    except Exception:
        pass
    return names


def fetch_commits(limit=12):
    public = fetch_public_repo_set()
    commits = []
    try:
        data = http(
            f"{API}/search/commits?q=author:{USER}&sort=committer-date&order=desc&per_page={limit * 2}"
        )
        for it in data.get("items", []):
            repo = it["repository"]["full_name"]
            if repo in SKIP_REPOS:
                continue
            if re.search(r"/[^/]+$", repo) and repo in public:
                commits.append(
                    {
                        "sha": it["sha"],
                        "repo": repo,
                        "msg": it["commit"]["message"].split("\n")[0].strip(),
                        "date": it["commit"]["committer"]["date"],
                    }
                )
    except Exception:
        pass
    if not commits:
        try:
            events = http(f"{API}/users/{USER}/events/public?per_page=50")
            for e in events:
                if e.get("type") != "PushEvent":
                    continue
                repo = e["repo"]["name"]
                if repo in SKIP_REPOS:
                    continue
                for c in (e.get("payload", {}).get("commits") or [])[:1]:
                    commits.append(
                        {
                            "sha": c["sha"],
                            "repo": repo,
                            "msg": c["message"].split("\n")[0].strip(),
                            "date": e["created_at"],
                        }
                    )
        except Exception:
            pass
    commits.sort(key=lambda c: c.get("date", ""), reverse=True)
    return commits[:limit]


def fetch_projects():
    out = []
    for full in PROJECTS:
        try:
            r = http(f"{API}/repos/{full}")
        except Exception:
            continue
        out.append(
            {
                "full": full,
                "name": r["name"],
                "description": r.get("description") or "",
                "language": (r.get("language") or "").strip(),
                "stars": r.get("stargazers_count", 0),
                "url": r.get("html_url") or ("https://github.com/" + full),
            }
        )
    return out


def fetch_avatar():
    try:
        info = http(f"{API}/users/{USER}")
        url = info.get("avatar_url", "")
        if not url:
            return None, None
        sep = "&" if "?" in url else "?"
        raw = http(url + sep + "s=200", raw=True)
        mime = "image/png" if raw[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
        try:
            import io
            from PIL import Image

            im = Image.open(io.BytesIO(raw)).convert("RGB")
            im = im.resize((184, 184))
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=82)
            raw = buf.getvalue()
            mime = "image/jpeg"
        except Exception:
            pass
        return base64.b64encode(raw).decode("ascii"), mime
    except Exception:
        return None, None


# --------------------------------------------------------------------------- #
# SVG renderers
# --------------------------------------------------------------------------- #
def pattern(seed, color, x0, y0, cell=11, n=8):
    h = int(hashlib.sha256(seed.encode()).hexdigest(), 16)
    parts = []
    for y in range(n):
        for x in range(n // 2):
            if (h >> ((y * n + x * 3) % 128)) & 1:
                parts.append(
                    f'<rect x="{x0 + x * cell}" y="{y0 + y * cell}" width="{cell}" height="{cell}" fill="{color}"/>'
                )
                parts.append(
                    f'<rect x="{x0 + (n - 1 - x) * cell}" y="{y0 + y * cell}" width="{cell}" height="{cell}" fill="{color}"/>'
                )
    return "".join(parts)


def render_banner(u):
    name = (u["name"] or u["login"]).upper()
    meta = "Software engineer"
    if u["location"]:
        meta += " · " + u["location"]
    if u["company"]:
        meta += " · " + u["company"]
    cx = 66 + int(len(name) * 27.0) + len(name) * 6 + 6
    right = u["blog"].replace("https://", "").replace("http://", "") if u["blog"] else ""
    body = f"""
<rect x="0" y="0" width="1000" height="150" rx="16" fill="{CARD}" stroke="{BORDER}"/>
<rect x="0" y="0" width="5" height="150" rx="2.5" fill="{GREEN}"/>
<text x="40" y="61" font-family="{FONT}" font-size="24" font-weight="bold" fill="{GREEN}">&gt;</text>
<text x="66" y="60" font-family="{FONT}" font-size="46" font-weight="bold" letter-spacing="6" fill="{TEXT}">{esc(name)}</text>
<rect class="c" x="{cx}" y="27" width="16" height="33" fill="{GREEN}"/>
<text x="38" y="106" font-family="{FONT}" font-size="17" fill="{MUTED}">{esc(meta)}</text>
<text x="962" y="58" text-anchor="end" font-family="{FONT}" font-size="16" fill="{BLUE}">{esc(right)}</text>
<text x="962" y="86" text-anchor="end" font-family="{FONT}" font-size="12.5" fill="{MUTED}">github.com/{esc(u['login'])}</text>
<line x1="36" y1="128" x2="964" y2="128" stroke="{BORDER}" stroke-width="1" stroke-dasharray="3 6"/>
"""
    return svg(1000, 150, body)


def render_about(u, stars, avatar_b64, avatar_mime):
    meta = []
    if u["location"]:
        meta.append(u["location"])
    if u["company"]:
        meta.append(u["company"])
    meta.append(f"{u['followers']} followers")
    meta.append(f"{u['public_repos']} repositories")
    meta.append(f"★ {stars} stars")
    meta_line = "  ·  ".join(meta)
    avatar = ""
    if avatar_b64:
        avatar = (
            f'<rect x="868" y="36" width="100" height="100" rx="4" fill="none" stroke="{TEXT}" stroke-width="3"/>'
            f'<image x="872" y="40" width="92" height="92" preserveAspectRatio="xMidYMid slice" href="data:{avatar_mime};base64,{avatar_b64}"/>'
        )
    body = f"""
<rect x="0" y="0" width="1000" height="240" rx="16" fill="{CARD}" stroke="{BORDER}"/>
<text x="40" y="55" font-family="{FONT}" font-size="19" font-weight="bold" letter-spacing="4" fill="{GREEN}">&gt; ABOUT</text>
<text x="38" y="122" font-family="{FONT}" font-size="44" font-weight="bold" fill="{TEXT}">{esc(u['name'])}</text>
<text x="38" y="164" font-family="{FONT}" font-size="19" fill="{TEXT}">Software engineer. Working on goble right now.</text>
<text x="38" y="208" font-family="{FONT}" font-size="15.5" fill="{MUTED}">{esc(meta_line)}</text>
{avatar}
"""
    return svg(1000, 240, body)


def render_stats(stats):
    cols = [
        (fmt_num(stats["commits"]), "COMMITS"),
        (fmt_num(stats["prs"]), "PULL REQS"),
        (fmt_num(stats["stars"]), "STARS"),
        (fmt_num(stats["streak"]), "BEST STREAK"),
    ]
    body = f'<rect x="0" y="0" width="1000" height="150" rx="16" fill="{CARD}" stroke="{BORDER}"/>'
    for i, (val, label) in enumerate(cols):
        cx = 125 + i * 250
        if i:
            body += f'<line x1="{cx - 125}" y1="34" x2="{cx - 125}" y2="116" stroke="#21262d" stroke-width="1"/>'
        body += (
            f'<text x="{cx}" y="86" text-anchor="middle" font-family="{FONT}" font-size="44" font-weight="bold" fill="{TEXT}">{esc(val)}</text>'
            f'<text x="{cx}" y="118" text-anchor="middle" font-family="{FONT}" font-size="14.5" letter-spacing="3" fill="{MUTED}">{esc(label)}</text>'
        )
    return svg(1000, 150, body)


def render_projects_title():
    body = f"""
<text x="36" y="40" font-family="{FONT}" font-size="22" font-weight="bold" letter-spacing="5" fill="{GREEN}">&gt; PROJECTS</text>
<line x1="250" y1="35" x2="964" y2="35" stroke="{BORDER}" stroke-width="1.5" stroke-dasharray="5 7"/>
"""
    return svg(1000, 60, body)


def render_project(repo):
    name = repo["name"]
    desc = repo["description"] or ""
    lang = repo["language"] or ""
    stars = repo["stars"]
    color, bg = LANG_COLORS.get(lang, (BLUE, "#15202b"))
    lines = wrap(desc, 42)[:2]
    if len(wrap(desc, 42)) > 2 and lines:
        lines[-1] = lines[-1][:40].rstrip() + "…"
    title_size = 21 if len(name) <= 12 else 18
    desc_svg = "".join(
        f'<text x="132" y="{92 + i * 20}" font-family="{FONT}" font-size="12.5" fill="{MUTED}">{esc(t)}</text>'
        for i, t in enumerate(lines)
    )
    lang_w = len(lang) * 6.4
    body = f"""
<rect x="0" y="0" width="480" height="170" rx="14" fill="{CARD}" stroke="{BORDER}"/>
<rect x="22" y="32" width="96" height="96" rx="6" fill="#0d1117" stroke="{BORDER}"/>
{pattern(repo["full"], color, 26, 36)}
<text x="132" y="60" font-family="{FONT}" font-size="{title_size}" font-weight="bold" fill="{TEXT}">{esc(name)}</text>
{desc_svg}
<text x="132" y="150" font-family="{FONT}" font-size="13" fill="{MUTED}">★ {stars}</text>
<rect x="{456 - lang_w - 14:.1f}" y="141" width="8" height="8" rx="2" fill="{color}"/>
<text x="456" y="150" text-anchor="end" font-family="{FONT}" font-size="12.5" fill="{MUTED}">{esc(lang)}</text>
"""
    return svg(480, 170, body)


# --------------------------------------------------------------------------- #
# README
# --------------------------------------------------------------------------- #
def logs_block(commits):
    if not commits:
        body = "$ git log --oneline -8\n(no recent commits)"
        return "```sh\n" + body + "\n```"
    lines = ["```sh", "$ git log --oneline -8"]
    for c in commits[:8]:
        short = c["sha"][:7]
        repo = c["repo"].split("/")[-1][:13].ljust(13)
        msg = c["msg"].replace("`", "'").strip()
        if len(msg) > 52:
            msg = msg[:51].rstrip() + "…"
        lines.append(f"{short}  {repo} {msg}")
    lines.append("```")
    return "\n".join(lines)


def scene_version(root="."):
    p = os.path.join(root, "assets", "scene.svg")
    try:
        return hashlib.sha1(open(p, "rb").read()).hexdigest()[:8]
    except Exception:
        return "1"


def readme_html(u, stats, projects, commits, scene_ver="1"):
    proj_cards = ""
    for i in range(0, len(projects), 2):
        pair = projects[i : i + 2]
        row = " ".join(
            f'<a href="{p["url"]}"><img src="assets/projects/{p["name"]}.svg" alt="{esc(p["name"])}" width="48%"></a>'
            for p in pair
        )
        proj_cards += row + ("<br>\n" if i + 2 < len(projects) else "\n")
    return f"""<!-- generated by scripts/generate.py -->
<div align="center">
  <img src="assets/scene.svg?v={scene_ver}" alt="TUCEAN — cozy programmer room, latest commits on the monitor" width="100%">
</div>

<div align="center">
  <img src="assets/about.svg" alt="About Tucean" width="100%">
</div>

<div align="center">
  <img src="assets/stats.svg" alt="Commits {stats['commits']} · Pull requests {stats['prs']} · Stars {stats['stars']} · Best streak {stats['streak']}" width="100%">
</div>

<div align="center">
  <img src="assets/projects-title.svg" alt="Projects" width="100%">
</div>

<p align="center">
{proj_cards}
</p>
"""


def update_logs_only(readme_path):
    commits = fetch_commits(12)
    if not commits:
        print("no commits fetched; leaving latest logs unchanged")
        return
    block = f"{LOGS_START}\n{logs_block(commits)}\n{LOGS_END}"
    src = open(readme_path, encoding="utf-8").read()
    new = re.sub(re.escape(LOGS_START) + r".*?" + re.escape(LOGS_END), lambda m: block, src, flags=re.S)
    if new != src:
        open(readme_path, "w", encoding="utf-8").write(new)
        print("logs updated")
    else:
        print("logs unchanged")


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--logs-only", action="store_true")
    ap.add_argument("--root", default=".")
    args = ap.parse_args()
    root = args.root
    readme_path = os.path.join(root, "README.md")

    if args.logs_only:
        update_logs_only(readme_path)
        return

    os.makedirs(os.path.join(root, "assets", "projects"), exist_ok=True)
    u = fetch_user()
    stars = fetch_own_stars()
    stats = fetch_contrib()
    stats["stars"] = stars
    projects = fetch_projects()
    commits = fetch_commits(12)
    avatar_b64, avatar_mime = fetch_avatar()

    files = {
        "assets/about.svg": render_about(u, stars, avatar_b64, avatar_mime),
        "assets/stats.svg": render_stats(stats),
        "assets/projects-title.svg": render_projects_title(),
    }
    for p in projects:
        files[f"assets/projects/{p['name']}.svg"] = render_project(p)

    for rel, content in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)

    with open(readme_path, "w", encoding="utf-8") as f:
        f.write(readme_html(u, stats, projects, commits, scene_version(root)))

    print("generated", len(files), "svgs + README")
    print("stats", stats, "projects", [p["name"] for p in projects], "commits", len(commits))


if __name__ == "__main__":
    main()
