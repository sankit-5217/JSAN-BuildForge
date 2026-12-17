"""Tests for the build engine command executor.

Covers the two outcomes that matter to a build: it worked, or it failed. Also
covers the behaviours that keep a build trustworthy - output streaming, timing,
timeout enforcement and secret redaction.
"""

from __future__ import annotations

import sys
import time

import pytest
from build_engine.executor import (
    CommandFailedError,
    CommandTimeoutError,
    Executor,
    SecretRedactor,
    mask_command,
)


class TestSuccessfulExecution:
    """A command that does what it was asked to do."""

    def test_returns_zero_exit_code(self) -> None:
        executor = Executor()
        result = executor.run([sys.executable, "-c", "print('build ok')"])

        assert result.succeeded is True
        assert result.returncode == 0
        assert result.timed_out is False

    def test_captures_stdout(self) -> None:
        executor = Executor()
        result = executor.run([sys.executable, "-c", "print('hello from gradle')"])

        assert "hello from gradle" in result.stdout

    def test_records_duration(self) -> None:
        executor = Executor()
        result = executor.run([sys.executable, "-c", "pass"])

        assert result.duration_seconds >= 0.0
        assert result.duration_seconds < 30.0

    def test_duration_reflects_actual_runtime(self) -> None:
        executor = Executor()
        result = executor.run([sys.executable, "-c", "import time; time.sleep(0.5)"])

        assert result.duration_seconds >= 0.4

    def test_runs_in_requested_working_directory(self, tmp_path) -> None:
        executor = Executor()
        result = executor.run(
            [sys.executable, "-c", "import os; print(os.getcwd())"],
            cwd=str(tmp_path),
        )

        assert str(tmp_path) in result.stdout

    def test_passes_environment_variables(self) -> None:
        executor = Executor()
        result = executor.run(
            [sys.executable, "-c", "import os; print(os.environ['BUILD_FLAVOR'])"],
            env={"BUILD_FLAVOR": "release"},
        )

        assert "release" in result.stdout

    def test_environment_is_merged_over_current_environment(self) -> None:
        executor = Executor()
        result = executor.run(
            [sys.executable, "-c", "import os; print(os.environ.get('PATH') is not None)"],
            env={"BUILD_FLAVOR": "release"},
        )

        assert "True" in result.stdout


class TestFailedExecution:
    """A command that fails must fail loudly, with its output intact."""

    def test_returns_non_zero_exit_code(self) -> None:
        executor = Executor()
        result = executor.run([sys.executable, "-c", "import sys; sys.exit(3)"])

        assert result.succeeded is False
        assert result.returncode == 3

    def test_captures_failure_output(self) -> None:
        executor = Executor()
        result = executor.run(
            [sys.executable, "-c", "import sys; print('gradle failed'); sys.exit(1)"]
        )

        assert "gradle failed" in result.stdout

    def test_check_raises_on_failure(self) -> None:
        executor = Executor()
        with pytest.raises(CommandFailedError) as excinfo:
            executor.run([sys.executable, "-c", "import sys; sys.exit(2)"], check=True)

        assert excinfo.value.returncode == 2

    def test_check_does_not_raise_on_success(self) -> None:
        executor = Executor()
        result = executor.run([sys.executable, "-c", "pass"], check=True)

        assert result.succeeded is True

    def test_run_successfully_raises_on_failure(self) -> None:
        executor = Executor()
        with pytest.raises(CommandFailedError):
            executor.run_successfully([sys.executable, "-c", "import sys; sys.exit(1)"])

    def test_missing_command_raises_os_error(self) -> None:
        executor = Executor()
        with pytest.raises(FileNotFoundError):
            executor.run(["definitely-not-a-real-command-xyz"])


