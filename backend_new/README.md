# BuildForge Backend

Enterprise Mobile CI/CD Platform - FastAPI Backend

## Tech Stack

- **Framework**: FastAPI 0.110+ with Python 3.11+
- **Database**: PostgreSQL 16 + SQLAlchemy 2.0 (async) + Alembic
- **Queue**: Celery 5.4 + Redis 7
- **Storage**: S3/MinIO compatible (boto3)
- **Secrets**: OpenBao/Vault (hvac)
- **Auth**: Entra ID / Azure AD (MSAL) + JWT RS256
- **Real-time**: WebSocket (native FastAPI)
- **Monitoring**: Prometheus + Grafana
- **Container**: Docker multi-stage builds

## Quick Start

### Prerequisites

- Docker 24+ and Docker Compose 2+
- Or: Python 3.11+, PostgreSQL 16, Redis 7, MinIO

### Using Docker Compose (Recommended)

```bash
# Copy environment template
cp .env.example .env

# Edit .env with your values
# Required: SECRET_KEY, JWT_PRIVATE_KEY, JWT_PUBLIC_KEY, ENTRA_* credentials

# Start all services
docker-compose up -d

# View logs
docker-compose logs -f backend

# Run migrations
docker-compose exec backend alembic upgrade head
```

### Local Development

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # or venv\Scripts\activate on Windows

# Install dependencies
pip install -e ".[dev]"

# Copy and edit environment
cp .env.example .env

# Start PostgreSQL and Redis (via Docker)
docker-compose up -d postgres redis minio openbao

# Run migrations
alembic upgrade head

# Start development server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# In another terminal, start Celery worker
celery -A app.core.celery_app worker --loglevel=info --queues=default,builds,notifications,cleanup

# In another terminal, start Celery beat
celery -A app.core.celery_app beat --loglevel=info
```

## Environment Variables

See `.env.example` for all configuration options.

### Required for Production

- `SECRET_KEY` - 32+ character random string
- `JWT_PRIVATE_KEY` / `JWT_PUBLIC_KEY` - RSA 2048 keys for RS256
- `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID`, `ENTRA_CLIENT_SECRET` - Azure AD app
- `S3_ACCESS_KEY`, `S3_SECRET_KEY` - MinIO/S3 credentials
- `OPENBAO_TOKEN` - Vault root token

### Generate JWT Keys

```bash
openssl genrsa -out private.pem 2048
openssl rsa -in private.pem -pubout -out public.pem
```

## API Documentation

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- OpenAPI JSON: http://localhost:8000/openapi.json

## Project Structure

```
backend_new/
├── app/
│   ├── api/v1/           # API routes
│   │   ├── auth.py       # Authentication (Entra ID, demo, tokens)
│   │   ├── projects.py   # Project CRUD, members, templates
│   │   ├── builds.py     # Build trigger, logs, queue, workers
│   │   ├── artifacts.py  # Upload, download, QR codes, branded pages
│   │   ├── releases.py   # Release management, approvals, quality gates
│   │   ├── dashboard.py  # Analytics, trends, worker utilization
│   │   ├── secrets.py    # OpenBao secret references
│   │   ├── ota.py        # OTA updates, rollouts, client endpoints
│   │   ├── notifications.py # User notifications, preferences
│   │   ├── workers.py    # Worker management, heartbeat, metrics
│   │   └── webhooks.py   # Webhook CRUD, GitHub/GitLab endpoints
│   ├── core/
│   │   ├── config.py     # Pydantic Settings
│   │   ├── database.py   # Async SQLAlchemy
│   │   ├── security.py   # JWT, passwords, Entra validation
│   │   └── celery_app.py # Celery configuration
│   ├── models/           # SQLAlchemy models
│   ├── schemas/          # Pydantic schemas
│   ├── services/         # Business logic services
│   │   ├── storage.py    # S3/MinIO operations
│   │   ├── openbao.py    # Vault integration
│   │   └── websocket/    # WebSocket manager
│   ├── tasks/            # Celery tasks
│   │   ├── build_tasks.py
│   │   ├── worker_tasks.py
│   │   ├── cleanup_tasks.py
│   │   ├── notification_tasks.py
│   │   ├── scheduled_tasks.py
│   │   └── webhook_tasks.py
│   └── main.py           # FastAPI app entry point
├── migrations/           # Alembic migrations
├── tests/                # Pytest tests
├── Dockerfile            # Multi-stage build
├── docker-compose.yml    # Full stack
├── pyproject.toml        # Dependencies
├── alembic.ini           # Alembic config
└── .env.example          # Environment template
```

## Key Features

### Authentication
- Entra ID / Azure AD OAuth2 with JWT RS256
- Demo tokens for development
- API keys for programmatic access
- Global roles (ADMIN, DEVELOPER, VIEWER)
- Project roles (OWNER, ADMIN, DEVELOPER, VIEWER)

### Build System
- Multi-platform (Android, iOS, both)
- Build templates per environment
- Worker pool with capabilities
- Real-time logs via WebSocket
- Build queue with priority
- Expo EAS cloud fallback
- Stuck build detection

### Artifacts
- Signed S3 URLs for upload/download
- QR codes for mobile installs
- Branded download pages
- Download links with expiry/password
- Artifact retention policies

### Releases
- Version management
- Approval workflows
- Quality gates (tests, security, performance)
- Rollback support
- Artifact association

### Secrets
- OpenBao/Vault references (no secrets in DB)
- Signing credentials (keystore, certificates)
- Sync and validation

### OTA Updates
- Platform-specific (Android/iOS)
- Staged rollouts with targeting
- Mandatory/optional updates
- Client check/install endpoints

### Monitoring
- Prometheus metrics
- Grafana dashboards
- Structured logging (structlog)
- Health/readiness endpoints

## Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov-report=html

# Run specific test file
pytest tests/test_auth.py -v
```

## Deployment

### Production Docker

```bash
# Build production image
docker build -t buildforge/backend:latest --target production .

# Run with production compose
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

### Kubernetes

Helm charts available in `/helm` (not included in this repo).

## License

Proprietary - JSAN BuildForge