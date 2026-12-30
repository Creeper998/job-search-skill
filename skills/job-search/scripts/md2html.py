#!/usr/bin/env python3
"""Editorial-grade Markdown-to-HTML converter for ATS-friendly, non-AI-looking resumes.

Features:
- Splits `### Title | Role | Date` into left-aligned title/role + right-aligned date
- Renders Skills section (`## 专业技能` / `## Technical Skills`) as clean label-value rows (no bullets)
- Renders Education line with right-aligned date when pipe-delimited
- Keeps pure selectable text and linear DOM order for ATS-friendly text extraction
"""

import html
import re
import sys
from pathlib import Path


def render_inline(text: str) -> str:
    escaped = html.escape(text, quote=False)
    code_spans: list[str] = []

    def _save_code(m: re.Match[str]) -> str:
        code_spans.append(f"<code>{m.group(1)}</code>")
        return f"\x00CODE{len(code_spans) - 1}\x00"

    escaped = re.sub(r"`([^`]+)`", _save_code, escaped)
    escaped = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda m: f"{m.group(1)} ({m.group(2)})",
        escaped,
    )
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", escaped)

    for idx, span in enumerate(code_spans):
        escaped = escaped.replace(f"\x00CODE{idx}\x00", span)
    return escaped


def render_h3(content: str) -> str:
    parts = [p.strip() for p in content.split("|")]
    if len(parts) == 3:
        org, role, date = parts
        return (
            '<div class="entry-header">'
            '<div class="entry-main">'
            f'<span class="entry-org">{render_inline(org)}</span>'
            f'<span class="entry-role">{render_inline(role)}</span>'
            "</div>"
            f'<div class="entry-date">{render_inline(date)}</div>'
            "</div>"
        )
    if len(parts) == 2:
        left, right = parts
        return (
            '<div class="entry-header">'
            '<div class="entry-main">'
            f'<span class="entry-org">{render_inline(left)}</span>'
            "</div>"
            f'<div class="entry-date">{render_inline(right)}</div>'
            "</div>"
        )
    return f"<h3>{render_inline(content)}</h3>"


def render_skill_row(item_text: str) -> str:
    # Match **Label**：Value or **Label**: Value
    m = re.match(r"^\*\*([^*]+)\*\*\s*[：:]\s*(.+)$", item_text)
    if m:
        label, value = m.group(1).strip(), m.group(2).strip()
        return (
            '<div class="skill-row">'
            f'<div class="skill-label">{html.escape(label)}</div>'
            f'<div class="skill-value">{render_inline(value)}</div>'
            "</div>"
        )
    return f'<div class="skill-row"><div class="skill-value">{render_inline(item_text)}</div></div>'


def render_edu_row(item_text: str) -> str:
    # Match **School** | Major | Date — Details
    parts = [p.strip() for p in item_text.split("|")]
    if len(parts) >= 3:
        school = parts[0]
        major = parts[1]
        rest = " | ".join(parts[2:])
        date_part, detail_part = rest, ""
        for sep in (" — ", " – ", " - "):
            if sep in rest:
                date_part, detail_part = rest.split(sep, 1)
                break
        html_out = (
            '<div class="entry-header edu-header">'
            '<div class="entry-main">'
            f'<span class="entry-org">{render_inline(school)}</span>'
            f'<span class="entry-role">{render_inline(major)}</span>'
            "</div>"
            f'<div class="entry-date">{render_inline(date_part.strip())}</div>'
            "</div>"
        )
        if detail_part.strip():
            html_out += f'<p class="edu-detail">{render_inline(detail_part.strip())}</p>'
        return html_out
    return f"<p>{render_inline(item_text)}</p>"


