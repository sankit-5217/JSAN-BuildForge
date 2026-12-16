# JSAN-BuildForge Rewrite Plan — FastAPI + Celery + Redis + S3 + WebSocket

## Tech Stack Migration
| Current | Target |
|---------|--------|
| Express.js + TypeScript | FastAPI + Python 3.11+ |
| Prisma ORM | SQLAlchemy 2.0 + Alembic |
| Local queue processor | Celery + Redis |
| SSE live logs | WebSocket (native) |
| Local file storage | S3/MinIO compatible |
| JWT (custom) | JWT + Entra ID validation |
| — | OpenBao secret references |
| — | Expo cloud fallback |
| — | OTA update management |
| — | iOS support preparation |
| Chart.js dashboard | Chart.js + Prometheus/Grafana metrics |
| Docker + GH Actions | Docker + GH Actions (enhanced) |

---

## Phase 1: Foundation (Week 1-2)

### 1.1 Project Structure
```
buildforge/
├── backend/
│   ├── app/
│   │   ├── api/v1/           # API routes
│   │   ├── core/             # Config, security, database
│   │   ├── models/           # SQLAlchemy models
│   │   ├── schemas/          # Pydantic schemas
│   │   ├── services/         # Business logic
│   │   ├── tasks/            # Celery tasks
│   │   ├── websocket/        # WebSocket handlers
│   │   └── utils/            # Helpers
│   ├── tests/
│   ├── alembic/              # Migrations
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/                 # Keep React/TS/Tailwind (update API calls)
├── docker/
│   ├── docker-compose.yml
│   ├── docker-compose.prod.yml
│   ├── Dockerfile.backend
│   ├── Dockerfile.frontend
│   └── nginx.conf
├── .github/workflows/
└── docs/
```

### 1.2 Backend Setup
- [ ] Python 3.11+, FastAPI, SQLAlchemy 2.0, Alembic
- [ ] PostgreSQL + Redis (Docker Compose)
- [ ] Celery worker + beat scheduler
- [ ] Pydantic Settings for config
- [ ] JWT authentication with Entra ID validation
- [ ] OpenBao client integration
- [ ] S3/MinIO client (boto3)
- [ ] WebSocket manager (fastapi-websockets or native)

### 1.3 Database Models (Alembic Migrations)
- [ ] Users, Roles, Permissions
- [ ] Projects, ProjectMembers, Repositories
- [ ] Builds, BuildLogs, BuildArtifacts
- [ ] Workers, WorkerMetrics
- [ ] Releases, ReleaseArtifacts, ReleaseApprovals
- [ ] Artifacts, DownloadLinks, QR Codes
- [ ] AuditLogs, APIKeys
- [ ] SigningCredentials, Secrets (OpenBao refs)
- [ ] OTAUpdates, OTARollouts
- [ ] Notifications, Settings

---

## Phase 2: Core APIs (Week 2-4)

### 2.1 Authentication & Authorization
- [ ] Entra ID OIDC integration (MSAL)
- [ ] JWT token generation/validation
- [ ] RBAC: Global roles (ADMIN, DEVELOPER, VIEWER) + Project roles (OWNER, ADMIN, DEVELOPER, VIEWER)
- [ ] Project-level authorization dependencies
- [ ] API Key management
- [ ] Audit logging middleware

### 2.2 Project & Repository Management
- [ ] Project CRUD APIs
- [ ] Repository configuration (public/private Git, SSH/HTTPS)
- [ ] Branch/tag/commit selection
- [ ] Framework detection (Gradle, Xcode, Flutter, React Native, Expo)
- [ ] Build configuration per project (environment variables, build commands)
- [ ] Build templates
- [ ] Project permissions

### 2.3 Build Management
- [ ] Build database schema
- [ ] Manual build trigger API
- [ ] Scheduled builds (Celery Beat)
- [ ] Git-triggered builds (webhook endpoints for GitHub/GitLab/Azure DevOps)
- [ ] Environment support (dev, testing, UAT, production)
- [ ] APK/AAB build configuration (Android)
- [ ] IPA build configuration (iOS - prep)
- [ ] Custom build commands
- [ ] Build status tracking (PENDING, QUEUED, RUNNING, SUCCESS, FAILED, CANCELLED)
- [ ] Build cancellation & retry
- [ ] Automatic version/build number management
- [ ] Build failure diagnostics

### 2.4 Celery Tasks
- [ ] Build execution task (runs on worker)
- [ ] Log streaming task (WebSocket push)
- [ ] Artifact upload task (S3)
- [ ] Cleanup/retention tasks
- [ ] Scheduled build trigger task
- [ ] Worker heartbeat task
- [ ] Stuck build detection task

---

## Phase 3: Real-Time & Artifacts (Week 4-5)

### 3.1 WebSocket Build Console
- [ ] Authenticated WebSocket endpoint (/ws/builds/{build_id})
- [ ] Terminal-style frontend component
- [ ] Real-time log streaming from Celery worker
- [ ] Log timestamps, error highlighting
- [ ] Log search & download
- [ ] WebSocket reconnection with missed log recovery
- [ ] Credential filtering in logs

### 3.2 Artifact & Distribution Management
- [ ] S3/MinIO integration (boto3)
- [ ] Artifact upload (APK, AAB, IPA, build reports)
- [ ] Authorized downloads with signed URLs
- [ ] Customer-specific download links
- [ ] Password-protected downloads
- [ ] Expiring download links (configurable TTL)
- [ ] QR code generation for downloads
- [ ] SHA-256 checksums
- [ ] Branded download pages
- [ ] Download history & audit logs
- [ ] Configurable artifact retention policies

