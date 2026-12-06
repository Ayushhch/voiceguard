"""Cross-platform one-command runner: `python run.py`
Runs the sample data end-to-end and writes reports/audit.json.
Extra arguments are forwarded to the CLI, e.g. `python run.py --fail-on-findings`."""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))

from voiceguard.cli import main  # noqa: E402

if __name__ == "__main__":
    os.chdir(ROOT)
    sys.exit(main(["--input", "sample_data/calls.json", "--output", "reports/audit.json",
                   "--policy", "config/policies.json"] + sys.argv[1:]))
