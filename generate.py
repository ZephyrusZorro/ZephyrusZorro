"""Render the public project showcase and refresh the repository index."""
import argparse
import html
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.request

ROOT = Path(__file__).resolve().parent


def api(path):
    token = os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN")
    if token:
        request = urllib.request.Request(
            "https://api.github.com/" + path,
            headers={
                "Authorization": "Bearer " + token,
                "Accept": "application/vnd.github+json",
                "User-Agent": "systems-lab-profile",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    try:
        result = subprocess.run(["gh", "api", path], capture_output=True, encoding="utf-8", check=True)
        return json.loads(result.stdout)
    except (FileNotFoundError, subprocess.SubprocessError):
        request = urllib.request.Request(
            "https://api.github.com/" + path,
            headers={"User-Agent": "systems-lab-profile"},
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)


def fetch_repos(username):
    repos = []
    page = 1
    while True:
        batch = api(f"users/{username}/repos?type=owner&per_page=100&page={page}")
        if not isinstance(batch, list):
            raise ValueError("GitHub did not return a repository list")
        repos.extend(batch)
        if len(batch) < 100:
            return repos
        page += 1


def public_repos(repos, username):
    return sorted(
        (r for r in repos if r.get("private") is False
         and r.get("owner", {}).get("login", "").lower() == username.lower()),
        key=lambda r: r["name"].lower(),
    )


def esc(value):
    return html.escape(str(value)).replace("|", "&#124;").replace("\n", " ")


def render(config, repos):
    visible = public_repos(repos, config["username"])
    # The curated profile lives in README.md. Refresh only the generated index.
    marker = "<!-- public-repository-index -->"
    profile = (ROOT / "README.md").read_text(encoding="utf-8-sig").split(marker, 1)[0].rstrip()
    lines = [
        profile,
        "",
        marker,
        "<details>",
        f"<summary>{len(visible)} public repositories</summary>",
        "",
        "| Repository | Description | Language |",
        "| :--- | :--- | :--- |",
    ]

    for repo in visible:
        name = repo["name"]
        note = repo.get("description") or config.get("repository_notes", {}).get(name) or "Public repository."
        if repo.get("archived"):
            note = "Archived · " + note
        language = repo.get("language") or "-"
        lines.append(f"| [{esc(name)}]({repo['html_url']}) | {esc(note)} | {esc(language)} |")

    lines.extend(["", "</details>", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repos", type=Path, help="Offline GitHub API JSON fixture")
    parser.add_argument("--output", type=Path, default=ROOT / "README.md")
    args = parser.parse_args()

    config = json.loads((ROOT / "profile.json").read_text(encoding="utf-8-sig"))
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", config["username"]):
        raise ValueError("Invalid GitHub username")

    repos = json.loads(args.repos.read_text(encoding="utf-8-sig")) if args.repos else fetch_repos(config["username"])
    content = render(config, repos)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = args.output.with_suffix(".tmp")
    temp.write_text(content, encoding="utf-8", newline="\n")
    temp.replace(args.output)
    print(f"Generated {args.output.name}: {len(public_repos(repos, config['username']))} public repos.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Generation failed; existing README preserved: {error}", file=sys.stderr)
        sys.exit(1)
