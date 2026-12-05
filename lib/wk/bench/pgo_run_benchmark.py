"""Upstream's run-benchmark, as `Tools/Scripts/collect-pgo-profiles --run-benchmark-harness` runs it, with the osx
minibrowser driver naming its profile directories as the safari driver does. run-benchmark's `--generate-pgo-profiles`
clears `pgo_profile_output_directories` before a run and copies them into the diagnose directory after it, and only
OSXSafariDriver names them (`/private/tmp/WebKitPGO`, the path the instrumented frameworks compile in), so a collection
in MiniBrowser raises NotImplementedError at its first leg (webkitpy/benchmark_runner/browser_driver at 4109168d6af9;
the previous tree's build/pgo-run-benchmark.py did the same, with "TODO: upstream the property onto OSXMiniDriver",
N21). The checkout is the working directory, as a build step's is. Nothing else differs from run-benchmark."""

import os
import sys

SCRIPTS = os.path.join(os.getcwd(), "Tools", "Scripts")
if not os.path.isfile(os.path.join(SCRIPTS, "run-benchmark")):
    sys.exit("pgo_run_benchmark: not run from a WebKit checkout, there is no Tools/Scripts/run-benchmark under " + os.getcwd())
sys.path.insert(0, SCRIPTS)

from webkitpy.benchmark_runner.browser_driver.browser_driver_factory import BrowserDriverFactory  # noqa: E402
from webkitpy.benchmark_runner.run_benchmark import format_logger, main  # noqa: E402

WHERE = "pgo_profile_output_directories"
DRIVERS = BrowserDriverFactory.browser_drivers.get("osx", {})
MINIBROWSER, SAFARI = DRIVERS.get("minibrowser"), DRIVERS.get("safari")
if MINIBROWSER is None or SAFARI is None:
    sys.exit("pgo_run_benchmark: this checkout registers no osx minibrowser or safari driver")
if WHERE in vars(MINIBROWSER):
    print("pgo_run_benchmark: %s names its own profile directories; wk can run run-benchmark itself (N21)" % MINIBROWSER.__name__, file=sys.stderr)
else:
    setattr(MINIBROWSER, WHERE, vars(SAFARI)[WHERE])

if __name__ == "__main__":
    format_logger(__import__("logging").getLogger())
    sys.exit(main())
