"""Pytest plugin that preserves rewritten assertion details in tracebacks.

Pytest rewrites assert statements at import time for test modules (and any
modules registered via pytest.register_assert_rewrite). The rewritten asserts
raise AssertionError instances that include rich explanation text and left/right
diffs inside pytest's repr objects, not on the exception itself. This plugin
extracts those repr details and appends them to beautiful_traceback output.
"""

import os
from collections.abc import Generator

# pluggy is a required dependency of pytest when this pytest11 plugin runs
import pluggy  # ty: ignore[missing-direct-dependency]
import pytest
from pytest import Config
from pytest_plugin_utils.config import (
    get_pytest_option,
    register_pytest_options,
    set_pytest_option,
)

from . import config, formatting
from .pytest_assertion import (
    get_exception_message_override,
    get_pytest_assertion_details,
)

# __package__ is str | None (None when run as a top-level script), so we narrow it here
assert __package__ is not None
_namespace: str = __package__

set_pytest_option(
    _namespace,
    "enable_beautiful_traceback",
    default=config.env_bool("ENABLED", True),
    type_hint=bool,
    available="all",
    help="Enable the beautiful traceback plugin",
)
set_pytest_option(
    _namespace,
    "enable_beautiful_traceback_local_stack_only",
    default=None,
    type_hint=bool,
    available="all",
    help="Show only local code (filter out library/framework internals)",
)
set_pytest_option(
    _namespace,
    "beautiful_traceback_exclude_patterns",
    default=None,
    type_hint=list[str],
    available="all",
    help="Exclude traceback frames that match regex patterns",
)
set_pytest_option(
    _namespace,
    "beautiful_traceback_show_aliases",
    default=None,
    type_hint=bool,
    available="all",
    help="Show the 'Aliases for entries in sys.path' section",
)


def _opt_bool(config_obj: Config, key: str, fallback: bool = False) -> bool:
    val = get_pytest_option(_namespace, config_obj, key, type_hint=bool)
    if val is not None:
        assert isinstance(val, bool)
        return val
    return fallback


def _opt_str_list(config_obj: Config, key: str, fallback: list[str]) -> list[str]:
    val = get_pytest_option(_namespace, config_obj, key, type_hint=list[str])
    if val is not None:
        assert isinstance(val, list)
        return val
    return fallback


def _format_traceback(
    excinfo: pytest.ExceptionInfo[BaseException], config_obj: Config
) -> str:
    """Format a traceback with beautiful_traceback styling and pytest details."""
    message_override = get_exception_message_override(excinfo)
    assertion_details = get_pytest_assertion_details(excinfo)

    local_stack_only_fallback = config.get_default(
        "local_stack_only", config.env_bool("LOCAL_STACK_ONLY", True)
    )
    exclude_patterns_fallback = config.get_default("exclude_patterns", [])
    show_aliases_fallback = config.get_default(
        "show_aliases", config.env_bool("SHOW_ALIASES", True)
    )

    formatted_traceback = formatting.exc_to_traceback_str(
        excinfo.value,
        excinfo.tb,
        color=True,
        local_stack_only=_opt_bool(
            config_obj,
            "enable_beautiful_traceback_local_stack_only",
            local_stack_only_fallback,
        ),
        exc_msg_override=message_override,
        exclude_patterns=_opt_str_list(
            config_obj,
            "beautiful_traceback_exclude_patterns",
            exclude_patterns_fallback,
        ),
        show_aliases=_opt_bool(
            config_obj, "beautiful_traceback_show_aliases", show_aliases_fallback
        ),
    )

    if assertion_details is not None and assertion_details:
        formatted_traceback += os.linesep + assertion_details + os.linesep

    return formatted_traceback


def _should_format_traceback(
    config_obj: Config,
    call: pytest.CallInfo[object],
    report: pytest.TestReport | pytest.CollectReport,
) -> bool:
    """Return whether this report has an exception traceback to restyle.

    Skip the strict-xfail unexpected-pass shape: ``report.failed`` is True,
    ``call.excinfo`` is None, and ``report.longrepr`` is the string
    ``"[XPASS(strict)] <reason>"``. There is no traceback to format.
    """
    return (
        _opt_bool(config_obj, "enable_beautiful_traceback")
        and bool(report.failed)
        and call.excinfo is not None
    )


def pytest_addoption(parser: pytest.Parser) -> None:
    register_pytest_options(_namespace, parser)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pluggy.Result[pytest.TestReport], None]:
    """Format test execution tracebacks with beautiful_traceback.

    This hook runs during the test execution phase and replaces pytest's
    default traceback formatting with beautiful_traceback's output.
    """
    outcome = yield
    report = outcome.get_result()

    if _should_format_traceback(item.config, call, report):
        assert call.excinfo is not None
        report.longrepr = _format_traceback(call.excinfo, item.config)


def pytest_exception_interact(
    node: pytest.Item | pytest.Collector,
    call: pytest.CallInfo[object],
    report: pytest.TestReport | pytest.CollectReport,
) -> None:
    """Format collection-phase tracebacks with beautiful_traceback.

    This hook runs during collection (e.g., import errors, fixture errors)
    and ensures those errors also use beautiful_traceback formatting.
    """
    if _should_format_traceback(node.config, call, report):
        assert call.excinfo is not None
        report.longrepr = _format_traceback(call.excinfo, node.config)
