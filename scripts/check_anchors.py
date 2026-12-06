"""Fail if a Markdown file links to a #heading that does not exist.

Usage: python scripts/check_anchors.py README.md [more.md ...]
Slugs follow GitHub's rules: lowercase, drop punctuation, spaces to hyphens,
and -1, -2 ... for repeated headings.
"""
import re
import sys

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
LINK = re.compile(r"\]\(#([^)\s]+)\)")


def slug(text):
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = text.strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def anchors(lines):
    seen = {}
    found = set()
    in_code = False
    for line in lines:
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = HEADING.match(line)
        if not m:
            continue
        base = slug(m.group(2))
        n = seen.get(base, 0)
        seen[base] = n + 1
        found.add(base if n == 0 else f"{base}-{n}")
    return found


def main(paths):
    bad = 0
    for path in paths:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
        known = anchors(lines)
        for no, line in enumerate(lines, 1):
            for target in LINK.findall(line):
                if target not in known:
                    print(f"{path}:{no}: no heading for #{target}")
                    bad += 1
    if bad:
        return 1
    print(f"All in-page links resolve ({', '.join(paths)}).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["README.md"]))
