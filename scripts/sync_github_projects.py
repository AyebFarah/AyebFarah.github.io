#!/usr/bin/env python3
"""Build portfolio pages from public GitHub repositories.

Reads the GitHub handle from _config.yml, skips repos already written up in
_projects/, and writes the rest into _github_projects/ for Jekyll. Hand-written
project pages are never overwritten.

A repo is included when it is public, not a fork, not archived, and has a
description or a README. Names listed in _data/portfolio_sync.yml are skipped.

The text shown on the site is not this GitHub description. English and French
summaries, titles, and categories live in _data/project_catalog.yml. Add a row
there when a new repository should read correctly in both languages.
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "_config.yml")
EXCLUDE_PATH = os.path.join(ROOT, "_data", "portfolio_sync.yml")
CURATED_DIR = os.path.join(ROOT, "_projects")
OUTPUT_DIR = os.path.join(ROOT, "_github_projects")
API = "https://api.github.com"
README_CAP = 80_000
EXCERPT_CAP = 240
USER_AGENT = "ayebfarah-portfolio-sync"

LINK_RE = re.compile(r'(!?)\[([^\]]*)\]\(([^)\s]+)([^)]*)\)')
IMG_RE = re.compile(r'(src=["\'])([^"\']+)')


def yaml_quote(value):
    return json.dumps(value, ensure_ascii=False)


class GitHub:
    def __init__(self, token):
        self.token = token
        self.remaining = None

    def get(self, url, accept="application/vnd.github+json", raw=False):
        last_error = None
        for use_token in (True, False) if self.token else (False,):
            request = urllib.request.Request(url, headers=self._headers(accept, use_token))
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    self.remaining = response.headers.get("X-RateLimit-Remaining")
                    payload = response.read()
                    if raw:
                        return response.status, payload, response.headers
                    return response.status, payload.decode("utf-8", errors="replace"), response.headers
            except urllib.error.HTTPError as error:
                self.remaining = error.headers.get("X-RateLimit-Remaining") if error.headers else None
                detail = error.read().decode("utf-8", errors="replace")
                last_error = (error.code, detail)
                if error.code in (403, 429) and use_token:
                    continue
                if error.code == 404:
                    return 404, b"" if raw else "", error.headers
                raise SystemExit(f"GitHub API {error.code} for {url}\n{detail[:400]}") from error
        code, detail = last_error
        raise SystemExit(f"GitHub API {code} for {url}\n{detail[:400]}")

    def _headers(self, accept, use_token):
        headers = {
            "Accept": accept,
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if use_token and self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def json(self, url):
        status, body, _headers = self.get(url)
        if status == 404 or not body:
            return None
        return json.loads(body)


def read_handle():
    with open(CONFIG_PATH, encoding="utf-8") as handle:
        for line in handle:
            match = re.match(r'\s*github_handle:\s*["\']?([^"\'#\s]+)', line)
            if match:
                return match.group(1)
    raise SystemExit("github_handle is missing from _config.yml")


def read_exclude():
    if not os.path.exists(EXCLUDE_PATH):
        return set()
    names = set()
    in_list = False
    with open(EXCLUDE_PATH, encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if re.match(r"exclude:\s*$", stripped):
                in_list = True
                continue
            if in_list:
                match = re.match(r"-\s+(\S+)", stripped)
                if match:
                    names.add(match.group(1).lower())
                    continue
                in_list = False
    return names


def curated_repo_names():
    names = set()
    if not os.path.isdir(CURATED_DIR):
        return names
    for filename in os.listdir(CURATED_DIR):
        if not filename.endswith(".md"):
            continue
        path = os.path.join(CURATED_DIR, filename)
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        for match in re.finditer(r"https?://github\.com/[^/\s\"']+/([^/\s\"'#]+)", text, re.I):
            names.add(match.group(1).rstrip("."))
    return {name.lower() for name in names}


def list_repos(github, owner):
    repos = []
    page = 1
    while True:
        payload = github.json(
            f"{API}/users/{owner}/repos?per_page=100&page={page}&sort=pushed&direction=desc&type=owner"
        )
        if not payload:
            break
        repos.extend(payload)
        if len(payload) < 100:
            break
        page += 1
    return repos


def decode_readme(raw):
    """Turn README bytes into markdown. Some repos are UTF-16 or contain NULs."""
    if not raw:
        return ""
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        text = raw.decode("utf-16", errors="replace")
    elif raw.count(0) > max(8, len(raw) // 8):
        odd = raw[1::2].count(0)
        even = raw[0::2].count(0)
        encoding = "utf-16-le" if odd > even else "utf-16-be"
        text = raw.decode(encoding, errors="replace")
    else:
        text = raw.decode("utf-8-sig", errors="replace")
    text = text.replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        return ""
    bad = text.count("\ufffd")
    printable = sum(1 for char in text if char.isprintable() or char in "\n\t")
    if bad > max(4, len(text) // 40) or printable / len(text) < 0.9:
        return ""
    return text


def readme_text(github, owner, repo):
    status, body, _headers = github.get(
        f"{API}/repos/{owner}/{repo}/readme",
        accept="application/vnd.github.raw",
        raw=True,
    )
    if status == 404:
        return ""
    return decode_readme(body)


def language_tags(github, owner, repo, primary, fetch_languages):
    tags = []
    if fetch_languages and github.remaining not in ("0", "1"):
        payload = github.json(f"{API}/repos/{owner}/{repo}/languages") or {}
        total = sum(payload.values()) or 1
        ranked = sorted(payload.items(), key=lambda item: item[1], reverse=True)
        for name, size in ranked:
            if len(tags) >= 4:
                break
            if size / total < 0.02 and tags:
                continue
            tags.append(name)
    if primary and primary not in tags:
        tags.insert(0, primary)
    return tags[:4]


def title_from_name(name):
    words = []
    for part in re.split(r"[-_]+", name):
        if not part:
            continue
        if part.isupper() or part[:1].isdigit() or part.lower() != part:
            words.append(part)
        else:
            words.append(part[:1].upper() + part[1:])
    return " ".join(words) or name


def plain_excerpt(text):
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    kept = []
    for line in text.splitlines():
        stripped = re.sub(r"^[#>*\-\d.\s]+", "", line).strip()
        if not stripped:
            if kept:
                break
            continue
        if stripped.startswith(("!", "<", "[!", "|")):
            continue
        if re.match(r"^(base[_\s]?url\b|https?://)", stripped, re.I):
            continue
        if stripped.startswith("[") and "](" in stripped and stripped.endswith(")"):
            continue
        kept.append(stripped)
        if len(" ".join(kept)) > EXCERPT_CAP:
            break
    excerpt = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", " ".join(kept))
    excerpt = re.sub(r"[*_`>#]", "", excerpt)
    excerpt = re.sub(r"\s+", " ", excerpt).strip()
    if len(excerpt) > EXCERPT_CAP:
        excerpt = excerpt[: EXCERPT_CAP - 1].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
    return excerpt


def rewrite_relative(markdown, owner, repo, branch):
    raw_base = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/"
    blob_base = f"https://github.com/{owner}/{repo}/blob/{branch}/"

    def absolute(url, images):
        if re.match(r"^(https?:|mailto:|#)", url):
            return url
        path = url[1:] if url.startswith("/") else url
        while path.startswith("./"):
            path = path[2:]
        return (raw_base if images else blob_base) + path

    def link_sub(match):
        bang, text, url, rest = match.groups()
        return f"{bang}[{text}]({absolute(url, bool(bang))}{rest})"

    def img_sub(match):
        return match.group(1) + absolute(match.group(2), True)

    return IMG_RE.sub(img_sub, LINK_RE.sub(link_sub, markdown))


def strip_leading_h1(markdown):
    lines = markdown.lstrip("\n").splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
        while lines and not lines[0].strip():
            lines.pop(0)
    return "\n".join(lines).strip()


def protect_liquid(markdown):
    guarded = markdown.replace("{% endraw %}", "{% endraw %}{{ '{% endraw %}' }}{% raw %}")
    return "{% raw %}\n" + guarded + "\n{% endraw %}\n"


def render_page(repo, excerpt, tags, body):
    pushed = (repo.get("pushed_at") or "")[:10]
    lines = [
        "---",
        f"title: {yaml_quote(title_from_name(repo['name']))}",
        "featured: false",
        f"order: {repo['_order']}",
        f"github: {yaml_quote(repo['html_url'])}",
        f"synced: true",
    ]
    if repo.get("homepage"):
        lines.append(f"homepage: {yaml_quote(repo['homepage'])}")
    if pushed:
        lines.append(f"flag: {yaml_quote('Updated ' + pushed)}")
    if tags:
        lines.append(f"tags: {yaml_quote(tags)}")
    lines.append(f"excerpt: {yaml_quote(excerpt)}")
    lines.append("---")
    lines.append("")
    lines.append(body.rstrip())
    lines.append("")
    return "\n".join(lines)


def include_repo(repo, owner, excluded, curated):
    name = repo["name"]
    if repo.get("fork") or repo.get("archived") or repo.get("private"):
        return False
    if name.lower() == owner.lower() or name.lower().endswith(".github.io"):
        return False
    if name.lower() in excluded or name.lower() in curated:
        return False
    return True


def main():
    owner = read_handle()
    excluded = read_exclude()
    curated = curated_repo_names()
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    github = GitHub(token)

    repos = [repo for repo in list_repos(github, owner) if include_repo(repo, owner, excluded, curated)]
    fetch_languages = github.remaining is None or int(github.remaining) >= len(repos) * 2 + 5

    pages = []
    order = 10
    for repo in repos:
        readme = readme_text(github, owner, repo["name"])
        description = (repo.get("description") or "").strip()
        if not description and len(readme.strip()) < 40:
            continue
        excerpt = description or plain_excerpt(readme)
        if not excerpt:
            continue
        tags = language_tags(github, owner, repo["name"], repo.get("language"), fetch_languages)
        details = strip_leading_h1(rewrite_relative(readme, owner, repo["name"], repo.get("default_branch") or "HEAD"))
        if details:
            body = protect_liquid(details[:README_CAP])
        else:
            body = description
        repo["_order"] = order
        order += 1
        pages.append((repo["name"], render_page(repo, excerpt, tags, body)))

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    for filename in os.listdir(OUTPUT_DIR):
        if filename.endswith(".md"):
            os.remove(os.path.join(OUTPUT_DIR, filename))
    for name, content in pages:
        path = os.path.join(OUTPUT_DIR, f"{name}.md")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    print(f"Wrote {len(pages)} project pages to _github_projects/ (skipped {len(curated)} hand-written).")
    if not fetch_languages:
        print("Skipped per-repo language lists because the GitHub rate limit was low.", file=sys.stderr)


if __name__ == "__main__":
    main()
