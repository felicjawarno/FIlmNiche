"""Basic performance test for Film Niche Explorer API.

Assumes the app is running at http://localhost:8000.
Run: python performance/perf_test.py
"""

import statistics
import time

import requests

BASE_URL = "http://localhost:8000"
REQUESTS_PER_ENDPOINT = 100


def benchmark_endpoint(path: str, count: int = REQUESTS_PER_ENDPOINT) -> dict:
    times = []
    errors = 0
    start_total = time.perf_counter()

    for _ in range(count):
        start = time.perf_counter()
        try:
            response = requests.get(f"{BASE_URL}{path}", timeout=10)
            elapsed = time.perf_counter() - start
            times.append(elapsed)
            if response.status_code != 200:
                errors += 1
        except requests.RequestException:
            errors += 1
            times.append(time.perf_counter() - start)

    total_time = time.perf_counter() - start_total
    avg_time = statistics.mean(times) if times else 0

    return {
        "path": path,
        "requests": count,
        "total_time_s": round(total_time, 3),
        "avg_time_ms": round(avg_time * 1000, 2),
        "min_time_ms": round(min(times) * 1000, 2) if times else 0,
        "max_time_ms": round(max(times) * 1000, 2) if times else 0,
        "errors": errors,
    }


def print_report(results: list[dict]) -> None:
    print("\n" + "=" * 60)
    print("  Film Niche Explorer — Performance Report")
    print("=" * 60)
    for r in results:
        print(f"\n  Endpoint: {r['path']}")
        print(f"  Requests:  {r['requests']}")
        print(f"  Total:     {r['total_time_s']}s")
        print(f"  Average:   {r['avg_time_ms']}ms")
        print(f"  Min:       {r['min_time_ms']}ms")
        print(f"  Max:       {r['max_time_ms']}ms")
        print(f"  Errors:    {r['errors']}")
    print("\n" + "=" * 60)


def main():
    print(f"Running performance tests against {BASE_URL}...")
    try:
        requests.get(f"{BASE_URL}/api/health", timeout=5).raise_for_status()
    except requests.RequestException:
        print("ERROR: App is not running. Start it first:")
        print("  uvicorn app.main:app --host 0.0.0.0 --port 8000")
        return

    results = [
        benchmark_endpoint("/api/health"),
        benchmark_endpoint("/api/films"),
    ]
    print_report(results)


if __name__ == "__main__":
    main()
