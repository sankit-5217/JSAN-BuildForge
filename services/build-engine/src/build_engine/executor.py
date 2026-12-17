"""Command execution for the BuildForge build engine.

This module is the lowest layer of the engine: it runs an external command and
reports everything that happened - stdout, stderr, exit code and how long it
took. Everything above it (git, framework detection, Gradle) is built on top of
this, so it has to be dependable on its own.

Design notes
------------
* Output is streamed line by line through a callback as it arrives, so the
  platform can push live logs to the browser. The callback is optional; when it
  is not supplied the lines are only collected.
* Secrets are redacted before a line is handed to the callback or stored. A
  keystore password must never reach the build log, which is persisted in the
  database and streamed over the WebSocket.
* A timeout is enforced. Builds hang, and a worker that hangs forever holds a
  slot that no other build can use.
"""

from __future__ import annotations

import contextlib
import os
import re
import subprocess
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

# Called with each output line as it is produced.
LogCallback = Callable[[str], None]


class CommandTimeoutError(Exception):
    """Raised when a command exceeds its allotted time."""

    def __init__(self, command: Sequence[str], timeout: float) -> None:
        self.command = list(command)
        self.timeout = timeout
        super().__init__(f"Command timed out after {timeout}s: {' '.join(self.command)}")


class CommandFailedError(Exception):
    """Raised when a command exits with a non-zero status."""

    def __init__(self, command: Sequence[str], returncode: int, stderr: str) -> None:
        self.command = list(command)
        self.returncode = returncode
        self.stderr = stderr
        super().__init__(f"Command failed with exit code {returncode}: {' '.join(self.command)}")


@dataclass
class CommandResult:
    """The outcome of a single command execution."""

    command: list[str]
    returncode: int
    stdout: str
    stderr: str
    duration_seconds: float
    timed_out: bool = False

    @property
    def succeeded(self) -> bool:
        """True when the command finished cleanly within its timeout."""
        return self.returncode == 0 and not self.timed_out

    @property
    def output(self) -> str:
        """stdout and stderr combined, in the order the process produced them."""
        if self.stdout and self.stderr:
            return f"{self.stdout}\n{self.stderr}"
        return self.stdout or self.stderr


@dataclass
class SecretRedactor:
    """Removes known secret values from text before it is logged.

    Values are matched literally. Every registered value is replaced with the
    placeholder, regardless of how long the value is - a one character secret is
    still a secret.
    """

    placeholder: str = "***"
    _values: list[str] = field(default_factory=list, repr=False)

    def add(self, value: str | None) -> None:
        """Register a secret value. Empty or None values are ignored."""
        if value:
            self._values.append(value)

    def add_many(self, values: Sequence[str | None]) -> None:
        """Register several secret values at once."""
        for value in values:
            self.add(value)

    def redact(self, text: str) -> str:
        """Return the text with every registered secret replaced."""
        if not text:
            return text
        for value in self._values:
            if value and value in text:
                text = text.replace(value, self.placeholder)
        return text


class Executor:
    """Runs external commands and reports their output, status and duration."""

    def __init__(self, redactor: SecretRedactor | None = None) -> None:
        """
        Args:
            redactor: Optional redactor applied to every captured and streamed
                line. Build the engine with one that knows the secrets in play
                (keystore password, access token) so they never reach a log.
        """
        self.redactor = redactor or SecretRedactor()

    def run(
        self,
        command: Sequence[str],
        cwd: str | None = None,
        env: dict[str, str] | None = None,
        timeout: float | None = None,
        on_output: LogCallback | None = None,
        check: bool = False,
    ) -> CommandResult:
        """Run a command and return its result.

        Args:
            command: The command and its arguments. Never passed through a
                shell, so arguments are not interpreted by the shell.
            cwd: Working directory for the command.
            env: Environment for the command. Merged over the current
                environment, so the command still sees PATH and HOME.
            timeout: Seconds to allow before the process is killed. None means
                no limit.
            on_output: Called with each output line as it arrives.
            check: When True, raise CommandFailedError on a non-zero exit.

        Returns:
            A CommandResult holding the exit code, output and duration.

        Raises:
            CommandTimeoutError: The command exceeded its timeout.
            CommandFailedError: The command failed and check was True.
        """
        command = [str(part) for part in command]
        started = time.monotonic()

        process = subprocess.Popen(  # noqa: S603 - command is a list, never a shell string
            command,
            cwd=cwd,
            env=self._build_env(env),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            encoding="utf-8",
            errors="replace",
        )

        stdout_lines: list[str] = []
        stderr_lines: list[str] = []
        timed_out = False

        # The output loop below blocks until the process ends, so the timeout
        # cannot be enforced by wait(timeout=...) alone - that call is only
        # reached once the process has already finished. A watchdog thread kills
        # the process when the limit is reached, which closes the pipe and ends
        # the read loop.
        watchdog: threading.Timer | None = None

        def _on_timeout() -> None:
            nonlocal timed_out
            timed_out = True
            with contextlib.suppress(OSError):
                process.kill()

        if timeout is not None:
            watchdog = threading.Timer(timeout, _on_timeout)
            watchdog.daemon = True
            watchdog.start()

        try:
            assert process.stdout is not None
            for raw_line in process.stdout:
                line = self.redactor.redact(raw_line.rstrip("\n"))
                stdout_lines.append(line)
                if on_output:
                    on_output(line)
            process.wait()
        finally:
            if watchdog is not None:
                watchdog.cancel()
            if process.stdout is not None:
                process.stdout.close()

        duration = time.monotonic() - started

        if timed_out:
            stdout_lines.append(f"[build-engine] Command timed out after {timeout}s")
            stdout_lines.append(f"[build-engine] Terminated: {' '.join(command)}")

        # stderr is merged into stdout above, so a non-zero exit has its output
        # in stdout_lines. Keep the split field honest about that.
        result = CommandResult(
            command=command,
            returncode=process.returncode if process.returncode is not None else -1,
            stdout="\n".join(stdout_lines),
            stderr="\n".join(stderr_lines),
            duration_seconds=duration,
            timed_out=timed_out,
        )

        if timed_out:
            raise CommandTimeoutError(command, timeout or 0.0)
        if check and not result.succeeded:
            raise CommandFailedError(command, result.returncode, result.stderr or result.stdout)

        return result

    def run_successfully(self, command: Sequence[str], **kwargs) -> CommandResult:
        """Run a command and raise if it does not succeed."""
        kwargs.setdefault("check", True)
        return self.run(command, **kwargs)

    def _build_env(self, env: dict[str, str] | None) -> dict[str, str] | None:
        """Merge the caller's environment over the current one."""
        if env is None:
            return None
        merged = dict(os.environ)
        merged.update(env)
        return merged


def mask_command(command: Sequence[str]) -> str:
    """Render a command for logging, hiding anything that looks like a secret.

    Used when a command must be shown to the user but may carry a token or a
    password in an argument.
    """
    secret_pattern = re.compile(
        r"(--?(?:password|token|secret|key|apikey|api-key|auth)[= ])(\S+)",
        re.IGNORECASE,
    )
    rendered = " ".join(str(part) for part in command)
    return secret_pattern.sub(rf"\1{SecretRedactor.placeholder}", rendered)
