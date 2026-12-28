"""Render the language card: lines added in my own commits, by language and time window.

Counts every non-fork repo the local gh login can read under my account, plus the
organizations in PROFILE_ORGS (space separated). Only combined totals are published.
"""
import os
import re
import shutil
import subprocess
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

OWNER = "gamenerds"
AUTHORS = {"gamenerds", "Game Nerds", "Alex Novosad", 'Alex "Sasha" Novosad'}
CACHE = Path.home() / "Library/Caches/gamenerds-profile"
DAY = 86400
# Days ago, from and up to. The windows do not overlap, and together cover a year.
WINDOWS = {"Past 60 days": (60, 0), "305 days before that": (365, 60)}
TOP = 5  # per window; the rest are totalled under Other

EXTENSIONS = {
    "Blood": "blood", "WGSL": "wgsl", "Solidity": "sol",
    "Python": "py pyi", "Swift": "swift", "TypeScript": "ts tsx mts cts",
    "JavaScript": "js jsx mjs cjs", "Rust": "rs", "Go": "go", "Move": "move",
    "Objective-C": "m mm h", "C#": "cs", "C": "c", "C++": "cpp cc cxx hpp",
    "HTML": "html htm", "CSS": "css scss sass less", "Shell": "sh bash zsh",
    "Ruby": "rb", "Kotlin": "kt kts", "Java": "java", "Vue": "vue",
    "Svelte": "svelte", "Astro": "astro", "SQL": "sql", "Lua": "lua",
    "Metal": "metal", "GLSL": "glsl vert frag", "HLSL": "hlsl shader cginc",
}
LANGUAGE = {ext: lang for lang, exts in EXTENSIONS.items() for ext in exts.split()}
VENDORED = re.compile(
    # Dependencies
    r"(^|/)(node_modules|bower_components|vendor|third_party|External|Pods|Carthage|libs|htmx"
    r"|\.venv|venv|site-packages|MagicalRecord|Mantle"
    # Build output, generated code, bundled assets and translations
    r"|dist|build|Build|\.build|DerivedData|target|out|coverage|\.next|\.nuxt|\.output|\.svelte-kit"
    r"|typechain|typechain-types|generated|artifacts|TemplateData|Resources|locales)/"
    r"|\.min\.(js|css)$|\.framework/|\.d\.ts$"
    # Single third-party files
    r"|(^|/)(wallet\.js|(Modified)?StyledPageControl\.[hm]|UIImage\+ImageEffects\.[hm])$"
)

THEMES = {
    "light": dict(bg="#ffffff", border="#d1d9e0", ink="#191919", muted="#666666", track="#efefef", bar="#257de0"),
    "dark": dict(bg="#0d1117", border="#3d444d", ink="#efefef", muted="#9c9c9c", track="#21262d", bar="#338ced"),
}


def run(*cmd):
    result = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    if result.returncode:
        raise RuntimeError(f"{' '.join(cmd[:3])} failed")
    return result.stdout


def list_repos():
    repos = []
    for owner in [OWNER, *os.environ.get("PROFILE_ORGS", "").split()]:
        repos += run("gh", "repo", "list", owner, "--source", "--limit", "1000",
                     "--json", "nameWithOwner,isEmpty",
                     "--jq", ".[] | select(.isEmpty | not) | .nameWithOwner").split()
    return [repo for repo in repos if repo != f"{OWNER}/{OWNER}"]


def parse_log(log):
    """Yield (commit, author timestamp, path, lines added, blob, is new file) for each file in my commits.

    Expects oldest commits first. A file created again at a path that already existed was
    carried over from another branch or restored, so only its first creation counts.
    """
    mine, when, commit = False, 0, ""
    existed, change = set(), {}
    for line in log.splitlines():
        if line.startswith("\x01"):
            when, author, commit = line[1:].split("\x02")
            mine, when = author in AUTHORS, int(when)
            change = {}
        elif line.startswith(":"):
            meta, path = line.split("\t")[:2]
            blob, status = meta.split()[3:5]
            if status == "A":
                change[path] = (blob, "recreated" if path in existed else "created")
                existed.add(path)
            else:
                change[line.split("\t")[-1]] = (blob, "edited")
        elif mine and line:
            added, _, path = line.split("\t", 2)
            blob, kind = change.get(path, (None, "edited"))
            if added != "-" and kind != "recreated":
                yield commit, when, path.rstrip('}"'), int(added), blob, kind == "created"


