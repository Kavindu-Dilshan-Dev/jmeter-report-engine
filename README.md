# jmeter-report

Generate **detailed, decision-ready performance reports** — as both **PDF and Word** —
from Apache JMeter output, automatically after any test run.

It reads JMeter's raw results (`.jtl`) or its HTML-dashboard `statistics.json`,
computes the metrics that matter (percentiles, throughput, error rates,
saturation point), grades every scenario against your **SLA thresholds**, renders
modern charts, and writes a single Word document that it converts to a
pixel-faithful PDF.

One document serves every reader:

- **Executives** get a one-page summary: an overall PASS / PASS-WITH-RISK / FAIL
  verdict, the peak sustainable throughput, a colour-coded SLA scorecard, and the
  top risks.
- **Engineers** get per-scenario deep-dives — percentile tables, response-time
  distributions, throughput/error timelines, and a saturation curve that shows
  exactly where the system's capacity runs out.
- **Auditors** get an appendix: full environment, application versions, complete
  aggregate tables, methodology, and a glossary.

## Why this design

| Decision | Choice | Reason |
|---|---|---|
| Language | Python | Best libraries for all three hard parts: pandas (parse), matplotlib (chart), python-docx (Word). |
| Source of truth | One `.docx`, converted to PDF | The two files can never diverge; the Word file stays editable for client letterhead/wording. |
| PDF engine | LibreOffice headless | The only reliable, license-free, CI-friendly DOCX→PDF renderer. |
| Charts | matplotlib → PNG embedded | Reproducible and faithful in both Word and PDF (native Word charts render inconsistently). |
| Input | Auto-detect JTL **or** statistics.json | Raw JTL gives full-fidelity time-series; dashboard JSON works when that's all you have. |
| Run mode | CLI, CI-friendly | Chain it right after the JMeter CLI; publish the report as a pipeline artifact. |

## Install

```bash
pip install -r requirements.txt
# PDF conversion needs LibreOffice (external binary):
#   Windows:  winget install TheDocumentFoundation.LibreOffice
#   Ubuntu:   sudo apt-get install libreoffice-writer
#   macOS:    brew install --cask libreoffice
```

## Use

```bash
# 1. run your JMeter test, writing a JTL (and optionally the HTML dashboard)
jmeter -n -t plan.jmx -l results.jtl -e -o dashboard/

# 2. generate the report
python -m jmeter_report results.jtl -o report_out --sla sla.example.yaml --project "DBP_UB"
# -> report_out/performance_report.docx
# -> report_out/performance_report.pdf
```

Try it immediately with generated sample data:

```bash
python samples/make_sample_jtl.py samples/sample_results.jtl
python -m jmeter_report samples/sample_results.jtl -o report_out --sla sla.example.yaml
```

## SLA policy

Copy [`sla.example.yaml`](sla.example.yaml) and set your thresholds. Every
scenario is graded PASS/WARN/FAIL; the run takes the worst. Per-scenario
overrides are supported (e.g. a slower downstream fund-transfer gets a higher
latency budget).

## CI/CD

Design goal is auto-trigger after every load test. See
[`docker/Dockerfile`](docker/Dockerfile) for a ready image (Python + LibreOffice
+ fonts) and [`.github/workflows/report.yml`](.github/workflows/report.yml) for a
GitHub Actions example that publishes the PDF + DOCX as build artifacts.

## Architecture

```
ingest/     detect + parse JTL / statistics.json  ─┐
model.py    source-agnostic TestRun contract       │ everything downstream
metrics/    percentiles, TPS, errors               │ depends only on the model
sla.py      thresholds -> PASS/WARN/FAIL            │
charts/     matplotlib figures -> PNG              ─┤
analysis.py numbers -> executive & scenario prose   │
render/     build .docx in code -> LibreOffice PDF ─┘
cli.py      command-line entry point
```

The `model.py` boundary is the key design decision: no code past `ingest/` ever
touches a raw JMeter artifact, so new input formats or new outputs slot in
without disturbing the rest.