---

## Phase 4: Release & Advanced Features (Week 5-7)

### 4.1 Release Management
- [ ] Release CRUD APIs
- [ ] Release version history
- [ ] Release notes generation (from commits/changelog)
- [ ] Production approval workflows (configurable approvers)
- [ ] Quality gates (tests passed, scans clean, approvals)
- [ ] Controlled access to previous releases
- [ ] Release activity history

### 4.2 Security & Secrets
- [ ] Signing credential management (keystores, provisioning profiles)
- [ ] OpenBao secret references (not storing secrets in DB)
- [ ] Vulnerability scanning integration (Trivy, Snyk)
- [ ] Secret scanning in build logs
- [ ] Sensitive data exclusion from API responses

### 4.3 Cloud Fallback (Expo)
- [ ] Expo EAS Build integration
- [ ] Fallback build request API
- [ ] Fallback status tracking & audit
- [ ] Cost tracking for cloud builds

### 4.4 OTA Updates (Preparation)
- [ ] OTA update manifest generation
- [ ] Staged rollout configuration (percentage, groups)
- [ ] Rollback controls
- [ ] Client SDK integration docs

### 4.5 iOS Support Preparation
- [ ] Xcode build configuration schema
- [ ] Provisioning profile management
- [ ] Certificate management
- [ ] TestFlight / App Store Connect API prep

---

## Phase 5: Dashboard & Monitoring (Week 7-8)

### 5.1 Engineering Dashboard
- [ ] Total projects, builds, success/failure rates
- [ ] Average build duration trends
- [ ] Project-wise build consumption
- [ ] Worker registration & management UI
- [ ] Worker CPU, RAM, storage metrics (from node_exporter)
- [ ] Worker health & availability
- [ ] Build & release notifications (email, Slack, Teams)
- [ ] Platform settings & administration

### 5.2 Prometheus & Grafana Integration
- [ ] Prometheus metrics endpoint (/metrics)
- [ ] Custom metrics: build duration, queue depth, worker load
- [ ] Grafana dashboards (JSON provisioning)
- [ ] Alert rules (build failures, worker offline, queue backup)

---

## Phase 6: Testing & Quality (Week 8-9)

### 6.1 Automated Testing
- [ ] Backend unit tests (pytest, >80% coverage)
- [ ] Backend integration tests (Testcontainers)
- [ ] Frontend unit tests (Vitest + React Testing Library)
- [ ] E2E tests (Playwright)
- [ ] CI pipeline: lint → test → build → security scan → deploy

### 6.2 Quality Reports
- [ ] Test results interface (unit, integration, E2E)
- [ ] Device/emulator test results
- [ ] Security scanning reports
- [ ] Production release quality gates enforcement

---

## Phase 7: Documentation & Deployment (Week 9-10)

### 7.1 Documentation
- [ ] Architecture diagrams (Mermaid/PlantUML)
- [ ] Database schema docs (Alembic + SQLAlchemy models)
- [ ] OpenAPI/Swagger (auto-generated from FastAPI)
- [ ] Environment configuration templates
- [ ] Security & credential management guide
- [ ] Installation & configuration guide
- [ ] Developer & administrator user guides
- [ ] Backup & recovery procedures
- [ ] Known limitations & pending enhancements
- [ ] Version history & release notes

### 7.2 Deployment
- [ ] Production Docker Compose (multi-service)
- [ ] Kubernetes manifests (optional)
- [ ] Database backup/restore scripts
- [ ] CI/CD pipelines (GitHub Actions)
- [ ] Health checks & readiness probes
- [ ] Log aggregation (Loki/ELK prep)

---

## Priority Order (MVP First)

**Must Have (Core Platform):**
1. FastAPI + SQLAlchemy + Alembic + PostgreSQL + Redis + Celery
2. Entra ID auth + RBAC + audit logs
3. Project CRUD + repository config
4. Build trigger + queue + status + WebSocket logs
5. Artifact upload/download (S3/MinIO) + signed URLs
6. Release management + versioning
7. Dashboard with basic metrics
8. Docker + CI/CD

**Should Have (Enterprise):**
9. Scheduled builds + Git webhooks
10. Build templates + framework detection
11. Quality gates + approval workflows
12. Signing credentials + OpenBao
13. Prometheus/Grafana metrics
14. Notifications

**Nice to Have (Advanced):**
15. Expo cloud fallback
14. OTA updates
15. iOS support
16. AI diagnostics
17. Device farm management

---

## Migration Strategy

1. **Create new backend** in `backend_new/` alongside existing
2. **Migrate frontend** to new API contracts (same UI, new endpoints)
3. **Run both** in parallel for validation
4. **Switch over** once feature parity achieved
5. **Archive old** Express backend

---

## Estimated Effort

| Phase | Weeks | Complexity |
|-------|-------|------------|
| Foundation | 2 | High |
| Core APIs | 3 | High |
| Real-time + Artifacts | 2 | Medium |
| Release + Advanced | 3 | High |
| Dashboard + Monitoring | 2 | Medium |
| Testing + Quality | 2 | Medium |
| Docs + Deployment | 2 | Medium |
| **Total** | **16** | — |

With parallel frontend work: ~12-14 weeks for full feature parity.