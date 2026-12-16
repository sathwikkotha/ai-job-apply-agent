"""Markdown and eye-catching Gmail HTML formatters for the Daily AI Engineer Job Digest."""

from html import escape

from job_agent.models import FitAssessment, JobPosting


def split_action_groups(career_links: list) -> tuple[list, list]:
    """Separate link-only LinkedIn feed posts (e.g. Google Forms) from ATS/startup boards."""
    post_links = [m for m in career_links if m.posting.source == "linkedin_post"]
    board_links = [m for m in career_links if m.posting.source != "linkedin_post"]
    return post_links, board_links


def format_digest_markdown(
    run_date_ist: str,
    drafts: list,
    career_links: list,
    rejected_stage2: list,
    stats: dict,
) -> str:
    post_links, board_links = split_action_groups(career_links)
    lines = [
        f"# Daily AI Engineer Job Digest ({run_date_ist} IST)",
        "",
        f"- Scraped: **{stats['scraped']}** | Stage-1 Passed: **{stats['prefiltered']}** "
        f"| Matches (Score >= {stats['min_fit_score']}): **{len(drafts) + len(career_links)}**",
        f"- 1) Gmail Drafts (Email Posts): **{len(drafts)}** | "
        f"2) Google Forms & Post Links: **{len(post_links)}** | "
        f"3) ATS/Startup Roles: **{len(board_links)}** | "
        f"4) Skipped (Audit): **{len(rejected_stage2)}**",
        "",
        "## 1. Gmail Drafts Ready to Send (Email Posts)",
        "",
    ]
    if not drafts:
        lines.append("_No email-based LinkedIn hiring posts matched today._")
    for idx, m in enumerate(drafts, start=1):
        company = m.posting.company or "LinkedIn Post"
        lines.extend(
            [
                f"### {idx}. [{m.assessment.fit_score}/10] {m.posting.title} — {company}",
                f"- **To:** `{m.assessment.target_email}` | **Subject:** {m.assessment.draft_subject}",
                f"- **Why:** {m.assessment.reason}",
                f"- **Post URL:** {m.posting.url}",
                "",
            ]
        )

    lines.extend(["## 2. Google Forms & Direct Post Links", ""])
    if not post_links:
        lines.append("_No form/link-based LinkedIn hiring posts matched today._")
    for idx, m in enumerate(post_links, start=1):
        apply_link = m.posting.apply_url or m.posting.url
        company = m.posting.company or "LinkedIn Post"
        lines.extend(
            [
                f"### {idx}. [{m.assessment.fit_score}/10] {m.posting.title} — {company}",
                f"- **Form / Apply Link:** {apply_link}",
                f"- **Original Post:** {m.posting.url}",
                f"- **Why:** {m.assessment.reason}",
                f"- **Ready-to-Paste Answer:** {m.assessment.career_form_blurb}",
                "",
            ]
        )

    lines.extend(["## 3. Core AI Startup & ATS Openings", ""])
    if not board_links:
        lines.append("_No ATS/startup openings matched today._")
    for idx, m in enumerate(board_links, start=1):
        apply_link = m.posting.apply_url or m.posting.url
        loc_label = m.posting.location or "Unspecified"
        lines.extend(
            [
                f"### {idx}. [{m.assessment.fit_score}/10] {m.posting.title} — {m.posting.company} ({loc_label})",
                f"- **Source:** `{m.posting.source}` | **Posted:** `{m.posting.posted_text or 'Today'}`",
                f"- **Apply Link:** {apply_link}",
                f"- **Why:** {m.assessment.reason}",
                f"- **Ready-to-Paste Answer:** {m.assessment.career_form_blurb}",
                "",
            ]
        )

    if rejected_stage2:
        lines.extend(["## 4. Skipped by AI Screener (Quick Sanity Check)", ""])
        for m in rejected_stage2:
            lines.append(
                f"- **[{m.assessment.fit_score}/10]** {m.posting.title} ({m.posting.url}) — {m.assessment.reason}"
            )
        lines.append("")
    return "\n".join(lines)


def _score_badge(score: int) -> str:
    if score >= 8:
        bg, fg = "#dcfce7", "#166534"
    elif score >= 7:
        bg, fg = "#dbeafe", "#1e40af"
    else:
        bg, fg = "#f1f5f9", "#475569"
    return (
        f'<span style="display:inline-block;padding:3px 9px;border-radius:999px;'
        f'background:{bg};color:{fg};font-weight:700;font-size:12px;">{score}/10</span>'
    )


