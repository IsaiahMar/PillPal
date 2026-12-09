"""HTML versions of PillPal's emails. The plain-text version is always sent alongside.

Email clients ignore stylesheets and most modern CSS, so these use tables and inline styles
only, with no images (many clients block them) and no web fonts. Every value that comes from
a person (names, medicines, instructions) is escaped.
"""
from html import escape

BRAND = "#0f766e"
BRAND_DEEP = "#115e59"
BRAND_SOFT = "#e7f3f1"
INK = "#0d1b1a"
INK_2 = "#45524f"
INK_3 = "#5f6b68"
LINE = "#e1e5df"
CANVAS = "#f4f6f3"
WARN = "#a35a00"
WARN_SOFT = "#fef6e7"
WARN_LINE = "#f6c56b"
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"


def _logo() -> str:
    # A two-tone capsule drawn with two rounded spans, then the wordmark.
    return (
        '<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>'
        f'<td style="padding-right:10px;vertical-align:middle;">'
        f'<span style="display:inline-block;width:14px;height:12px;background:{BRAND};'
        'border-radius:6px 0 0 6px;"></span>'
        f'<span style="display:inline-block;width:14px;height:12px;background:#ffffff;'
        f'border:2px solid {BRAND};border-left:0;border-radius:0 6px 6px 0;box-sizing:border-box;"></span>'
        "</td>"
        f'<td style="font-family:{FONT};font-size:20px;font-weight:700;letter-spacing:-0.4px;'
        f'color:{INK};vertical-align:middle;">PillPal</td>'
        "</tr></table>"
    )


def _button(label: str, url: str, color: str = BRAND) -> str:
    return (
        '<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:28px 0 8px;"><tr>'
        f'<td style="border-radius:10px;background:{color};">'
        f'<a href="{escape(url, quote=True)}" style="display:inline-block;padding:14px 26px;'
        f'font-family:{FONT};font-size:16px;font-weight:600;color:#ffffff;text-decoration:none;'
        f'border-radius:10px;">{escape(label)}</a>'
        "</td></tr></table>"
    )


