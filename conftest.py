"""Keep routine pytest runs quick while allowing focused reruns of any case."""

import os
from pathlib import Path
import sys

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--full", action="store_true", help="Include slow FlexColor tests."
    )


def _default_suite(config):
    # A file, expression or rerun can select tests that are normally slow.
    return not (
        config.getoption("--full")
        or config.option.markexpr
        or config.option.keyword
        or config.getoption("lf", default=False)
        or any("::" in arg or Path(arg).is_file() for arg in config.args)
    )


def _can_distribute(config):
    # xdist calls pytest_cmdline_main again inside each worker.
    if hasattr(config, "workerinput") or "PYTEST_XDIST_WORKER" in os.environ:
        return False
    if not config.pluginmanager.hasplugin("xdist"):
        return False
    opts = config.option
    if opts.numprocesses is not None or opts.tx or opts.dist != "no" or opts.distload:
        return False
    if opts.collectonly or opts.capture == "no" or opts.usepdb or opts.trace:
        return False
    # A profiler or debugger attached to the parent would miss the tests.
    if sys.gettrace() is not None or sys.getprofile() is not None:
        return False
    # On Python 3.12+ cProfile uses sys.monitoring instead of sys.setprofile.
    monitor = getattr(sys, "monitoring", None)
    if monitor and any(
        monitor.get_tool(i) for i in (monitor.DEBUGGER_ID, monitor.PROFILER_ID)
    ):
        return False
    coverage = sys.modules.get("coverage")
    return coverage is None or coverage.Coverage.current() is None


@pytest.hookimpl(wrapper=True)
def pytest_cmdline_main(config):
    # Set defaults before xdist translates -n into worker processes.
    if _default_suite(config) and _can_distribute(config):
        opts = config.option
        opts.numprocesses = "auto"
        if opts.maxprocesses is None:
            opts.maxprocesses = 8
        # Small batches keep CPU-heavy image renders spread across workers.
        if opts.maxschedchunk is None:
            opts.maxschedchunk = 4
    return (yield)


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "slow: large renders, optical fits, reference replays and expensive comparisons",
    )
    if _default_suite(config):
        config.option.markexpr = "not slow"
    # pytest-benchmark disables itself under xdist. Avoid one warning per worker.
    if hasattr(config, "workerinput") or config.getoption("dist", "no") != "no":
        if hasattr(config.option, "benchmark_disable"):
            config.option.benchmark_disable = True
