# KANNA CODE — Cross-Platform AI Automation Assistant

**KANNA CODE** is a security-first, cross-platform AI productivity and automation assistant built with **Flutter/Dart** (Android, iOS, Windows, Linux, macOS), **Python FastAPI**, **PostgreSQL / SQLite**, **OAuth 2.0 + PKCE**, and the **Model Context Protocol (MCP)**.

[![Build & Release KANNA CODE](https://github.com/kannanekkanti-glitch/kanna-code/actions/workflows/build-releases.yml/badge.svg)](https://github.com/kannanekkanti-glitch/kanna-code/actions/workflows/build-releases.yml)
[![Live Web App](https://img.shields.io/badge/Live%20Web%20App-kanna--code.vercel.app-4f46e5)](https://kanna-code.vercel.app)

## Downloads

Pre-built binaries are automatically compiled for every platform by GitHub Actions and published to [GitHub Releases](https://github.com/kannanekkanti-glitch/kanna-code/releases/latest) (pointed at the live backend `https://kanna-code.vercel.app`).

| Platform | Download | Notes |
| --- | --- | --- |
| **Web (Instant)** | [Open Live App](https://kanna-code.vercel.app) | Runs immediately in any browser (API Docs: [`/docs`](https://kanna-code.vercel.app/docs)) |
| **Android** | [Download `KANNA-CODE-android.apk`](https://github.com/kannanekkanti-glitch/kanna-code/releases/latest/download/KANNA-CODE-android.apk) | Android APK (arm64/arm/x86_64 release build) |
| **Windows (x64)** | [Download `KANNA-CODE-windows.zip`](https://github.com/kannanekkanti-glitch/kanna-code/releases/latest/download/KANNA-CODE-windows.zip) | Extract ZIP and run `kanna.exe` |
| **macOS** | [Download `KANNA-CODE-macos.zip`](https://github.com/kannanekkanti-glitch/kanna-code/releases/latest/download/KANNA-CODE-macos.zip) | Extract ZIP and open the `.app` bundle |
| **Linux (x64)** | [Download `KANNA-CODE-linux.tar.gz`](https://github.com/kannanekkanti-glitch/kanna-code/releases/latest/download/KANNA-CODE-linux.tar.gz) | Extract with `tar -xzf` and run `./kanna` |

- **All Releases & Checksums**: https://github.com/kannanekkanti-glitch/kanna-code/releases
- **Build Status / Logs**: https://github.com/kannanekkanti-glitch/kanna-code/actions/workflows/build-releases.yml

Users issue natural language commands such as:
- *"Prepare my daily plan using Gmail, Calendar and GitHub."*
- *"Summarize today's important emails."*
- *"Show today's meetings."*
- *"Find my free time tomorrow."*
- *"Check my GitHub pull requests."*
- *"Create a draft reply to this email."*
- *"Send an email to Rahul about tomorrow's meeting."* (requires explicit approval)
- *"Create a GitHub issue after approval."* (requires explicit approval)

---

## 1. Architecture Overview

```text
Flutter Cross-Platform App (Android, iOS, Windows, Linux, macOS)
   │  HTTPS / JWT (flutter_secure_storage)
   ▼
FastAPI Backend (backend/app/)
   ├── Auth & Session Service (PBKDF2-HMAC-SHA256, rotating JWT refresh tokens, user isolation)
   ├── OAuth 2.0 + PKCE Service (Google Gmail/Calendar, GitHub App/OAuth, Fernet encryption at rest)
   ├── AI Planning Engine (OpenAI-compatible / Gemini / Ollama local / deterministic fallback)
   ├── Automation Orchestrator (multi-step execution, retries, idempotency keys, partial results, cancel)
   ├── Permission & Approval Engine (READ/WRITE/DESTRUCTIVE, SHA-256 action+params binding, AuditLog)
   ├── MCP Client Manager (Official `mcp` Python SDK: Streamable HTTP + local stdio with consent, SSRF guard)
   ├── Prompt-Injection Defense (untrusted data fencing & pattern detection on external tool outputs)
   └── PostgreSQL (production via docker-compose) / SQLite (local development)
```

### Folder Structure

```text
KANNA/
├── backend/
│   ├── alembic/                      # Database migrations (0001_initial_schema.py)
│   ├── app/
│   │   ├── api/                      # REST endpoints (auth, oauth, services, mcp, assistant, permissions, settings)
│   │   ├── core/                     # Config, security (Fernet, PKCE, SSRF, prompt injection), logging redactor, DB
│   │   ├── mcp_servers/              # Built-in local MCP server (kanna_builtin_mcp.py)
│   │   ├── models/                   # SQLAlchemy ORM models
│   │   ├── schemas/                  # Pydantic v2 request/response schemas
│   │   └── services/                 # Auth, OAuth, MCP client, permissions, AI engine, automation, integrations
│   ├── tests/                        # Pytest suite covering all 10 required security & workflow scenarios
│   ├── .env.example
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/
│   ├── lib/
│   │   ├── app/                      # App root, Material 3 Dark/Light theme, responsive navigation shell
│   │   ├── core/                     # Config, API client, models, secure storage, OAuth launcher
│   │   ├── screens/                  # All 8 screens (Welcome/Login, Dashboard, Chat, Services, MCP, Approvals, History, Settings)
│   │   ├── state/                    # KannaController state management
│   │   └── widgets/                  # KannaLogo, StatusBadge, ApprovalCard, ExecutionPlanCard, EmptyStateCard
│   ├── test/
│   ├── analysis_options.yaml
│   └── pubspec.yaml
├── scripts/
│   └── start_backend.ps1
├── docker-compose.yml
└── README.md
```

---

## 2. Quick Start (Backend)

### Option A — Local Python (SQLite default)

```powershell
# From workspace root on Windows PowerShell
.\scripts\start_backend.ps1
```

Or manually:

```bash
cd backend
python -m venv ../.venv
# Activate venv, then:
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### Option B — Docker Compose (PostgreSQL + FastAPI)

```bash
docker compose up --build
```

---

## 3. Clearly Labelled Demo Mode

To test KANNA without real Google, GitHub, or LLM API keys:
1. Keep `ENABLE_DEMO_MODE=true` in `backend/.env` (default in `.env.example`).
2. Register an account in the Flutter app (or via `POST /api/auth/register`).
3. Open **Connected Services** and click **Connect Demo Mode** on Google and/or GitHub.
4. All simulated accounts and results are explicitly tagged **`DEMO`** / **`DEMO DATA`**. Demo mode never pretends to complete real OAuth authentication.

To disable demo mode in production, set `ENABLE_DEMO_MODE=false`.

---

## 4. Real OAuth & Developer Console Setup

### Google Cloud Console (Gmail & Google Calendar)
1. Go to **Google Cloud Console** → **APIs & Services** → **Library**.
2. Enable **Gmail API** and **Google Calendar API**.
3. Configure **OAuth consent screen** (External or Internal) and add test users.
4. Create **Credentials** → **OAuth client ID** → **Web application** (or platform-specific clients for mobile).
5. Add Authorized redirect URI:
   - `http://127.0.0.1:8000/api/oauth/callback/google`
   - `http://localhost:8000/api/oauth/callback/google`
   - (Optional deep link for mobile/desktop: `kanna://oauth/callback`)
6. Put `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `backend/.env`.

**Incremental least-privilege scopes requested by KANNA:**
- Read-only initial connect: `openid`, `email`, `profile`, `gmail.readonly`, `calendar.readonly`
- Optional write upgrade: `gmail.compose`, `gmail.send`, `calendar.events`

### GitHub App Setup (Fine-Grained Permissions Recommended)
1. Go to **GitHub** → **Settings** → **Developer settings** → **GitHub Apps** → **New GitHub App**.
2. Set **Callback URL**: `http://127.0.0.1:8000/api/oauth/callback/github`.
3. Under **Repository permissions**, grant only:
   - **Contents**: Read-only
   - **Issues**: Read and write
   - **Pull requests**: Read-only
   - **Metadata**: Read-only
4. Generate a Client Secret and copy `Client ID` and `Client Secret` into `backend/.env` as `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET`.

### Security Keys (Production)
Generate strong keys for `backend/.env`:
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```
Never expose `APP_SECRET_KEY`, `ENCRYPTION_KEY`, client secrets, provider tokens, or `LLM_API_KEY` to the Flutter client.

---

## 5. MCP Server Manager & Built-in MCP Server

KANNA uses the official **`mcp` Python SDK** (tested against `mcp 2.4.1`) supporting:
- **Streamable HTTP** remote MCP servers (HTTPS enforced; SSRF protection blocks cloud metadata, link-local, and private IPs by default).
- **Local `stdio`** MCP servers (blocked from direct shell executables like `sh`/`bash`/`powershell.exe`, and requires **both** explicit server trust **and** explicit `stdio_execution_consent`).

### Try KANNA's Built-in MCP Server
In the **MCP Server Manager** screen, register:
- **Transport**: `Local stdio`
- **Command**: `python` (or full path to `.venv/Scripts/python.exe`)
- **Arguments**: `-m app.mcp_servers.kanna_builtin_mcp`
- Check **I trust this MCP server** and **Allow local command execution**, then click **Connect**.

You can also run it over Streamable HTTP for testing:
```bash
cd backend
python -m app.mcp_servers.kanna_builtin_mcp --http
```

---

## 6. Permission & Approval Security Model

- **Categories**: `READ`, `WRITE`, `DESTRUCTIVE`
- **Backend enforcement**: Every tool call passes through `evaluate_permission()` on the backend; AI-generated tool calls can never bypass permissions.
- **Exact action & parameter binding**: Every approval stores a canonical SHA-256 hash (`action_hash`) over `action_name + service + tool_name + parameters`.
  - **Approve**: Fails with HTTP `409 Conflict` if `expected_action_hash` does not match.
  - **Edit**: Updates parameters, recomputes a new `action_hash`, resets status to `PENDING`, and forces fresh approval.
  - **Deny**: Blocks execution permanently and writes an audit log entry.
- **Idempotency**: Write steps store `idempotency_key` and `external_action_id` so retries never send duplicate emails or create duplicate issues.
- **Prompt-Injection Defense**: External content from Gmail, Calendar, GitHub, and MCP tools is scanned and wrapped in `<untrusted_data>` fences.
- **Secret-Safe Logging**: `SecretRedactingFilter` automatically redacts Bearer tokens, Google/GitHub tokens, API keys, and passwords from logs.

---

## 7. Running Automated Tests

```bash
cd backend
../.venv/Scripts/python.exe -m pytest -v
```

Covered scenarios:
- Auth registration, login, rotating refresh tokens, and user account isolation
- Successful OAuth PKCE flow & encrypted token storage & state replay prevention
- User denies OAuth permission (`access_denied`, audit logged)
- Expired/revoked token refresh handling
- SSRF blocking (metadata IPs, loopback, private ranges, unsupported schemes)
- Untrusted MCP server blocking, stdio consent enforcement, shell executable blocking
- Disconnected MCP server blocks tool execution & JSON Schema input validation
- Read-only command execution without approval
- Approved write action with SHA-256 hash binding & audit logging
- Denied write action blocked
- Modified action after approval invalidates old hash & forces re-approval (`409`)
- Multi-service daily plan (Gmail + Calendar + GitHub)
- Tool failure, partial results, auto-retry on reads, safe retry preventing duplicate writes
- Prompt injection detection & boundary tag neutralization
- Secret log redaction

---

## 8. Flutter Frontend Setup & Platform Builds

> **Note**: Flutter/Dart SDK is not installed in the current sandbox environment, so `flutter pub get` / `flutter test` / platform binary builds must be run on a machine with Flutter SDK installed.

### Initialize Platform Folders (once per clone)
Because `frontend/` contains the clean cross-platform Dart source (`lib/`, `test/`, `pubspec.yaml`), generate platform runners for your desired targets:

```bash
cd frontend
flutter create --platforms=android,ios,windows,linux,macos .
flutter pub get
flutter test
```

*(Updated for Flutter 3.27+ with `CardThemeData`.)*

### Run & Build per Platform

- **Android** (emulator reaches host backend via `10.0.2.2`):
  ```bash
  flutter run -d android --dart-define=KANNA_API_URL=http://10.0.2.2:8000
  flutter build apk --release --dart-define=KANNA_API_URL=https://api.yourdomain.com
  ```
- **iOS** (requires macOS + Xcode):
  ```bash
  flutter run -d ios --dart-define=KANNA_API_URL=http://127.0.0.1:8000
  flutter build ipa --release --dart-define=KANNA_API_URL=https://api.yourdomain.com
  ```
- **Windows** (requires Visual Studio Desktop C++ workload):
  ```bash
  flutter run -d windows
  flutter build windows --release --dart-define=KANNA_API_URL=https://api.yourdomain.com
  ```
- **Linux** (requires `clang`, `cmake`, `ninja-build`, `pkg-config`, `libgtk-3-dev`, `libsecret-1-dev`):
  ```bash
  flutter run -d linux
  flutter build linux --release --dart-define=KANNA_API_URL=https://api.yourdomain.com
  ```
- **macOS** (requires macOS + Xcode):
  ```bash
  flutter run -d macos
  flutter build macos --release --dart-define=KANNA_API_URL=https://api.yourdomain.com
  ```

---

## 9. Roadmap (Phase 4 Architecture Hooks Included)

- **Voice Commands**: Add `speech_to_text` / platform speech plugin feeding into `KannaController.executeCommand()`.
- **Scheduled Automations**: Database table `scheduled_workflows` and CRUD API (`/api/settings/schedules`) are already implemented and exposed in Settings. Connect a worker (APScheduler / Celery / Temporal) to trigger due workflows.
- **Notifications**: Attach push/local notification triggers on `approval.requested` and `run.completed` events.
- **Local AI Models**: Set `LLM_PROVIDER=ollama` and `LLM_BASE_URL=http://localhost:11434/v1` in `backend/.env`.
