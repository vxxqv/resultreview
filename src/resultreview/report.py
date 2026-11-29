from __future__ import annotations

import base64
import html
from decimal import Decimal, localcontext
from importlib.resources import files

from .artifacts import Image, Provenance
from .compare import Comparison, Finding, Plot

VERDICTS = {
    "passed": ("Passed", "All declared numerical checks passed."),
    "regression": ("Regression found", "One or more measured results exceeded the review policy."),
    "incomparable": ("Incomparable runs", "Resolve the input issues below before using these results to review a change."),
}
FINDING_LABELS = {
    "regression": "Regression", "improved": "Improved", "unchanged": "Unchanged",
    "within-tolerance": "Within limit", "added": "Added", "removed": "Removed",
}
DEMO_CASES = (
    ("index.html", "Hidden regression"),
    ("reordered.html", "Reordered rows"),
    ("incomparable.html", "Different dataset"),
    ("coverage.html", "Low row overlap"),
)


def escape(value: str) -> str:
    return html.escape(value, quote=True)


def number(value: Decimal | None, unit: str, *, delta: bool = False) -> str:
    if value is None:
        return "—"
    with localcontext() as arithmetic:
        arithmetic.prec = 512
        scaled = value * 100 if unit == "rate" else value
        magnitude = abs(scaled)
        if not magnitude:
            magnitude = Decimal(0)
        if magnitude and (magnitude >= Decimal("1000000") or magnitude < Decimal("0.0001")):
            display = f"{magnitude:.4E}".lower().replace("e+", "e")
        else:
            display = f"{magnitude:,.4f}".rstrip("0").rstrip(".")
            if unit == "rate" and "." not in display:
                display += ".0"
        sign = "−" if scaled < 0 else "+" if delta and scaled > 0 else ""
    suffix = {"rate": " pp" if delta else "%", "seconds": " s", "milliseconds": " ms"}.get(unit, "")
    return f"{sign}{display}{suffix}"


def measure_name(finding: Finding) -> str:
    if finding.key:
        return f"{' / '.join(finding.key)} · {finding.label}"
    return finding.label


def context(finding: Finding) -> str:
    if finding.threshold is None or finding.limit is None:
        return "—"
    value = number(finding.limit, finding.threshold.unit, delta=True).lstrip("+")
    direction = {"higher": "max drop", "lower": "max increase", "either": "max change"}[finding.threshold.direction]
    return f"{value} {direction}"


def primary_finding(result: Comparison) -> str:
    flagged = next((row for row in result.findings if row.status == "regression"), None)
    primary = flagged if result.status == "regression" else next(iter(result.findings), None)
    if primary is None or result.status == "incomparable" or primary.threshold is None:
        return ""
    unit = primary.threshold.unit
    status = FINDING_LABELS[primary.status]
    before = escape(number(primary.before, unit))
    after = escape(number(primary.after, unit))
    change = escape(number(primary.delta, unit, delta=True))
    anchors = "#regressions" if flagged else "#measurements"
    return f"""<aside class="spotlight">
      <p class="spotlight-context">{escape(primary.group)} <span> / </span> {escape(status)}</p>
      <h2>{escape(measure_name(primary))}</h2>
      <div class="spotlight-values">
        <div><span>Baseline</span><strong>{before}</strong></div>
        <div><span>Candidate</span><strong>{after}</strong></div>
        <div class="{escape(primary.status)}"><span>Change</span><strong>{change}</strong></div>
      </div>
      <p class="spotlight-limit">{escape(context(primary))} <a href="{anchors}">Inspect measurements <span aria-hidden="true">↓</span></a></p>
    </aside>"""


