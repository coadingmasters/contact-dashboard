from __future__ import annotations

import html
import json
from urllib.parse import urlencode
from typing import Any

US_STATES = [
    ("", "Select state"),
    ("al", "Alabama"),
    ("ak", "Alaska"),
    ("az", "Arizona"),
    ("ar", "Arkansas"),
    ("ca", "California"),
    ("co", "Colorado"),
    ("ct", "Connecticut"),
    ("de", "Delaware"),
    ("fl", "Florida"),
    ("ga", "Georgia"),
    ("hi", "Hawaii"),
    ("id", "Idaho"),
    ("il", "Illinois"),
    ("in", "Indiana"),
    ("ia", "Iowa"),
    ("ks", "Kansas"),
    ("ky", "Kentucky"),
    ("la", "Louisiana"),
    ("me", "Maine"),
    ("md", "Maryland"),
    ("ma", "Massachusetts"),
    ("mi", "Michigan"),
    ("mn", "Minnesota"),
    ("ms", "Mississippi"),
    ("mo", "Missouri"),
    ("mt", "Montana"),
    ("ne", "Nebraska"),
    ("nv", "Nevada"),
    ("nh", "New Hampshire"),
    ("nj", "New Jersey"),
    ("nm", "New Mexico"),
    ("ny", "New York"),
    ("nc", "North Carolina"),
    ("nd", "North Dakota"),
    ("oh", "Ohio"),
    ("ok", "Oklahoma"),
    ("or", "Oregon"),
    ("pa", "Pennsylvania"),
    ("ri", "Rhode Island"),
    ("sc", "South Carolina"),
    ("sd", "South Dakota"),
    ("tn", "Tennessee"),
    ("tx", "Texas"),
    ("ut", "Utah"),
    ("vt", "Vermont"),
    ("va", "Virginia"),
    ("wa", "Washington"),
    ("wv", "West Virginia"),
    ("wi", "Wisconsin"),
    ("wy", "Wyoming"),
    ("dc", "District of Columbia"),
]


def h(value: Any) -> str:
    return html.escape(str(value or ""))


def fmt(value: Any) -> str:
    try:
        return f"{int(value):,}"
    except Exception:
        return "0"


def json_default(value: Any) -> Any:
    try:
        return float(value)
    except Exception:
        return str(value)


def pct(value: Any, total: Any) -> str:
    try:
        total_int = max(int(total or 0), 1)
        value_int = max(int(value or 0), 0)
        return f"{round((value_int / total_int) * 100)}%"
    except Exception:
        return "0%"


def state_options_html(selected: str = "") -> str:
    selected_value = str(selected or "").strip().lower()
    return "".join(
        f'<option value="{h(value)}"{" selected" if value == selected_value or label.lower() == selected_value else ""}>{h(label)}</option>'
        for value, label in US_STATES
    )


def city_options_html(selected: str = "") -> str:
    value = str(selected or "").strip()
    if not value:
        return '<option value="">Select city</option>'
    return f'<option value="">Select city</option><option value="{h(value)}" selected>{h(value)}</option>'


def metric_href(facet_key: str | None, facet_value: Any, filters: dict[str, Any] | None = None) -> str:
    if not facet_key:
        return ""

    params: dict[str, str] = {}
    for source_key, target_key in {
        "query": "q",
        "q": "q",
        "profession": "profession",
        "industry": "industry",
        "location": "location",
        "email_domain": "email_domain",
        "company": "company",
        "seniority": "seniority",
        "source": "source",
        "contactability": "contactability",
        "show_all": "show_all",
        "city": "city",
        "state": "state",
        "zip_code": "zip_code",
        "company_size": "company_size",
        "homeowner_status": "homeowner_status",
        "last_verified_after": "last_verified_after",
        "last_updated_after": "last_updated_after",
        "exclude_terms": "exclude_terms",
        "exclude_profession": "exclude_profession",
        "exclude_industry": "exclude_industry",
        "exclude_company": "exclude_company",
        "exclude_email_domain": "exclude_email_domain",
        "exclude_company_size": "exclude_company_size",
        "exclude_status": "exclude_status",
        "campaign_use_case": "campaign_use_case",
    }.items():
        value = (filters or {}).get(source_key)
        if value:
            params[target_key] = str(value)

    params[facet_key] = str(facet_value or "")
    return f"/dashboards?{urlencode(params)}"


def contactability_filter_value(label: Any) -> str:
    normalized = str(label or "").strip().lower().replace("+", " ").replace("&", " ")
    normalized = " ".join(normalized.replace("-", " ").split())
    values = {
        "with email": "with_email",
        "email": "with_email",
        "with phone": "with_phone",
        "with phone number": "with_phone_number",
        "phone": "with_phone",
        "no phone": "no_phone",
        "email phone": "email_phone",
        "email and phone": "email_phone",
        "email only": "with_email",
        "phone only": "with_phone",
        "with mobile": "with_mobile",
        "mobile": "with_mobile",
        "company backed": "company_backed",
        "source backed": "source_backed",
    }
    return values.get(normalized, normalized.replace(" ", "_"))


def stats_card_href(kind: str) -> str:
    params_by_kind = {
        "all": {"show_all": "1"},
        "with_email": {"contactability": "with_email"},
        "with_phone": {"contactability": "with_phone"},
        "email_phone": {"contactability": "email_phone"},
        "company_backed": {"contactability": "company_backed"},
        "source_backed": {"contactability": "source_backed"},
    }
    return f"/dashboards?{urlencode(params_by_kind.get(kind, {'show_all': '1'}))}"


def stat_visual_html(kind: str, value: Any, base_total: Any) -> str:
    try:
        total = max(int(base_total or 0), 1)
        current = max(int(value or 0), 0)
        percent = max(1, min(round((current / total) * 100), 100))
    except Exception:
        percent = 1

    if kind == "all":
        return """
        <div class="stat-viz stat-bars" aria-hidden="true">
          <span style="height:42%"></span><span style="height:68%"></span><span style="height:52%"></span>
          <span style="height:86%"></span><span style="height:61%"></span><span style="height:76%"></span>
        </div>
        """
    if kind == "with_email":
        return f"""
        <div class="stat-viz stat-ring" style="--p:{percent}%;" aria-hidden="true">
          <span>{percent}%</span>
        </div>
        """
    if kind == "with_phone":
        return """
        <div class="stat-viz stat-spark" aria-hidden="true">
          <svg viewBox="0 0 140 44" role="img">
            <path class="spark-fill" d="M0 35 C18 20 26 31 40 21 S65 7 82 20 S112 37 140 14 L140 44 L0 44 Z"></path>
            <path class="spark-line" d="M0 35 C18 20 26 31 40 21 S65 7 82 20 S112 37 140 14"></path>
          </svg>
        </div>
        """
    if kind == "email_phone":
        direct = max(8, min(percent, 100))
        secondary = max(6, min(100 - direct + 18, 76))
        return f"""
        <div class="stat-viz stat-segments" aria-hidden="true">
          <span style="width:{direct}%"></span>
          <span style="width:{secondary}%"></span>
          <span style="width:42%"></span>
        </div>
        """
    if kind == "company_backed":
        return """
        <div class="stat-viz stat-area" aria-hidden="true">
          <svg viewBox="0 0 140 46" role="img">
            <path class="area-fill" d="M0 36 L18 28 L36 32 L54 18 L72 22 L90 10 L108 16 L126 8 L140 13 L140 46 L0 46 Z"></path>
            <path class="area-line" d="M0 36 L18 28 L36 32 L54 18 L72 22 L90 10 L108 16 L126 8 L140 13"></path>
          </svg>
        </div>
        """
    return """
    <div class="stat-viz stat-pulse" aria-hidden="true">
      <span></span><span></span><span></span><span></span>
    </div>
    """


def render_distribution_html(
    rows: list[dict[str, Any]],
    base_total: int | None = None,
    facet_key: str | None = None,
    filters: dict[str, Any] | None = None,
) -> str:
    if not rows:
        return '<div class="empty">No records yet.</div>'
    usable_rows = [row for row in rows if int(row.get("total", 0) or 0) > 0]
    if not usable_rows:
        return '<div class="empty">No records yet.</div>'
    base = int(base_total or 0) or sum(int(row.get("total", 0) or 0) for row in usable_rows) or 1
    max_total = max(int(row.get("total", 0)) for row in usable_rows) or 1
    parts = []
    for row in usable_rows:
        href = metric_href(facet_key, row.get("label", ""), filters)
        attrs = (
            f' href="{h(href)}" data-facet-key="{h(facet_key)}" data-facet-value="{h(row.get("label", ""))}"'
            if href
            else ""
        )
        tag = "a" if href else "div"
        parts.append(
        f"""
        <{tag} class="metric-row metric-link"{attrs}>
          <div class="metric-head">
            <strong>{h(row.get("label", ""))}</strong>
            <span>{fmt(row.get("total", 0))} <em>{pct(row.get("total", 0), base)}</em></span>
          </div>
          <div class="metric-track"><div class="metric-fill" style="width:{max(8, (int(row.get('total', 0)) / max_total) * 100)}%"></div></div>
        </{tag}>
        """
        )
    return "".join(parts)


def render_geo_distribution_html(
    rows: list[dict[str, Any]],
    base_total: int | None = None,
    facet_key: str | None = None,
    filters: dict[str, Any] | None = None,
) -> str:
    usable_rows = [row for row in rows if int(row.get("total", 0) or 0) > 0][:8]
    if not usable_rows:
        return '<div class="empty">No records yet.</div>'
    base = int(base_total or 0) or sum(int(row.get("total", 0) or 0) for row in usable_rows) or 1
    max_total = max(int(row.get("total", 0) or 0) for row in usable_rows) or 1
    parts = []
    for index, row in enumerate(usable_rows, start=1):
        value = int(row.get("total", 0) or 0)
        level = max(1, min(12, round((value / max_total) * 12)))
        cells = "".join(
            f'<span class="{"is-hot" if cell <= level else ""}"></span>'
            for cell in range(1, 13)
        )
        href = metric_href(facet_key, row.get("label", ""), filters)
        attrs = (
            f' href="{h(href)}" data-facet-key="{h(facet_key)}" data-facet-value="{h(row.get("label", ""))}"'
            if href
            else ""
        )
        tag = "a" if href else "div"
        parts.append(
            f"""
            <{tag} class="geo-row {'metric-link' if href else ''}"{attrs}>
              <div class="geo-topline">
                <div class="geo-rank">{index:02d}</div>
                <strong>{h(row.get("label", ""))}</strong>
              </div>
              <div class="geo-main">
                <span class="geo-value">{fmt(value)}</span>
                <span>{pct(value, base)}</span>
              </div>
              <div class="geo-signal" aria-hidden="true">{cells}</div>
            </{tag}>
            """
        )
    return '<div class="geo-list">' + "".join(parts) + "</div>"


def render_contactability_bars_html(
    rows: list[dict[str, Any]],
    base_total: int | None = None,
    facet_key: str | None = None,
    filters: dict[str, Any] | None = None,
) -> str:
    usable_rows = [row for row in rows if int(row.get("total", 0) or 0) > 0][:5]
    if not usable_rows:
        return '<div class="empty">No records yet.</div>'
    total = int(base_total or 0) or sum(int(row.get("total", 0) or 0) for row in usable_rows) or 1
    max_total = max(total, max(int(row.get("total", 0) or 0) for row in usable_rows))
    colors = ["#0f766e", "#2563eb", "#7c3aed", "#ea580c", "#be123c"]
    rows_html = [
        f"""
        <a class="contact-bar-row metric-link" href="{h(stats_card_href('all'))}" data-facet-key="show_all" data-facet-value="1">
          <div class="contact-bar-meta"><strong>Total data</strong><span>{fmt(total)} · 100%</span></div>
          <div class="contact-bar-track"><div style="width:100%;background:#111827;"></div></div>
        </a>
        """
    ]
    for index, row in enumerate(usable_rows):
        value = int(row.get("total", 0) or 0)
        facet_value = contactability_filter_value(row.get("label", "")) if facet_key == "contactability" else row.get("label", "")
        href = metric_href(facet_key, facet_value, filters) if facet_key else ""
        rows_html.append(
            f"""
            <a class="contact-bar-row metric-link" href="{h(href)}" data-facet-key="{h(facet_key)}" data-facet-value="{h(facet_value)}">
              <div class="contact-bar-meta"><strong>{h(row.get("label", ""))}</strong><span>{fmt(value)} · {pct(value, total)}</span></div>
              <div class="contact-bar-track"><div style="width:{max(5, (value / max_total) * 100)}%;background:{colors[index % len(colors)]};"></div></div>
            </a>
            """
        )
    return '<div class="contact-bars">' + "".join(rows_html) + "</div>"


def render_donut_chart_html(
    rows: list[dict[str, Any]],
    base_total: int | None = None,
    facet_key: str | None = None,
    filters: dict[str, Any] | None = None,
    total_href: str | None = None,
) -> str:
    usable_rows = [row for row in rows if int(row.get("total", 0) or 0) > 0][:5]
    if not usable_rows:
        return '<div class="empty">No records yet.</div>'
    colors = ["#0f766e", "#2563eb", "#7c3aed", "#ea580c", "#be123c"]
    total = int(base_total or 0) or sum(int(row.get("total", 0) or 0) for row in usable_rows) or 1
    cursor = 0.0
    segments: list[str] = []
    legends: list[str] = []
    for index, row in enumerate(usable_rows):
        value = int(row.get("total", 0) or 0)
        start = cursor
        cursor += (value / total) * 100
        color = colors[index % len(colors)]
        segments.append(f"{color} {start:.2f}% {cursor:.2f}%")
        facet_value = contactability_filter_value(row.get("label", "")) if facet_key == "contactability" else row.get("label", "")
        href = metric_href(facet_key, facet_value, filters) if facet_key else ""
        tag = "a" if href else "div"
        attrs = (
            f' href="{h(href)}" data-facet-key="{h(facet_key)}" data-facet-value="{h(facet_value)}"'
            if href
            else ""
        )
        legends.append(
            f"""
            <{tag} class="legend-row {'metric-link legend-link' if href else ''}"{attrs}>
              <span class="legend-swatch" style="background:{color}"></span>
              <span class="legend-label">{h(row.get("label", ""))}</span>
              <strong>{fmt(value)}</strong>
              <em>{pct(value, total)}</em>
            </{tag}>
            """
        )
    chart_style = "background: conic-gradient(" + ", ".join(segments) + ");"
    donut_tag = "a" if total_href else "div"
    donut_attrs = f' href="{h(total_href)}"' if total_href else ""
    return f"""
    <div class="donut-wrap">
      <{donut_tag} class="donut-chart {'donut-link' if total_href else ''}" style="{chart_style}"{donut_attrs}>
        <div class="donut-hole">
          <span>Total</span>
          <strong>{fmt(total)}</strong>
        </div>
      </{donut_tag}>
      <div class="legend-list">{''.join(legends)}</div>
    </div>
    """


def render_overview_stats_html(payload: dict[str, Any] | None = None) -> str:
    stats = (payload or {}).get("stats", {})
    dataset_total = stats.get("dataset_contacts", 0)
    cards = [
        ("Directory Size", stats.get("dataset_contacts", 0), "Total contacts currently available", "all", "#"),
        ("With Email", stats.get("contacts_with_email", 0), "Contacts with at least one email", "with_email", "@"),
        ("With Phone", stats.get("contacts_with_any_phone", 0), "Contacts with mobile or phone", "with_phone", "P"),
        ("Email + Phone", stats.get("contacts_with_email_and_phone", 0), "Best direct-reach subset", "email_phone", "+"),
        ("Company-Backed", stats.get("company_backed_contacts", 0), "Records with company names", "company_backed", "Co"),
        ("Source-Backed", stats.get("source_backed_contacts", 0), "Records with a known source", "source_backed", "S"),
    ]
    return "".join(
        f"""
        <a class="stat-card stat-link" href="{h(stats_card_href(kind))}">
          <div class="stat-top">
            <span class="stat-icon">{h(icon)}</span>
            <span class="stat-menu" aria-hidden="true">...</span>
          </div>
          <div class="stat-value">{fmt(value)}</div>
          <div class="stat-label">{h(label)}</div>
          {stat_visual_html(kind, value, dataset_total)}
          <div class="stat-note">{h(note)}</div>
        </a>
        """
        for label, value, note, kind, icon in cards
    )


def render_search_stats_html(payload: dict[str, Any] | None = None, filters: dict[str, Any] | None = None) -> str:
    stats = (payload or {}).get("stats", {})
    stats_mode = str((payload or {}).get("stats_mode") or "").strip()
    visible_mode = stats_mode == "visible_results"
    matched_total = stats.get("total_matches", 0)
    cards = [
        (
            "Visible Records" if visible_mode else "Matching Records",
            stats.get("total_matches", 0),
            "Records currently shown in the result list" if visible_mode else "Total matched records across the full search",
            "",
            "#",
        ),
        (
            "With Email",
            stats.get("contacts_with_email", 0),
            "Email coverage in the current group",
            "with_email",
            "@",
        ),
        (
            "With Phone",
            stats.get("contacts_with_any_phone", 0),
            "Phone coverage in the current group",
            "with_phone",
            "P",
        ),
        (
            "Email + Phone",
            stats.get("contacts_with_email_and_phone", 0),
            "Best direct-reach subset in the current group",
            "email_phone",
            "+",
        ),
        (
            "Company-Backed",
            stats.get("company_backed_contacts", 0),
            "Records with company names",
            "company_backed",
            "Co",
        ),
        (
            "Source-Backed",
            stats.get("source_backed_contacts", 0),
            "Records with a known source",
            "source_backed",
            "S",
        ),
    ]
    parts = []
    for label, value, note, kind, icon in cards:
        href = metric_href("contactability", kind, filters) if kind else ""
        tag = "a" if href else "article"
        attrs = f' href="{h(href)}"' if href else ""
        parts.append(
        f"""
        <{tag} class="stat-card {'stat-link' if href else ''}"{attrs}>
          <div class="stat-top">
            <span class="stat-icon">{h(icon)}</span>
            <span class="stat-menu" aria-hidden="true">...</span>
          </div>
          <div class="stat-value">{fmt(value)}</div>
          <div class="stat-label">{h(label)}</div>
          {stat_visual_html(kind or "all", value, matched_total)}
          <div class="stat-note">{h(note)}</div>
        </{tag}>
        """
        )
    return "".join(parts)


def render_results_html(rows: list[dict[str, Any]], active_id: int | None) -> str:
    if not rows:
        return '<div class="empty large-empty">No matching contacts found. Try a broader role, company, or location.</div>'
    return f"""
    <div class="results-table-wrap">
      <table class="results-table">
        <thead>
          <tr>
            <th>Contact</th>
            <th>Company</th>
            <th>Location</th>
            <th>Email</th>
            <th>Status</th>
            <th>Score</th>
          </tr>
        </thead>
        <tbody>
          {''.join(
              f'''
              <tr class="results-row {'active' if active_id == int(row.get("id") or 0) else ''}" data-id="{row.get("id")}">
                <td>
                  <div class="cell-primary">{h(row.get("name") or "Unnamed contact")}</div>
                  <div class="cell-secondary">{h(row.get("job_title") or "Unknown title")}</div>
                </td>
                <td>{h(row.get("company") or "Independent")}</td>
                <td>{h(row.get("location") or "Unknown location")}</td>
                <td>{h(row.get("email") or "Unavailable")}</td>
                <td><span class="status-pill">{h(row.get("email_verification_status") or "unverified")}</span></td>
                <td>{h(row.get("contact_score") or 0)}/99</td>
              </tr>
              '''
              for row in rows
          )}
        </tbody>
      </table>
    </div>
    """