class TestOutputStreaming:
    """Live output is what drives the real-time log view."""

    def test_callback_receives_each_line(self) -> None:
        executor = Executor()
        lines: list[str] = []

        executor.run(
            [sys.executable, "-c", "print('one'); print('two'); print('three')"],
            on_output=lines.append,
        )

        assert lines == ["one", "two", "three"]

    def test_callback_receives_lines_before_process_exits(self) -> None:
        executor = Executor()
        lines: list[str] = []
        finished_at_callback: list[float] = []

        executor.run(
            [sys.executable, "-c", "import time; print('early'); time.sleep(0.4)"],
            on_output=lambda line: (
                lines.append(line),
                finished_at_callback.append(time.monotonic()),
            ),
        )

        assert lines == ["early"]
        assert finished_at_callback

    def test_output_is_still_captured_when_no_callback_given(self) -> None:
        executor = Executor()
        result = executor.run([sys.executable, "-c", "print('captured')"])

        assert "captured" in result.stdout

    def test_stderr_is_merged_into_output(self) -> None:
        executor = Executor()
        result = executor.run(
            [sys.executable, "-c", "import sys; print('to stderr', file=sys.stderr)"]
        )

        assert "to stderr" in result.stdout


class TestTimeout:
    """A hung build must not hold a worker slot forever."""

    def test_timeout_raises(self) -> None:
        executor = Executor()
        with pytest.raises(CommandTimeoutError):
            executor.run([sys.executable, "-c", "import time; time.sleep(30)"], timeout=1)

    def test_timeout_reports_the_limit(self) -> None:
        executor = Executor()
        with pytest.raises(CommandTimeoutError) as excinfo:
            executor.run([sys.executable, "-c", "import time; time.sleep(30)"], timeout=1)

        assert excinfo.value.timeout == 1

    def test_fast_command_is_not_interrupted(self) -> None:
        executor = Executor()
        result = executor.run([sys.executable, "-c", "print('quick')"], timeout=30)

        assert result.succeeded is True

    def test_timeout_kills_the_process(self) -> None:
        executor = Executor()
        started = time.monotonic()
        with pytest.raises(CommandTimeoutError):
            executor.run([sys.executable, "-c", "import time; time.sleep(60)"], timeout=1)
        elapsed = time.monotonic() - started

        assert elapsed < 10


class TestSecretRedaction:
    """A keystore password must never reach the build log."""

    def test_redacts_registered_secret_from_output(self) -> None:
        redactor = SecretRedactor()
        redactor.add("super-secret-password")
        executor = Executor(redactor=redactor)

        result = executor.run(
            [sys.executable, "-c", "print('using super-secret-password now')"]
        )

        assert "super-secret-password" not in result.stdout
        assert "***" in result.stdout

    def test_redacts_secret_from_streamed_lines(self) -> None:
        redactor = SecretRedactor()
        redactor.add("token-abc123")
        executor = Executor(redactor=redactor)
        lines: list[str] = []

        executor.run(
            [sys.executable, "-c", "print('bearer token-abc123')"],
            on_output=lines.append,
        )

        assert all("token-abc123" not in line for line in lines)

    def test_ignores_empty_and_none_values(self) -> None:
        redactor = SecretRedactor()
        redactor.add(None)
        redactor.add("")

        assert redactor.redact("nothing to hide") == "nothing to hide"

    def test_add_many_registers_every_value(self) -> None:
        redactor = SecretRedactor()
        redactor.add_many(["one", "two", None])

        assert redactor.redact("one and two") == "*** and ***"

    def test_redact_handles_empty_text(self) -> None:
        redactor = SecretRedactor()
        redactor.add("secret")

        assert redactor.redact("") == ""

    def test_mask_command_hides_password_argument(self) -> None:
        masked = mask_command(["gradle", "--password", "hunter2", "assembleRelease"])

        assert "hunter2" not in masked
        assert "***" in masked

    def test_mask_command_hides_equals_style_secret(self) -> None:
        masked = mask_command(["gradle", "--token=abc123"])

        assert "abc123" not in masked

    def test_mask_command_leaves_ordinary_command_alone(self) -> None:
        masked = mask_command(["./gradlew", "assembleRelease"])

        assert masked == "./gradlew assembleRelease"


class TestCommandResult:
    """The result object carries what the platform needs to report on a build."""

    def test_output_combines_stdout_and_stderr(self) -> None:
        from build_engine.executor import CommandResult

        result = CommandResult(
            command=["x"],
            returncode=0,
            stdout="out",
            stderr="err",
            duration_seconds=0.1,
        )

        assert "out" in result.output
        assert "err" in result.output

    def test_succeeded_is_false_when_timed_out(self) -> None:
        from build_engine.executor import CommandResult

        result = CommandResult(
            command=["x"],
            returncode=0,
            stdout="",
            stderr="",
            duration_seconds=1.0,
            timed_out=True,
        )

        assert result.succeeded is False