def measurements(result: Comparison) -> str:
    if not result.findings:
        return ""
    rows = []
    flagged = any(finding.status == "regression" for finding in result.findings)
    first = True
    for finding in result.findings:
        unit = finding.threshold.unit if finding.threshold else "number"
        before = number(finding.before, unit)
        after = number(finding.after, unit)
        change = number(finding.delta, unit, delta=True)
        row_id = ""
        if first and finding.status == "regression":
            row_id = ' id="regressions"'
            first = False
        rows.append(f"""<tr role="row" data-status="{finding.status}"{row_id}>
          <th role="rowheader" scope="row">{escape(measure_name(finding))}
            <span class="row-source">{escape(finding.group)} · {escape(finding.source)}</span>
          </th>
          <td role="cell" class="numeric" title="{escape(str(finding.before)) if finding.before is not None else ''}"><span class="mobile-label" aria-hidden="true">Baseline</span>{escape(before)}</td>
          <td role="cell" class="numeric" title="{escape(str(finding.after)) if finding.after is not None else ''}"><span class="mobile-label" aria-hidden="true">Candidate</span>{escape(after)}</td>
          <td role="cell" class="numeric {finding.status}" title="{escape(str(finding.delta)) if finding.delta is not None else ''}"><span class="mobile-label" aria-hidden="true">Change</span>{escape(change)}</td>
          <td role="cell" class="compact-limit"><span class="mobile-label" aria-hidden="true">Policy limit</span>{escape(context(finding))}</td>
          <td role="cell"><span class="mobile-label" aria-hidden="true">Verdict</span><span class="finding-status {finding.status}">{FINDING_LABELS[finding.status]}</span></td>
        </tr>""")
    filters = ""
    if flagged:
        filters = """<div class="filters" role="group" aria-label="Filter measurements" hidden>
          <button type="button" data-filter="all" aria-pressed="true">All</button>
          <button type="button" data-filter="regression" aria-pressed="false">Regressions</button>
        </div>"""
    return f"""<section class="report-section" id="measurements">
      <div class="section-heading"><h2>Measured results</h2>{filters}</div>
      <div class="table-scroll" role="region" aria-label="Measurement comparison" tabindex="0">
        <table role="table">
          <thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col">Measure</th><th role="columnheader" scope="col">Baseline</th>
          <th role="columnheader" scope="col">Candidate</th><th role="columnheader" scope="col">Change</th>
          <th role="columnheader" scope="col">Policy limit</th><th role="columnheader" scope="col">Verdict</th></tr></thead>
          <tbody role="rowgroup">{''.join(rows)}</tbody>
        </table>
      </div>
    </section>"""


def figure(image: Image, label: str, side: str) -> str:
    payload = base64.b64encode(image.png).decode("ascii")
    return f"""<figure>
      <figcaption>{side}</figcaption>
      <img src="data:image/png;base64,{payload}" alt="{escape(label)} · {side}"
           width="{image.width}" height="{image.height}" decoding="async" loading="lazy">
    </figure>"""


def plot_card(plot: Plot) -> str:
    status = "File changed" if plot.changed else "File unchanged"
    image_pair = figure(plot.before, plot.label, "Baseline") + figure(plot.after, plot.label, "Candidate")
    return f"""<div class="plot-card">
      <div class="plot-heading"><h3>{escape(plot.label)}</h3><span>{status}</span></div>
      <div class="plot-grid">{image_pair}</div>
    </div>"""


def plots(result: Comparison) -> str:
    if not result.plots:
        return ""
    return f"""<section class="report-section" id="plots">
      <div class="section-heading"><h2>Visual evidence</h2><p>PNG comparisons use file checksums.</p></div>
      {''.join(plot_card(plot) for plot in result.plots)}
    </section>"""


def provenance_card(provenance: Provenance | None, role: str) -> str:
    if provenance is None:
        return f"<div class='provenance-card'><h3>{role}</h3><p>Run manifest unavailable.</p></div>"
    run = escape(provenance.run_id)
    if provenance.run_url:
        run = f'<a href="{escape(provenance.run_url)}" rel="noreferrer">{run}</a>'
    pairs = (
        ("Run", run), ("Commit", f'<code title="{provenance.commit}">{provenance.commit[:12]}</code>'),
        ("Workflow", escape(provenance.workflow)), ("Dataset", escape(provenance.dataset)),
        ("Evaluation", escape(provenance.evaluation)),
    )
    fields = "".join(f"<dt>{label}</dt><dd>{value}</dd>" for label, value in pairs)
    return f"<div class='provenance-card'><h3>{role}</h3><dl>{fields}</dl></div>"


def provenance_section(result: Comparison, download: tuple[str, bytes] | None) -> str:
    raw = ""
    if download:
        filename, content = download
        payload = base64.b64encode(content).decode("ascii")
        raw = f'<a href="data:application/json;base64,{payload}" download="{escape(filename)}">Download JSON</a>'
    policy = ""
    if result.policy_sha256:
        policy = f"<p class='policy'>Policy SHA-256 <code>{result.policy_sha256}</code></p>"
    return f"""<section class="report-section" id="provenance">
      <div class="section-heading"><h2>Run provenance</h2>{raw}</div>
      <div class="provenance-grid">{provenance_card(result.baseline, 'Baseline')}{provenance_card(result.candidate, 'Candidate')}</div>
      {policy}
    </section>"""