def drop_copies(rows):
    """Skip new files whose exact content was already committed, such as a package copied between repos."""
    seen = set()
    for when, lang, added, blob, created in sorted(rows, key=lambda row: row[0]):
        if not (created and blob in seen):
            yield when, lang, added
        seen.add(blob)


def sync(repo):
    """Clone the repo into the cache, or fetch what is new, and leave FETCH_HEAD at its default branch."""
    path = CACHE / repo
    if not path.exists():
        partial = path.with_name(path.name + ".partial")
        shutil.rmtree(partial, ignore_errors=True)
        run("gh", "repo", "clone", repo, str(partial), "--", "--bare", "--single-branch")
        partial.rename(path)
    run("git", "-C", str(path), "fetch", "-q", "origin", "HEAD")
    return str(path)


def additions(repo):
    log = run("git", "-C", sync(repo), "log", "FETCH_HEAD", "--reverse", "--no-merges", "-M",
              "--raw", "--no-abbrev", "--numstat", "--format=%x01%at%x02%an%x02%H")
    return {(commit, file): (when, LANGUAGE[ext], added, blob, created)
            for commit, when, file, added, blob, created in parse_log(log)
            if (ext := file.rpartition(".")[2].lower()) in LANGUAGE and not VENDORED.search(file)}


def tally(rows, now):
    totals = {name: Counter() for name in WINDOWS}
    for when, lang, added in rows:
        for name, (start, end) in WINDOWS.items():
            if end * DAY <= max(0, now - when) < start * DAY:
                totals[name][lang] += added
    return totals


def percent(share):
    return "&lt;1%" if share < 0.01 else f"{share:.0%}"


def top_languages(counts):
    ranked = counts.most_common()
    rest = sum(count for _, count in ranked[TOP:])
    return ranked[:TOP] + ([("Other", rest)] if rest else [])


def render(totals, theme):
    label, bar, row, top = 94, 240, 26, 92
    height = top + row * (TOP + 1) + 10
    c = THEMES[theme]
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="840" height="{height}" viewBox="0 0 840 {height}" role="img" aria-labelledby="t">',
        '<title id="t">Top languages by share of lines added: past 60 days, and the 305 days before that</title>',
        f'<style>text{{font:13px -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;fill:{c["ink"]}}}'
        f'.m{{fill:{c["muted"]};font-size:12px}}.h{{font-weight:600}}</style>',
        f'<rect x=".5" y=".5" width="839" height="{height - 1}" rx="6" fill="{c["bg"]}" stroke="{c["border"]}"/>',
        '<text class="h" x="20" y="30" style="font-size:15px">Languages</text>',
        '<text class="m" x="820" y="30" text-anchor="end">share of lines added in my commits</text>',
    ]
    for left, (name, counts) in zip((20, 440), totals.items()):
        x, total = left + label, counts.total()
        out.append(f'<text class="h" x="{left}" y="66">{name}</text>')
        out.append(f'<text class="m" x="{x + bar}" y="66" text-anchor="end">{total:,} lines</text>')
        for i, (lang, count) in enumerate(top_languages(counts)):
            y, share = top + i * row, count / total
            out.append(f'<text x="{left}" y="{y + 9}">{lang}</text>')
            out.append(f'<rect x="{x}" y="{y}" width="{bar}" height="8" rx="4" fill="{c["track"]}"/>')
            out.append(f'<rect x="{x}" y="{y}" width="{max(4, share * bar):.1f}" height="8" rx="4" fill="{c["bar"]}"/>')
            out.append(f'<text class="m" x="{x + bar + 10}" y="{y + 8}">{percent(share)}</text>')
    return "\n".join([*out, "</svg>", ""])


def main():
    with ThreadPoolExecutor(6) as pool:
        # Keyed by commit and file, so history copied between repos counts once.
        rows = {}
        for repo_rows in pool.map(additions, list_repos()):
            rows.update(repo_rows)
    if not rows:
        raise SystemExit("no commits matched, keeping the existing card")
    totals = tally(list(drop_copies(rows.values())), time.time())
    for theme in THEMES:
        Path(f"languages-{theme}.svg").write_text(render(totals, theme))
    for name, counts in totals.items():
        print(name, dict(counts.most_common()))


if __name__ == "__main__":
    main()