def _render_apply_card(idx: int, p: JobPosting, a: FitAssessment, btn_color: str, btn_label: str) -> str:
    apply_link = escape(p.apply_url or p.url, quote=True)
    post_link = escape(p.url, quote=True)
    loc = escape(p.location or "India / Unspecified")
    source_tag = escape(p.source.replace("ats_", "").upper())
    company = escape(p.company or "LinkedIn Post")
    title = escape(p.title)
    reason = escape(a.reason)
    blurb = escape(a.career_form_blurb)
    extra_post = (
        f' &nbsp;&middot;&nbsp; <a href="{post_link}" '
        'style="color:#475569;text-decoration:underline;">Original Post</a>'
        if p.apply_url and p.apply_url != p.url
        else ""
    )
    badge = _score_badge(a.fit_score)
    pill_css = (
        "display:inline-block;padding:2px 8px;border-radius:999px;"
        "background:#f1f5f9;color:#334155;font-size:11px;font-weight:600;"
    )
    card_css = "border:1px solid #e2e8f0;border-radius:10px;padding:14px 16px;margin-bottom:12px;background:#ffffff;"
    btn_css = (
        f"display:inline-block;background:{btn_color};color:#ffffff;"
        "text-decoration:none;padding:7px 14px;border-radius:6px;font-weight:600;"
    )
    return (
        f'<div style="{card_css}">'
        f'<div style="margin-bottom:6px;">{badge} <span style="{pill_css}">{source_tag}</span> '
        f'<span style="font-size:12px;color:#64748b;">{loc}</span></div>'
        f'<div style="font-size:16px;font-weight:700;color:#0f172a;margin-bottom:4px;">'
        f'{idx}. {title} — <span style="color:#334155;">{company}</span></div>'
        f'<div style="font-size:13px;color:#334155;margin:6px 0;">'
        f"<strong>Why you match:</strong> {reason}</div>"
        f'<div style="background:#f8fafc;border-left:3px solid {btn_color};'
        f'padding:8px 10px;margin:8px 0;font-size:13px;color:#1e293b;">'
        f"<strong>Copy-Paste Answer:</strong> {blurb}</div>"
        f'<div style="margin-top:10px;font-size:13px;">'
        f'<a href="{apply_link}" style="{btn_css}">{escape(btn_label)}</a>{extra_post}</div>'
        f"</div>"
    )


def _render_draft_card(idx: int, p: JobPosting, a: FitAssessment) -> str:
    post_link = escape(p.url, quote=True)
    badge = _score_badge(a.fit_score)
    company = escape(p.company or "LinkedIn Post")
    card_css = "border:1px solid #bbf7d0;border-radius:10px;padding:14px 16px;margin-bottom:12px;background:#f0fdf4;"
    pill_css = (
        "display:inline-block;padding:2px 8px;border-radius:999px;"
        "background:#dcfce7;color:#166534;font-size:11px;font-weight:600;"
    )
    code_css = "background:#ffffff;padding:2px 6px;border-radius:4px;border:1px solid #cbd5e1;"
    btn_css = (
        "display:inline-block;background:#16a34a;color:#ffffff;"
        "text-decoration:none;padding:7px 14px;border-radius:6px;font-weight:600;"
    )
    return (
        f'<div style="{card_css}">'
        f'<div style="margin-bottom:6px;">{badge} <span style="{pill_css}">GMAIL DRAFT READY</span></div>'
        f'<div style="font-size:16px;font-weight:700;color:#0f172a;margin-bottom:6px;">'
        f'{idx}. {escape(p.title)} — <span style="color:#334155;">{company}</span></div>'
        f'<div style="font-size:13px;color:#0f172a;margin-bottom:4px;">'
        f'<strong>To:</strong> <code style="{code_css}">{escape(a.target_email)}</code></div>'
        f'<div style="font-size:13px;color:#334155;margin-bottom:4px;">'
        f"<strong>Subject:</strong> {escape(a.draft_subject)}</div>"
        f'<div style="font-size:13px;color:#334155;margin-bottom:8px;">'
        f"<strong>Why you match:</strong> {escape(a.reason)}</div>"
        f'<div style="font-size:12px;color:#166534;">'
        f'<a href="https://mail.google.com/mail/u/0/#drafts" style="{btn_css}">Open Gmail Drafts</a>'
        f' &nbsp;&middot;&nbsp; <a href="{post_link}" '
        f'style="color:#166534;text-decoration:underline;">View LinkedIn Post</a>'
        f"</div></div>"
    )


