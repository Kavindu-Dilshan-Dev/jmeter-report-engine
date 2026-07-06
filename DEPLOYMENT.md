# Deploying the report generator on another JMeter machine

**Key idea:** the report generator is **not a JMeter plugin** and does **not run
inside JMeter**. It's a small program that runs *after* a test, reading the
`results.jtl` file JMeter writes. So "setting it up on another computer" is three
things:

1. Tell JMeter to save a `results.jtl` (Part A).
2. Put the generator + its two runtimes (Python, LibreOffice) on the machine (Part B).
3. Wire it to fire automatically — after a GUI run and/or in CI (Part C).

---

## Part A — Make JMeter write a results file

The generator reads either a raw **`results.jtl`** or JMeter's dashboard
**`statistics.json`**. Prefer the JTL — it has per-sample detail for the
time-series and saturation charts.

### GUI users
Add a **Simple Data Writer** listener to your Thread Group (right-click → Add →
Listener → Simple Data Writer):
- **Filename:** `results.jtl`
- Click **Configure** and ensure it saves as **CSV** with **Save Field Names**
  ticked, plus **Thread Counts** (needed for the saturation chart), **Bytes**,
  **Latency**, **Connect Time**.

`jmeter/report-teardown.jmx` in this folder is a ready example with the listener
already configured correctly — open it and copy the listener into your plan.

### Recommended global defaults
In `<jmeter>/bin/user.properties`:
```properties
jmeter.save.saveservice.output_format=csv
jmeter.save.saveservice.print_field_names=true
jmeter.save.saveservice.thread_counts=true
jmeter.save.saveservice.sent_bytes=true
jmeter.save.saveservice.connect_time=true
```

### CLI users
```bash
jmeter -n -t YourPlan.jmx -l results.jtl -e -o dashboard
```

---

## Part B — Put the generator on the machine

Pick the model that matches the machine. **If you're unsure, use the Portable
bundle** — it works everywhere and needs no admin rights.

### Model B (recommended): Portable bundle, no install

A single self-contained folder with Python + LibreOffice + the tool inside it.
Nothing is installed on the target machine.

**Build the bundle once (on a machine that already has the working runtimes):**
```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_portable_bundle.ps1
# -> dist\jmeter-report-portable\   (copy this whole folder anywhere)
```

To create the runtimes the bundler copies from (only needed once, if you don't
already have `C:\jrpy` and `C:\jrlo`):

*Python (embeddable, no install, no admin):*
```powershell
# download python-3.12.x-embed-amd64.zip from python.org, extract to C:\jrpy
# edit C:\jrpy\python312._pth : uncomment "import site" and add a line "Lib\site-packages"
# then:
C:\jrpy\python.exe get-pip.py
C:\jrpy\python.exe -m pip install pandas matplotlib python-docx PyYAML
```
*LibreOffice (extract-only, no admin — works even where the installer is blocked):*
```powershell
# download the LibreOffice .msi, then EXTRACT (do not install) it:
msiexec /a "LibreOffice_x.y.z_Win_x86-64.msi" /qn TARGETDIR=C:\jrlo
# soffice ends up at C:\jrlo\program\soffice.exe
```

**Deploy:** copy `dist\jmeter-report-portable\` to the target machine. Run:
```bat
C:\path\to\jmeter-report-portable\run_report.bat results.jtl -o report_out --project "DBP_UB"
```
`run_report.bat` finds the bundled `python\` and `libreoffice\` next to itself.

### Model A: Local install (machines you control)

```powershell
winget install Python.Python.3.12
winget install TheDocumentFoundation.LibreOffice
pip install -r requirements.txt
```
Then copy just the `jmeter_report\` folder + `run.py` + `run_report.bat`, and run
the `.bat` — it falls back to the system `python` and LibreOffice on `PATH`.

> Note: on locked-down corporate machines these installers may be blocked by
> policy (that is exactly why Model B exists).

### Model C: CI / build server (best long-term)

No per-laptop setup — the pipeline runs the test and publishes the report. Use
the provided `docker/Dockerfile` (Python + LibreOffice + fonts baked in) or the
`.github/workflows/report.yml` example. See Part C.

---

## Part C — Fire it automatically

### Automatically after ANY JMeter run (GUI or CLI) — tearDown Thread Group

JMeter's **tearDown Thread Group** runs once after every test finishes. Put an
**OS Process Sampler** in it that calls `run_report.bat`. This works the same
whether a tester clicks **Run** in the GUI or CI runs `jmeter -n`.

`jmeter/report-teardown.jmx` is a ready reference. To add it to your own plan:
1. Right-click **Test Plan → Add → Threads (Users) → tearDown Thread Group**.
2. Inside it: **Add → Sampler → OS Process Sampler**:
   - **Command:** `cmd`
   - **Arguments** (one per line):
     ```
     /c
     C:\path\to\jmeter-report-portable\run_report.bat
     results.jtl
     -o
     report_out
     --project
     DBP_UB
     ```
3. Make sure your Simple Data Writer (Part A) writes to that same `results.jtl`.

Now every run drops `report_out\performance_report.pdf` and `.docx` beside the test.

> Why tearDown works: the Simple Data Writer flushes samples to `results.jtl`
> continuously, so the file is complete by the time tearDown starts.

### Automatically in CI/CD

```bash
# 1. run the load test
jmeter -n -t plan.jmx -l results.jtl \
  -Jresults_file=results.jtl -Jreport_dir=report_out -Jproject_name="DBP_UB"

# 2. generate the report (Linux CI: use the Docker image, or python directly)
python run.py results.jtl -o report_out --sla sla.example.yaml --project "DBP_UB"

# 3. publish report_out/performance_report.pdf and .docx as build artifacts
```
See `.github/workflows/report.yml` for a complete GitHub Actions example, and
`docker/Dockerfile` for an image with everything preinstalled.

The `${__P(name,default)}` properties in `report-teardown.jmx` let one .jmx serve
both worlds — CI overrides paths with `-Jresults_file=... -Jreport_dir=...`.

---

## Quick checklist for a new machine

- [ ] JMeter writes `results.jtl` (Simple Data Writer, CSV, thread counts on).
- [ ] Report generator present (portable bundle copied, or installed).
- [ ] `run_report.bat results.jtl -o out` produces a PDF + DOCX when run by hand.
- [ ] tearDown Thread Group added (for auto-run after GUI tests), **or** the CI
      step added (for pipelines).
- [ ] `--sla your-sla.yaml` points at your real thresholds (copy `sla.example.yaml`).
