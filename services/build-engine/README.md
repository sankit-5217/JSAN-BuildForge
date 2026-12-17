# BuildForge Build Engine

Standalone service that turns a build request into a signed, checksummed
artifact.

## Why this is a separate package

The engine has **no dependency on the platform API**. It does not import
FastAPI, SQLAlchemy or anything from `backend_new/`. That is deliberate:

- It can be unit tested without a database, Redis or the API running.
- It can be containerised on its own, which is what the isolated build
  environment needs.
- It stays independent of the API and frontend work owned by Developer 1.

The API (Developer 1) is the **caller**. It hands the engine a request and
receives back a result. The engine never calls the API.

## Layout

```
services/build-engine/
├── pyproject.toml
├── src/build_engine/
│   ├── __init__.py
│   └── executor.py       # lowest layer: run a command, stream output, redact secrets
└── tests/
    └── test_executor.py
```

`src/` layout means the package is never accidentally importable from the repo
root — you have to install it (`pip install -e .`) to import it. That keeps
imports honest.

## Current modules

| Module | Responsibility | Status |
|---|---|---|
| `executor.py` | Run an external command, stream output line by line, redact secrets, enforce a timeout | done |

## Planned modules

| Module | Responsibility |
|---|---|
| `repository.py` | Clone a repository, check out a branch or commit, inject credentials |
| `detector.py` | Detect the project framework (gradle / flutter / expo / react-native / node / xcode) |
| `expo.py` | Run `expo prebuild` to generate native projects |
| `android.py` | Build APK and AAB via Gradle |
| `signing.py` | Sign artifacts with a keystore; keep signing material out of the container |
| `checksum.py` | SHA-256 checksum and artifact validation |

## Development

```bash
cd services/build-engine

python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

pytest              # run the test suite
ruff check .        # lint
mypy src            # type check
```

## Security rules

These are not optional and are not subject to review-time negotiation.

1. **Signing material never enters the container.** Production keystores are
   mounted at build time by the host, never baked into an image.
2. **Secrets never reach a log.** Every value that is secret must be
   registered with the `SecretRedactor` before the command runs. Build logs
   are persisted in the database and streamed to the browser.
3. **The private key is not in this repository.** Keys live outside the repo
   (`~/.buildforge/keystores/`) and are referenced by path. `.gitignore`
   blocks `*.pem`, `*.key`, `*.keystore`, `*.jks`, `*.p12` and `*.pfx`.