def md_to_html(md_text: str) -> tuple[str, str]:
    lines = md_text.splitlines()
    out: list[str] = []
    in_ul = False
    in_skills = False
    in_edu = False
    header_p_count = 0
    in_header = False
    candidate_name = ""

    def close_ul() -> None:
        nonlocal in_ul
        if in_ul:
            out.append("</ul>")
            in_ul = False

    def close_header() -> None:
        nonlocal in_header
        if in_header:
            out.append("</header>")
            in_header = False

    for raw in lines:
        line = raw.rstrip()
        stripped = line.strip()

        if not stripped:
            close_ul()
            continue

        if stripped == "---" or stripped == "***":
            close_ul()
            close_header()
            out.append("<hr />")
            continue

        if stripped.startswith("# "):
            close_ul()
            close_header()
            candidate_name = stripped[2:].strip()
            out.append('<header class="doc-header">')
            out.append(f"<h1>{render_inline(candidate_name)}</h1>")
            in_header = True
            header_p_count = 0
            continue

        if stripped.startswith("## "):
            close_ul()
            close_header()
            title = stripped[3:].strip()
            in_skills = title in ("专业技能", "技术栈", "Technical Skills", "Tech Stack", "Skills")
            in_edu = title in ("教育背景", "Education")
            out.append(f"<h2>{render_inline(title)}</h2>")
            continue

        if stripped.startswith("##### "):
            close_ul()
            close_header()
            out.append(f"<h5>{render_inline(stripped[6:].strip())}</h5>")
            continue

        if stripped.startswith("#### "):
            close_ul()
            close_header()
            out.append(f"<h4>{render_inline(stripped[5:].strip())}</h4>")
            continue

        if stripped.startswith("### "):
            close_ul()
            close_header()
            out.append(render_h3(stripped[4:].strip()))
            continue

        if stripped.startswith("- ") or stripped.startswith("* "):
            close_header()
            item_text = stripped[2:].strip()
            if in_skills:
                close_ul()
                out.append(render_skill_row(item_text))
                continue
            if in_edu:
                close_ul()
                out.append(render_edu_row(item_text))
                continue
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{render_inline(item_text)}</li>")
            continue

        close_ul()
        if in_header:
            header_p_count += 1
            cls = "header-subtitle" if header_p_count == 1 else "header-contact"
            out.append(f'<p class="{cls}">{render_inline(stripped)}</p>')
            continue

        if stripped.startswith("技术关键词：") or stripped.startswith("Tech Keywords:"):
            sep = "：" if stripped.startswith("技术关键词：") else ":"
            label, rest = stripped.split(sep, 1)
            out.append(f'<p class="tech-keywords"><strong>{html.escape(label + sep)}</strong>{render_inline(rest)}</p>')
            continue

        out.append(f'<p class="role-summary">{render_inline(stripped)}</p>')

    close_ul()
    close_header()
    return "\n".join(out), candidate_name


def build_document(md_path: Path, css_path: Path, lang: str = "zh-CN") -> str:
    md_text = md_path.read_text(encoding="utf-8")
    css_text = css_path.read_text(encoding="utf-8")
    body_html, candidate_name = md_to_html(md_text)
    title = html.escape(candidate_name or md_path.stem)
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <style>
{css_text}
  </style>
</head>
<body>
  <main class="resume">
{body_html}
  </main>
</body>
</html>
"""


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: md2html.py <input.md> <output.html> [css_path] [lang]", file=sys.stderr)
        return 1

    md_path = Path(sys.argv[1]).resolve()
    out_path = Path(sys.argv[2]).resolve()
    css_path = (
        Path(sys.argv[3]).resolve()
        if len(sys.argv) >= 4
        else md_path.parent.parent / "assets" / "resume.css"
    )
    if not css_path.exists():
        css_path = Path(__file__).resolve().parent.parent / "assets" / "resume.css"

    lang = sys.argv[4] if len(sys.argv) >= 5 else "en"
    if not re.fullmatch(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*", lang):
        raise ValueError("invalid language tag")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(build_document(md_path, css_path, lang), encoding="utf-8")
    print(f"Generated HTML: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
