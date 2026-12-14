"""Run the packaged AquaSim checks sequentially and preserve each attempt."""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
TESTS = {
    "smoke": ("--smoke-test",),
    "frames": ("--frame-test", "30"),
    "drive": ("--drive-test", "600"),
}
DRIVE_SECONDS = int(TESTS["drive"][1])


def cpu_limits():
    try:
        output = subprocess.run(
            ["/usr/bin/pmset", "-g", "therm"], capture_output=True,
            text=True, timeout=3, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return "", ""
    values = dict(re.findall(r"CPU_(Speed|Scheduler)_Limit\s*=\s*(\d+)", output))
    return values.get("Speed", ""), values.get("Scheduler", "")


def extract(log):
    """Keep incomplete measurements separate from the timed stage summaries."""
    snapshots, intervals, totals = [], [], []
    for line in log.read_text(errors="replace").splitlines():
        match = re.fullmatch(r"(\S+) scene colors=(\d+)", line)
        if match:
            snapshots.append({"sample": match[1], "colors": int(match[2])})
        elif line.startswith("{"):
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue  # The process may have stopped mid-write.
            if "elapsed" in record:
                intervals.append(record)
            elif "stage" in record and "fps" in record:
                totals.append(record)
    for suffix, rows in ((".csv", intervals), ("-scene.csv", snapshots)):
        if rows:
            with log.with_name(log.stem + suffix).open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
    return totals, snapshots


def complete(name, totals, snapshots):
    # Closing a Qt window early can return zero even with no final report.
    if any(sample["colors"] < 4 for sample in snapshots):
        return False
    stages = [row["stage"] for row in totals]
    if name == "smoke":
        return [sample["sample"] for sample in snapshots] == ["0", "manual", "orbit", "light", "dense", "1"]
    if name == "frames":
        return stages == ["manual", "astar", "dense"] and len(snapshots) == 6
    # The final periodic timer and the finish timer can fire in either order.
    return (stages == ["manual"] and len(snapshots) == totals[0].get("checks")
            and len(snapshots) >= DRIVE_SECONDS // 15 + 1)


def measure(binary, name, folder):
    log = folder / f"{name}.log"
    with log.open("w") as stream, (folder / "limits.csv").open("a", newline="") as limits:
        writer = csv.writer(limits)
        if limits.tell() == 0:
            writer.writerow(["stage", "epoch", "cpu_speed_limit", "scheduler_limit"])
        with subprocess.Popen([binary, *TESTS[name]], stdout=stream, stderr=subprocess.STDOUT) as proc:
            deadline = time.monotonic() + {"smoke": 120, "frames": 160, "drive": 670}[name]
            try:
                while proc.poll() is None:
                    writer.writerow([name, int(time.time()), *cpu_limits()])
                    limits.flush()
                    try:
                        proc.wait(timeout=min(15, max(0, deadline - time.monotonic())))
                    except subprocess.TimeoutExpired:
                        if time.monotonic() >= deadline:
                            print(f"{name} zaman aşımına uğradı", flush=True)
                            break
            finally:
                if proc.poll() is None:
                    proc.kill()
    totals, snapshots = extract(log)
    finished = complete(name, totals, snapshots)
    if name == "smoke":
        finished = finished and "standard median " in log.read_text(errors="replace")
    return {"exit": proc.returncode, "complete": finished,
            "snapshots": len(snapshots), "results": totals}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path, help="AquaSim Studio.app")
    parser.add_argument("--only", nargs="+", choices=TESTS, default=list(TESTS))
    args = parser.parse_args()
    app = args.app.resolve()
    binary = app / "Contents/MacOS/AquaSim Studio"
    if sys.platform != "darwin" or not binary.is_file():
        parser.error("macOS ve geçerli bir AquaSim Studio.app paketi gerekiyor")
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", app], check=True)
    folder = ROOT / "build/results" / app.parent.name / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(folder, flush=True)
    results = {}
    for name in TESTS:
        if name in args.only:
            print(f"{name} başladı. Test penceresini açık bırakın ve kontrolleri kullanmayın.", flush=True)
            results[name] = measure(binary, name, folder)
            (folder / "results.json").write_text(json.dumps(results, indent=2) + "\n")
            print(name, results[name], flush=True)
    return int(any(stage["exit"] != 0 or not stage["complete"] for stage in results.values()))


if __name__ == "__main__":
    sys.exit(main())
