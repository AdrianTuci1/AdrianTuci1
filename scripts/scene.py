#!/usr/bin/env python3
"""Refresh the commit log rendered on the monitor inside assets/scene.svg."""
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import generate as g  # noqa: E402

START = "<!-- SCREEN_LOGS:START -->"
END = "<!-- SCREEN_LOGS:END -->"


def block(commits):
    rows = ['    <text x="538" y="258" fill="#4af626">$ git log --oneline -6</text>']
    for i, c in enumerate(commits[:6]):
        repo = c["repo"].split("/")[-1]
        line = f"{c['sha'][:7]} {repo} {c['msg']}"
        line = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")[:36]
        rows.append(f'    <text x="538" y="{280 + i * 18}" fill="#8fa3b8">{line}</text>')
    return (
        f'{START}\n  <g font-family="Menlo, Consolas, monospace" font-size="11.5">\n'
        + "\n".join(rows)
        + f'\n  </g>\n  {END}\n'
        + '  <rect class="cursor" x="688" y="246" width="7" height="12" fill="#4af626"/>'
    )


def main():
    path = os.path.join(os.path.dirname(HERE), "assets", "scene.svg")
    src = open(path, encoding="utf-8").read()
    if START not in src or END not in src:
        print("scene markers missing; aborting")
        return
    commits = g.fetch_commits(8)
    if not commits:
        print("no commits fetched; leaving scene unchanged")
        return
    out = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda m: block(commits), src, flags=re.S)
    if out == src:
        print("scene logs unchanged")
        return
    data = out.encode("utf-8")
    open(path, "wb").write(data)
    ver = hashlib.sha1(data).hexdigest()[:8]
    readme = os.path.join(os.path.dirname(HERE), "README.md")
    r = open(readme, encoding="utf-8").read()
    r2 = re.sub(r"assets/scene\.svg\?v=[0-9a-f]+", f"assets/scene.svg?v={ver}", r)
    if r2 != r:
        open(readme, "w", encoding="utf-8").write(r2)
    print("scene logs refreshed")


if __name__ == "__main__":
    main()
