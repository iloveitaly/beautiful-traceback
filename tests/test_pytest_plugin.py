"""
Tests for the beautiful_traceback pytest plugin.

These tests verify that the plugin correctly formats tracebacks
in pytest output when tests fail.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from beautiful_traceback import formatting, pytest_plugin

pytest_plugins = ["pytester"]


def test_plugin_hooks_exist() -> None:
    """Verify the plugin hooks are defined."""
    assert hasattr(pytest_plugin, "pytest_addoption")
    assert hasattr(pytest_plugin, "pytest_runtest_makereport")
    assert hasattr(pytest_plugin, "pytest_exception_interact")
    assert callable(pytest_plugin.pytest_addoption)
    assert callable(pytest_plugin.pytest_runtest_makereport)
    assert callable(pytest_plugin.pytest_exception_interact)


def test_pytest_addoption() -> None:
    """Test that pytest_addoption delegates to register_pytest_options."""
    from unittest.mock import Mock, patch

    parser = Mock()

    with patch(
        "beautiful_traceback.pytest_plugin.register_pytest_options"
    ) as mock_register:
        pytest_plugin.pytest_addoption(parser)
        mock_register.assert_called_once_with("beautiful_traceback", parser)


def test_exc_to_traceback_str_integration() -> None:
    """Test that exc_to_traceback_str works with real exceptions."""
    try:
        raise ValueError("Test error message")
    except ValueError as e:
        assert e.__traceback__ is not None
        tb_str = formatting.exc_to_traceback_str(
            e, e.__traceback__, color=False, local_stack_only=False
        )

        assert isinstance(tb_str, str)
        assert "ValueError" in tb_str
        assert "Test error message" in tb_str
        assert "test_exc_to_traceback_str_integration" in tb_str


def test_formatting_with_local_stack_only() -> None:
    """Test formatting with local_stack_only=True."""
    try:
        raise RuntimeError("Local stack test")
    except RuntimeError as e:
        assert e.__traceback__ is not None
        tb_str_all = formatting.exc_to_traceback_str(
            e, e.__traceback__, color=False, local_stack_only=False
        )
        tb_str_local = formatting.exc_to_traceback_str(
            e, e.__traceback__, color=False, local_stack_only=True
        )

        # Both should contain the error
        assert "RuntimeError" in tb_str_all
        assert "RuntimeError" in tb_str_local
        assert "Local stack test" in tb_str_all
        assert "Local stack test" in tb_str_local


def test_formatting_with_color() -> None:
    """Test that color formatting works."""
    try:
        raise TypeError("Color test")
    except TypeError as e:
        assert e.__traceback__ is not None
        tb_str_color = formatting.exc_to_traceback_str(
            e, e.__traceback__, color=True, local_stack_only=False
        )
        tb_str_no_color = formatting.exc_to_traceback_str(
            e, e.__traceback__, color=False, local_stack_only=False
        )

        # Both should work
        assert isinstance(tb_str_color, str)
        assert isinstance(tb_str_no_color, str)
        assert "TypeError" in tb_str_color
        assert "TypeError" in tb_str_no_color


def test_exception_message_override_for_assertions() -> None:
    """Test that assertion errors include verbose messages."""
    try:
        assert 1 == 2  # ruff: ignore[comparison-of-constant]
    except AssertionError:
        excinfo = pytest.ExceptionInfo.from_current()
        message = pytest_plugin.get_exception_message_override(excinfo)

        tb_str = formatting.exc_to_traceback_str(
            excinfo.value,
            excinfo.tb,
            color=False,
            local_stack_only=False,
            exc_msg_override=message,
        )

        assert "assert 1 == 2" in tb_str


def test_pytest_assertion_details_capture() -> None:
    """Test that pytest assertion details are extracted."""
    try:
        assert 1 == 2  # ruff: ignore[comparison-of-constant]
    except AssertionError:
        excinfo = pytest.ExceptionInfo.from_current()
        details = pytest_plugin.get_pytest_assertion_details(excinfo)

        assert details is not None
        assert "assert 1 == 2" in details


@pytest.mark.parametrize(
    ("exc_type", "message"),
    [
        (ValueError, "Test error message"),
        (KeyError, "missing key"),
        (TypeError, "bad type"),
        (AttributeError, "missing attribute"),
    ],
)
def test_exception_message_override_ignores_standard_message(
    exc_type: type[BaseException], message: str
) -> None:
    """Test that standard exception messages do not override."""
    try:
        raise exc_type(message)
    except exc_type:
        excinfo = pytest.ExceptionInfo.from_current()
        message_override = pytest_plugin.get_exception_message_override(excinfo)
        assert message_override is None


def test_chained_exceptions_in_formatting() -> None:
    """Test that chained exceptions are formatted correctly."""
    try:
        try:
            raise ValueError("Original error")
        except ValueError as e:
            raise RuntimeError("Wrapped error") from e
    except RuntimeError as e:
        assert e.__traceback__ is not None
        tb_str = formatting.exc_to_traceback_str(
            e, e.__traceback__, color=False, local_stack_only=False
        )

        # Should contain both exceptions
        assert "ValueError" in tb_str
        assert "Original error" in tb_str
        assert "RuntimeError" in tb_str
        assert "Wrapped error" in tb_str
        assert "direct cause" in tb_str


def test_nested_exceptions_in_formatting() -> None:
    """Test that nested exceptions (context) are formatted correctly."""
    try:
        try:
            raise ValueError("First error")
        except ValueError:
            raise RuntimeError("Second error")  # ruff: ignore[raise-without-from-inside-except]
    except RuntimeError as e:
        assert e.__traceback__ is not None
        tb_str = formatting.exc_to_traceback_str(
            e, e.__traceback__, color=False, local_stack_only=False
        )

        # Should contain both exceptions
        assert "ValueError" in tb_str
        assert "First error" in tb_str
        assert "RuntimeError" in tb_str
        assert "Second error" in tb_str


def test_plugin_registered_with_pytest(pytestconfig: pytest.Config) -> None:
    """Test that the plugin is actually registered with pytest."""
    # This test will only work if the plugin entry point is configured
    plugin_names = [
        p.__name__ if hasattr(p, "__name__") else str(p)
        for p in pytestconfig.pluginmanager.get_plugins()
    ]

    # Check if our plugin module is loaded
    assert any("beautiful_traceback" in name for name in plugin_names)


def test_plugin_config_options_registered(pytestconfig: pytest.Config) -> None:
    """Test that config options are registered and return correct default values."""
    from pytest_plugin_utils.config import get_pytest_option

    enable_bt = get_pytest_option(
        "beautiful_traceback",
        pytestconfig,
        "enable_beautiful_traceback",
        type_hint=bool,
    )
    enable_local = get_pytest_option(
        "beautiful_traceback",
        pytestconfig,
        "enable_beautiful_traceback_local_stack_only",
        type_hint=bool,
    )

    assert enable_bt is True
    assert enable_local is None

    # Check that _opt_bool falls back correctly
    assert (
        pytest_plugin._opt_bool(
            pytestconfig, "enable_beautiful_traceback_local_stack_only", fallback=True
        )
        is True
    )


def test_xfail_strict_unexpected_pass_does_not_internalerror(
    pytester: pytest.Pytester,
) -> None:
    """Strict XPASS is FAILED with no exception; do not crash while formatting."""
    pytester.makepyfile(
        """
        import pytest

        @pytest.mark.xfail(reason="Blocked by Issue #198", strict=True)
        def test_unexpected_pass():
            assert True
        """
    )

    result = pytester.runpytest("-v")
    output = result.stdout.str() + result.stderr.str()

    assert "INTERNALERROR" not in output
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*[XPASS(strict)]*Blocked by Issue #198*"])


def test_xfail_strict_ini_unexpected_pass_does_not_internalerror(
    pytester: pytest.Pytester,
) -> None:
    """Global xfail_strict=true also marks unexpected passes as FAILED with no traceback."""
    pytester.makeini(
        """
        [pytest]
        xfail_strict = true
        """
    )
    pytester.makepyfile(
        """
        import pytest

        @pytest.mark.xfail(reason="Blocked by Issue #198")
        def test_unexpected_pass():
            assert True
        """
    )

    result = pytester.runpytest("-v")
    output = result.stdout.str() + result.stderr.str()

    assert "INTERNALERROR" not in output
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*[XPASS(strict)]*Blocked by Issue #198*"])


def test_xfail_strict_expected_failure_is_xfail(pytester: pytest.Pytester) -> None:
    """Expected failures still report as XFAIL and do not fail the suite."""
    pytester.makepyfile(
        """
        import pytest

        @pytest.mark.xfail(reason="Blocked by Issue #198", strict=True)
        def test_expected_failure():
            assert False
        """
    )

    result = pytester.runpytest("-v")
    output = result.stdout.str() + result.stderr.str()

    assert "INTERNALERROR" not in output
    assert result.ret == pytest.ExitCode.OK
    result.assert_outcomes(xfailed=1)


def test_no_assert_rewrite_warning_when_preimported(tmp_path: Path) -> None:
    """Pre-importing before pytest startup must not trigger rewrite warnings."""
    test_file = tmp_path / "test_ok.py"
    test_file.write_text("def test_ok() -> None:\n    assert True\n", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys, beautiful_traceback, pytest; "
                "beautiful_traceback.install(only_tty=False); "
                "raise SystemExit(pytest.main(["
                "'-W', 'error::pytest.PytestAssertRewriteWarning', "
                "'-o', 'addopts=', '-q', sys.argv[1]"
                "]))"
            ),
            str(test_file),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