def _layout(preheader: str, eyebrow: str, eyebrow_color: str, title: str, inner: str, footer: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><title>{escape(title)}</title></head>
<body style="margin:0;padding:0;background:{CANVAS};">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:{CANVAS};">{escape(preheader)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:{CANVAS};">
<tr><td align="center" style="padding:32px 16px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px;">
<tr><td style="padding:0 4px 18px;">{_logo()}</td></tr>
<tr><td style="background:#ffffff;border:1px solid {LINE};border-radius:16px;padding:32px 32px 28px;">
<p style="margin:0 0 8px;font-family:{FONT};font-size:12px;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;color:{eyebrow_color};">{escape(eyebrow)}</p>
<h1 style="margin:0 0 16px;font-family:{FONT};font-size:26px;line-height:1.25;font-weight:700;letter-spacing:-0.5px;color:{INK};">{escape(title)}</h1>
{inner}
</td></tr>
<tr><td style="padding:20px 8px 0;font-family:{FONT};font-size:13px;line-height:1.55;color:{INK_3};">{footer}</td></tr>
</table>
</td></tr></table>
</body></html>"""


def _p(text: str, color: str = INK_2, size: int = 16, margin: str = "0 0 16px") -> str:
    return f'<p style="margin:{margin};font-family:{FONT};font-size:{size}px;line-height:1.55;color:{color};">{text}</p>'


def _med_rows(items: list[tuple[str, str, str]], accent: str, tint: str) -> str:
    """items: (left label, main line, detail line). Left label may be blank."""
    rows = []
    for left, main, detail in items:
        left_cell = (
            f'<td style="width:86px;padding:14px 0 14px 16px;vertical-align:top;font-family:{FONT};'
            f'font-size:14px;font-weight:700;color:{accent};white-space:nowrap;">{escape(left)}</td>'
            if left else ""
        )
        detail_html = (
            f'<div style="margin-top:3px;font-size:14px;color:{INK_3};">{escape(detail)}</div>' if detail else ""
        )
        rows.append(
            f'<tr><td style="padding:0 0 8px;"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
            f'style="background:{tint};border-left:4px solid {accent};border-radius:10px;"><tr>{left_cell}'
            f'<td style="padding:14px 16px;font-family:{FONT};font-size:16px;font-weight:600;color:{INK};">'
            f"{escape(main)}{detail_html}</td></tr></table></td></tr>"
        )
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:4px 0 0;">'
        + "".join(rows) + "</table>"
    )


DISCLAIMER = "PillPal reminds and records. It never changes your doses or gives medical advice."


def dose_reminder(first: str, time_label: str, meds: list[tuple[str, str, str]], url: str) -> str:
    """meds: (name, "10 mg · 1 pill", instructions)."""
    count = "this medicine" if len(meds) == 1 else f"these {len(meds)} medicines"
    inner = (
        _p(f"Hi {escape(first)}, it&rsquo;s time to take {count}.")
        + _med_rows([("", f"{name}  ·  {dose}", note) for name, dose, note in meds], BRAND, BRAND_SOFT)
        + _button("Mark as taken", url)
        + _p("Already taken it? Tap the button so your record and pill count stay right.", INK_3, 14, "8px 0 0")
    )
    return _layout(
        f"{', '.join(m[0] for m in meds)} at {time_label}",
        "Medicine reminder", BRAND, f"Time for your {time_label} medicine", inner,
        f"{DISCLAIMER}<br>You get this email because email reminders are on. "
        f'You can turn them off on the <a href="{escape(url.rsplit("/", 1)[0], quote=True)}/reminders" '
        f'style="color:{BRAND_DEEP};">Reminders</a> page.',
    )


def missed_dose(caregiver_first: str, patient_name: str, patient_first: str, doses: list[tuple[str, str]], url: str) -> str:
    """doses: (time label, "Lisinopril, 10 mg")."""
    which = "this dose" if len(doses) == 1 else "these doses"
    inner = (
        _p(f"Hi {escape(caregiver_first)}, {escape(patient_name)} hasn&rsquo;t confirmed {which} in PillPal:")
        + _med_rows([(t, med, "Not marked as taken") for t, med in doses], WARN, WARN_SOFT)
        + f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:16px 0 0;">'
        f'<tr><td style="background:#ffffff;border:1px solid {LINE};border-radius:10px;padding:14px 16px;'
        f'font-family:{FONT};font-size:14px;line-height:1.55;color:{INK_2};">'
        f"<strong style=\"color:{INK};\">It may still have been taken.</strong> A missed confirmation "
        f"only means the dose wasn&rsquo;t marked in PillPal. You might want to check in with {escape(patient_first)}."
        "</td></tr></table>"
        + _button(f"See {patient_first}'s day", url)
    )
    return _layout(
        f"{patient_first} hasn't confirmed {len(doses)} dose{'s' if len(doses) != 1 else ''}",
        "Missed-dose alert", WARN, f"{patient_first} may have missed a dose", inner,
        f"You get this email because {escape(patient_name)} added you as a caregiver on PillPal. "
        "We send one email per missed dose, never more.<br>" + DISCLAIMER.replace("your doses", "doses"),
    )


def caregiver_invite(inviter: str, url: str, valid_days: int) -> str:
    inner = (
        _p(f"{escape(inviter)} would like you to be their caregiver on PillPal.")
        + _med_rows(
            [("", "See their medicines each day", "What is due, what was taken, and pills left"),
             ("", "Get an email if a dose is missed", "One email when a dose goes unconfirmed for an hour")],
            BRAND, BRAND_SOFT,
        )
        + _button("Accept the invitation", url)
        + _p(f"This link works for {valid_days} days. Your access is read-only, and {escape(inviter)} can remove it at any time.",
             INK_3, 14, "8px 0 0")
    )
    return _layout(
        f"{inviter} invited you to be their caregiver", "Caregiver invitation", BRAND,
        f"{inviter} invited you to PillPal", inner,
        f"If you don&rsquo;t know {escape(inviter)}, you can ignore this email.<br>{DISCLAIMER}",
    )
