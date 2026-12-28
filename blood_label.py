"""Show a Blood line count in the description of my public Blood repos until GitHub labels them itself.

GitHub has no Blood support yet (github-linguist/linguist#8427). Once a repo's own language
stats list Blood, the count is removed from its description. Run after languages.py,
which refreshes the cached clones.
"""
import json
import re

from languages import CACHE, OWNER, run

COUNT = re.compile(r"( · )?🩸 [\d,]+k? lines of Blood$")


def describe(description, lines, supported):
    base = COUNT.sub("", description)
    if supported or not lines:
        return base
    count = f"🩸 {round(lines / 1000)}k lines of Blood" if lines >= 1000 else f"🩸 {lines} lines of Blood"
    return f"{base} · {count}" if base else count


def blood_lines(repo):
    git = ("git", "-C", str(CACHE / repo))
    if ".blood\n" not in run(*git, "ls-tree", "-r", "--name-only", "FETCH_HEAD"):
        return 0
    counts = run(*git, "grep", "-c", "", "FETCH_HEAD", "--", "*.blood")
    return sum(int(line.rpartition(":")[2]) for line in counts.splitlines())


def main():
    repos = json.loads(run("gh", "repo", "list", OWNER, "--source", "--visibility", "public", "--no-archived",
                           "--limit", "1000", "--json", "nameWithOwner,description"))
    for repo in repos:
        name, old = repo["nameWithOwner"], repo["description"] or ""
        lines = blood_lines(name) if (CACHE / name).exists() else 0
        if not lines and not COUNT.search(old):
            continue
        supported = "Blood" in json.loads(run("gh", "api", f"repos/{name}/languages"))
        new = describe(old, lines, supported)
        if new != old:
            run("gh", "repo", "edit", name, "--description", new)
            print(f"{name}: {new}")


if __name__ == "__main__":
    main()
