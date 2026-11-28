"""Yerel Compose servisinde tahmin gecikmesini ve konteyner kaynak kullanımını ölçer."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import platform
from statistics import median
import subprocess
import threading
from time import perf_counter
from urllib.error import URLError
from urllib.request import Request, urlopen


PAYLOAD = json.dumps({
    "district": "Kadıköy", "neighborhood": "Kozyatağı", "rooms": 3, "halls": 1,
    "gross_sqm": 120, "net_sqm": 98, "building_age": 12, "floor": 3,
    "total_floors": 5, "bathroom_count": 2, "heating_type": "Combi Boiler",
    "usage_status": "Vacant", "deed_status": "Condominium Title",
    "orientation": ["North", "East"], "is_in_complex": True, "credit_eligible": True,
}).encode()


def predict(url):
    request = Request(url, data=PAYLOAD, headers={"Content-Type": "application/json"})
    start = perf_counter()
    try:
        with urlopen(request, timeout=10) as response:
            json.load(response)
        return (perf_counter() - start) * 1000
    except (URLError, TimeoutError, ValueError):
        return None


def sample_resources(containers, stop, samples):
    while not stop.is_set():
        result = subprocess.run(
            ["docker", "stats", "--no-stream", "--format", "{{json .}}", *containers.values()],
            capture_output=True, text=True, check=True, timeout=12,
        )
        snapshot = {row["ID"]: row for row in map(json.loads, result.stdout.splitlines())}
        samples.append({
            "utc": datetime.now(timezone.utc).isoformat(),
            **{
                service: {
                    "cpu_percent": float(snapshot[container[:12]]["CPUPerc"].rstrip("%")),
                    "memory": snapshot[container[:12]]["MemUsage"].split(" / ")[0].strip(),
                }
                for service, container in containers.items()
            },
        })


def measure(url, duration, concurrency, containers):
    stop = threading.Event()
    samples = []
    with ThreadPoolExecutor(max_workers=concurrency + 1) as executor:
        monitor = executor.submit(sample_resources, containers, stop, samples)
        start = perf_counter()
        deadline = start + duration

        def worker():
            timings = []
            while perf_counter() < deadline:
                timings.append(predict(url))
            return timings

        try:
            timings = [item for group in executor.map(lambda _: worker(), range(concurrency)) for item in group]
            elapsed = perf_counter() - start
        finally:
            stop.set()
        monitor.result()

    successes = sorted(value for value in timings if value is not None)
    return {
        "concurrency": concurrency,
        "duration_seconds": round(elapsed, 2),
        "successful_requests": len(successes),
        "failed_requests": len(timings) - len(successes),
        "successful_requests_per_second": round(len(successes) / elapsed, 2),
        "median_ms": round(median(successes), 2) if successes else None,
        "p95_ms": round(successes[math.ceil(len(successes) * .95) - 1], 2) if successes else None,
        "resource_samples": samples,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--duration", type=int, default=10, help="Her yük seviyesi için saniye")
    parser.add_argument("--concurrency", type=int, nargs="+", default=[1, 4, 8, 16])
    parser.add_argument("--output", type=Path, default=Path("benchmarks/local.json"))
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.duration < 2 or min(args.concurrency) < 1:
        parser.error("Geçerli bir port, pozitif eşzamanlı istek sayısı ve en az iki saniye verin.")

    containers = {
        service: subprocess.check_output(["docker", "compose", "ps", "-q", service], text=True).strip()
        for service in ("app", "db")
    }
    if not all(containers.values()):
        parser.error("Önce Docker Compose ile app ve db servislerini başlatın.")

    url = f"http://127.0.0.1:{args.port}/predict"
    if any(predict(url) is None for _ in range(3)):
        parser.error("API hazırlık isteklerine yanıt vermedi.")
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "client_platform": platform.platform(),
        "scenarios": [],
    }
    for concurrency in args.concurrency:
        result = measure(url, args.duration, concurrency, containers)
        report["scenarios"].append(result)
        print(
            f'{concurrency} eşzamanlı | {result["successful_requests_per_second"]} istek/sn | '
            f'p95 {result["p95_ms"]} ms | {result["failed_requests"]} hata',
            flush=True,
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(args.output)
    return int(any(result["failed_requests"] for result in report["scenarios"]))


if __name__ == "__main__":
    raise SystemExit(main())