def _kpi_cell(count: int, label: str, color: str, border_left: bool = True) -> str:
    border = "border-left:1px solid #e2e8f0;" if border_left else ""
    return (
        f'<td style="width:25%;{border}">'
        f'<div style="font-size:20px;font-weight:800;color:{color};">{count}</div>'
        f'<div style="font-size:11px;color:#475569;font-weight:600;">{label}</div></td>'
    )


def _section_heading(title: str, color: str, border_color: str, margin_top: int = 24) -> str:
    return (
        f'<h2 style="font-size:16px;color:{color};border-bottom:2px solid {border_color};'
        f'padding-bottom:6px;margin-top:{margin_top}px;">{title}</h2>'
    )


def format_digest_html(
    run_date_ist: str,
    drafts: list,
    career_links: list,
    rejected_stage2: list,
    stats: dict,
) -> str:
    post_links, board_links = split_action_groups(career_links)
    empty_css = "color:#64748b;font-size:13px;"

    draft_cards = (
        "".join(_render_draft_card(i, m.posting, m.assessment) for i, m in enumerate(drafts, 1))
        or f'<p style="{empty_css}">No email-based LinkedIn hiring posts matched today.</p>'
    )
    post_link_cards = (
        "".join(
            _render_apply_card(i, m.posting, m.assessment, "#2563eb", "Open Form / Apply ->")
            for i, m in enumerate(post_links, 1)
        )
        or f'<p style="{empty_css}">No Google Form or link-only posts matched today.</p>'
    )
    board_cards = (
        "".join(
            _render_apply_card(i, m.posting, m.assessment, "#4f46e5", "Apply on ATS ->")
            for i, m in enumerate(board_links, 1)
        )
        or f'<p style="{empty_css}">No ATS/startup board openings matched today.</p>'
    )

    skipped_html = ""
    if rejected_stage2:
        rows = "".join(
            f'<li style="margin-bottom:6px;font-size:12px;color:#475569;">'
            f"{_score_badge(m.assessment.fit_score)} "
            f'<a href="{escape(m.posting.url, quote=True)}" '
            f'style="color:#334155;font-weight:600;text-decoration:none;">{escape(m.posting.title)}</a>'
            f" — {escape(m.assessment.reason)}</li>"
            for m in rejected_stage2
        )
        skipped_html = (
            _section_heading(
                f"4. Skipped by AI Screener ({len(rejected_stage2)}) — Quick Sanity Check",
                "#475569",
                "#cbd5e1",
            )
            + f'<ul style="padding-left:18px;margin-top:8px;">{rows}</ul>'
        )

    kpis = (
        _kpi_cell(len(drafts), "GMAIL DRAFTS", "#16a34a", border_left=False)
        + _kpi_cell(len(post_links), "FORMS &amp; POST LINKS", "#2563eb")
        + _kpi_cell(len(board_links), "ATS / STARTUPS", "#4f46e5")
        + _kpi_cell(len(rejected_stage2), "SKIPPED", "#64748b")
    )
    body_css = (
        "margin:0;padding:16px;background:#f1f5f9;"
        "font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Arial,sans-serif;"
    )
    wrap_css = (
        "max-width:720px;margin:0 auto;background:#ffffff;"
        "border-radius:12px;overflow:hidden;border:1px solid #e2e8f0;"
    )
    kpi_tbl_css = "background:#f8fafc;border-bottom:1px solid #e2e8f0;text-align:center;"
    return (
        f'<!DOCTYPE html><html><body style="{body_css}">'
        f'<div style="{wrap_css}">'
        '<div style="background:#0f172a;color:#ffffff;padding:20px 24px;">'
        f'<div style="font-size:20px;font-weight:700;">AI Engineer Daily Job Digest — {escape(run_date_ist)} IST</div>'
        f'<div style="font-size:13px;color:#cbd5e1;margin-top:4px;">'
        f'Scraped {stats["scraped"]} &rarr; Prefiltered {stats["prefiltered"]} '
        f'&rarr; Core AI Score &ge; {stats["min_fit_score"]}</div>'
        "</div>"
        f'<table width="100%" cellpadding="10" cellspacing="0" style="{kpi_tbl_css}"><tr>{kpis}</tr></table>'
        '<div style="padding:20px 24px;">'
        + _section_heading(f"1. Gmail Drafts Ready to Send ({len(drafts)})", "#166534", "#bbf7d0", margin_top=0)
        + draft_cards
        + _section_heading(f"2. Google Forms &amp; Post Apply Links ({len(post_links)})", "#1e40af", "#bfdbfe")
        + post_link_cards
        + _section_heading(f"3. Core AI Startup &amp; ATS Openings ({len(board_links)})", "#3730a3", "#c7d2fe")
        + board_cards
        + skipped_html
        + "</div></div></body></html>"
    )
