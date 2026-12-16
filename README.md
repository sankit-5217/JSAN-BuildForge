# BuildForge

A modern CI/CD platform for mobile app builds (Android/iOS) with real-time logs, artifact management, and team collaboration.

## 🚀 Quick Start

### Prerequisites

- Node.js 20+
- Docker & Docker Compose (for PostgreSQL)
- pnpm (recommended) or npm

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd JSAN-BuildForge

# Install dependencies
npm install

# Start PostgreSQL database
npm run docker:up

# Set up database schema
npm run db:generate
npm run db:push

# Start development servers (backend + frontend)
npm run dev
```

The application will be available at:
- **Frontend**: http://localhost:5173
- **Backend API**: http://localhost:3001
- **API Health**: http://localhost:3001/health

## 📁 Project Structure

```
buildforge/
├── backend/                 # Express + TypeScript API
│   ├── src/
│   │   ├── config/         # Configuration
│   │   ├── lib/            # Shared utilities (Prisma client)
│   │   ├── routes/         # API routes
│   │   ├── app.ts          # Express app setup
│   │   └── index.ts        # Entry point
│   ├── prisma/
│   │   └── schema.prisma   # Database schema
│   └── package.json
├── frontend/               # React + TypeScript + Vite
│   ├── src/
│   │   ├── api/           # API client & types
│   │   ├── components/    # Reusable UI components
│   │   ├── pages/         # Page components
│   │   ├── store/         # Zustand state management
│   │   ├── utils/         # Utility functions
│   │   ├── App.tsx        # Root component
│   │   └── main.tsx       # Entry point
│   └── package.json
├── docker/
│   └── docker-compose.yml  # PostgreSQL (and optional Redis/MinIO)
└── package.json            # Root workspace config
```

## 🛠 Tech Stack

### Backend
- **Runtime**: Node.js 20+ with TypeScript
- **Framework**: Express.js
- **Database**: PostgreSQL with Prisma ORM
- **Validation**: Zod
- **Logging**: Morgan
- **Security**: Helmet, CORS

### Frontend
- **Framework**: React 18 with TypeScript
- **Build Tool**: Vite
- **Styling**: Tailwind CSS
- **State Management**: Zustand (with persistence)
- **Routing**: React Router v6
- **HTTP Client**: Axios
- **Icons**: Lucide React
- **Date Formatting**: date-fns

### Infrastructure
- **Database**: PostgreSQL 16 (Docker)
- **Containerization**: Docker Compose
- **Package Manager**: npm workspaces

## 📋 Development Roadmap

| Week | Task | Status |
|------|------|--------|
| 1 | Project setup: Frontend, backend, database | ✅ In Progress |
| 2 | Project management: Registration, CRUD | ⏳ Pending |
| 3 | Build management: Creation, history APIs | ⏳ Pending |
| 4 | Worker integration: Execution, live logs | ⏳ Pending |
| 5 | Artifacts & releases: Secure APK/AAB downloads | ⏳ Pending |
| 6 | Authentication: Entra ID, RBAC, audit logs | ⏳ Pending |
| 7 | Dashboard: Analytics, monitoring | ⏳ Pending |
| 8 | Testing & deployment: Integrated platform | ⏳ Pending |

## 🔧 Available Scripts

```bash
# Development
npm run dev              # Start both frontend & backend
npm run dev:backend      # Backend only (port 3001)
npm run dev:frontend     # Frontend only (port 5173)

# Database
npm run db:generate      # Generate Prisma client
npm run db:push          # Push schema to database
npm run db:migrate       # Run migrations
npm run db:studio        # Open Prisma Studio

# Docker
npm run docker:up        # Start PostgreSQL
npm run docker:down      # Stop PostgreSQL
npm run docker:logs      # View PostgreSQL logs

# Building
npm run build            # Build all workspaces
npm run build:backend    # Build backend only
npm run build:frontend   # Build frontend only

# Testing & Linting
npm run test             # Run tests
npm run lint             # Lint all workspaces
```

## 🔐 Environment Variables

### Backend (`.env`)

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string | `postgresql://postgres:postgres@localhost:5432/buildforge` |
| `PORT` | Backend server port | `3001` |
| `NODE_ENV` | Environment mode | `development` |
| `CORS_ORIGIN` | Frontend URL for CORS | `http://localhost:5173` |
| `JWT_SECRET` | JWT signing secret | Required for production |
| `ENTRA_TENANT_ID` | Azure AD tenant ID | Week 6 |
| `ENTRA_CLIENT_ID` | Azure AD client ID | Week 6 |
| `ENTRA_CLIENT_SECRET` | Azure AD client secret | Week 6 |
| `STORAGE_PROVIDER` | Storage backend (local/s3/azure) | `local` |
| `STORAGE_LOCAL_PATH` | Local storage path | `./storage` |

## 📡 API Endpoints

### Health
- `GET /health` - Health check
- `GET /health/ready` - Readiness check

### Projects
- `GET /api/projects` - List projects
- `GET /api/projects/:id` - Get project
- `POST /api/projects` - Create project
- `PATCH /api/projects/:id` - Update project
- `DELETE /api/projects/:id` - Delete project

### Builds
- `GET /api/builds` - List builds (with filters)
- `GET /api/builds/:id` - Get build details
- `POST /api/builds` - Trigger new build
- `PATCH /api/builds/:id` - Update build status/logs
- `POST /api/builds/:id/cancel` - Cancel build

### Workers
- `GET /api/workers` - List workers
- `GET /api/workers/:id` - Get worker details
- `POST /api/workers` - Register worker
- `PATCH /api/workers/:id` - Update worker (heartbeat)
- `POST /api/workers/:id/heartbeat` - Worker heartbeat
- `DELETE /api/workers/:id` - Remove worker

### Artifacts
- `GET /api/artifacts` - List artifacts
- `GET /api/artifacts/:id` - Get artifact
- `POST /api/artifacts` - Register artifact
- `DELETE /api/artifacts/:id` - Delete artifact record

## 🗄 Database Schema

Key models:
- **User** - Authentication (Entra ID, GitHub)
- **Project** - Build projects with slugs
- **ProjectMember** - Team collaboration with roles
- **Build** - Build jobs with status, logs, timing
- **Worker** - Build agents with capabilities
- **Artifact** - Build outputs (APK, AAB, IPA, etc.)
- **AuditLog** - Security audit trail

## 🐳 Docker Services

```yaml
services:
  postgres:
    image: postgres:16-alpine
    ports: ["5432:5432"]
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
      POSTGRES_DB: buildforge
    volumes: [postgres_data:/var/lib/postgresql/data]

  # Optional (uncomment in docker-compose.yml):
  # redis:     # Caching & queues (Week 4+)
  # minio:     # S3-compatible storage (Week 5+)
```

## 👥 Team Workflow

Each developer works on their own branch:
- **Ankit**: `ankit` branch → `ankit.code-workspace`
- **Anshul**: `anshul` branch → `anshul.code-workspace`

```bash
# Daily workflow
git pull --ff-only
# ... make changes ...
git add .
git commit -m "feat: description"
git push
# Open PR to main
```

## 📝 License

Private project for JSAN team.