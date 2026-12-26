"""Structured Markdown verdicts shared by review evidence workflows."""

import re


def read_review_verdict(content: str, *, starts_body: bool = False) -> str | None:
    """Return the single verdict field from a structured review, if present."""
    if starts_body:
        content = "\n".join(content.splitlines())
    content = re.sub(
        r"\A---[ \t]*\n.*?^---[ \t]*(?:\n|\Z)",
        "",
        content,
        count=1,
        flags=re.MULTILINE | re.DOTALL,
    )
    if starts_body:
        body = (line.rstrip(" \t") for line in content.splitlines() if line.strip())
        if next(body, None) != "## Review Verdict":
            return None
        if not next(body, "").startswith("**Verdict:**"):
            return None

    fence = None
    in_comment = False
    in_preformatted_html = False
    in_verdict_section = False
    found_verdict_section = False
    verdicts = []

    for line in content.splitlines():
        if in_preformatted_html:
            in_preformatted_html = "</pre>" not in line.lower()
            continue
        fence_match = re.fullmatch(r" {0,3}(`{3,}|~{3,})(.*)", line)
        if fence:
            if fence_match:
                marker, suffix = fence_match.groups()
                if marker.startswith(fence) and not suffix.strip():
                    fence = None
            continue
        if in_comment:
            in_comment = "-->" not in line
            continue
        if fence_match:
            fence = fence_match[1]
            continue
        if re.match(r" {0,3}<pre(?=[ \t>]|$)", line, re.IGNORECASE):
            in_preformatted_html = "</pre>" not in line.lower()
            continue
        if "<!--" in line:
            # A comment marker inside an inline code span is literal text.
            comment_source = re.sub(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", "", line)
            _, marker, remainder = comment_source.partition("<!--")
            in_comment = bool(marker) and "-->" not in remainder
            if line.lstrip().startswith("<!--"):
                continue

        # The protocol's heading and field start at column zero. This also
        # excludes Markdown examples indented inside a list item.
        heading = re.match(r"#{1,6}(?:[ \t]+|$)", line)
        if heading:
            in_verdict_section = bool(
                re.fullmatch(r"##[ \t]+Review Verdict(?:[ \t]+#+)?[ \t]*", line)
            )
            if in_verdict_section:
                if found_verdict_section:
                    return None
                found_verdict_section = True
            continue

        if in_verdict_section:
            field = re.fullmatch(r"\*\*Verdict:\*\*(.*)", line)
            if field:
                verdicts.append(field[1].strip())

    return verdicts[0] if len(verdicts) == 1 else None


def has_approved_verdict(content: str) -> bool:
    """Check whether a review contains an unambiguous approval."""
    return read_review_verdict(content) == "APPROVED"
