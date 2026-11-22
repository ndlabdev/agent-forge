"""The ingestion eval's documents and questions: one document per format a
knowledge base takes, each the way a company has it — a Word handbook with a
long table, a web pricing page, an exported PDF report with a ruled table, a
scanned page — and questions whose answer is in one place of it.

A case passes when a passage the agent gets before answering (top 5) holds
the answer; for a table, that passage must also hold the answer's row and the
header row with their cells told apart, or "20" can't be read as "20 weeks of
parental leave". Tables are longer than one passage (~1,500 characters), and
the asked row is near their end: the header has to travel with it.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

from tests.kb_eval import pdf


@dataclass(frozen=True)
class Case:
    question: str
    expect: tuple[str, ...]          # all in one retrieved passage
    # A table answer: its whole row and the table's header row, each a line of
    # that passage whose cells can be told apart (see the eval's _fields).
    row: tuple[str, ...] = ()
    header: tuple[str, ...] = ()
    doc: str = ""                    # the file the answer is in


@dataclass
class Document:
    filename: str
    content_type: str
    data: bytes
    fmt: str
    cases: list[Case] = field(default_factory=list)
    needs_ocr: bool = False


# ── Word: an employee handbook with a long leave table ───────

_COUNTRIES = [
    "Austria", "Belgium", "Brazil", "Bulgaria", "Canada", "Chile", "Croatia", "Cyprus", "Czechia", "Denmark",
    "Estonia", "Finland", "France", "Germany", "Greece", "Hungary", "Iceland", "India", "Ireland", "Italy",
    "Japan", "Latvia", "Lithuania", "Luxembourg", "Malta", "Mexico", "Netherlands", "Norway", "Poland",
    "Portugal", "Romania", "Singapore", "Slovakia", "Slovenia", "Spain", "Sweden", "Switzerland", "Vietnam",
]


_LEAVE_HEADER = ["Country", "Office", "Annual leave (days)", "Parental leave (weeks)", "Sick leave (days)",
                 "Notice period (weeks)", "Probation (months)"]


def _leave(i: int, country: str) -> list[str]:
    return [country, f"{country} office", str(20 + i % 9), str(8 + (i * 7) % 15), str(10 + (i * 5) % 21),
            str(2 + i % 11), str(1 + i % 6)]


def handbook() -> Document:
    import docx

    d = docx.Document()
    d.add_heading("Employee Handbook 2026", level=0)
    d.add_heading("Leave", level=1)
    d.add_paragraph("Leave entitlements depend on the country of your employment contract. "
                    "Part-time employees receive leave pro rata to their contracted hours.")
    d.add_heading("Leave by country", level=2)
    table = d.add_table(rows=1, cols=len(_LEAVE_HEADER))
    for cell, title in zip(table.rows[0].cells, _LEAVE_HEADER):
        cell.text = title
    for i, country in enumerate(_COUNTRIES):
        for cell, value in zip(table.add_row().cells, _leave(i, country)):
            cell.text = value
    d.add_heading("Expenses", level=1)
    d.add_paragraph("Book travel through the travel desk at least two weeks ahead. Economy class is the "
                    "default for flights under six hours.")
    d.add_paragraph("Meals while travelling are reimbursed up to 45 EUR per day; keep the receipts for "
                    "the monthly expense report.")
    out = io.BytesIO()
    d.save(out)
    vietnam = _leave(_COUNTRIES.index("Vietnam"), "Vietnam")  # the last row
    return Document("employee-handbook.docx",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    out.getvalue(), "docx", [
        Case("How many weeks of parental leave do employees in Vietnam get?",
             ("Vietnam", vietnam[3]), tuple(vietnam), tuple(_LEAVE_HEADER)),
        Case("What is the daily meal allowance when travelling?", ("45 EUR per day",)),
    ])


# ── HTML: a pricing page with plans, add-ons and an FAQ ──────

_ADDONS = [
    "Extra seats pack", "Priority support", "Custom domain", "Single sign-on", "SCIM provisioning",
    "Data residency EU", "Data residency US", "Dedicated IP", "Sandbox workspace", "Extended history",
    "Webhook retries plus", "Advanced analytics", "Usage export", "White label widget", "Phone support",
    "Onboarding session", "Quarterly review", "Uptime SLA 99.95", "Custom roles", "IP allowlist",
    "Audit log export", "Bring your own key", "Private model endpoint", "Extra knowledge storage",
]


def pricing() -> Document:
    rows = "".join(f"<tr><td>{name}</td><td>${19 + i * 5}</td><td>{'Team, Business' if i % 2 else 'Business'}</td></tr>"
                   for i, name in enumerate(_ADDONS))
    html = f"""<!doctype html><html><head><meta charset="utf-8"><title>Pricing</title>
