"""BuildForge build engine.

The engine turns a build request into a signed, checksummed artifact. It is a
standalone package on purpose: it has no dependency on the platform API and
can be tested and run on its own, which keeps it independent of the API and
frontend work owned by Developer 1.
"""

from build_engine.executor import (
    CommandFailedError,
    CommandResult,
    CommandTimeoutError,
    Executor,
    SecretRedactor,
    mask_command,
)

__all__ = [
    "CommandFailedError",
    "CommandResult",
    "CommandTimeoutError",
    "Executor",
    "SecretRedactor",
    "mask_command",
]

__version__ = "0.1.0"