def render_profile_html(payload: dict[str, Any] | None) -> str:
    if not payload or payload.get("error"):
        return """
        <div class="panel-eyebrow">Profile</div>
        <h2 class="profile-name">Select a contact</h2>
        <div class="empty">Choose a result to see contact details.</div>
        """
    contact = payload["contact"]
    return f"""
    <div class="panel-eyebrow">Profile</div>
    <h2 class="profile-name">{h(contact.get("name"))}</h2>
    <div class="profile-role">{h(contact.get("job_title") or "Unknown title")}</div>
    <div class="tag-row">
      <span class="tag">{h(contact.get("email_verification_status") or "unverified")}</span>
      <span class="tag">{h(contact.get("contact_score") or 0)}/99 score</span>
    </div>
    <div class="detail-grid">
      <div class="detail-item"><span>Email</span><strong>{h(contact.get("email") or "Unavailable")}</strong></div>
      <div class="detail-item"><span>Phone</span><strong>{h(contact.get("phone") or "Unavailable")}</strong></div>
      <div class="detail-item"><span>Company</span><strong>{h(contact.get("company") or "Independent")}</strong></div>
      <div class="detail-item"><span>Location</span><strong>{h(contact.get("location") or "Unknown")}</strong></div>
      <div class="detail-item"><span>Industry</span><strong>{h(contact.get("industry") or "Unknown")}</strong></div>
      <div class="detail-item"><span>Source</span><strong>{h(contact.get("source") or "Not recorded")}</strong></div>
    </div>
    """


def render_filter_chips(filters: dict[str, Any] | None = None) -> str:
    labels = {
        "q": "Query",
        "profession": "Role",
        "industry": "Industry",
        "location": "Location",
        "email_domain": "Email domain",
        "company": "Company",
        "seniority": "Seniority",
        "source": "Source",
        "contactability": "Contactability",
        "show_all": "Directory",
        "city": "City",
        "state": "State",
        "zip_code": "ZIP",
        "company_size": "Company size",
        "homeowner_status": "Homeowner",
        "last_verified_after": "Verified after",
        "last_updated_after": "Updated after",
        "exclude_terms": "Exclude",
        "exclude_profession": "Exclude roles",
        "exclude_industry": "Exclude industries",
        "exclude_company": "Exclude companies",
        "exclude_email_domain": "Exclude domains",
        "exclude_company_size": "Exclude size",
        "exclude_status": "Exclude status",
        "campaign_use_case": "Campaign",
    }
    chips = []
    for key, label in labels.items():
        value = (filters or {}).get(key)
        if value:
            if isinstance(value, list):
                value = ", ".join(str(item) for item in value if str(item).strip())
            if key == "show_all" and value:
                value = "all"
            if not value:
                continue
            chips.append(f'<span class="filter-chip"><span>{h(label)}</span><strong>{h(value)}</strong></span>')
    return "".join(chips)


