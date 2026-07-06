"""Generate a realistic JMeter .jtl (CSV) for developing/demoing the reporter.

The shapes here deliberately mirror patterns seen in real bank load-test reports:
  * Login  - fast and stable, scales well, tiny error rate at the very end.
  * Contact-Us - very fast read endpoint, high throughput.
  * Fund Transfer - slower (downstream LankaPay), moderate latency, clean.
  * Customer Onboarding - degrades hard under load: latency climbs, errors spike
    past a saturation point (the "knee").

Output columns are the JMeter CSV default with a header row, which is exactly
what `jmeter -n -l results.jtl` writes when
`jmeter.save.saveservice.output_format=csv`.

Usage:
    python make_sample_jtl.py [output.jtl]
"""

from __future__ import annotations

import csv
import random
import sys
from pathlib import Path

random.seed(1234)  # reproducible sample

HEADER = [
    "timeStamp", "elapsed", "label", "responseCode", "responseMessage",
    "threadName", "dataType", "success", "failureMessage", "bytes", "sentBytes",
    "grpThreads", "allThreads", "Latency", "IdleTime", "Connect",
]

START_EPOCH_MS = 1_720_000_000_000  # fixed base time for reproducibility


def _row(ts, elapsed, label, ok, thread, all_threads, recv, sent, latency, connect):
    return {
        "timeStamp": ts,
        "elapsed": elapsed,
        "label": label,
        "responseCode": "200" if ok else random.choice(["500", "502", "503"]),
        "responseMessage": "OK" if ok else "Server Error",
        "threadName": thread,
        "dataType": "text",
        "success": "true" if ok else "false",
        "failureMessage": "" if ok else "Non HTTP response: timeout",
        "bytes": recv,
        "sentBytes": sent,
        "grpThreads": all_threads,
        "allThreads": all_threads,
        "Latency": latency,
        "IdleTime": 0,
        "Connect": connect,
    }


def _lognormal_ms(median_ms: float, sigma: float, floor: int = 5) -> int:
    """A right-skewed latency sample — realistic for web response times."""
    val = random.lognormvariate(mu=_ln(median_ms), sigma=sigma)
    return max(floor, int(val))


def _ln(x: float) -> float:
    import math
    return math.log(max(x, 1e-9))


def gen_scenario(rows, label, base_ts, n_samples, ramp_sec,
                 median_ms, sigma, recv_bytes, sent_bytes,
                 degrade=False, err_floor=0.0):
    """Append n_samples rows for one scenario/label.

    If degrade=True, latency inflates and errors rise as concurrency grows
    (models a system past its saturation knee).
    Returns the timestamp just after the last sample ends.
    """
    ramp_ms = ramp_sec * 1000
    last_end = base_ts
    for i in range(n_samples):
        frac = i / max(n_samples - 1, 1)            # 0..1 progress
        ts = base_ts + int(frac * ramp_ms) + random.randint(0, 40)
        concurrency = 1.0 + frac                    # rough load factor

        if degrade:
            # latency grows up to ~6x, error probability ramps after 60% load
            lat_factor = 1.0 + (concurrency ** 2) * 0.9
            elapsed = _lognormal_ms(median_ms * lat_factor, sigma + 0.25)
            err_p = err_floor + max(0.0, (frac - 0.6)) * 1.9
        else:
            elapsed = _lognormal_ms(median_ms * (1 + 0.15 * frac), sigma)
            err_p = err_floor + max(0.0, (frac - 0.95)) * 0.6

        ok = random.random() > err_p
        latency = int(elapsed * random.uniform(0.4, 0.7))
        connect = random.randint(1, 25)
        all_threads = max(1, int(1 + frac * (n_samples ** 0.5)))
        thread = f"{label} {1 + i % 50}-{i}"
        rows.append(_row(ts, elapsed, label, ok, thread, all_threads,
                         recv_bytes + random.randint(-200, 200),
                         sent_bytes, latency, connect))
        last_end = max(last_end, ts + elapsed)
    return last_end + 500  # small gap before next scenario


def main(out_path: str) -> None:
    rows: list[dict] = []
    t = START_EPOCH_MS

    # Login: fast, stable, scales to 1000 with a whisper of errors at the top.
    t = gen_scenario(rows, "Login", t, n_samples=1000, ramp_sec=25,
                     median_ms=780, sigma=0.35, recv_bytes=2200, sent_bytes=850,
                     err_floor=0.0)

    # Contact-Us: very fast read, big throughput.
    t = gen_scenario(rows, "Contact-Us", t, n_samples=1000, ramp_sec=10,
                     median_ms=45, sigma=0.5, recv_bytes=1400, sent_bytes=520,
                     err_floor=0.0)

    # Fund Transfer Outward: slower downstream dependency, clean.
    t = gen_scenario(rows, "Fund Transfer Outward", t, n_samples=800, ramp_sec=1,
                     median_ms=1900, sigma=0.4, recv_bytes=3100, sent_bytes=1200,
                     err_floor=0.0)

    # Customer Onboarding: degrades hard -> the scenario that FAILS SLA.
    t = gen_scenario(rows, "Customer Onboarding", t, n_samples=600, ramp_sec=5,
                     median_ms=1200, sigma=0.5, recv_bytes=5200, sent_bytes=2100,
                     degrade=True, err_floor=0.01)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=HEADER)
        writer.writeheader()
        # JMeter writes rows in execution order; sort by timestamp to be faithful.
        for r in sorted(rows, key=lambda x: x["timeStamp"]):
            writer.writerow(r)

    print(f"Wrote {len(rows)} samples to {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "sample_results.jtl")