<style>.x{{color:red}}</style><script>track('pricing')</script></head><body>
<nav><a href="/">Home</a> <a href="/pricing">Pricing</a> <a href="/docs">Docs</a></nav>
<header>Plans that grow with you</header>
<main>
<h1>Pricing</h1>
<p>Every plan includes unlimited agents and the Gallery.</p>
<h2>Plans</h2>
<table>
<thead><tr><th>Plan</th><th>Monthly price</th><th>API requests per minute</th><th>Seats</th></tr></thead>
<tbody>
<tr><td>Free</td><td>$0</td><td>20</td><td>1</td></tr>
<tr><td>Pro</td><td>$29</td><td>120</td><td>3</td></tr>
<tr><td>Business</td><td>$99</td><td>600</td><td>25</td></tr>
</tbody></table>
<h2>Add-ons</h2>
<table>
<tr><th>Add-on</th><th>Price per month</th><th>Available on</th></tr>
{rows}
</table>
<h2>FAQ</h2>
<h3>Can I cancel anytime?</h3>
<p>Yes. Plans renew monthly and you can cancel from <b>Settings</b> &gt; Billing; you keep access until the end of the period.</p>
</main>
<footer>© 2026 Example Inc. <a href="/terms">Terms</a></footer>
</body></html>"""
    audit = _ADDONS.index("Audit log export")
    return Document("pricing.html", "text/html", html.encode(), "html", [
        Case("How many API requests per minute does the Business plan allow?",
             ("Business", "600"), ("Business", "$99", "600", "25"),
             ("Plan", "Monthly price", "API requests per minute", "Seats")),
        Case("How much does the Audit log export add-on cost per month?",
             ("Audit log export", f"${19 + audit * 5}"),
             ("Audit log export", f"${19 + audit * 5}", "Team, Business" if audit % 2 else "Business"),
             ("Add-on", "Price per month", "Available on")),
        Case("Can I cancel my plan anytime?", ("cancel from Settings",)),
    ])


# ── PDF: an exported sales report with a ruled table ─────────

_REGIONS = [
    "Nordics", "Baltics", "DACH", "France", "Iberia", "Italy", "UK and Ireland", "Poland",
    "Czechia and Slovakia", "Hungary", "Romania", "Balkans", "Greece", "Turkey", "Israel", "Gulf",
    "Egypt", "South Africa", "Nigeria", "Kenya", "India", "Vietnam", "Japan", "Australia", "New Zealand",
    "Canada East", "Canada West", "US Northeast", "US Southeast", "US Midwest", "US West", "Mexico",
    "Brazil", "Benelux", "Andean region", "Southern Cone",
]
_SALES_HEADER = ["Region", "Q1 2026", "Q2 2026", "Q3 2026", "Growth", "Margin"]


def _sales(i: int, region: str) -> list[str]:
    q1, q2, q3 = 1000 + i * 137, 1100 + i * 151, 1200 + i * 167
    return [region, f"{q1:,}", f"{q2:,}", f"{q3:,}", f"{(q3 - q2) * 100 // q2}%", f"{18 + i % 7}.{i % 10}%"]


def sales_report() -> Document:
    p1 = pdf.Page()
    y = p1.paragraph(50, 60, "Quarterly Sales Report Q3 2026", size=16, leading=20)
    y = p1.paragraph(50, y, "Revenue grew in every region this quarter. The table lists net sales in thousands "
                     "of euros by region; growth compares the third quarter with the second.")
    rows = [_SALES_HEADER, *[_sales(i, r) for i, r in enumerate(_REGIONS)]]
    p1.table(40, y + 6, rows, [140, 70, 70, 70, 60, 60], row_h=15)
    p2 = pdf.Page()
    y = p2.paragraph(50, 60, "Outlook", size=14, leading=18)
    p2.paragraph(50, y, "The outlook for the fourth quarter assumes a 3% price increase effective 1 November "
                 "and no change in headcount. Currency effects are not included.")
    benelux = _sales(_REGIONS.index("Benelux"), "Benelux")
    return Document("sales-report-q3.pdf", "application/pdf", pdf.build([p1, p2]), "pdf", [
        Case("What were Q3 2026 sales in Benelux?", ("Benelux", benelux[3]), tuple(benelux), tuple(_SALES_HEADER)),
        Case("What price increase does the outlook for the fourth quarter assume?", ("3% price increase",)),
    ])


WARRANTY_LINES = [
    "Warranty Terms",
    "",
    "The warranty period is 24 months from the date of delivery.",
    "Claims must be filed within 14 days of finding the defect.",
    "Damage caused by misuse is not covered.",
]


def warranty_scan() -> Document:
    data = pdf.scanned(WARRANTY_LINES)
    return Document("warranty-scan.pdf", "application/pdf", data, "pdf (scan)", [
        Case("How long is the warranty period?", ("24 months",)),
        Case("Within how many days must a warranty claim be filed?", ("14 days",)),
    ], needs_ocr=True)


# ── Formats taken before: their retrieval must stay as good ──

def support_txt() -> Document:
    text = ("Customer support\n\nOur support line is open Monday to Friday from 8:00 to 18:00 CET.\n\n"
            "Urgent incidents outside these hours: call the on-call number +31 20 555 0199.\n\n"
            "Response times: critical within 1 hour, high within 4 hours, normal within 2 business days.")
    return Document("support.txt", "text/plain", text.encode(), "txt", [
        Case("What hours is the support line open?", ("8:00 to 18:00",)),
    ])


def products_csv() -> Document:
    names = [f"Model {n}" for n in range(1000, 1080)]
    names[57] = "Trail Runner 2"
    lines = ["sku,name,price_eur,stock"] + [f"SKU-{1000 + i},{n},{49 + i * 3},{(i * 13) % 90}" for i, n in enumerate(names)]
    return Document("products.csv", "text/csv", "\n".join(lines).encode(), "csv", [
        Case("What is the price of the Trail Runner 2?", ("Trail Runner 2", str(49 + 57 * 3)),
             ("SKU-1057", "Trail Runner 2", str(49 + 57 * 3), str((57 * 13) % 90)), ("sku", "name", "price_eur", "stock")),
    ])


def onboarding_md() -> Document:
    tools = [f"| tool-{i} | {i}.{i % 4}.0 | optional for the {['web', 'data', 'mobile'][i % 3]} team |" for i in range(80)]
    tools[71] = "| Node.js | 22.11 | required |"
    text = "\n".join([
        "# Engineer onboarding", "", "Welcome! Set up your laptop before your first standup.", "",
        "## Laptop setup", "", "Install these versions:", "",
        "| Tool | Version | Status |", "| --- | --- | --- |", *tools, "",
        "## Access", "", "Ask your manager for repository access on your first day.",
    ])
    return Document("onboarding.md", "text/markdown", text.encode(), "md", [
        Case("Which version of Node.js is required?", ("Node.js", "22.11"),
             ("Node.js", "22.11", "required"), ("Tool", "Version", "Status")),
    ])


def corpus() -> list[Document]:
    docs = [handbook(), pricing(), sales_report(), warranty_scan(), support_txt(), products_csv(), onboarding_md()]
    for d in docs:
        d.cases = [Case(c.question, c.expect, c.row, c.header, d.filename) for c in d.cases]
    return docs