def demo_navigation(active: str) -> str:
    links = []
    for target, name in DEMO_CASES:
        current = ' aria-current="page"' if active == target else ""
        links.append(f'<a href="{target}"{current}>{name}</a>')
    return f'<nav class="example-nav" aria-label="Demo cases">{"".join(links)}</nav>'


def error_panel(result: Comparison) -> str:
    if not result.errors:
        return ""
    items = "".join(f"<li>{escape(error)}</li>" for error in result.errors)
    return f'<section class="input-issues" aria-label="Input issues"><h2>What prevented comparison</h2><ul>{items}</ul></section>'


def demo_head(site: str, page: str) -> str:
    title = "ResultReview · Compare the outputs from two CI runs"
    description = "Find the exact result that regressed. Compare keyed CSVs, JSON metrics, and plots in one report."
    canonical = site if page == "index.html" else site + page
    return f"""<meta name="description" content="{escape(description)}">
    <link rel="canonical" href="{escape(canonical)}">
    <meta property="og:title" content="{escape(title)}">
    <meta property="og:description" content="{escape(description)}">
    <meta property="og:type" content="website">
    <meta property="og:url" content="{escape(canonical)}">
    <meta property="og:image" content="{escape(site + 'preview.png')}">"""


def render(
    result: Comparison, *, download: tuple[str, bytes] | None = None, demo: str | None = None,
    demo_site: str | None = None, repository: str | None = None,
) -> str:
    css = files("resultreview").joinpath("report.css").read_text(encoding="utf-8")
    verdict, description = VERDICTS[result.status]
    issue_section = error_panel(result)
    flags = sum(finding.status == "regression" for finding in result.findings)
    if result.status == "regression" and flags == 1:
        description = "One measured result crossed a policy limit."
    counts = [f"{len(result.findings)} measured", f"{flags} flagged"]
    if result.plots:
        counts.append(f"{len(result.plots)} plot {'pair' if len(result.plots) == 1 else 'pairs'}")
    overview = " · ".join(counts) if result.findings else ""
    if demo == "coverage.html":
        description = "The candidate misses the shared-key threshold even though overall accuracy improves."
        overview = ""
    tabs = demo_navigation(demo) if demo is not None else ""
    metadata = demo_head(demo_site, demo) if demo_site is not None and demo is not None else ""
    links = '<a href="#provenance" class="nav-anchor">Run provenance <span aria-hidden="true">↓</span></a>'
    if repository is not None:
        repo = escape(repository)
        links = (
            f'<a class="nav-anchor" href="{repo}/#quickstart">Quickstart</a>'
            f'<a class="nav-anchor" href="{repo}">Source on GitHub</a>'
        )
    files_link = '<a class="nav-anchor" href="classifier-fixtures.zip">Get the demo fixtures ↓</a>' if demo else ""
    spotlight = primary_finding(result)
    header_class = "hero with-detail" if spotlight else "hero"
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
  <title>{escape(result.name)} — {verdict} | ResultReview</title>
  {metadata}
  <style>{css}</style>
</head>
<body>
  <a href="#report" class="skip">Skip to report</a>
  <header class="top"><div class="top-inner">
    <div class="brand"><span class="mark" aria-hidden="true"></span>ResultReview</div>
    <nav class="report-nav" aria-label="Report links">{links}</nav>
  </div></header>
  <main id="report">
    {f'<div class="demo-tools">{tabs}{files_link}</div>' if demo else ""}
    <section class="{header_class} {result.status}" aria-label="Comparison decision">
      <div class="intro">
        <p class="decision"><span aria-hidden="true"></span>{verdict}</p>
        <h1>{escape(result.name)}</h1>
        <p class="lede">{description}</p>
        {"<p class='overview'>" + escape(overview) + "</p>" if overview else ""}
      </div>
      {spotlight}
    </section>
    {issue_section}
    {measurements(result)}
    {plots(result)}
    {provenance_section(result, download)}
    <footer class="footer"><a href="#report">Back to top ↑</a></footer>
  </main>
  <script>
    const filterBar = document.querySelector('.filters');
    if (filterBar) {{
      filterBar.hidden = false;
      const rows = [...document.querySelectorAll('tr[data-status]')];
      filterBar.addEventListener('click', event => {{
        const button = event.target.closest('button[data-filter]');
        if (!button) return;
        for (const choice of filterBar.querySelectorAll('button')) {{
          choice.setAttribute('aria-pressed', String(choice === button));
        }}
        for (const row of rows) {{
          row.hidden = button.dataset.filter !== 'all' && row.dataset.status !== button.dataset.filter;
        }}
      }});
    }}
  </script>
</body>
</html>
"""