def render_auth_page(mode: str, error: str = "") -> str:
    is_signup = mode == "signup"
    title = "Create account" if is_signup else "LeadMatrix login"
    eyebrow = "New Account" if is_signup else "Secure Access"
    copy = "Create an account to search contacts, export CSVs, and track your download history." if is_signup else "Sign in to access contact search, filtered analytics, and exports."
    action = "/dashboards/signup" if is_signup else "/dashboards/login"
    button = "Create Account" if is_signup else "Sign In"
    password_autocomplete = "new-password" if is_signup else "current-password"
    confirm_html = """
      <label>Confirm password
        <input type="password" name="confirm_password" autocomplete="new-password" required>
      </label>
    """ if is_signup else ""
    switch_html = (
        '<p class="auth-switch">Already have an account? <a href="/dashboards/login">Sign in</a>.</p>'
        if is_signup
        else '<p class="auth-switch">Need an account? <a href="/dashboards/signup">Sign up</a>.</p>'
    )
    error_html = f'<div class="login-error">{h(error)}</div>' if error else ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{h(title)}</title>
  <style>
    :root {{
      --bg: #f6f3ee;
      --panel: #fffdf9;
      --text: #18221d;
      --muted: #6f766f;
      --line: rgba(28, 42, 34, 0.10);
      --accent: #1f6a53;
      --shadow: 0 24px 70px rgba(48, 43, 33, 0.10);
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; background: radial-gradient(circle at top, #fbf7ef 0, var(--bg) 55%); color: var(--text); font-family: "IBM Plex Sans", "Segoe UI", sans-serif; }}
    .login-shell {{ width: min(460px, calc(100vw - 32px)); background: var(--panel); border: 1px solid var(--line); border-radius: 28px; box-shadow: var(--shadow); padding: 34px; }}
    h1 {{ margin: 10px 0 8px; font: 600 34px/1.02 "IBM Plex Serif", Georgia, serif; letter-spacing: -0.04em; }}
    p {{ margin: 0 0 22px; color: var(--muted); }}
    .eyebrow {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.16em; color: var(--accent); font-weight: 700; }}
    form {{ display: grid; gap: 14px; }}
    label {{ display: grid; gap: 7px; font-size: 13px; color: var(--muted); }}
    input {{ width: 100%; padding: 14px 15px; border-radius: 14px; border: 1px solid var(--line); background: #fff; font: inherit; }}
    button {{ padding: 14px 16px; border: 0; border-radius: 14px; background: var(--accent); color: white; font: 600 15px/1 "IBM Plex Sans", sans-serif; cursor: pointer; }}
    .login-error {{ margin-bottom: 14px; padding: 12px 14px; border-radius: 12px; background: #fff1ef; color: #9c2f1e; border: 1px solid rgba(156, 47, 30, 0.18); }}
    .auth-switch {{ margin: 18px 0 0; font-size: 14px; }}
    .auth-switch a {{ color: var(--accent); font-weight: 700; }}
  </style>
</head>
<body>
  <main class="login-shell">
    <div class="eyebrow">{h(eyebrow)}</div>
    <h1>{h(title)}</h1>
    <p>{h(copy)}</p>
    {error_html}
    <form method="post" action="{h(action)}">
      <label>Email
        <input type="email" name="email" autocomplete="username" required>
      </label>
      <label>Password
        <input type="password" name="password" autocomplete="{h(password_autocomplete)}" required>
      </label>
      {confirm_html}
      <button type="submit">{h(button)}</button>
    </form>
    {switch_html}
  </main>
</body>
</html>"""


def render_login_page(error: str = "") -> str:
    return render_auth_page("login", error)


def render_signup_page(error: str = "") -> str:
    return render_auth_page("signup", error)


def render_download_history_page(downloads: list[dict[str, Any]], current_user_email: str = "") -> str:
    rows = []
    for item in downloads:
        search_name = item.get("search_name") or item.get("query_text") or "LeadMatrix export"
        created_at = str(item.get("created_at") or "")
        rows.append(
            f"""
            <tr>
              <td><strong>{h(item.get("filename") or "export.csv")}</strong><span>{h(search_name)}</span></td>
              <td>{h(item.get("row_count") or 0)}</td>
              <td>{h(created_at)}</td>
            </tr>
            """
        )
    rows_html = "".join(rows) or """
            <tr>
              <td colspan="3" class="empty-state">No CSV downloads yet.</td>
            </tr>
    """
    total_downloads = len(downloads)
    total_rows = sum(int(item.get("row_count") or 0) for item in downloads)
    latest_name = (downloads[0].get("filename") if downloads else "None yet")
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Download History - LeadMatrix</title>
  <style>
    :root {{
      --bg: #eef5f4;
      --panel: rgba(255,255,255,0.88);
      --panel-strong: #ffffff;
      --text: #172033;
      --muted: #69768a;
      --line: rgba(52,70,96,0.14);
      --accent: #2563eb;
      --teal: #13b8a6;
      --shadow: 0 28px 70px rgba(31,49,73,0.12);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      min-height: 100vh;
      background: linear-gradient(135deg, #e9f7f3 0%, #f5f8ff 48%, #eef3f8 100%);
      color: var(--text);
      font-family: Inter, "Segoe UI", Arial, sans-serif;
    }}
    a {{ color: inherit; text-decoration: none; }}
    .dashboard-layout {{ display: grid; grid-template-columns: 244px minmax(0, 1fr); min-height: 100vh; }}
    .dashboard-sidebar {{
      position: sticky;
      top: 0;
      height: 100vh;
      padding: 20px 18px;
      background: rgba(255,255,255,0.74);
      border-right: 1px solid var(--line);
      backdrop-filter: blur(18px);
      display: grid;
      grid-template-rows: auto auto 1fr auto;
      gap: 24px;
    }}
    .brand {{ display: flex; align-items: center; gap: 10px; font-size: 18px; font-weight: 900; }}
    .brand-mark {{ width: 30px; height: 30px; border-radius: 8px; background: linear-gradient(135deg, #17c7b5, #4338ca); box-shadow: 0 14px 30px rgba(37,99,235,0.18); }}
    .sidebar-label {{ color: var(--muted); font-size: 10px; font-weight: 900; letter-spacing: 0.14em; text-transform: uppercase; margin-bottom: 10px; }}
    .sidebar-nav {{ display: grid; gap: 8px; }}
    .sidebar-link {{
      min-height: 48px;
      display: grid;
      grid-template-columns: 28px minmax(0, 1fr);
      align-items: center;
      column-gap: 10px;
      padding: 8px 10px;
      border: 1px solid transparent;
      border-radius: 8px;
      color: #40506a;
      font-size: 13px;
      font-weight: 800;
    }}
    .sidebar-link:hover, .sidebar-link.active {{ background: rgba(37,99,235,0.08); border-color: rgba(37,99,235,0.16); color: var(--text); }}
    .sidebar-copy {{ min-width: 0; display: grid; gap: 2px; }}
    .sidebar-copy strong {{ display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; line-height: 1.15; }}
    .sidebar-link small {{ display: block; color: var(--muted); font-size: 11px; line-height: 1.15; font-weight: 700; }}
    .sidebar-icon {{ width: 26px; height: 26px; border-radius: 8px; display: grid; place-items: center; background: #eaf1ff; color: var(--accent); font-size: 11px; font-weight: 900; }}
    .sidebar-actions {{ display: grid; gap: 8px; padding-top: 18px; border-top: 1px solid var(--line); }}
    .sidebar-action {{ min-height: 36px; border: 1px solid var(--line); border-radius: 9px; background: #fff; display: flex; align-items: center; padding: 0 12px; font-weight: 850; }}
    .shell {{ padding: 28px min(4vw, 48px) 52px; }}
    .topbar {{ display: flex; justify-content: flex-end; align-items: center; gap: 14px; margin-bottom: 28px; color: var(--muted); }}
    .logout-btn {{ border: 1px solid var(--line); border-radius: 10px; padding: 10px 14px; background: #fff; color: var(--text); cursor: pointer; font: inherit; }}
    .hero {{ display: flex; justify-content: space-between; gap: 28px; align-items: flex-end; margin-bottom: 22px; }}
    .eyebrow {{ color: var(--teal); text-transform: uppercase; letter-spacing: 0.18em; font-size: 11px; font-weight: 900; }}
    h1 {{ margin: 8px 0 8px; font-size: clamp(34px, 5vw, 64px); line-height: 0.95; letter-spacing: 0; }}
    .hero p {{ margin: 0; color: var(--muted); max-width: 620px; font-size: 16px; }}
    .summary-grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin-bottom: 18px; }}
    .stat-card {{ background: var(--panel-strong); border: 1px solid var(--line); border-radius: 12px; padding: 18px; box-shadow: var(--shadow); }}
    .stat-card span {{ display: block; color: var(--muted); font-size: 12px; font-weight: 900; letter-spacing: 0.08em; text-transform: uppercase; }}
    .stat-card strong {{ display: block; margin-top: 8px; font-size: 30px; line-height: 1; }}
    .panel {{ background: var(--panel); border: 1px solid var(--line); border-radius: 14px; box-shadow: var(--shadow); overflow: hidden; }}
    .panel-head {{ display: flex; justify-content: space-between; align-items: center; gap: 14px; padding: 18px 20px; border-bottom: 1px solid var(--line); }}
    .panel-head h2 {{ margin: 0; font-size: 18px; }}
    .panel-head a {{ color: var(--accent); font-weight: 900; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ padding: 15px 20px; text-align: left; border-bottom: 1px solid var(--line); vertical-align: top; }}
    th {{ color: var(--muted); font-size: 11px; letter-spacing: 0.12em; text-transform: uppercase; }}
    td strong {{ display: block; }}
    td span {{ display: block; color: var(--muted); margin-top: 4px; }}
    .empty-state {{ color: var(--muted); text-align: center; padding: 36px 20px; }}
    @media (max-width: 900px) {{
      .dashboard-layout {{ grid-template-columns: 1fr; }}
      .dashboard-sidebar {{ position: static; height: auto; grid-template-rows: auto; }}
      .summary-grid {{ grid-template-columns: 1fr; }}
      .hero {{ display: block; }}
    }}
  </style>
</head>
<body>
  <div class="dashboard-layout">
    <aside class="dashboard-sidebar">
      <a class="brand" href="/dashboards"><span class="brand-mark"></span><span>LeadMatrix</span></a>
      <div>
        <div class="sidebar-label">Navigate</div>
        <nav class="sidebar-nav">
          <a class="sidebar-link" href="/dashboards"><span class="sidebar-icon">O</span><span class="sidebar-copy"><strong>Overview</strong><small>Main dashboard</small></span></a>
          <a class="sidebar-link" href="/dashboards/data-sources"><span class="sidebar-icon">D</span><span class="sidebar-copy"><strong>Data sources</strong><small>Top source table</small></span></a>
          <a class="sidebar-link active" href="/dashboards/downloads"><span class="sidebar-icon">H</span><span class="sidebar-copy"><strong>Download history</strong><small>CSV log</small></span></a>
        </nav>
      </div>
      <div></div>
      <div class="sidebar-actions">
        <a class="sidebar-action" href="/dashboards">Back to dashboard</a>
      </div>
    </aside>
    <main class="shell">
      <div class="topbar">
        <span>{h(current_user_email)}</span>
        <form method="post" action="/dashboards/logout"><button class="logout-btn" type="submit">Log Out</button></form>
      </div>
      <section class="hero">
        <div>
          <div class="eyebrow">CSV Activity</div>
          <h1>Download history</h1>
          <p>Review the CSV exports created by this account, including the saved file name, search label, row count, and download time.</p>
        </div>
      </section>
      <section class="summary-grid">
        <div class="stat-card"><span>Total exports</span><strong>{total_downloads:,}</strong></div>
        <div class="stat-card"><span>Rows exported</span><strong>{total_rows:,}</strong></div>
        <div class="stat-card"><span>Latest file</span><strong>{h(latest_name)}</strong></div>
      </section>
      <section class="panel">
        <div class="panel-head">
          <h2>CSV downloads</h2>
          <a href="/dashboards">Run a search</a>
        </div>
        <table>
          <thead>
            <tr><th>File</th><th>Rows</th><th>Downloaded</th></tr>
          </thead>
          <tbody>
            {rows_html}
          </tbody>
        </table>
      </section>
    </main>
  </div>
</body>
</html>"""


def render_data_sources_page(source_rows: list[dict[str, Any]], current_user_email: str = "") -> str:
    top_rows = source_rows[:10]
    total_rows = sum(int(item.get("total") or 0) for item in top_rows)
    top_source = top_rows[0].get("label") if top_rows else "None yet"
    rows = []
    for index, item in enumerate(top_rows, start=1):
        label = str(item.get("label") or "Unknown source")
        total = int(item.get("total") or 0)
        rows.append(
            f"""
            <tr>
              <td>{index}</td>
              <td><strong>{h(label)}</strong><span><a href="{h(metric_href("source", label))}">View contacts from this source</a></span></td>
              <td>{fmt(total)}</td>
            </tr>
            """
        )
    rows_html = "".join(rows) or """
            <tr>
              <td colspan="3" class="empty-state">No source data available yet.</td>
            </tr>
    """
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Data Sources - LeadMatrix</title>
  <style>
    :root {{
      --bg: #eef5f4;
      --panel: rgba(255,255,255,0.88);
      --panel-strong: #ffffff;
      --text: #172033;
      --muted: #69768a;
      --line: rgba(52,70,96,0.14);
      --accent: #2563eb;
      --teal: #13b8a6;
      --shadow: 0 28px 70px rgba(31,49,73,0.12);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      min-height: 100vh;
      background: linear-gradient(135deg, #e9f7f3 0%, #f5f8ff 48%, #eef3f8 100%);
      color: var(--text);
      font-family: Inter, "Segoe UI", Arial, sans-serif;
    }}
    a {{ color: inherit; text-decoration: none; }}
    .dashboard-layout {{ display: grid; grid-template-columns: 244px minmax(0, 1fr); min-height: 100vh; }}
    .dashboard-sidebar {{
      position: sticky;
      top: 0;
      height: 100vh;
      padding: 20px 18px;
      background: rgba(255,255,255,0.74);
      border-right: 1px solid var(--line);
      backdrop-filter: blur(18px);
      display: grid;
      grid-template-rows: auto auto 1fr auto;
      gap: 24px;
    }}
    .brand {{ display: flex; align-items: center; gap: 10px; font-size: 18px; font-weight: 900; }}
    .brand-mark {{ width: 30px; height: 30px; border-radius: 8px; background: linear-gradient(135deg, #17c7b5, #4338ca); box-shadow: 0 14px 30px rgba(37,99,235,0.18); }}
    .sidebar-label {{ color: var(--muted); font-size: 10px; font-weight: 900; letter-spacing: 0.14em; text-transform: uppercase; margin-bottom: 10px; }}
    .sidebar-nav {{ display: grid; gap: 8px; }}
    .sidebar-link {{
      min-height: 48px;
      display: grid;
      grid-template-columns: 28px minmax(0, 1fr);
      align-items: center;
      column-gap: 10px;
      padding: 8px 10px;
      border: 1px solid transparent;
      border-radius: 8px;
      color: #40506a;
      font-size: 13px;
      font-weight: 800;
    }}
    .sidebar-link:hover, .sidebar-link.active {{ background: rgba(37,99,235,0.08); border-color: rgba(37,99,235,0.16); color: var(--text); }}
    .sidebar-copy {{ min-width: 0; display: grid; gap: 2px; }}
    .sidebar-copy strong {{ display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; line-height: 1.15; }}
    .sidebar-link small {{ display: block; color: var(--muted); font-size: 11px; line-height: 1.15; font-weight: 700; }}
    .sidebar-icon {{ width: 26px; height: 26px; border-radius: 8px; display: grid; place-items: center; background: #eaf1ff; color: var(--accent); font-size: 11px; font-weight: 900; }}
    .sidebar-actions {{ display: grid; gap: 8px; padding-top: 18px; border-top: 1px solid var(--line); }}
    .sidebar-action {{ min-height: 36px; border: 1px solid var(--line); border-radius: 9px; background: #fff; display: flex; align-items: center; padding: 0 12px; font-weight: 850; }}
    .shell {{ padding: 28px min(4vw, 48px) 52px; }}
    .topbar {{ display: flex; justify-content: flex-end; align-items: center; gap: 14px; margin-bottom: 28px; color: var(--muted); }}
    .logout-btn {{ border: 1px solid var(--line); border-radius: 10px; padding: 10px 14px; background: #fff; color: var(--text); cursor: pointer; font: inherit; }}
    .hero {{ display: flex; justify-content: space-between; gap: 28px; align-items: flex-end; margin-bottom: 22px; }}
    .eyebrow {{ color: var(--teal); text-transform: uppercase; letter-spacing: 0.18em; font-size: 11px; font-weight: 900; }}
    h1 {{ margin: 8px 0 8px; font-size: clamp(34px, 5vw, 64px); line-height: 0.95; letter-spacing: 0; }}
    .hero p {{ margin: 0; color: var(--muted); max-width: 620px; font-size: 16px; }}
    .summary-grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin-bottom: 18px; }}
    .stat-card {{ background: var(--panel-strong); border: 1px solid var(--line); border-radius: 12px; padding: 18px; box-shadow: var(--shadow); }}
    .stat-card span {{ display: block; color: var(--muted); font-size: 12px; font-weight: 900; letter-spacing: 0.08em; text-transform: uppercase; }}
    .stat-card strong {{ display: block; margin-top: 8px; font-size: 30px; line-height: 1; }}
    .panel {{ background: var(--panel); border: 1px solid var(--line); border-radius: 14px; box-shadow: var(--shadow); overflow: hidden; }}
    .panel-head {{ display: flex; justify-content: space-between; align-items: center; gap: 14px; padding: 18px 20px; border-bottom: 1px solid var(--line); }}
    .panel-head h2 {{ margin: 0; font-size: 18px; }}
    .panel-head a, td a {{ color: var(--accent); font-weight: 900; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ padding: 15px 20px; text-align: left; border-bottom: 1px solid var(--line); vertical-align: top; }}
    th {{ color: var(--muted); font-size: 11px; letter-spacing: 0.12em; text-transform: uppercase; }}
    td strong {{ display: block; }}
    td span {{ display: block; color: var(--muted); margin-top: 4px; }}
    .empty-state {{ color: var(--muted); text-align: center; padding: 36px 20px; }}
    @media (max-width: 900px) {{
      .dashboard-layout {{ grid-template-columns: 1fr; }}
      .dashboard-sidebar {{ position: static; height: auto; grid-template-rows: auto; }}
      .summary-grid {{ grid-template-columns: 1fr; }}
      .hero {{ display: block; }}
    }}
  </style>
</head>
<body>
  <div class="dashboard-layout">
    <aside class="dashboard-sidebar">
      <a class="brand" href="/dashboards"><span class="brand-mark"></span><span>LeadMatrix</span></a>
      <div>
        <div class="sidebar-label">Navigate</div>
        <nav class="sidebar-nav">
          <a class="sidebar-link" href="/dashboards"><span class="sidebar-icon">O</span><span class="sidebar-copy"><strong>Overview</strong><small>Main dashboard</small></span></a>
          <a class="sidebar-link active" href="/dashboards/data-sources"><span class="sidebar-icon">D</span><span class="sidebar-copy"><strong>Data sources</strong><small>Top source table</small></span></a>
          <a class="sidebar-link" href="/dashboards/downloads"><span class="sidebar-icon">H</span><span class="sidebar-copy"><strong>Download history</strong><small>CSV log</small></span></a>
        </nav>
      </div>
      <div></div>
      <div class="sidebar-actions">
        <a class="sidebar-action" href="/dashboards">Back to dashboard</a>
      </div>
    </aside>
    <main class="shell">
      <div class="topbar">
        <span>{h(current_user_email)}</span>
        <form method="post" action="/dashboards/logout"><button class="logout-btn" type="submit">Log Out</button></form>
      </div>
      <section class="hero">
        <div>
          <div class="eyebrow">Source Coverage</div>
          <h1>Data sources</h1>
          <p>Review the top 10 record sources currently represented in LeadMatrix.</p>
        </div>
      </section>
      <section class="summary-grid">
        <div class="stat-card"><span>Sources shown</span><strong>{len(top_rows):,}</strong></div>
        <div class="stat-card"><span>Rows in top sources</span><strong>{total_rows:,}</strong></div>
        <div class="stat-card"><span>Top source</span><strong>{h(top_source)}</strong></div>
      </section>
      <section class="panel">
        <div class="panel-head">
          <h2>Top 10 sources</h2>
          <a href="/dashboards">Back to dashboard</a>
        </div>
        <table>
          <thead>
            <tr><th>Rank</th><th>Source</th><th>Records</th></tr>
          </thead>
          <tbody>
            {rows_html}
          </tbody>
        </table>
      </section>
    </main>
  </div>
</body>
</html>"""


def render_dashboard_page(
    state: dict[str, Any],
    q: str = "",
    profession: str = "",
    industry: str = "",
    location: str = "",
    email_domain: str = "",
    company: str = "",
    city: str = "",
    state_filter: str = "",
    zip_code: str = "",
    company_size: str = "",
    source: str = "",
    contactability: str = "",
    homeowner_status: str = "",
    last_verified_after: str = "",
    last_updated_after: str = "",
    freshness_days: str = "",
    exclude_terms: str = "",
    exclude_profession: str = "",
    exclude_industry: str = "",
    exclude_company: str = "",
    exclude_email_domain: str = "",
    exclude_company_size: str = "",
    exclude_status: str = "",
    apply_suppression: str = "1",
    campaign_use_case: str = "",
    current_user_email: str = "",
) -> str:
    initial_overview = state.get("initial_overview") or {}
    initial_search = state.get("initial_search") or {}
    initial_search_overview = (state.get("initial_search_overview") or {}).get("payload") or {}
    initial_profile = state.get("initial_profile")
    active_id = initial_profile.get("contact", {}).get("id") if initial_profile else None
    filters_present = bool(initial_search)
    initial_state_json = json.dumps(
        {
            "overview": initial_overview,
            "search": initial_search,
            "searchOverview": initial_search_overview,
            "profile": initial_profile,
        },
        default=json_default,
    ).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>LeadMatrix</title>
  <style>
    :root {{
      --bg: #f3f6f4;
      --bg-deep: #e7edf0;
      --panel: #ffffff;
      --panel-strong: #f7faf9;
      --text: #0f172a;
      --muted: #64748b;
      --line: #dbe3e7;
      --line-soft: #edf2f4;
      --accent: #0f766e;
      --accent-strong: #115e59;
      --accent-blue: #2563eb;
      --accent-gold: #d97706;
      --accent-soft: #e8f7f4;
      --shadow: 0 18px 48px rgba(15, 23, 42, 0.10);
      --shadow-soft: 0 10px 28px rgba(15, 23, 42, 0.06);
      --radius: 8px;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      color: var(--text);
      background:
        linear-gradient(120deg, rgba(15,118,110,0.12), rgba(37,99,235,0.06) 42%, rgba(217,119,6,0.09) 100%) 0 0 / 100% 280px no-repeat,
        linear-gradient(180deg, #fbfcfc 0, var(--bg) 58%, var(--bg-deep) 100%);
      font-family: Inter, Arial, "Helvetica Neue", sans-serif;
    }}
    body.dark-mode {{
      --bg: #0f172a;
      --bg-deep: #020617;
      --panel: #111827;
      --panel-strong: #172033;
      --text: #e5edf7;
      --muted: #94a3b8;
      --line: #253245;
      --line-soft: #1f2a3a;
      --accent-soft: rgba(20,184,166,0.12);
      color: var(--text);
      background:
        linear-gradient(120deg, rgba(20,184,166,0.16), rgba(37,99,235,0.11) 42%, rgba(124,58,237,0.13) 100%) 0 0 / 100% 280px no-repeat,
        linear-gradient(180deg, #0b1120 0, #0f172a 58%, #020617 100%);
    }}
    body::before {{
      content: "";
      position: fixed;
      inset: 0;
      pointer-events: none;
      background-image:
        linear-gradient(rgba(15,23,42,0.035) 1px, transparent 1px),
        linear-gradient(90deg, rgba(15,23,42,0.03) 1px, transparent 1px);
      background-size: 44px 44px;
      mask-image: linear-gradient(180deg, rgba(0,0,0,0.5), transparent 460px);
    }}
    button, input, summary, select {{ font: inherit; }}
    button, summary {{ touch-action: manipulation; }}
    button {{ transition: transform 140ms ease, box-shadow 140ms ease, border-color 140ms ease, background 140ms ease; }}
    .shell {{ width: min(1480px, calc(100vw - 292px)); margin: 0 24px 0 260px; padding: 12px 0 48px; position: relative; }}
    body.overview-mode .shell {{ width: min(1480px, calc(100vw - 292px)); }}
    .app-sidebar {{
      position: fixed;
      inset: 18px auto 18px 18px;
      z-index: 10;
      width: 214px;
      display: grid;
      align-content: start;
      gap: 14px;
      padding: 16px;
      overflow-y: auto;
      border: 1px solid rgba(219,227,231,0.88);
      border-radius: 8px;
      background: rgba(255,255,255,0.88);
      box-shadow: 0 24px 62px rgba(15,23,42,0.12);
      backdrop-filter: blur(18px);
    }}
    .sidebar-brand {{ display: flex; align-items: center; gap: 10px; font-weight: 850; color: var(--text); text-decoration: none; }}
    .sidebar-mark {{
      width: 30px;
      height: 30px;
      border-radius: 8px;
      background: linear-gradient(135deg, #14b8a6, #2563eb 68%, #7c3aed);
      box-shadow: 0 14px 28px rgba(37,99,235,0.26);
    }}
    .sidebar-nav {{ display: grid; gap: 6px; align-content: start; }}
    .sidebar-link, .sidebar-toggle {{
      display: grid;
      grid-template-columns: 24px minmax(0, 1fr);
      align-items: center;
      column-gap: 10px;
      row-gap: 2px;
      min-height: 40px;
      padding: 6px 9px;
      border-radius: 8px;
      color: var(--muted);
      text-decoration: none;
      font-size: 13px;
      font-weight: 760;
      border: 1px solid transparent;
      background: transparent;
      cursor: pointer;
      text-align: left;
      line-height: 1.18;
      overflow: hidden;
    }}
    .sidebar-link:hover, .sidebar-toggle:hover, .sidebar-link.active {{
      color: var(--text);
      background: rgba(37,99,235,0.08);
      border-color: rgba(37,99,235,0.12);
    }}
    .sidebar-link small {{ display: block; grid-column: 2; min-width: 0; color: var(--muted); font-size: 11px; line-height: 1.18; font-weight: 650; overflow-wrap: anywhere; }}
    .sidebar-section {{ display: grid; gap: 7px; padding-top: 12px; border-top: 1px solid var(--line-soft); }}
    .sidebar-section:first-of-type {{ padding-top: 0; border-top: 0; }}
    .sidebar-label {{ color: var(--muted); font-size: 10px; font-weight: 900; letter-spacing: 0.14em; text-transform: uppercase; }}
    .sidebar-query, .sidebar-action {{
      width: 100%;
      min-height: 32px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: rgba(255,255,255,0.82);
      color: var(--text);
      cursor: pointer;
      text-align: left;
      padding: 0 10px;
      font-size: 12px;
      font-weight: 760;
      text-decoration: none;
      display: flex;
      align-items: center;
    }}
    .sidebar-query:hover, .sidebar-action:hover {{ border-color: #aebbc4; box-shadow: var(--shadow-soft); transform: translateY(-1px); }}
    .sidebar-icon {{
      width: 24px;
      height: 24px;
      border-radius: 8px;
      display: inline-grid;
      place-items: center;
      color: #2563eb;
      background: #eef2ff;
      font-size: 12px;
      font-weight: 900;
      flex: 0 0 auto;
      grid-row: 1 / span 2;
    }}
    .sidebar-footer {{
      display: none;
      gap: 10px;
      padding-top: 14px;
      border-top: 1px solid var(--line-soft);
    }}
    .theme-switch {{
      margin-left: auto;
      width: 34px;
      height: 20px;
      border-radius: 999px;
      padding: 3px;
      background: #cbd5e1;
      transition: background 140ms ease;
    }}
    .theme-switch::before {{
      content: "";
      display: block;
      width: 14px;
      height: 14px;
      border-radius: 999px;
      background: #fff;
      transition: transform 140ms ease;
    }}
    body.dark-mode .theme-switch {{ background: #7c3aed; }}
    body.dark-mode .theme-switch::before {{ transform: translateX(14px); }}
    body.dark-mode .panel,
    body.dark-mode .sidebar-panel,
    body.dark-mode .suggestion-strip,
    body.dark-mode .autocomplete-menu,
    body.dark-mode .subtle-card,
    body.dark-mode .popular-search-bar {{
      background: rgba(15,23,42,0.86);
      border-color: rgba(71,85,105,0.76);
      box-shadow: 0 24px 64px rgba(0,0,0,0.28);
    }}
    body.dark-mode .stat-card {{
      background:
        radial-gradient(circle at 50% -18px, rgba(30,41,59,0.96), rgba(15,23,42,0) 64px),
        linear-gradient(180deg, rgba(15,23,42,0.98), rgba(17,24,39,0.94));
      border-color: rgba(71,85,105,0.78);
    }}
    body.dark-mode .stat-value, body.dark-mode .panel-title, body.dark-mode .profile-name {{ color: #f8fafc; }}
    body.dark-mode .field input,
    body.dark-mode .filter-field input,
    body.dark-mode .filter-field select,
    body.dark-mode .results-table,
    body.dark-mode .results-table th,
    body.dark-mode .suggestion-card,
    body.dark-mode .autocomplete-option,
    body.dark-mode .popular-chip,
    body.dark-mode .filter-drawer summary {{
      background: #111827;
      border-color: #253245;
      color: var(--text);
    }}
    body.dark-mode #overviewInsights.visible,
    body.dark-mode #searchInsights.visible {{
      background:
        radial-gradient(circle at 16% 0%, rgba(124,58,237,0.14), transparent 260px),
        radial-gradient(circle at 88% 12%, rgba(14,165,233,0.12), transparent 280px),
        rgba(15,23,42,0.66);
      border-color: rgba(71,85,105,0.76);
    }}
    body.dark-mode .hero-copy, body.dark-mode .topbar-right, body.dark-mode .popular-title span {{ color: #cbd5e1; }}
    body.dark-mode .donut-hole {{ background: #0f172a; }}
    body.dark-mode .filter-chip, body.dark-mode .tag, body.dark-mode .status-pill, body.dark-mode .back-link, body.dark-mode .ghost-btn, body.dark-mode .tool-btn, body.dark-mode .ai-pill, body.dark-mode .ai-empty {{ background: #111827; color: var(--text); border-color: #253245; }}
    body.dark-mode .sidebar-query, body.dark-mode .sidebar-action {{ background: #111827; color: var(--text); border-color: #253245; }}
    body.dark-mode .geo-row {{ background: #111827; border-color: #253245; }}
    body.dark-mode .popular-arrow {{ background: #111827; border-color: #253245; color: var(--text); }}
    body.dark-mode .autocomplete-option:hover,
    body.dark-mode .autocomplete-option.active {{
      background: rgba(45,212,191,0.10);
      border-color: rgba(45,212,191,0.24);
    }}
    .topbar {{
      display: flex;
      justify-content: flex-end;
      align-items: center;
      gap: 16px;
      margin-bottom: 10px;
      padding: 6px 0 10px;
      border-bottom: 1px solid rgba(148, 163, 184, 0.28);
    }}
    .topbar > .brand {{ display: none; }}
    .brand {{ display: inline-flex; align-items: center; gap: 11px; font: 750 15px/1 Arial, sans-serif; color: var(--text); }}
    .brand::before {{
      content: "";
      width: 30px;
      height: 30px;
      border-radius: 8px;
      background:
        linear-gradient(135deg, rgba(255,255,255,0.22), transparent 45%),
        linear-gradient(135deg, #0f766e, #2563eb 58%, #0f172a);
      box-shadow: 0 14px 28px rgba(15, 118, 110, 0.24);
    }}
    .topbar-right {{ display: flex; align-items: center; gap: 12px; color: #475569; }}
    .logout-form {{ margin: 0; }}
    .ghost-btn, .primary-btn, .tool-btn {{
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.92);
      color: var(--text);
      border-radius: 8px;
      padding: 8px 12px;
      cursor: pointer;
      min-height: 40px;
      box-shadow: 0 1px 0 rgba(255,255,255,0.72) inset;
    }}
    .ghost-btn:hover, .primary-btn:hover, .tool-btn:hover, .example-chip:hover, .suggestion-card:hover {{
      border-color: #aebbc4;
      box-shadow: var(--shadow-soft);
      transform: translateY(-1px);
    }}
    .primary-btn {{
      background: linear-gradient(135deg, var(--accent), var(--accent-blue));
      color: #fff;
      border-color: transparent;
      font-weight: 750;
      padding-inline: 24px;
      box-shadow: 0 16px 30px rgba(15, 118, 110, 0.24);
    }}
    .primary-btn:hover {{ background: linear-gradient(135deg, var(--accent-strong), #1d4ed8); }}
    .tool-btn {{ font-weight: 700; background: #f8fbfb; }}
    .hero {{ margin: 0 auto 12px; max-width: 860px; text-align: center; transition: max-width 160ms ease; }}
    .hero.compact {{ max-width: none; text-align: left; margin-bottom: 12px; }}
    .panel, .sidebar-panel, .suggestion-strip {{ background: rgba(255,255,255,0.94); border: 1px solid rgba(219, 227, 231, 0.92); }}
    .panel, .sidebar-panel, .suggestion-strip {{ border-radius: var(--radius); }}
    .eyebrow {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.12em; color: #516172; font-weight: 800; }}
    h1 {{ margin: 0 0 6px; font: 760 clamp(34px, 4.2vw, 48px)/0.98 Arial, sans-serif; letter-spacing: 0; color: var(--text); }}
    .pixel-heading {{
      font-family: "Courier New", "Lucida Console", monospace;
      font-weight: 900;
      letter-spacing: 0;
      text-transform: uppercase;
      text-shadow:
        2px 0 0 rgba(15,118,110,0.18),
        0 2px 0 rgba(37,99,235,0.15),
        4px 4px 0 rgba(15,23,42,0.06);
    }}
    .hero.compact h1, .hero.compact .hero-copy {{ display: none; }}
    .hero-copy {{ display: block; margin: 0 auto 12px; max-width: 640px; color: #475569; font-size: 14px; line-height: 1.4; }}
    .search-grid {{ display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 10px; align-items: center; }}
    .hero:not(.compact) .search-grid {{ grid-template-columns: minmax(0, 720px) auto; justify-content: center; }}
    .field {{ width: 100%; position: relative; }}
    .field label {{ position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0, 0, 0, 0); }}
    .field input {{
      width: 100%;
      min-height: 44px;
      padding: 0 16px;
      border-radius: 8px;
      border: 1px solid #cbd6dc;
      background: rgba(255,255,255,0.98);
      color: var(--text);
      font-size: 15px;
      outline: none;
      box-shadow: var(--shadow);
    }}
    .hero.compact .field input {{ min-height: 44px; font-size: 15px; box-shadow: var(--shadow-soft); }}
    .field input:hover, .field input:focus {{ border-color: #94a3b8; box-shadow: 0 0 0 4px rgba(15,118,110,0.11), var(--shadow); }}
    .autocomplete-menu {{
      position: absolute;
      left: 0;
      right: 0;
      top: calc(100% + 8px);
      z-index: 30;
      display: none;
      max-height: 320px;
      overflow: auto;
      padding: 8px;
      border: 1px solid rgba(203,213,225,0.92);
      border-radius: 8px;
      background: rgba(255,255,255,0.96);
      box-shadow: var(--shadow);
      backdrop-filter: blur(14px);
    }}
    .autocomplete-menu.visible {{ display: grid; gap: 4px; }}
    .autocomplete-option {{
      width: 100%;
      min-height: 38px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 0 10px;
      border: 1px solid transparent;
      border-radius: 8px;
      background: transparent;
      color: var(--text);
      text-align: left;
      cursor: pointer;
      font-size: 14px;
      font-weight: 760;
    }}
    .autocomplete-option:hover, .autocomplete-option.active {{
      background: rgba(15,118,110,0.08);
      border-color: rgba(15,118,110,0.16);
      transform: none;
      box-shadow: none;
    }}
    .autocomplete-option span {{
      color: var(--muted);
      font-size: 10px;
      text-transform: uppercase;
      letter-spacing: 0.1em;
      font-weight: 800;
    }}
    .actions {{ display: flex; gap: 10px; align-items: center; }}
    .feedback {{ margin-top: 8px; color: var(--muted); min-height: 18px; font-size: 13px; }}
    .search-nav {{
      display: none;
      align-items: center;
      justify-content: center;
      margin-top: 12px;
    }}
    .search-nav.visible {{ display: flex; }}
    .back-link {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      min-height: 34px;
      padding: 0 13px;
      border-radius: 999px;
      border: 1px solid rgba(203,213,225,0.88);
      background: rgba(255,255,255,0.9);
      color: var(--text);
      text-decoration: none;
      font-size: 13px;
      font-weight: 800;
      box-shadow: var(--shadow-soft);
    }}
    .back-link:hover {{ transform: translateY(-1px); border-color: #aebbc4; box-shadow: var(--shadow); }}
    .filter-drawer {{ grid-column: 1 / -1; position: relative; text-align: left; }}
    .filter-drawer summary {{
      list-style: none;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      min-height: 32px;
      padding: 0 11px;
      border: 1px solid rgba(203, 213, 225, 0.92);
      border-radius: 8px;
      background: rgba(255,255,255,0.88);
      color: var(--text);
      cursor: pointer;
      box-shadow: var(--shadow-soft);
      font-weight: 760;
    }}
    .filter-drawer summary::-webkit-details-marker {{ display: none; }}
    .filter-drawer summary::before {{ content: ""; width: 8px; height: 8px; border-radius: 999px; background: var(--accent-gold); box-shadow: 0 0 0 4px rgba(217,119,6,0.14); }}
    .filter-drawer summary span {{ color: var(--muted); font-weight: 650; }}
    .filter-drawer[open] summary {{ border-color: #9aa9b5; }}
    .filter-grid {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 10px;
      margin-top: 10px;
      padding: 14px;
      border: 1px solid rgba(203, 213, 225, 0.92);
      border-radius: 8px;
      background: rgba(255,255,255,0.96);
      box-shadow: var(--shadow);
      backdrop-filter: blur(12px);
    }}
    .filter-field {{ position: relative; display: grid; gap: 5px; min-width: 0; text-align: left; }}
    .filter-field span {{ font-size: 11px; color: var(--muted); font-weight: 800; text-transform: uppercase; letter-spacing: 0.08em; }}
    .filter-field input, .filter-field select {{
      width: 100%;
      min-height: 40px;
      padding: 0 11px;
      border: 1px solid transparent;
      border-radius: 8px;
      background: #f4f7f7;
      color: var(--text);
      outline: none;
      font-size: 14px;
    }}
    .filter-field select {{ appearance: auto; }}
    .filter-field input:hover, .filter-field input:focus, .filter-field select:hover, .filter-field select:focus {{ border-color: #aebbc4; background: #fff; box-shadow: 0 0 0 3px rgba(15,118,110,0.09); }}
    .active-filters {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; justify-content: flex-start; }}
    .hero:not(.compact) .active-filters {{ justify-content: center; }}
    .filter-chip, .tag {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 8px 10px;
      border-radius: 999px;
      border: 1px solid #d5dde2;
      background: #f6faf9;
      font-size: 13px;
    }}
    .filter-chip span {{ color: var(--muted); }}
    .filter-chip.muted {{ color: var(--muted); }}
    .suggestion-strip {{ display: none; margin: 0 0 14px; padding: 10px 12px; box-shadow: var(--shadow-soft); }}
    .suggestion-strip.visible {{ display: block; }}
    .suggestion-head {{ display: flex; justify-content: space-between; gap: 12px; align-items: center; margin-bottom: 8px; }}
    .suggestion-grid {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }}
    .suggestion-card {{ min-height: 38px; text-align: left; border: 1px solid var(--line); background: linear-gradient(180deg, #fff, #f7faf9); border-radius: 8px; padding: 7px 9px; cursor: pointer; color: var(--text); font-size: 13px; line-height: 1.2; }}
    .suggestion-card span {{ display: block; color: var(--muted); font-size: 9px; text-transform: uppercase; letter-spacing: 0.08em; margin-bottom: 2px; font-weight: 800; }}
    .popular-search-bar {{
      display: none;
      align-items: center;
      gap: 10px;
      margin: 0 0 10px;
      padding: 10px 14px;
      border: 1px solid rgba(219,227,231,0.92);
      border-radius: 8px;
      background: rgba(255,255,255,0.94);
      box-shadow: var(--shadow-soft);
    }}
    .popular-search-bar.visible {{ display: flex; }}
    .popular-title {{ display: grid; gap: 1px; min-width: 160px; }}
    .popular-title strong {{ font-size: 13px; text-transform: uppercase; letter-spacing: 0.1em; }}
    .popular-title span {{ color: var(--muted); font-size: 12px; }}
    .popular-scroll {{ display: flex; gap: 10px; overflow-x: auto; padding-bottom: 2px; scrollbar-width: none; scroll-behavior: smooth; }}
    .popular-scroll::-webkit-scrollbar {{ display: none; }}
    .popular-arrow {{ flex: 0 0 auto; width: 34px; height: 34px; border-radius: 999px; border: 1px solid var(--line); background: rgba(255,255,255,0.9); color: var(--text); cursor: pointer; font-weight: 900; box-shadow: var(--shadow-soft); }}
    .popular-chip {{
      flex: 0 0 auto;
      min-height: 34px;
      padding: 0 13px;
      border: 1px solid var(--line);
      border-radius: 999px;
      background: linear-gradient(180deg, #fff, #f7faf9);
      color: var(--text);
      cursor: pointer;
      font-weight: 760;
      box-shadow: 0 8px 20px rgba(15,23,42,0.05);
    }}
    .popular-chip:hover {{ transform: translateY(-1px); border-color: #aebbc4; box-shadow: var(--shadow-soft); }}
    .search-insights {{ display: none; gap: 14px; margin-bottom: 0; }}
    .search-insights.visible {{ display: grid; }}
    #overviewInsights.visible, #searchInsights.visible {{
      padding: 14px;
      border: 1px solid rgba(226,232,240,0.86);
      border-radius: 8px;
      background:
        radial-gradient(circle at 16% 0%, rgba(124,58,237,0.08), transparent 260px),
        radial-gradient(circle at 88% 12%, rgba(14,165,233,0.08), transparent 280px),
        rgba(248,250,252,0.78);
      box-shadow: 0 26px 68px rgba(15,23,42,0.08);
    }}
    .stats-grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }}
    .stat-card {{
      display: block;
      border: 1px solid rgba(226,232,240,0.82);
      border-radius: 8px;
      padding: 14px 16px;
      color: var(--text);
      min-height: 158px;
      background:
        radial-gradient(circle at 50% -18px, rgba(255,255,255,0.96), rgba(255,255,255,0) 64px),
        linear-gradient(180deg, rgba(255,255,255,0.98), rgba(248,250,252,0.94));
      box-shadow: 0 18px 42px rgba(15,23,42,0.08);
      position: relative;
      overflow: hidden;
      text-align: center;
    }}
    .stat-link {{ text-decoration: none; cursor: pointer; transition: transform 140ms ease, box-shadow 140ms ease, border-color 140ms ease; }}
    .stat-link:hover {{ transform: translateY(-4px); border-color: rgba(99,102,241,0.34); box-shadow: 0 28px 64px rgba(79,70,229,0.15); }}
    .stat-card::before {{ content: ""; position: absolute; inset: 0 0 auto; height: 3px; background: linear-gradient(90deg, #7c3aed, #2563eb); opacity: 0; transition: opacity 140ms ease; }}
    .stat-link:hover::before {{ opacity: 1; }}
    .stat-top {{ display: flex; align-items: center; justify-content: space-between; gap: 10px; min-height: 28px; }}
    .stat-icon {{
      display: inline-grid;
      place-items: center;
      width: 32px;
      height: 32px;
      margin: 0 auto;
      border-radius: 999px;
      background: #ede9fe;
      color: #7c3aed;
      font-size: 13px;
      font-weight: 900;
      box-shadow: 0 12px 28px rgba(124,58,237,0.16);
    }}
    .stat-menu {{ color: #cbd5e1; font-weight: 900; letter-spacing: 0; line-height: 1; align-self: flex-start; }}
    .stat-card:nth-child(6n+2) .stat-icon {{ background: #e0f2fe; color: #0284c7; box-shadow: 0 12px 28px rgba(2,132,199,0.15); }}
    .stat-card:nth-child(6n+3) .stat-icon {{ background: #ffedd5; color: #ea580c; box-shadow: 0 12px 28px rgba(234,88,12,0.14); }}
    .stat-card:nth-child(6n+4) .stat-icon {{ background: #fae8ff; color: #c026d3; box-shadow: 0 12px 28px rgba(192,38,211,0.14); }}
    .stat-card:nth-child(6n+5) .stat-icon {{ background: #dcfce7; color: #16a34a; box-shadow: 0 12px 28px rgba(22,163,74,0.14); }}
    .stat-card:nth-child(6n+6) .stat-icon {{ background: #fee2e2; color: #e11d48; box-shadow: 0 12px 28px rgba(225,29,72,0.13); }}
    .stat-label {{ margin-top: 5px; font-size: 12px; color: var(--muted); font-weight: 760; }}
    .stat-value {{ margin-top: 8px; font-size: clamp(25px, 2vw, 30px); line-height: 1; font-weight: 840; letter-spacing: 0; color: #111827; }}
    .stat-note {{ margin: 6px auto 0; max-width: 220px; font-size: 11px; color: #718096; line-height: 1.28; }}
    .stat-viz {{ width: min(100%, 148px); margin: 8px auto 0; }}
    .stat-bars {{ height: 34px; display: flex; align-items: end; justify-content: center; gap: 7px; }}
    .stat-bars span {{ width: 12px; min-height: 9px; border-radius: 999px 999px 5px 5px; background: linear-gradient(180deg, #8b5cf6, #2563eb); box-shadow: 0 10px 20px rgba(99,102,241,0.18); animation: statBarRise 1800ms ease-in-out infinite alternate; }}
    .stat-bars span:nth-child(2n) {{ animation-delay: 180ms; }}
    .stat-bars span:nth-child(3n) {{ animation-delay: 320ms; }}
    .stat-ring {{
      --p: 1%;
      width: 52px;
      height: 52px;
      border-radius: 50%;
      display: grid;
      place-items: center;
      background: conic-gradient(#7c3aed var(--p), #e2e8f0 0);
      box-shadow: 0 16px 34px rgba(124,58,237,0.16);
      animation: statFloat 2200ms ease-in-out infinite;
    }}
    .stat-ring span {{
      width: 36px;
      height: 36px;
      border-radius: 50%;
      display: grid;
      place-items: center;
      background: #fff;
      color: #4c1d95;
      font-size: 12px;
      font-weight: 900;
    }}
    .stat-spark, .stat-area {{ height: 34px; }}
    .stat-spark svg, .stat-area svg {{ display: block; width: 100%; height: 100%; overflow: visible; }}
    .spark-fill {{ fill: rgba(14,165,233,0.16); }}
    .spark-line {{ fill: none; stroke: #0ea5e9; stroke-width: 4; stroke-linecap: round; stroke-dasharray: 190; stroke-dashoffset: 190; animation: statDraw 1800ms ease-out infinite alternate; }}
    .stat-segments {{ display: grid; gap: 8px; padding-top: 4px; }}
    .stat-segments span {{ display: block; height: 10px; border-radius: 999px; background: linear-gradient(90deg, #c026d3, #7c3aed, #2563eb); box-shadow: 0 10px 22px rgba(124,58,237,0.12); transform-origin: left center; animation: statSegment 1700ms ease-in-out infinite alternate; }}
    .stat-segments span:nth-child(2) {{ animation-delay: 180ms; }}
    .stat-segments span:nth-child(3) {{ animation-delay: 320ms; }}
    .area-fill {{ fill: rgba(34,197,94,0.16); }}
    .area-line {{ fill: none; stroke: #16a34a; stroke-width: 4; stroke-linecap: round; stroke-linejoin: round; stroke-dasharray: 220; stroke-dashoffset: 220; animation: statDraw 1900ms ease-out infinite alternate; }}
    .stat-pulse {{ height: 34px; display: flex; align-items: center; justify-content: center; gap: 8px; }}
    .stat-pulse span {{ width: 13px; border-radius: 999px; background: linear-gradient(180deg, #fb7185, #e11d48); box-shadow: 0 12px 24px rgba(225,29,72,0.16); animation: statPulse 1300ms ease-in-out infinite alternate; }}
    .stat-pulse span:nth-child(1) {{ height: 20px; }}
    .stat-pulse span:nth-child(2) {{ height: 34px; animation-delay: 140ms; }}
    .stat-pulse span:nth-child(3) {{ height: 26px; animation-delay: 260ms; }}
    .stat-pulse span:nth-child(4) {{ height: 38px; animation-delay: 380ms; }}
    @keyframes statBarRise {{ from {{ transform: scaleY(0.72); opacity: 0.72; }} to {{ transform: scaleY(1); opacity: 1; }} }}
    @keyframes statFloat {{ 0%, 100% {{ transform: translateY(0); }} 50% {{ transform: translateY(-3px); }} }}
    @keyframes statDraw {{ to {{ stroke-dashoffset: 0; }} }}
    @keyframes statSegment {{ from {{ transform: scaleX(0.72); }} to {{ transform: scaleX(1); }} }}
    @keyframes statPulse {{ from {{ transform: scaleY(0.66); opacity: 0.72; }} to {{ transform: scaleY(1); opacity: 1; }} }}
    .breakdown-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
    .panel {{ padding: 16px; box-shadow: var(--shadow-soft); }}
    .panel-head {{ display: flex; justify-content: space-between; gap: 12px; align-items: baseline; margin-bottom: 12px; padding-bottom: 10px; border-bottom: 1px solid var(--line-soft); }}
    .panel-title {{ margin: 0; font-size: 18px; letter-spacing: 0; }}
    .panel-meta {{ color: var(--muted); font-size: 13px; }}
    .metric-row {{ display: grid; gap: 7px; margin-bottom: 12px; }}
    .metric-link {{ color: inherit; text-decoration: none; border-radius: 8px; padding: 7px; margin: 0 -7px 6px; }}
    .metric-link:hover {{ background: #f6faf9; }}
    .metric-head {{ display: flex; justify-content: space-between; gap: 12px; font-size: 14px; }}
    .metric-head strong {{ overflow-wrap: anywhere; }}
    .metric-head em {{ font-style: normal; color: var(--muted); margin-left: 6px; }}
    .metric-track {{ height: 9px; border-radius: 999px; background: var(--line-soft); overflow: hidden; }}
    .metric-fill {{ height: 100%; border-radius: inherit; background: linear-gradient(90deg, var(--accent-blue), var(--accent), var(--accent-gold)); }}
    .geo-list {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }}
    .contact-bars {{ display: grid; gap: 10px; }}
    .geo-row {{ min-height: 118px; display: grid; grid-template-rows: auto auto 1fr; gap: 10px; padding: 14px; border: 1px solid rgba(37,99,235,0.16); border-radius: 8px; background: linear-gradient(135deg, rgba(37,99,235,0.07), rgba(255,255,255,0.96)); color: var(--text); text-decoration: none; overflow: hidden; box-shadow: inset 0 1px 0 rgba(255,255,255,0.72); }}
    .geo-row:hover {{ transform: translateY(-1px); box-shadow: 0 16px 34px rgba(15,23,42,0.1); }}
    .geo-topline {{ min-width: 0; display: grid; grid-template-columns: 34px minmax(0, 1fr); gap: 9px; align-items: center; }}
    .geo-rank {{ display: grid; place-items: center; width: 30px; height: 30px; border-radius: 8px; background: rgba(37,99,235,0.1); color: var(--accent-blue); font-size: 11px; font-weight: 900; }}
    .geo-topline strong {{ min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 15px; }}
    .geo-main {{ min-width: 0; display: flex; justify-content: space-between; gap: 12px; align-items: baseline; }}
    .geo-main span {{ color: var(--muted); font-size: 13px; white-space: nowrap; }}
    .geo-main .geo-value {{ color: var(--text); font-size: 21px; font-weight: 900; letter-spacing: 0; }}
    .geo-signal {{ align-self: end; display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 5px; }}
    .geo-signal span {{ height: 11px; border-radius: 4px; background: rgba(100,116,139,0.16); }}
    .geo-signal span.is-hot {{ background: linear-gradient(135deg, var(--accent-blue), var(--accent)); box-shadow: 0 7px 16px rgba(37,99,235,0.18); }}
    .contact-bar-track {{ height: 9px; border-radius: 999px; background: var(--line-soft); overflow: hidden; }}
    .contact-bar-row {{ display: grid; gap: 8px; color: var(--text); text-decoration: none; }}
    .contact-bar-meta {{ display: flex; justify-content: space-between; gap: 12px; align-items: baseline; }}
    .contact-bar-meta span {{ color: var(--muted); font-size: 13px; white-space: nowrap; }}
    .contact-bar-track {{ height: 13px; }}
    .contact-bar-track div {{ height: 100%; border-radius: inherit; }}
    .donut-wrap {{ display: grid; grid-template-columns: minmax(220px, 250px) minmax(0, 1fr); gap: 22px; align-items: center; }}
    .donut-chart {{ width: 220px; height: 220px; border-radius: 50%; display: grid; place-items: center; margin: 0 auto; box-shadow: inset 0 0 0 1px rgba(15,23,42,0.04), 0 18px 36px rgba(15,23,42,0.08); }}
    .donut-link {{ text-decoration: none; color: inherit; transition: transform 140ms ease, box-shadow 140ms ease; }}
    .donut-link:hover {{ transform: translateY(-2px); box-shadow: inset 0 0 0 1px rgba(15,23,42,0.04), 0 24px 48px rgba(15,23,42,0.14); }}
    .donut-hole {{ width: 148px; height: 148px; border-radius: 50%; background: linear-gradient(180deg, #fff, #f6faf9); display: grid; place-items: center; text-align: center; box-shadow: inset 0 0 0 1px var(--line); padding: 14px; }}
    .donut-hole span {{ display: block; font-size: 11px; text-transform: uppercase; letter-spacing: 0.14em; color: var(--muted); }}
    .donut-hole strong {{ display: block; margin-top: 4px; font-size: 18px; letter-spacing: 0; line-height: 1.05; max-width: 126px; overflow-wrap: anywhere; }}
    .legend-list {{ display: grid; gap: 10px; }}
    .legend-row {{ display: grid; grid-template-columns: 12px minmax(0, 1fr) auto auto; gap: 10px; align-items: center; font-size: 13px; }}
    .legend-link {{ color: inherit; text-decoration: none; border-radius: 8px; padding: 6px; margin: -6px; }}
    .legend-link:hover {{ background: #f6faf9; }}
    .legend-swatch {{ width: 12px; height: 12px; border-radius: 999px; box-shadow: 0 0 0 3px rgba(15,23,42,0.04); }}
    .legend-label {{ min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
    .legend-row em {{ font-style: normal; color: var(--muted); }}
    .workspace {{ display: grid; grid-template-columns: minmax(0, 1fr) minmax(300px, clamp(320px, 24vw, 380px)); gap: 16px; align-items: start; margin-bottom: 18px; }}
    .results-panel, .sidebar-stack {{ display: grid; gap: 18px; }}
    .sidebar-stack {{ align-content: start; position: static; }}
    .right-stats {{ display: none; }}
    .right-stats.visible {{ display: block; }}
    .right-stats .stats-grid {{ grid-template-columns: 1fr; gap: 12px; }}
    .right-stats .stat-card {{ min-height: 168px; padding: 14px 16px; text-align: left; }}
    .right-stats .stat-top {{ min-height: 28px; }}
    .right-stats .stat-icon {{ margin: 0; width: 30px; height: 30px; }}
    .right-stats .stat-value {{ margin-top: 8px; font-size: 26px; }}
    .right-stats .stat-label {{ margin-top: 4px; }}
    .right-stats .stat-note {{ margin: 6px 0 0; max-width: none; }}
    .right-stats .stat-viz {{ width: min(100%, 150px); margin: 10px 0 0; }}
    .right-stats .stat-ring {{ width: 56px; height: 56px; }}
    .right-stats .stat-ring span {{ width: 38px; height: 38px; font-size: 11px; }}
    .results-toolbar {{ display: flex; justify-content: space-between; gap: 12px; align-items: center; margin-bottom: 14px; }}
    .results-table-wrap {{ overflow: auto; border: 1px solid var(--line-soft); border-radius: 8px; }}
    .results-table {{ width: 100%; border-collapse: collapse; background: #fff; }}
    .results-table th, .results-table td {{ padding: 14px 12px; border-bottom: 1px solid var(--line-soft); text-align: left; vertical-align: top; }}
    .results-table th {{ color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.12em; font-weight: 800; background: #f7faf9; }}
    .results-row {{ cursor: pointer; transition: background 140ms ease, box-shadow 140ms ease; }}
    .results-row:hover, .results-row.active {{ background: var(--accent-soft); }}
    .results-row.active {{ box-shadow: inset 3px 0 0 var(--accent); }}
    .loading-state {{
      min-height: 260px;
      display: grid;
      place-items: center;
      padding: 28px;
      border: 1px dashed var(--line);
      border-radius: 8px;
      background:
        linear-gradient(90deg, rgba(248,250,252,0.92), rgba(255,255,255,0.98), rgba(248,250,252,0.92));
      color: var(--muted);
      text-align: center;
    }}
    .loading-card {{ display: grid; justify-items: center; gap: 12px; width: min(360px, 100%); }}
    .loading-spinner {{
      width: 40px;
      height: 40px;
      border-radius: 999px;
      border: 4px solid rgba(37,99,235,0.14);
      border-top-color: var(--accent-blue);
      animation: spin 820ms linear infinite;
    }}
    .loading-title {{ color: var(--text); font-weight: 850; }}
    .loading-bars {{ display: grid; gap: 8px; width: 100%; margin-top: 4px; }}
    .loading-bars span {{
      height: 10px;
      border-radius: 999px;
      background: linear-gradient(90deg, #e2e8f0 0%, #f8fafc 45%, #e2e8f0 100%);
      background-size: 220% 100%;
      animation: shimmer 1200ms ease-in-out infinite;
    }}
    .loading-bars span:nth-child(2) {{ width: 82%; animation-delay: 120ms; }}
    .loading-bars span:nth-child(3) {{ width: 64%; animation-delay: 240ms; }}
    @keyframes spin {{ to {{ transform: rotate(360deg); }} }}
    @keyframes shimmer {{ 0% {{ background-position: 100% 0; }} 100% {{ background-position: -100% 0; }} }}
    .cell-primary {{ font-weight: 700; }}
    .cell-secondary {{ margin-top: 4px; color: var(--muted); font-size: 13px; }}
    .status-pill {{ display: inline-flex; align-items: center; padding: 5px 8px; border-radius: 999px; border: 1px solid #cbd6dc; background: #f6faf9; color: #475569; font-size: 12px; white-space: nowrap; }}
    .pagination {{ display: flex; justify-content: space-between; gap: 12px; margin-top: 14px; }}
    .sidebar-panel {{ padding: 20px; border-radius: 8px; box-shadow: var(--shadow-soft); }}
    .sidebar-panel:first-child {{ border-top: 4px solid var(--accent); }}
    .panel-eyebrow {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.16em; color: var(--accent); font-weight: 800; }}
    .profile-name {{ margin: 10px 0 6px; font: 660 28px/1.1 Arial, sans-serif; letter-spacing: 0; overflow-wrap: anywhere; }}
    .profile-role {{ color: var(--muted); margin-bottom: 14px; line-height: 1.45; }}
    .tag-row {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }}
    .ai-summary {{ margin: 10px 0 10px; font-size: 17px; line-height: 1.45; font-weight: 760; color: var(--text); }}
    .ai-meta {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 14px; }}
    .ai-pill {{ display: inline-flex; align-items: center; min-height: 26px; padding: 0 9px; border: 1px solid var(--line); border-radius: 999px; background: rgba(248,250,252,0.88); color: var(--muted); font-size: 12px; font-weight: 760; }}
    .ai-section {{ display: grid; gap: 9px; margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--line-soft); }}
    .ai-section-title {{ font-size: 12px; text-transform: uppercase; letter-spacing: 0.12em; color: var(--muted); font-weight: 900; }}
    .ai-list {{ display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }}
    .ai-list li {{ position: relative; padding-left: 16px; color: var(--text); line-height: 1.38; font-size: 14px; }}
    .ai-list li::before {{ content: ""; position: absolute; left: 0; top: 0.55em; width: 6px; height: 6px; border-radius: 999px; background: var(--accent); box-shadow: 0 0 0 4px rgba(15,118,110,0.10); }}
    .ai-empty {{ padding: 12px; border: 1px dashed var(--line); border-radius: 8px; background: rgba(248,250,252,0.7); color: var(--muted); line-height: 1.4; }}
    .ai-query {{
      border: 1px solid var(--line);
      background: rgba(248,250,252,0.88);
      color: var(--muted);
      cursor: pointer;
      font: inherit;
    }}
    .ai-query:hover {{ color: var(--text); border-color: #aebbc4; background: #fff; transform: translateY(-1px); }}
    .detail-grid {{ display: grid; gap: 10px; }}
    .detail-item {{ display: grid; gap: 4px; padding: 10px 0; border-bottom: 1px solid var(--line-soft); }}
    .detail-item span {{ color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: 0.14em; font-weight: 800; }}
    .detail-item strong {{ overflow-wrap: anywhere; }}
    .empty-state {{ display: grid; gap: 16px; padding: 24px; text-align: left; }}
    .example-row {{ display: flex; flex-wrap: wrap; gap: 10px; }}
    .example-chip {{ padding: 10px 12px; border-radius: 999px; border: 1px solid var(--line); background: #f6faf9; color: var(--text); cursor: pointer; }}
    .empty, .muted {{ color: var(--muted); }}
    .large-empty {{ padding: 24px 8px; }}
    .subtle-card {{ padding: 18px; border-radius: 8px; background: rgba(255,255,255,0.94); border: 1px solid rgba(219,227,231,0.92); box-shadow: var(--shadow-soft); margin-bottom: 18px; }}
    .profile-modal {{
      position: fixed;
      inset: 0;
      z-index: 40;
      display: none;
      place-items: center;
      padding: 24px;
      background: rgba(2,6,23,0.54);
      backdrop-filter: blur(10px);
    }}
    .profile-modal.visible {{ display: grid; }}
    .profile-dialog {{
      width: min(520px, 100%);
      max-height: min(760px, calc(100vh - 48px));
      overflow: auto;
      position: relative;
    }}
    .profile-close {{
      position: absolute;
      right: 14px;
      top: 14px;
      z-index: 2;
      width: 34px;
      height: 34px;
      border-radius: 999px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.9);
      color: var(--text);
      cursor: pointer;
      font-weight: 900;
    }}
    body.dark-mode .profile-close {{ background: #111827; border-color: #253245; color: var(--text); }}
    @media (max-width: 1280px) {{
      .workspace {{ grid-template-columns: 1fr; }}
      .right-stats .stats-grid {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
    }}
    @media (max-width: 1120px) {{
      .app-sidebar {{ position: static; width: min(100% - 32px, 1240px); margin: 16px auto 0; grid-template-rows: auto; }}
      .shell, body.overview-mode .shell {{ width: min(100% - 32px, 1240px); margin: 0 auto; }}
      .sidebar-nav {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
      .actions {{ grid-column: 1 / -1; }}
      .stats-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
      .suggestion-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
      .filter-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
      .workspace {{ grid-template-columns: 1fr; }}
      .sidebar-stack {{ position: static; }}
      .right-stats .stats-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    }}
    @media (max-width: 760px) {{
      .shell {{ width: min(100% - 20px, 1220px); }}
      .topbar {{ margin-bottom: 34px; }}
      h1 {{ font-size: 42px; line-height: 1.02; }}
      .hero {{ margin-bottom: 18px; }}
      .hero-copy {{ font-size: 15px; margin-bottom: 24px; }}
      .search-grid, .hero:not(.compact) .search-grid {{ grid-template-columns: 1fr; }}
      .field input {{ font-size: 15px; padding-inline: 18px; }}
      .actions {{ align-items: stretch; }}
      .actions .primary-btn {{ width: 100%; }}
      .popular-search-bar {{ align-items: stretch; flex-direction: column; }}
      .stats-grid, .breakdown-grid {{ grid-template-columns: 1fr; }}
      .geo-list {{ grid-template-columns: 1fr; }}
      .right-stats .stats-grid {{ grid-template-columns: 1fr; }}
      .suggestion-grid, .filter-grid {{ grid-template-columns: 1fr; }}
      .donut-wrap {{ grid-template-columns: 1fr; }}
      .topbar {{ align-items: flex-start; flex-direction: column; }}
      .results-toolbar, .pagination {{ flex-direction: column; align-items: stretch; }}
      .results-table thead {{ display: none; }}
      .results-table, .results-table tbody, .results-table tr, .results-table td {{ display: block; width: 100%; }}
      .results-table tr {{ border: 1px solid var(--line); border-radius: 8px; margin-bottom: 10px; background: #fff; }}
      .results-table td {{ border: 0; padding: 8px 10px; }}
    }}
  </style>
</head>
<body class="{'search-mode' if filters_present else 'overview-mode'}">
  <aside class="app-sidebar" aria-label="Dashboard tools">
    <a class="sidebar-brand" href="/dashboards"><span class="sidebar-mark"></span><span>LeadMatrix</span></a>
    <div class="sidebar-section">
      <div class="sidebar-label">Navigate</div>
      <nav class="sidebar-nav">
        <a class="sidebar-link active" href="/dashboards"><span class="sidebar-icon">O</span>Overview<small>Main dashboard</small></a>
        <a class="sidebar-link" href="/dashboards/data-sources"><span class="sidebar-icon">D</span>Data sources<small>Top source table</small></a>
        <a class="sidebar-link" href="/dashboards/downloads"><span class="sidebar-icon">H</span>Download history<small>CSV log</small></a>
      </nav>
    </div>
    <div class="sidebar-section">
      <div class="sidebar-label">Actions</div>
      <button id="sidebarAiBtn" type="button" class="sidebar-action">Run AI Insight</button>
      <a class="sidebar-action" href="/dashboards">Reset to overview</a>
    </div>
  </aside>
  <div class="shell">
    <div class="topbar">
      <div class="brand">LeadMatrix</div>
      <div class="topbar-right">
        <span>{h(current_user_email)}</span>
        <form class="logout-form" method="post" action="/dashboards/logout">
          <button type="submit" class="ghost-btn">Log Out</button>
        </form>
      </div>
    </div>

    <section id="heroSection" class="hero {'compact' if filters_present else ''}">
      <h1 class="pixel-heading">LeadMatrix</h1>
      <div class="hero-copy">Contact intelligence with live coverage, quality signals, and focused market slices.</div>
      <form id="searchForm" class="search-grid">
        <div class="field">
          <label for="query">Search</label>
          <input id="query" name="q" value="{h(q)}" placeholder="Search role, company, industry, location   e.g. Teachers in Texas" autocomplete="off" aria-autocomplete="list" aria-controls="suggestions" aria-expanded="false">
          <div id="suggestions" class="autocomplete-menu" role="listbox" aria-label="Search suggestions"></div>
        </div>
        <div class="actions">
          <button id="searchBtn" type="submit" class="primary-btn">Search</button>
        </div>
        <details class="filter-drawer">
          <summary>Filters <span>Click here to apply filters and find more useful contacts</span></summary>
          <div class="filter-grid" aria-label="Search filters">
            <label class="filter-field"><span>Role</span>
              <input id="profession" value="{h(profession)}" placeholder="teacher, owner, director">
            </label>
            <label class="filter-field"><span>Industry</span>
              <input id="industry" value="{h(industry)}" placeholder="real estate, education">
            </label>
            <label class="filter-field"><span>Location</span>
              <input id="location" value="{h(location)}" placeholder="usa, chicago">
            </label>
            <label class="filter-field"><span>State</span>
              <select id="state">{state_options_html(state_filter)}</select>
            </label>
            <label class="filter-field"><span>City</span>
              <select id="city" data-selected-city="{h(city)}">{city_options_html(city)}</select>
            </label>
            <label class="filter-field"><span>ZIP</span>
              <input id="zipCode" value="{h(zip_code)}" placeholder="90210">
            </label>
            <label class="filter-field"><span>Company</span>
              <input id="company" value="{h(company)}" placeholder="remax, google">
            </label>
            <label class="filter-field"><span>Email domain</span>
              <input id="emailDomain" value="{h(email_domain)}" placeholder="gmail.com">
            </label>
            <label class="filter-field"><span>Company size</span>
              <input id="companySize" value="{h(company_size)}" placeholder="small, medium, enterprise">
            </label>
            <label class="filter-field"><span>Source</span>
              <input id="source" value="{h(source)}" placeholder="otherlinks, WhereOrg">
            </label>
            <label class="filter-field"><span>Contactability</span>
              <input id="contactability" value="{h(contactability)}" placeholder="email, phone, both">
            </label>
            <label class="filter-field"><span>Homeowner</span>
              <input id="homeownerStatus" value="{h(homeowner_status)}" placeholder="homeowner">
            </label>
            <label class="filter-field"><span>Verified after</span>
              <input id="lastVerifiedAfter" value="{h(last_verified_after)}" placeholder="2026-01-01">
            </label>
            <label class="filter-field"><span>Updated after</span>
              <input id="lastUpdatedAfter" value="{h(last_updated_after)}" placeholder="2026-01-01">
            </label>
            <label class="filter-field"><span>Freshness days</span>
              <input id="freshnessDays" value="{h(freshness_days)}" placeholder="90">
            </label>
            <label class="filter-field"><span>Exclude terms</span>
              <input id="excludeTerms" value="{h(exclude_terms)}" placeholder="law firm, nonprofit">
            </label>
            <label class="filter-field"><span>Exclude roles</span>
              <input id="excludeProfession" value="{h(exclude_profession)}" placeholder="attorney, paralegal">
            </label>
            <label class="filter-field"><span>Exclude industries</span>
              <input id="excludeIndustry" value="{h(exclude_industry)}" placeholder="government, nonprofit">
            </label>
            <label class="filter-field"><span>Exclude companies</span>
              <input id="excludeCompany" value="{h(exclude_company)}" placeholder="county, city of">
            </label>
            <label class="filter-field"><span>Exclude domains</span>
              <input id="excludeEmailDomain" value="{h(exclude_email_domain)}" placeholder="example.gov">
            </label>
            <label class="filter-field"><span>Exclude size</span>
              <input id="excludeCompanySize" value="{h(exclude_company_size)}" placeholder="very small">
            </label>
            <label class="filter-field"><span>Exclude status</span>
              <input id="excludeStatus" value="{h(exclude_status)}" placeholder="bounced, complained">
            </label>
            <label class="filter-field"><span>Campaign use</span>
              <input id="campaignUseCase" value="{h(campaign_use_case)}" placeholder="construction, recruitment">
            </label>
          </div>
        </details>
      </form>
      <div id="feedback" class="feedback">{h('Showing matching records for the current search.' if filters_present else '')}</div>
      <div id="activeFilters" class="active-filters">{render_filter_chips(initial_search.get("applied_filters"))}</div>
    </section>

    <section id="suggestionStrip" class="suggestion-strip {'visible' if filters_present else ''}">
      <div class="suggestion-head">
        <div>
          <div class="eyebrow">Suggestions</div>
          <div class="muted">Related role, company, and market patterns.</div>
        </div>
      </div>
      <div id="suggestionBoxes" class="suggestion-grid"></div>
    </section>

    <section id="popularSearchBar" class="popular-search-bar {'visible' if not filters_present else ''}">
      <div class="popular-title">
        <strong>Popular searches</strong>
        <span>Trending segments from recent demand patterns</span>
      </div>
      <button class="popular-arrow" type="button" data-direction="-1" aria-label="Previous popular searches">&lt;</button>
      <div class="popular-scroll">
        <button class="popular-chip" data-query="teachers in texas">teachers in texas</button>
        <button class="popular-chip" data-query="owner with phone">owner with phone</button>
        <button class="popular-chip" data-query="healthcare directors in california">healthcare directors in california</button>
        <button class="popular-chip" data-query="marketing managers in chicago">marketing managers in chicago</button>
        <button class="popular-chip" data-query="teacher in usa">teacher in usa</button>
        <button class="popular-chip" data-query="doctor with gmail">doctor with gmail</button>
      </div>
      <button class="popular-arrow" type="button" data-direction="1" aria-label="Next popular searches">&gt;</button>
    </section>

    <section id="overviewInsights" class="search-insights {'visible' if not filters_present else ''}">
      <div class="stats-grid" id="overviewStats">{render_overview_stats_html(initial_overview if not filters_present else None)}</div>
      <div class="breakdown-grid">
        <div class="panel">
          <div class="panel-head"><h2 class="panel-title">Contactability Mix</h2><div class="panel-meta">Directory overview</div></div>
          <div id="overviewContactMix">{render_contactability_bars_html(initial_overview.get("channel_coverage", []), (initial_overview.get("stats") or {}).get("dataset_contacts", 0), "contactability", None) if not filters_present else '<div class="empty">Run a search to load stats.</div>'}</div>
        </div>
        <div class="panel">
          <div class="panel-head"><h2 class="panel-title">Source Mix</h2><div class="panel-meta">Directory overview</div></div>
          <div id="overviewSourceMix">{render_donut_chart_html(initial_overview.get("source_mix", []), (initial_overview.get("stats") or {}).get("dataset_contacts", 0), "source", None, stats_card_href("all")) if not filters_present else '<div class="empty">Run a search to load stats.</div>'}</div>
        </div>
      </div>
      <div class="breakdown-grid">
        <div class="panel">
          <div class="panel-head"><h2 class="panel-title">Top Roles</h2><div class="panel-meta">Directory overview</div></div>
          <div id="overviewTopTitles">{render_distribution_html(initial_overview.get("top_job_titles", []), (initial_overview.get("stats") or {}).get("dataset_contacts", 0), "profession") if not filters_present else '<div class="empty">Run a search to load stats.</div>'}</div>
        </div>
        <div class="panel">
          <div class="panel-head"><h2 class="panel-title">Top Industries</h2><div class="panel-meta">Directory overview</div></div>
          <div id="overviewTopIndustries">{render_distribution_html(initial_overview.get("top_industries", []), (initial_overview.get("stats") or {}).get("dataset_contacts", 0), "industry") if not filters_present else '<div class="empty">Run a search to load stats.</div>'}</div>
        </div>
      </div>
      <div class="breakdown-grid">
        <div class="panel">
          <div class="panel-head"><h2 class="panel-title">Top States (US)</h2><div class="panel-meta">Directory overview</div></div>
          <div id="overviewTopCountries">{render_geo_distribution_html(initial_overview.get("top_states", []), (initial_overview.get("stats") or {}).get("dataset_contacts", 0), "state") if not filters_present else '<div class="empty">Run a search to load stats.</div>'}</div>
        </div>
        <div class="panel">
          <div class="panel-head"><h2 class="panel-title">Top Cities</h2><div class="panel-meta">Directory overview</div></div>
          <div id="overviewVerification">{render_geo_distribution_html(initial_overview.get("top_cities", []), (initial_overview.get("stats") or {}).get("dataset_contacts", 0), "city") if not filters_present else '<div class="empty">Run a search to load stats.</div>'}</div>
        </div>
      </div>
    </section>

    {f'''
    <section class="subtle-card empty-state" id="emptyState" style="display:none;">
      <div class="eyebrow">Getting Started</div>
      <h2 style="margin:0;font:650 24px/1.2 Arial, sans-serif;letter-spacing:0;">Popular searches</h2>
      <div class="muted">Ready-made segments across role, company, and market.</div>
      <div class="example-row">
        <button class="example-chip" data-query="teacher in usa">teacher in usa</button>
        <button class="example-chip" data-query="real estate at remax">real estate at remax</button>
        <button class="example-chip" data-query="marketing director in chicago">marketing director in chicago</button>
      </div>
    </section>
    ''' if not filters_present else ''}

    <section id="workspace" class="workspace" style="{'display:grid;' if filters_present else 'display:none;'}">
      <div class="results-panel">
        <div class="panel">
          <div class="results-toolbar">
            <div>
              <div class="eyebrow">Results</div>
              <div id="pageMeta" class="muted">{h(f"{len(initial_search.get('results', []))} visible results" if filters_present else "Run a search to load results")}</div>
            </div>
            <div class="actions">
              <button id="aiBtn" type="button" class="tool-btn">AI Insight</button>
              <button id="inlineExportBtn" type="button" class="tool-btn">Export</button>
            </div>
          </div>
          <div id="matchMeta" class="muted">{h("Filtered result set" if filters_present else "")}</div>
          <div id="results">{render_results_html(initial_search.get('results', []), active_id) if filters_present else '<div class="empty large-empty">Search results will appear here.</div>'}</div>
          <div class="pagination">
            <button id="prevPage" class="ghost-btn">Previous</button>
            <button id="nextPage" class="ghost-btn">Next</button>
          </div>
        </div>
        <section id="searchInsights" class="search-insights {'visible' if filters_present else ''}">
          <div class="stats-grid" id="searchStats">{render_search_stats_html(initial_search_overview if filters_present else None, initial_search.get("applied_filters"))}</div>
          <div class="breakdown-grid">
            <div class="panel">
              <div class="panel-head"><h2 class="panel-title">Top Roles</h2><div id="searchOverviewMeta" class="panel-meta">{h(initial_search_overview.get("stats_note") or ("Current search" if filters_present else "Run a search to load stats"))}</div></div>
              <div id="searchTopTitles">{render_distribution_html(initial_search_overview.get("top_job_titles", []), (initial_search_overview.get("stats") or {}).get("total_matches", 0), "profession", initial_search.get("applied_filters")) if filters_present else '<div class="empty">Run a search to see matching role patterns.</div>'}</div>
            </div>
            <div class="panel">
              <div class="panel-head"><h2 class="panel-title">Contactability Mix</h2><div class="panel-meta">Current search</div></div>
              <div id="searchContactMix">{render_donut_chart_html(initial_search_overview.get("channel_coverage", []), (initial_search_overview.get("stats") or {}).get("total_matches", 0), "contactability", initial_search.get("applied_filters"), metric_href("show_all", "1", initial_search.get("applied_filters"))) if filters_present else '<div class="empty">Run a search to see contactability mix.</div>'}</div>
            </div>
          </div>
          <div class="breakdown-grid">
            <div class="panel">
              <div class="panel-head"><h2 class="panel-title">Top Industries</h2><div class="panel-meta">Current search</div></div>
              <div id="searchTopIndustries">{render_distribution_html(initial_search_overview.get("top_industries", []), (initial_search_overview.get("stats") or {}).get("total_matches", 0), "industry", initial_search.get("applied_filters")) if filters_present else '<div class="empty">Run a search to see matching industry patterns.</div>'}</div>
            </div>
            <div class="panel">
              <div class="panel-head"><h2 class="panel-title">Top States (US)</h2><div class="panel-meta">Current search</div></div>
              <div id="searchTopCountries">{render_distribution_html(initial_search_overview.get("top_states", []) or initial_search_overview.get("top_countries", []), (initial_search_overview.get("stats") or {}).get("total_matches", 0), "state", initial_search.get("applied_filters")) if filters_present else '<div class="empty">Run a search to see matching state patterns.</div>'}</div>
            </div>
          </div>
          <div class="breakdown-grid">
            <div class="panel">
              <div class="panel-head"><h2 class="panel-title">Source Mix</h2><div class="panel-meta">Current search</div></div>
              <div id="searchSourceMix">{render_donut_chart_html(initial_search_overview.get("source_mix", []), (initial_search_overview.get("stats") or {}).get("total_matches", 0), "source", initial_search.get("applied_filters"), metric_href("show_all", "1", initial_search.get("applied_filters"))) if filters_present else '<div class="empty">Run a search to see source distribution.</div>'}</div>
            </div>
            <div class="panel">
              <div class="panel-head"><h2 class="panel-title">Search Snapshot</h2><div class="panel-meta">Current search</div></div>
              <div id="searchSummaryCard" class="muted" style="line-height:1.7;">{h(initial_search_overview.get("stats_note") or "Run a search to see how the current result group is composed.")}</div>
            </div>
          </div>
        </section>
      </div>
      <div class="sidebar-stack">
        <aside class="sidebar-panel">
          <div class="panel-eyebrow">AI Insight</div>
          <div id="aiPanel" class="muted">Run AI Insight to get a short grounded read on the current search.</div>
        </aside>
        <aside id="rightStatsMount" class="right-stats {'visible' if filters_present else ''}"></aside>
      </div>
    </section>

    <div id="profileModal" class="profile-modal" role="dialog" aria-modal="true" aria-label="Contact profile">
      <div class="profile-dialog">
        <button id="profileClose" type="button" class="profile-close" aria-label="Close profile">x</button>
        <aside class="sidebar-panel" id="profilePanel">{render_profile_html(initial_profile)}</aside>
      </div>
    </div>

  </div>

  <script id="initial-state" type="application/json">{initial_state_json}</script>
  <script>
    const initialState = JSON.parse(document.getElementById("initial-state").textContent);
    const state = {{
      overview: initialState.overview || null,
      page: 1,
      cursor: "",
      nextCursor: (initialState.search || {{}}).next_cursor || null,
      hasMore: Boolean((initialState.search || {{}}).has_more),
      cursorStack: [],
      activeId: (initialState.profile || {{}}).contact ? (initialState.profile || {{}}).contact.id : null,
      searchToken: (initialState.search || {{}}).search_token || "",
      currentResults: (initialState.search || {{}}).results || [],
      currentRuntime: (initialState.search || {{}}).runtime || {{}},
      currentFilters: (initialState.search || {{}}).applied_filters || {{}},
      currentSearchStats: initialState.searchOverview || null,
      suggestionItems: [],
      suggestionActive: -1,
      suggestionRequest: 0,
      loading: false
    }};

    const els = {{
      query: document.getElementById("query"),
      heroSection: document.getElementById("heroSection"),
      profession: document.getElementById("profession"),
      industry: document.getElementById("industry"),
      location: document.getElementById("location"),
      emailDomain: document.getElementById("emailDomain"),
      company: document.getElementById("company"),
      city: document.getElementById("city"),
      state: document.getElementById("state"),
      zipCode: document.getElementById("zipCode"),
      companySize: document.getElementById("companySize"),
      source: document.getElementById("source"),
      contactability: document.getElementById("contactability"),
      homeownerStatus: document.getElementById("homeownerStatus"),
      lastVerifiedAfter: document.getElementById("lastVerifiedAfter"),
      lastUpdatedAfter: document.getElementById("lastUpdatedAfter"),
      freshnessDays: document.getElementById("freshnessDays"),
      excludeTerms: document.getElementById("excludeTerms"),
      excludeProfession: document.getElementById("excludeProfession"),
      excludeIndustry: document.getElementById("excludeIndustry"),
      excludeCompany: document.getElementById("excludeCompany"),
      excludeEmailDomain: document.getElementById("excludeEmailDomain"),
      excludeCompanySize: document.getElementById("excludeCompanySize"),
      excludeStatus: document.getElementById("excludeStatus"),
      campaignUseCase: document.getElementById("campaignUseCase"),
      searchForm: document.getElementById("searchForm"),
      searchBtn: document.getElementById("searchBtn"),
      aiBtn: document.getElementById("aiBtn"),
      sidebarAiBtn: document.getElementById("sidebarAiBtn"),
      inlineExportBtn: document.getElementById("inlineExportBtn"),
      prevPage: document.getElementById("prevPage"),
      nextPage: document.getElementById("nextPage"),
      feedback: document.getElementById("feedback"),
      activeFilters: document.getElementById("activeFilters"),
      overviewNav: document.getElementById("overviewNav"),
      overviewInsights: document.getElementById("overviewInsights"),
      searchInsights: document.getElementById("searchInsights"),
      searchStats: document.getElementById("searchStats"),
      rightStatsMount: document.getElementById("rightStatsMount"),
      searchOverviewMeta: document.getElementById("searchOverviewMeta"),
      searchTopTitles: document.getElementById("searchTopTitles"),
      searchContactMix: document.getElementById("searchContactMix"),
      searchTopIndustries: document.getElementById("searchTopIndustries"),
      searchTopCountries: document.getElementById("searchTopCountries"),
      searchSourceMix: document.getElementById("searchSourceMix"),
      searchSummaryCard: document.getElementById("searchSummaryCard"),
      workspace: document.getElementById("workspace"),
      pageMeta: document.getElementById("pageMeta"),
      matchMeta: document.getElementById("matchMeta"),
      results: document.getElementById("results"),
      profilePanel: document.getElementById("profilePanel"),
      profileModal: document.getElementById("profileModal"),
      profileClose: document.getElementById("profileClose"),
      aiPanel: document.getElementById("aiPanel"),
      suggestions: document.getElementById("suggestions"),
      suggestionStrip: document.getElementById("suggestionStrip"),
      suggestionBoxes: document.getElementById("suggestionBoxes"),
      popularSearchBar: document.getElementById("popularSearchBar"),
      emptyState: document.getElementById("emptyState"),
      geoNavLink: document.getElementById("geoNavLink"),
      sourceNavLink: document.getElementById("sourceNavLink"),
      kpiNavLink: document.getElementById("kpiNavLink")
    }};

    localStorage.removeItem("leadmatrix-theme");
    document.body.classList.remove("dark-mode");

    function esc(value) {{
      return String(value ?? "").replace(/[&<>"']/g, (ch) => ({{ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }})[ch]);
    }}

    function fmt(value) {{
      return new Intl.NumberFormat("en-US").format(value || 0);
    }}

    function pct(value, total) {{
      const safeTotal = Math.max(Number(total || 0), 1);
      return `${{Math.round((Number(value || 0) / safeTotal) * 100)}}%`;
    }}

    function contactabilityValue(label) {{
      const normalized = String(label || "")
        .toLowerCase()
        .replace(/[+&-]/g, " ")
        .trim()
        .replace(/\\s+/g, " ");
      const values = {{
        "with email": "with_email",
        "email": "with_email",
        "with phone": "with_phone",
        "with phone number": "with_phone_number",
        "phone": "with_phone",
        "no phone": "no_phone",
        "email phone": "email_phone",
        "email and phone": "email_phone",
        "email only": "with_email",
        "phone only": "with_phone",
        "with mobile": "with_mobile",
        "mobile": "with_mobile",
        "company backed": "company_backed",
        "source backed": "source_backed"
      }};
      return values[normalized] || normalized.replace(/\\s+/g, "_");
    }}

    function updateSidebarTargets(hasSearch) {{
      if (els.geoNavLink) els.geoNavLink.href = hasSearch ? "#searchTopCountries" : "#overviewTopCountries";
      if (els.sourceNavLink) els.sourceNavLink.href = hasSearch ? "#searchSourceMix" : "#overviewSourceMix";
      if (els.kpiNavLink) els.kpiNavLink.href = hasSearch ? "#searchStats" : "#overviewStats";
    }}

    function statVisual(kind, value, baseTotal) {{
      const total = Math.max(Number(baseTotal || 0), 1);
      const percent = Math.max(1, Math.min(Math.round((Number(value || 0) / total) * 100), 100));
      if (kind === "all" || !kind) {{
        return `
          <div class="stat-viz stat-bars" aria-hidden="true">
            <span style="height:42%"></span><span style="height:68%"></span><span style="height:52%"></span>
            <span style="height:86%"></span><span style="height:61%"></span><span style="height:76%"></span>
          </div>
        `;
      }}
      if (kind === "with_email") {{
        return `<div class="stat-viz stat-ring" style="--p:${{percent}}%;" aria-hidden="true"><span>${{percent}}%</span></div>`;
      }}
      if (kind === "with_phone") {{
        return `
          <div class="stat-viz stat-spark" aria-hidden="true">
            <svg viewBox="0 0 140 44" role="img">
              <path class="spark-fill" d="M0 35 C18 20 26 31 40 21 S65 7 82 20 S112 37 140 14 L140 44 L0 44 Z"></path>
              <path class="spark-line" d="M0 35 C18 20 26 31 40 21 S65 7 82 20 S112 37 140 14"></path>
            </svg>
          </div>
        `;
      }}
      if (kind === "email_phone") {{
        const direct = Math.max(8, Math.min(percent, 100));
        const secondary = Math.max(6, Math.min(100 - direct + 18, 76));
        return `
          <div class="stat-viz stat-segments" aria-hidden="true">
            <span style="width:${{direct}}%"></span>
            <span style="width:${{secondary}}%"></span>
            <span style="width:42%"></span>
          </div>
        `;
      }}
      if (kind === "company_backed") {{
        return `
          <div class="stat-viz stat-area" aria-hidden="true">
            <svg viewBox="0 0 140 46" role="img">
              <path class="area-fill" d="M0 36 L18 28 L36 32 L54 18 L72 22 L90 10 L108 16 L126 8 L140 13 L140 46 L0 46 Z"></path>
              <path class="area-line" d="M0 36 L18 28 L36 32 L54 18 L72 22 L90 10 L108 16 L126 8 L140 13"></path>
            </svg>
          </div>
        `;
      }}
      return `<div class="stat-viz stat-pulse" aria-hidden="true"><span></span><span></span><span></span><span></span></div>`;
    }}

    function setFeedback(message, isError = false) {{
      els.feedback.textContent = message;
      els.feedback.style.color = isError ? "#a43c2b" : "var(--muted)";
    }}

    function renderLoadingState(message = "Loading matching contacts") {{
      if (els.workspace) els.workspace.style.display = "grid";
      if (els.overviewInsights) els.overviewInsights.classList.remove("visible");
      if (els.searchInsights) els.searchInsights.classList.remove("visible");
      if (els.popularSearchBar) els.popularSearchBar.classList.remove("visible");
      if (els.suggestionStrip) els.suggestionStrip.classList.remove("visible");
      if (els.emptyState) els.emptyState.style.display = "none";
      if (els.rightStatsMount) {{
        els.rightStatsMount.classList.add("visible");
        els.rightStatsMount.innerHTML = `
          <div class="loading-state">
            <div class="loading-card">
              <div class="loading-spinner" aria-hidden="true"></div>
              <div class="loading-title">Loading stats</div>
              <div>Counting the matched set.</div>
              <div class="loading-bars"><span></span><span></span><span></span></div>
            </div>
          </div>
        `;
      }}
      if (els.results) {{
        els.results.innerHTML = `
          <div class="loading-state" role="status" aria-live="polite">
            <div class="loading-card">
              <div class="loading-spinner" aria-hidden="true"></div>
              <div class="loading-title">${{esc(message)}}</div>
              <div>Searching the contact index and preparing results.</div>
              <div class="loading-bars"><span></span><span></span><span></span></div>
            </div>
          </div>
        `;
      }}
      if (els.pageMeta) els.pageMeta.textContent = "Loading results...";
      if (els.matchMeta) els.matchMeta.textContent = "Searching";
      if (els.aiPanel) els.aiPanel.innerHTML = '<div class="ai-empty">AI Insight will be available after the search finishes.</div>';
      if (els.prevPage) els.prevPage.disabled = true;
      if (els.nextPage) els.nextPage.disabled = true;
    }}

    function paramsFromForm(cursor = "") {{
      return new URLSearchParams({{
        q: els.query.value.trim(),
        profession: els.profession.value.trim(),
        industry: els.industry.value.trim(),
        location: els.location.value.trim(),
        email_domain: els.emailDomain.value.trim(),
        company: els.company.value.trim(),
        city: els.city.value.trim(),
        state: els.state.value.trim(),
        zip_code: els.zipCode.value.trim(),
        company_size: els.companySize.value.trim(),
        source: els.source.value.trim(),
        contactability: els.contactability.value.trim(),
        homeowner_status: els.homeownerStatus.value.trim(),
        last_verified_after: els.lastVerifiedAfter.value.trim(),
        last_updated_after: els.lastUpdatedAfter.value.trim(),
        freshness_days: els.freshnessDays.value.trim(),
        exclude_terms: els.excludeTerms.value.trim(),
        exclude_profession: els.excludeProfession.value.trim(),
        exclude_industry: els.excludeIndustry.value.trim(),
        exclude_company: els.excludeCompany.value.trim(),
        exclude_email_domain: els.excludeEmailDomain.value.trim(),
        exclude_company_size: els.excludeCompanySize.value.trim(),
        exclude_status: els.excludeStatus.value.trim(),
        apply_suppression: "1",
        campaign_use_case: els.campaignUseCase.value.trim(),
        cursor,
        limit: "10"
      }});
    }}

    function dashboardParamsWithFacet(facetKey, facetValue) {{
      const params = new URLSearchParams({{
        q: els.query.value.trim(),
        profession: els.profession.value.trim(),
        industry: els.industry.value.trim(),
        location: els.location.value.trim(),
        email_domain: els.emailDomain.value.trim(),
        company: els.company.value.trim(),
        city: els.city.value.trim(),
        state: els.state.value.trim(),
        zip_code: els.zipCode.value.trim(),
        company_size: els.companySize.value.trim(),
        source: els.source.value.trim(),
        contactability: els.contactability.value.trim(),
        homeowner_status: els.homeownerStatus.value.trim(),
        last_verified_after: els.lastVerifiedAfter.value.trim(),
        last_updated_after: els.lastUpdatedAfter.value.trim(),
        freshness_days: els.freshnessDays.value.trim(),
        exclude_terms: els.excludeTerms.value.trim(),
        exclude_profession: els.excludeProfession.value.trim(),
        exclude_industry: els.excludeIndustry.value.trim(),
        exclude_company: els.excludeCompany.value.trim(),
        exclude_email_domain: els.excludeEmailDomain.value.trim(),
        exclude_company_size: els.excludeCompanySize.value.trim(),
        exclude_status: els.excludeStatus.value.trim(),
        apply_suppression: "1",
        campaign_use_case: els.campaignUseCase.value.trim()
      }});
      if (facetKey && facetValue) params.set(facetKey, facetKey === "contactability" ? contactabilityValue(facetValue) : facetValue);
      [...params.keys()].forEach((key) => {{
        if (!params.get(key)) params.delete(key);
      }});
      return params;
    }}

    function dashboardParamsFromForm() {{
      const params = paramsFromForm("");
      params.delete("cursor");
      params.delete("limit");
      [...params.keys()].forEach((key) => {{
        if (!params.get(key)) params.delete(key);
      }});
      return params;
    }}

    function persistSearchUrl() {{
      const params = dashboardParamsFromForm();
      const queryString = params.toString();
      window.history.replaceState({{}}, "", queryString ? `/dashboards?${{queryString}}` : "/dashboards");
    }}

    function applyFacet(facetKey, facetValue) {{
      if (!facetKey || !facetValue) return;
      const targets = {{
        profession: els.profession,
        industry: els.industry,
        location: els.location,
        email_domain: els.emailDomain,
        company: els.company,
        city: els.city,
        state: els.state,
        zip_code: els.zipCode,
        company_size: els.companySize,
        source: els.source,
        contactability: els.contactability
      }};
      const normalizedValue = facetKey === "contactability" ? contactabilityValue(facetValue) : facetValue;
      if (targets[facetKey]) {{
        targets[facetKey].value = normalizedValue;
      }} else {{
        els.query.value = normalizedValue;
      }}
      const params = dashboardParamsWithFacet(facetKey, normalizedValue);
      window.history.pushState({{}}, "", `/dashboards?${{params.toString()}}`);
      state.cursorStack = [];
      runSearch("", 1);
    }}

    function renderFilterChips(filters) {{
      const labels = {{
        q: "Query",
        profession: "Role",
        industry: "Industry",
        location: "Location",
        email_domain: "Email domain",
        company: "Company",
        seniority: "Seniority",
        source: "Source",
        contactability: "Contactability",
        city: "City",
        state: "State",
        zip_code: "ZIP",
        company_size: "Company size",
        homeowner_status: "Homeowner",
        last_verified_after: "Verified after",
        last_updated_after: "Updated after",
        exclude_terms: "Exclude",
        exclude_profession: "Exclude roles",
        exclude_industry: "Exclude industries",
        exclude_company: "Exclude companies",
        exclude_email_domain: "Exclude domains",
        exclude_company_size: "Exclude size",
        exclude_status: "Exclude status",
        campaign_use_case: "Campaign"
      }};
      const chips = Object.entries(labels)
        .map(([key, label]) => {{
          const rawValue = filters ? filters[key] : "";
          const value = key === "show_all" && rawValue ? "all" : (Array.isArray(rawValue) ? rawValue.filter(Boolean).join(", ") : rawValue);
          if (!value) return "";
          return `<span class="filter-chip"><span>${{esc(label)}}</span><strong>${{esc(value)}}</strong></span>`;
        }})
        .filter(Boolean);
      els.activeFilters.innerHTML = chips.join("");
    }}

    function fallbackSuggestions(query = "") {{
      const base = query || "teacher";
      return [
        base,
        `${{base}} with phone`,
        `${{base}} in usa`,
        `${{base}} at company`
      ];
    }}

    function renderSuggestionBoxes(items, source = "Suggested") {{
      const labels = [...new Set((items || []).map((item) => String(item || "").trim()).filter(Boolean))].slice(0, 4);
      const finalLabels = labels.length ? labels : fallbackSuggestions(els.query.value.trim());
      els.suggestionBoxes.innerHTML = finalLabels.map((label) => `
        <button type="button" class="suggestion-card" data-query="${{esc(label)}}">
          <span>${{esc(source)}}</span>
          ${{esc(label)}}
        </button>
      `).join("");
      els.suggestionStrip.classList.add("visible");
      els.suggestionBoxes.querySelectorAll(".suggestion-card").forEach((node) => {{
        node.addEventListener("click", () => {{
          els.query.value = node.dataset.query || "";
          state.cursorStack = [];
          runSearch("", 1);
        }});
      }});
    }}

    async function refreshSuggestionBoxes() {{
      const q = els.query.value.trim();
      if (!q) {{
        renderSuggestionBoxes(fallbackSuggestions("teacher"), "Popular");
        return;
      }}
      try {{
        const res = await fetch(`/dashboards/api/suggestions?q=${{encodeURIComponent(q)}}&kind=all&limit=12`, {{ cache: "no-store" }});
        if (!res.ok) throw new Error("Suggestions unavailable");
        const data = await res.json();
        const labels = (data.suggestions || []).map((item) => item.label);
        renderSuggestionBoxes(labels.length ? labels : fallbackSuggestions(q), "Refine");
      }} catch (error) {{
        renderSuggestionBoxes(fallbackSuggestions(q), "Refine");
      }}
    }}

    async function loadCitiesForState(keepSelected = true) {{
      const selectedState = els.state.value.trim();
      const selectedCity = keepSelected ? (els.city.dataset.selectedCity || els.city.value || "") : "";
      els.city.innerHTML = '<option value="">Select city</option>';
      els.city.disabled = !selectedState;
      if (!selectedState) return;
      try {{
        const res = await fetch(`/dashboards/api/state-cities?state=${{encodeURIComponent(selectedState)}}&limit=500`, {{ cache: "no-store" }});
        if (!res.ok) throw new Error("Cities unavailable");
        const data = await res.json();
        const cities = data.cities || [];
        els.city.innerHTML = '<option value="">Select city</option>' + cities.map((item) => {{
          const label = String(item.label || "").trim();
          if (!label) return "";
          return `<option value="${{esc(label)}}">${{esc(label)}}</option>`;
        }}).join("");
        if (selectedCity) {{
          const hasSelected = [...els.city.options].some((option) => option.value.toLowerCase() === selectedCity.toLowerCase());
          if (!hasSelected) {{
            els.city.insertAdjacentHTML("beforeend", `<option value="${{esc(selectedCity)}}">${{esc(selectedCity)}}</option>`);
          }}
          els.city.value = selectedCity;
        }}
      }} catch (error) {{
        if (selectedCity) {{
          els.city.innerHTML = `<option value="">Select city</option><option value="${{esc(selectedCity)}}">${{esc(selectedCity)}}</option>`;
          els.city.value = selectedCity;
        }}
      }}
    }}

    function renderDistribution(target, rows, baseTotal = null, facetKey = "") {{
      if (!rows || !rows.length) {{
        target.innerHTML = '<div class="empty">No records yet.</div>';
        return;
      }}
      const usableRows = rows.filter((row) => Number(row.total || 0) > 0);
      if (!usableRows.length) {{
        target.innerHTML = '<div class="empty">No records yet.</div>';
        return;
      }}
      const max = Math.max(...usableRows.map((row) => row.total), 1);
      const total = Number(baseTotal || 0) || usableRows.reduce((sum, row) => sum + Number(row.total || 0), 0) || 1;
      target.innerHTML = usableRows.map((row) => `
        <a class="metric-row metric-link" href="/dashboards?${{dashboardParamsWithFacet(facetKey, row.label).toString()}}" data-facet-key="${{esc(facetKey)}}" data-facet-value="${{esc(row.label)}}">
          <div class="metric-head">
            <strong>${{esc(row.label)}}</strong>
            <span>${{fmt(row.total)}} <em>${{pct(row.total, total)}}</em></span>
          </div>
          <div class="metric-track"><div class="metric-fill" style="width:${{Math.max(8, (row.total / max) * 100)}}%"></div></div>
        </a>
      `).join("");
    }}

    function renderGeoDistribution(target, rows, baseTotal = null, facetKey = "") {{
      const usableRows = (rows || []).filter((row) => Number(row.total || 0) > 0).slice(0, 8);
      if (!usableRows.length) {{
        target.innerHTML = '<div class="empty">No records yet.</div>';
        return;
      }}
      const max = Math.max(...usableRows.map((row) => Number(row.total || 0)), 1);
      const total = Number(baseTotal || 0) || usableRows.reduce((sum, row) => sum + Number(row.total || 0), 0) || 1;
      target.innerHTML = `<div class="geo-list">${{usableRows.map((row, index) => {{
        const value = Number(row.total || 0);
        const level = Math.max(1, Math.min(12, Math.round((value / max) * 12)));
        const cells = Array.from({{ length: 12 }}, (_, cellIndex) => `<span class="${{cellIndex < level ? "is-hot" : ""}}"></span>`).join("");
        return `
        <a class="geo-row metric-link" href="/dashboards?${{dashboardParamsWithFacet(facetKey, row.label).toString()}}" data-facet-key="${{esc(facetKey)}}" data-facet-value="${{esc(row.label)}}">
          <div class="geo-topline">
            <div class="geo-rank">${{String(index + 1).padStart(2, "0")}}</div>
            <strong>${{esc(row.label)}}</strong>
          </div>
          <div class="geo-main">
            <span class="geo-value">${{fmt(value)}}</span>
            <span>${{pct(value, total)}}</span>
          </div>
          <div class="geo-signal" aria-hidden="true">${{cells}}</div>
        </a>`;
      }}).join("")}}</div>`;
    }}

    function renderContactBars(target, rows, baseTotal = null, facetKey = "") {{
      const usableRows = (rows || []).filter((row) => Number(row.total || 0) > 0).slice(0, 5);
      if (!usableRows.length) {{
        target.innerHTML = '<div class="empty">No records yet.</div>';
        return;
      }}
      const colors = ["#0f766e", "#2563eb", "#7c3aed", "#ea580c", "#be123c"];
      const total = Number(baseTotal || 0) || usableRows.reduce((sum, row) => sum + Number(row.total || 0), 0) || 1;
      const max = Math.max(total, ...usableRows.map((row) => Number(row.total || 0)));
      const bars = [`
        <a class="contact-bar-row metric-link" href="/dashboards?${{dashboardParamsWithFacet("show_all", "1").toString()}}" data-facet-key="show_all" data-facet-value="1">
          <div class="contact-bar-meta"><strong>Total data</strong><span>${{fmt(total)}} · 100%</span></div>
          <div class="contact-bar-track"><div style="width:100%;background:#111827;"></div></div>
        </a>
      `];
      usableRows.forEach((row, index) => {{
        const value = Number(row.total || 0);
        const facetValue = facetKey === "contactability" ? contactabilityValue(row.label) : row.label;
        bars.push(`
          <a class="contact-bar-row metric-link" href="/dashboards?${{dashboardParamsWithFacet(facetKey, facetValue).toString()}}" data-facet-key="${{esc(facetKey)}}" data-facet-value="${{esc(facetValue)}}">
            <div class="contact-bar-meta"><strong>${{esc(row.label)}}</strong><span>${{fmt(value)}} · ${{pct(value, total)}}</span></div>
            <div class="contact-bar-track"><div style="width:${{Math.max(5, (value / max) * 100)}}%;background:${{colors[index % colors.length]}};"></div></div>
          </a>
        `);
      }});
      target.innerHTML = `<div class="contact-bars">${{bars.join("")}}</div>`;
    }}

    function renderDonut(target, rows, baseTotal = null, facetKey = "") {{
      const usableRows = (rows || []).filter((row) => Number(row.total || 0) > 0).slice(0, 5);
      if (!usableRows.length) {{
        target.innerHTML = '<div class="empty">No records yet.</div>';
        return;
      }}
      const colors = ["#0f766e", "#2563eb", "#7c3aed", "#ea580c", "#be123c"];
      const total = Number(baseTotal || 0) || usableRows.reduce((sum, row) => sum + Number(row.total || 0), 0) || 1;
      let cursor = 0;
      const segments = [];
      const legends = [];
      usableRows.forEach((row, index) => {{
        const value = Number(row.total || 0);
        const start = cursor;
        cursor += (value / total) * 100;
        const color = colors[index % colors.length];
        segments.push(`${{color}} ${{start.toFixed(2)}}% ${{cursor.toFixed(2)}}%`);
        const facetValue = facetKey === "contactability" ? contactabilityValue(row.label) : row.label;
        const href = facetKey ? `/dashboards?${{dashboardParamsWithFacet(facetKey, facetValue).toString()}}` : "";
        const tag = href ? "a" : "div";
        const attrs = href ? ` href="${{href}}" data-facet-key="${{esc(facetKey)}}" data-facet-value="${{esc(facetValue)}}"` : "";
        legends.push(`
          <${{tag}} class="legend-row ${{href ? "metric-link legend-link" : ""}}"${{attrs}}>
            <span class="legend-swatch" style="background:${{color}}"></span>
            <span class="legend-label">${{esc(row.label)}}</span>
            <strong>${{fmt(value)}}</strong>
            <em>${{pct(value, total)}}</em>
          </${{tag}}>
        `);
      }});
      target.innerHTML = `
        <div class="donut-wrap">
          <a class="donut-chart donut-link" href="/dashboards?${{dashboardParamsWithFacet("show_all", "1").toString()}}" style="background: conic-gradient(${{segments.join(", ")}});">
            <div class="donut-hole">
              <span>Total</span>
              <strong>${{fmt(total)}}</strong>
            </div>
          </a>
          <div class="legend-list">${{legends.join("")}}</div>
        </div>
      `;
    }}

    function positionSearchInsights() {{
      if (els.rightStatsMount) els.rightStatsMount.innerHTML = "";
      if (els.rightStatsMount && els.searchStats && els.searchStats.parentElement !== els.rightStatsMount) {{
        els.rightStatsMount.appendChild(els.searchStats);
      }}
      if (els.rightStatsMount) {{
        els.rightStatsMount.classList.add("visible");
      }}
    }}

    function openProfileModal() {{
      if (els.profileModal) {{
        els.profileModal.classList.add("visible");
      }}
    }}

    function closeProfileModal() {{
      if (els.profileModal) {{
        els.profileModal.classList.remove("visible");
      }}
    }}

    function renderSearchStats(payload) {{
      positionSearchInsights();
      const stats = (payload || {{}}).stats || {{}};
      const visibleMode = (payload || {{}}).stats_mode === "visible_results";
      const cards = [
        [visibleMode ? "Visible Records" : "Matching Records", stats.total_matches || 0, visibleMode ? "Records currently shown in the result list" : "Total matching rows", "", "#"],
        ["With Email", stats.contacts_with_email || 0, "Email coverage in the current group", "with_email", "@"],
        ["With Phone", stats.contacts_with_any_phone || 0, "Phone coverage in the current group", "with_phone", "P"],
        ["Email + Phone", stats.contacts_with_email_and_phone || 0, "Best direct-reach subset in the current group", "email_phone", "+"],
        ["Company-Backed", stats.company_backed_contacts || 0, "Records with company names", "company_backed", "Co"],
        ["Source-Backed", stats.source_backed_contacts || 0, "Records with a known source", "source_backed", "S"]
      ];
      els.searchStats.innerHTML = cards.map(([label, value, note, contactability, icon]) => {{
        const href = contactability ? `/dashboards?${{dashboardParamsWithFacet("contactability", contactability).toString()}}` : "";
        const tag = href ? "a" : "article";
        const attrs = href ? ` href="${{href}}"` : "";
        return `
        <${{tag}} class="stat-card ${{href ? "stat-link" : ""}}"${{attrs}}>
          <div class="stat-top">
            <span class="stat-icon">${{esc(icon)}}</span>
            <span class="stat-menu" aria-hidden="true">...</span>
          </div>
          <div class="stat-value">${{fmt(value)}}</div>
          <div class="stat-label">${{esc(label)}}</div>
          ${{statVisual(contactability || "all", value, stats.total_matches || value)}}
          <div class="stat-note">${{esc(note)}}</div>
        </${{tag}}>
      `;
      }}).join("");
      const total = ((payload || {{}}).stats || {{}}).total_matches || 0;
      renderDistribution(els.searchTopTitles, payload.top_job_titles || [], total, "profession");
      renderContactBars(els.searchContactMix, payload.channel_coverage || [], total, "contactability");
      renderDistribution(els.searchTopIndustries, payload.top_industries || [], total, "industry");
      renderGeoDistribution(els.searchTopCountries, (payload.top_states || payload.top_countries || []), total, "state");
      renderDonut(els.searchSourceMix, payload.source_mix || [], total, "source");
      els.searchOverviewMeta.textContent = payload.stats_note || "Current search";
      if (els.searchSummaryCard) els.searchSummaryCard.textContent = payload.stats_note || "Current search";
      els.searchInsights.classList.add("visible");
      if (els.overviewInsights) els.overviewInsights.classList.remove("visible");
      if (els.emptyState) els.emptyState.style.display = "none";
      if (els.popularSearchBar) els.popularSearchBar.classList.remove("visible");
      if (els.overviewNav) els.overviewNav.classList.add("visible");
      updateSidebarTargets(true);
    }}

    function renderResults(rows) {{
      if (!rows || !rows.length) {{
        els.results.innerHTML = '<div class="empty large-empty">No matching contacts found. Try a broader role, company, or location.</div>';
        return;
      }}
      els.results.innerHTML = `
        <div class="results-table-wrap">
          <table class="results-table">
            <thead>
              <tr><th>Contact</th><th>Company</th><th>Location</th><th>Email</th><th>Status</th><th>Score</th></tr>
            </thead>
            <tbody>
              ${{rows.map((row) => `
                <tr class="results-row ${{String(state.activeId) === String(row.id) ? "active" : ""}}" data-id="${{row.id}}">
                  <td><div class="cell-primary">${{esc(row.name || "Unnamed contact")}}</div><div class="cell-secondary">${{esc(row.job_title || "Unknown title")}}</div></td>
                  <td>${{esc(row.company || "Independent")}}</td>
                  <td>${{esc(row.location || "Unknown location")}}</td>
                  <td>${{esc(row.email || "Unavailable")}}</td>
                  <td><span class="status-pill">${{esc(row.email_verification_status || "unverified")}}</span></td>
                  <td>${{esc(row.contact_score || 0)}}/99</td>
                </tr>
              `).join("")}}
            </tbody>
          </table>
        </div>
      `;
      document.querySelectorAll(".results-row").forEach((node) => {{
        node.addEventListener("click", () => loadProfile(node.dataset.id));
      }});
    }}

    function renderProfile(payload) {{
      if (!payload || payload.error) {{
        els.profilePanel.innerHTML = `
          <div class="panel-eyebrow">Profile</div>
          <h2 class="profile-name">Select a contact</h2>
          <div class="empty">${{esc((payload || {{}}).error || "Choose a result to see contact details.")}}</div>
        `;
        return;
      }}
      const c = payload.contact;
      els.profilePanel.innerHTML = `
        <div class="panel-eyebrow">Profile</div>
        <h2 class="profile-name">${{esc(c.name)}}</h2>
        <div class="profile-role">${{esc(c.job_title || "Unknown title")}}</div>
        <div class="tag-row">
          <span class="tag">${{esc(c.email_verification_status || "unverified")}}</span>
          <span class="tag">${{esc(c.contact_score || 0)}}/99 score</span>
        </div>
        <div class="detail-grid">
          <div class="detail-item"><span>Email</span><strong>${{esc(c.email || "Unavailable")}}</strong></div>
          <div class="detail-item"><span>Phone</span><strong>${{esc(c.phone || "Unavailable")}}</strong></div>
          <div class="detail-item"><span>Company</span><strong>${{esc(c.company || "Independent")}}</strong></div>
          <div class="detail-item"><span>Location</span><strong>${{esc(c.location || "Unknown")}}</strong></div>
          <div class="detail-item"><span>Industry</span><strong>${{esc(c.industry || "Unknown")}}</strong></div>
          <div class="detail-item"><span>Source</span><strong>${{esc(c.source || "Not recorded")}}</strong></div>
        </div>
      `;
    }}

    async function loadSearchOverview() {{
      if (!state.searchToken) return;
      const res = await fetch(`/dashboards/api/facets?section=search_overview&search_token=${{encodeURIComponent(state.searchToken)}}`, {{ cache: "no-store" }});
      if (!res.ok) return;
      const data = await res.json();
      const payload = data.payload || {{}};
      state.currentSearchStats = payload;
      renderSearchStats(payload);
      const totalMatches = ((payload.stats || {{}}).total_matches || 0);
      const visibleCount = (state.currentResults || []).length;
      els.pageMeta.textContent = (payload.stats_mode === "visible_results")
        ? `${{fmt(visibleCount)}} visible results`
        : `${{fmt(visibleCount)}} visible results - ${{fmt(totalMatches)}} total matches`;
    }}

    async function fetchSuggestions() {{
      const q = els.query.value.trim();
      if (q.length < 2) {{
        hideSuggestionMenu();
        return;
      }}
      const requestId = ++state.suggestionRequest;
      const res = await fetch(`/dashboards/api/suggestions?q=${{encodeURIComponent(q)}}&kind=all&limit=10`, {{ cache: "no-store" }});
      if (!res.ok) return;
      const data = await res.json();
      if (requestId !== state.suggestionRequest) return;
      renderSuggestionMenu((data.suggestions || []).map((item) => item.label));
    }}

    function renderSuggestionMenu(items) {{
      const labels = [...new Set((items || []).map((item) => String(item || "").trim()).filter(Boolean))].slice(0, 10);
      state.suggestionItems = labels;
      state.suggestionActive = labels.length ? 0 : -1;
      if (!labels.length) {{
        hideSuggestionMenu();
        return;
      }}
      els.suggestions.innerHTML = labels.map((label, index) => `
        <button type="button" class="autocomplete-option ${{index === state.suggestionActive ? "active" : ""}}" role="option" aria-selected="${{index === state.suggestionActive ? "true" : "false"}}" data-index="${{index}}">
          ${{esc(label)}}<span>Refine</span>
        </button>
      `).join("");
      els.suggestions.classList.add("visible");
      els.query.setAttribute("aria-expanded", "true");
      els.suggestions.querySelectorAll(".autocomplete-option").forEach((node) => {{
        node.addEventListener("mousedown", (event) => event.preventDefault());
        node.addEventListener("click", () => selectSuggestion(Number(node.dataset.index)));
      }});
    }}

    function hideSuggestionMenu() {{
      state.suggestionItems = [];
      state.suggestionActive = -1;
      els.suggestions.innerHTML = "";
      els.suggestions.classList.remove("visible");
      els.query.setAttribute("aria-expanded", "false");
    }}

    function syncSuggestionActive() {{
      els.suggestions.querySelectorAll(".autocomplete-option").forEach((node, index) => {{
        const active = index === state.suggestionActive;
        node.classList.toggle("active", active);
        node.setAttribute("aria-selected", active ? "true" : "false");
        if (active) node.scrollIntoView({{ block: "nearest" }});
      }});
    }}

    function selectSuggestion(index) {{
      const label = state.suggestionItems[index];
      if (!label) return;
      els.query.value = label;
      hideSuggestionMenu();
      els.query.focus();
    }}

    async function loadProfile(id, showModal = true) {{
      state.activeId = id;
      const res = await fetch(`/dashboards/api/profile/${{id}}`, {{ cache: "no-store" }});
      if (!res.ok) return;
      const data = await res.json();
      renderProfile(data);
      if (showModal) openProfileModal();
      document.querySelectorAll(".results-row").forEach((node) => {{
        node.classList.toggle("active", String(node.dataset.id) === String(id));
      }});
    }}

    async function runSearch(cursor = "", page = 1) {{
      if (state.loading) return;
      state.loading = true;
      els.searchBtn.disabled = true;
      els.searchBtn.textContent = "Loading...";
      setFeedback("Searching contacts...");
      document.body.classList.remove("overview-mode");
      document.body.classList.add("search-mode");
      els.heroSection.classList.add("compact");
      renderLoadingState("Loading matching contacts");
      try {{
        const res = await fetch(`/dashboards/api/search?${{paramsFromForm(cursor).toString()}}`, {{ cache: "no-store" }});
        if (!res.ok) throw new Error(`Search failed with status ${{res.status}}`);
        const data = await res.json();
        state.cursor = cursor;
        state.page = page;
        state.nextCursor = data.next_cursor || null;
        state.hasMore = Boolean(data.has_more);
        state.searchToken = data.search_token || "";
        state.currentResults = data.results || [];
        state.currentRuntime = data.runtime || {{}};
        state.currentFilters = data.applied_filters || {{}};
        state.currentSearchStats = data.page_insights || null;
        state.activeId = null;
        persistSearchUrl();
        if (els.workspace) els.workspace.style.display = "grid";
        if (els.popularSearchBar) els.popularSearchBar.classList.remove("visible");
        renderFilterChips(state.currentFilters);
        await refreshSuggestionBoxes();
        renderResults(state.currentResults);
        const runtime = data.runtime || {{}};
        const summary = data.summary || {{}};
        const relaxedMessage = runtime.relaxation_message || summary.relaxation_message || "";
        els.matchMeta.textContent = runtime.search_relaxed ? "Broadened result set" : "Filtered result set";
        els.pageMeta.textContent = runtime.search_relaxed
          ? `${{fmt(summary.current_page_results || 0)}} visible results - broadened search`
          : `${{fmt(summary.current_page_results || 0)}} visible results`;
        els.prevPage.disabled = state.page <= 1;
        els.nextPage.disabled = !state.hasMore;
        setFeedback(runtime.search_relaxed ? relaxedMessage : `Showing records for your current search.`);
        closeProfileModal();
        renderProfile(data.results && data.results.length ? {{ error: "Select a result to view the contact profile." }} : {{ error: "No matching contact profile available." }});
        await loadSearchOverview();
      }} catch (error) {{
        console.error(error);
        setFeedback(error.message || "Search failed.", true);
      }} finally {{
        state.loading = false;
        els.searchBtn.disabled = false;
        els.searchBtn.textContent = "Search";
      }}
    }}

    async function runAiAssist() {{
      if (!state.currentResults || !state.currentResults.length) {{
        setFeedback("Run a search first, then AI Insight can summarize the visible results.", true);
        if (els.aiPanel) {{
          els.aiPanel.innerHTML = '<div class="ai-empty">Run a search first so AI Insight can summarize the current result set.</div>';
        }}
        return;
      }}
      els.aiPanel.textContent = "Generating insight from the full matched search...";
      const body = {{
        q: els.query.value.trim(),
        profession: els.profession.value.trim(),
        industry: els.industry.value.trim(),
        location: els.location.value.trim(),
        email_domain: els.emailDomain.value.trim(),
        company: els.company.value.trim(),
        city: els.city.value.trim(),
        state: els.state.value.trim(),
        zip_code: els.zipCode.value.trim(),
        company_size: els.companySize.value.trim(),
        source: els.source.value.trim(),
        contactability: els.contactability.value.trim(),
        homeowner_status: els.homeownerStatus.value.trim(),
        last_verified_after: els.lastVerifiedAfter.value.trim(),
        last_updated_after: els.lastUpdatedAfter.value.trim(),
        freshness_days: els.freshnessDays.value.trim(),
        exclude_terms: els.excludeTerms.value.trim(),
        exclude_profession: els.excludeProfession.value.trim(),
        exclude_industry: els.excludeIndustry.value.trim(),
        exclude_company: els.excludeCompany.value.trim(),
        exclude_email_domain: els.excludeEmailDomain.value.trim(),
        exclude_company_size: els.excludeCompanySize.value.trim(),
        exclude_status: els.excludeStatus.value.trim(),
        apply_suppression: "1",
        campaign_use_case: els.campaignUseCase.value.trim(),
        search_token: state.searchToken,
        search_snapshot: {{
          results: (state.currentResults || []).slice(0, 8),
          applied_filters: state.currentFilters || {{}},
          runtime: state.currentRuntime || {{}},
          overview: state.currentSearchStats || {{}}
        }}
      }};
      const res = await fetch(`/dashboards/api/ai/search-assist`, {{
        method: "POST",
        cache: "no-store",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify(body)
      }});
      if (!res.ok) {{
        els.aiPanel.textContent = "AI insight is unavailable right now.";
        return;
      }}
      const data = await res.json();
      const timings = data.timings || {{}};
      const queries = (data.suggested_queries || []).map((item) => `<button type="button" class="tag ai-query" data-query="${{esc(item)}}">${{esc(item)}}</button>`).join("");
      const insights = (data.insights || []).map((item) => `<li>${{esc(item)}}</li>`).join("");
      const strategy = (data.strategy || []).map((item) => `<li>${{esc(item)}}</li>`).join("");
      const totalMs = timings.model_total_ms ?? "n/a";
      els.aiPanel.innerHTML = `
        <div class="panel-eyebrow">AI Insight</div>
        <div class="ai-summary">${{esc(data.summary || "No insight available.")}}</div>
        <div class="ai-meta">
          <span class="ai-pill">${{esc(data.status || "unknown")}}</span>
          <span class="ai-pill">${{esc(data.model || "unknown")}}</span>
          <span class="ai-pill">${{esc(totalMs)}}ms</span>
        </div>
        <div class="ai-section">
          <div class="ai-section-title">What this means</div>
          ${{insights ? `<ul class="ai-list">${{insights}}</ul>` : '<div class="muted">No grounded details returned.</div>'}}
        </div>
        <div class="ai-section">
          <div class="ai-section-title">Next moves</div>
          ${{strategy ? `<ul class="ai-list">${{strategy}}</ul>` : '<div class="muted">No next move suggestions returned.</div>'}}
        </div>
        <div class="ai-section">
          <div class="ai-section-title">Follow-up searches</div>
          <div class="tag-row">${{queries || '<span class="muted">No follow-up suggestions.</span>'}}</div>
        </div>
      `;
      els.aiPanel.querySelectorAll(".ai-query").forEach((node) => {{
        node.addEventListener("click", () => {{
          const query = node.dataset.query || "";
          if (!query) return;
          els.query.value = query;
          state.cursorStack = [];
          runSearch("", 1);
        }});
      }});
    }}

    function exportCurrentSearch() {{
      const params = new URLSearchParams({{
        q: els.query.value.trim(),
        profession: els.profession.value.trim(),
        industry: els.industry.value.trim(),
        location: els.location.value.trim(),
        email_domain: els.emailDomain.value.trim(),
        company: els.company.value.trim(),
        city: els.city.value.trim(),
        state: els.state.value.trim(),
        zip_code: els.zipCode.value.trim(),
        company_size: els.companySize.value.trim(),
        source: els.source.value.trim(),
        contactability: els.contactability.value.trim(),
        homeowner_status: els.homeownerStatus.value.trim(),
        last_verified_after: els.lastVerifiedAfter.value.trim(),
        last_updated_after: els.lastUpdatedAfter.value.trim(),
        freshness_days: els.freshnessDays.value.trim(),
        exclude_terms: els.excludeTerms.value.trim(),
        exclude_profession: els.excludeProfession.value.trim(),
        exclude_industry: els.excludeIndustry.value.trim(),
        exclude_company: els.excludeCompany.value.trim(),
        exclude_email_domain: els.excludeEmailDomain.value.trim(),
        exclude_company_size: els.excludeCompanySize.value.trim(),
        exclude_status: els.excludeStatus.value.trim(),
        apply_suppression: "1",
        campaign_use_case: els.campaignUseCase.value.trim(),
        search_token: state.searchToken
      }});
      window.location.href = `/dashboards/export.csv?${{params.toString()}}`;
    }}

    els.searchForm.addEventListener("submit", (event) => {{
      event.preventDefault();
      state.cursorStack = [];
      runSearch("", 1);
    }});
    els.query.addEventListener("input", fetchSuggestions);
    els.query.addEventListener("focus", () => {{
      if (state.suggestionItems.length) {{
        els.suggestions.classList.add("visible");
        els.query.setAttribute("aria-expanded", "true");
      }} else {{
        fetchSuggestions();
      }}
    }});
    els.query.addEventListener("keydown", (event) => {{
      if (!els.suggestions.classList.contains("visible") || !state.suggestionItems.length) return;
      if (event.key === "ArrowDown") {{
        event.preventDefault();
        state.suggestionActive = (state.suggestionActive + 1) % state.suggestionItems.length;
        syncSuggestionActive();
      }} else if (event.key === "ArrowUp") {{
        event.preventDefault();
        state.suggestionActive = (state.suggestionActive - 1 + state.suggestionItems.length) % state.suggestionItems.length;
        syncSuggestionActive();
      }} else if (event.key === "Enter" && state.suggestionActive >= 0) {{
        event.preventDefault();
        selectSuggestion(state.suggestionActive);
      }} else if (event.key === "Escape") {{
        hideSuggestionMenu();
      }}
    }});
    document.addEventListener("click", (event) => {{
      if (!event.target.closest(".field")) hideSuggestionMenu();
    }});
    els.state.addEventListener("change", () => {{
      els.city.dataset.selectedCity = "";
      loadCitiesForState(false);
    }});
    els.aiBtn.addEventListener("click", runAiAssist);
    if (els.sidebarAiBtn) els.sidebarAiBtn.addEventListener("click", runAiAssist);
    els.inlineExportBtn.addEventListener("click", exportCurrentSearch);
    if (els.profileClose) {{
      els.profileClose.addEventListener("click", closeProfileModal);
    }}
    if (els.profileModal) {{
      els.profileModal.addEventListener("click", (event) => {{
        if (event.target === els.profileModal) closeProfileModal();
      }});
    }}
    document.addEventListener("keydown", (event) => {{
      if (event.key === "Escape") closeProfileModal();
    }});
    els.prevPage.addEventListener("click", () => {{
      if (!state.cursorStack.length) return;
      const previousCursor = state.cursorStack.pop();
      runSearch(previousCursor, Math.max(1, state.page - 1));
    }});
    els.nextPage.addEventListener("click", () => {{
      if (!state.hasMore || !state.nextCursor) return;
      state.cursorStack.push(state.cursor);
      runSearch(state.nextCursor, state.page + 1);
    }});
    document.addEventListener("click", (event) => {{
      const node = event.target.closest(".metric-link");
      if (!node) return;
      const facetKey = node.dataset.facetKey || "";
      const facetValue = node.dataset.facetValue || "";
      if (!facetKey || !facetValue) return;
      event.preventDefault();
      applyFacet(facetKey, facetValue);
    }});
    document.querySelectorAll(".example-chip").forEach((node) => {{
      node.addEventListener("click", () => {{
        els.query.value = node.dataset.query || "";
        state.cursorStack = [];
        runSearch("", 1);
      }});
    }});
    document.querySelectorAll(".popular-chip").forEach((node) => {{
      node.addEventListener("click", () => {{
        els.query.value = node.dataset.query || "";
        state.cursorStack = [];
        runSearch("", 1);
      }});
    }});
    document.querySelectorAll(".sidebar-query").forEach((node) => {{
      node.addEventListener("click", () => {{
        els.query.value = node.dataset.query || "";
        state.cursorStack = [];
        runSearch("", 1);
      }});
    }});
    document.querySelectorAll(".popular-arrow").forEach((node) => {{
      node.addEventListener("click", () => {{
        const scroller = document.querySelector(".popular-scroll");
        const direction = Number(node.dataset.direction || 1);
        if (scroller) scroller.scrollBy({{ left: direction * 260, behavior: "smooth" }});
      }});
    }});

    els.prevPage.disabled = state.page <= 1;
    els.nextPage.disabled = !state.hasMore;
    updateSidebarTargets(Boolean(state.searchToken));
    loadCitiesForState(true);
    if (state.currentResults && state.currentResults.length) {{
      renderResults(state.currentResults);
    }}
    if (state.searchToken && state.currentSearchStats) {{
      renderFilterChips(state.currentFilters || {{}});
      refreshSuggestionBoxes();
      renderSearchStats(state.currentSearchStats);
      if ((state.currentSearchStats || {{}}).stats_mode === "visible_results") {{
        els.pageMeta.textContent = `${{fmt((state.currentResults || []).length)}} visible results`;
      }} else {{
        els.pageMeta.textContent = `${{fmt((state.currentResults || []).length)}} visible results - ${{fmt(((state.currentSearchStats || {{}}).stats || {{}}).total_matches || 0)}} total matches`;
      }}
      if (els.emptyState) els.emptyState.style.display = "none";
    }} else if (state.searchToken) {{
      refreshSuggestionBoxes();
      loadSearchOverview();
    }}
  </script>
</body>
</html>"""
