"""Run every benchmark and rewrite the results that /evidence/ shows (about an hour on four cores).

    python -m bench.run_all [--academic]

A benchmark whose recordings or programs are missing is skipped and its old result is kept.
"""
import subprocess
import sys
import time

BENCHES = ("change", "timing", "conversation", "distance", "devices", "overload", "agreement", "patients", "heldout", "conventional", "days", "noise", "alone", "voices", "talk", "browser")
#: these can also use sets that are for academic, non-profit work only
ACADEMIC = ("overload", "agreement", "patients", "heldout", "alone")


def main() -> int:
    failed = []
    for name in BENCHES:
        began = time.time()
        done = subprocess.run([sys.executable, "-m", f"bench.{name}", *(["--academic"] if name in ACADEMIC and "--academic" in sys.argv else [])], capture_output=True, text=True, check=False)
        missing = "Run: python -m bench.fetch" in done.stderr
        state = "ok" if done.returncode == 0 else "no data" if missing else "FAILED"
        print(f"{name:13} {state:7} {time.time() - began:5.0f} s", flush=True)
        if done.returncode and not missing:
            failed.append(name)
            print("   ", (done.stderr or done.stdout).strip().splitlines()[-1])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
