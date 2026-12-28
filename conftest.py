"""Keep routine pytest runs quick while allowing focused reruns of any case."""

from pathlib import Path


def pytest_addoption(parser):
    parser.addoption(
        "--full", action="store_true", help="Include slow FlexColor tests."
    )


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "slow: large renders, optical fits, reference replays and expensive comparisons",
    )
    # Some files contain only slow tests. Honor a file, node ID, expression
    # or last-failed rerun, and let pytest report ordinary deselections.
    if (
        config.getoption("--full")
        or config.option.markexpr
        or config.option.keyword
        or config.getoption("lf", default=False)
        or any("::" in arg or Path(arg).is_file() for arg in config.args)
    ):
        return
    config.option.markexpr = "not slow"
