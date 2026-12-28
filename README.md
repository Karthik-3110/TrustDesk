# TrustDesk

TrustDesk is a multi-tenant document workspace. Approved organizations manage members, publish screened documents and privately review outside submissions. Visitors can browse the library and ask for relevant passages with citations.

## Architecture

- `frontend/src` contains the React 19 and JavaScript app, Vite, Tailwind CSS 4, React Router, Axios, Firebase Web SDK and Lucide. `routes` lazy-loads pages. `components` holds shared layout and controls, `features/documents` holds the queue, forms, details and file viewer, and `contexts` manages identity and workspace selection.
- `backend/app` contains FastAPI routes in `api`, access checks and configuration in `core`, SQLAlchemy models and sessions in `db`, and business logic in `services`. `backend/migrations` contains Alembic revisions. `backend/scripts` contains setup utilities.
- PostgreSQL 17 stores identities, tenants, requests, invitations, memberships, audit events, settings, documents, versions and safe member-document chunks. Sequences generate U, T, O and D identifiers. Sequence gaps are normal. Public Q&A ranks keyword matches and returns cited extracts. The vector extension is enabled for compatibility. No external LLM or embedding service is required.
- PyMuPDF, python-docx and RapidOCR extract text. Sentinel uses the existing joblib V1 classifier or local PyTorch and Transformers DistilBERT weights. `ml/` holds the models, training code and datasets. Private files stay outside frontend assets.
- `backend/tests` covers identity, tenant access, onboarding, screening and publication. `frontend/tests` contains local browser workflows. See [baseline inventory](docs/FEATURE_INVENTORY.md) and [verification report](TRUSTDESK_OPTIMIZATION_REPORT.md).

## Development setup

Use Python 3.11, Node 24, npm and Docker with Compose. Commands below use PowerShell from the repository root. Existing environment files take priority over example files. Process variables override `backend/.env`, then root `.env` supplies missing values.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
if (!(Test-Path frontend/.env)) { Copy-Item frontend/.env.example frontend/.env }
```

Set `POSTGRES_PASSWORD` to a strong local secret in the root `.env`. Match an existing volume's credentials if applicable. Configure `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_HOST` and `POSTGRES_PORT`. Compose binds PostgreSQL to loopback port 15432. The application constructs its psycopg connection from those variables.

Enable Email/Password and Google sign-in in a Firebase project. Add the local and deployed frontend domains to Authorized domains. Configure verification and reset email templates. In `frontend/.env`, copy only the Firebase web app settings into the matching `VITE_FIREBASE_*` variables and set `VITE_API_BASE_URL`. Put a Firebase Admin service account outside Git and set `FIREBASE_SERVICE_ACCOUNT_PATH` in `backend/.env`, or inject `FIREBASE_SERVICE_ACCOUNT_JSON` from a secret manager. Both SDKs must target the same project. Normal sign-in requires a verified mailbox.

### Sentinel artifacts

Obtain the approved weights from your private artifact store before startup. Git excludes `*.safetensors`. Keep `config.json`, `model.safetensors`, `tokenizer.json` and `tokenizer_config.json` from the same release together in `ml/sentinel_v2_improved_distilbert`. The default is `SENTINEL_ACTIVE_VERSION=v2` with `SENTINEL_V2_MODEL_VERSION=sentinel_distilbert_v2_1` and max length 256. Preserve thresholds 0.50 for review and 0.60 for suspicious. The original V2 directory and `ml/sentinel_english_model.pkl` remain available for explicit rollback. Change the configured model directory and label together. Load only trusted artifacts. Missing weights block readiness and cannot yield a safe result.

### Database and API

```powershell
docker compose up -d --wait
Set-Location backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m pip check
.venv/Scripts/python -m alembic current
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m alembic check
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Back up any existing database and private storage before migration. The database must provide pgvector. A database administrator can run `CREATE EXTENSION IF NOT EXISTS vector` before migration if the migration role lacks extension privileges. Never reset an existing volume to resolve a schema mismatch. Check `GET /health` for liveness and `GET /health/ready` for migration, vector and active model checks. The API schema is at `/docs`.

### Frontend

In a separate terminal from the repository root, run

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev -- --host 127.0.0.1
```

Open http://127.0.0.1:5173. Request an organization under Organization requests or accept an invitation. The workspace switcher lists active memberships. Owners and admins control public settings. Reviewers can also see and process external submissions. Regular members can upload internal files. An internal file needs an explicit publishing action to become public.

## Administrator provisioning

Use a trusted setup shell with Firebase Admin credentials for the intended project, `APP_ENV=development` and no existing `TRUSTDESK_SUPERADMIN_FIREBASE_UID`. This command creates a real Firebase account and must run only for an authorized setup.

```powershell
Set-Location backend
.venv/Scripts/python -m scripts.provision_admin
```

Enter a new dedicated email and a unique password of at least 16 characters at the hidden prompts. It refuses existing emails and refuses to run with a configured UID. Store the resulting UID as the backend-only `TRUSTDESK_SUPERADMIN_FIREBASE_UID`. Never put the password, service-account JSON or private keys in a web build. In production the configured UID is mandatory. The legacy platform-admin table fallback is retained for local installations without that setting.

1. Sign in at `/super-admin/login`, send verification from the sign-in screen and verify the mailbox. Sign in again.
2. For [Firebase authenticator support](https://firebase.google.com/docs/auth/web/totp-mfa), enable Identity Platform and TOTP on the project. Enroll through Profile, keep the setup key private and sign in again with the current code. Enforce `REQUIRE_ADMIN_MFA=true` once configured. Enrollment and ordinary profile access stay available before the admin checks pass.
3. Visit `/super-admin/dashboard`. The API checks verified identity, active user, designated administrator, optional second factor and the production authentication age on protected operations. The default admin session limit is 3600 seconds. On expiry sign out and reauthenticate. To rotate a password use Forgot password and complete Firebase's email flow. For compromise, [revoke Firebase sessions](https://firebase.google.com/docs/auth/admin/manage-sessions) and replace the configured UID when appropriate. Production verification checks revocation.
4. Admins can approve or reject requests, manage membership and suspension, inspect summaries and activity, and pause new applications. The platform role alone does not authorize private document reads.

## Isolated regression testing

Use a new disposable terminal. Keep the same terminal for the API and environment assignments in this section. The pytest guard expects `APP_ENV=test` and a database name ending in `_test`. Never point it at a real environment. The tests use database writes and controlled Firebase identities. The suite also initializes the configured Admin SDK. To avoid needing real credentials use the emulator environment below.

In a separate terminal start the local Firebase Auth emulator with Node 24 and Java 21 or newer.

```powershell
Set-Location frontend/tests
npx.cmd --yes firebase-tools emulators:start --only auth --project demo-trustdesk --config firebase.json
```

In the disposable terminal at repository root, start a fresh PostgreSQL instance and prepare both suites.

```powershell
$env:APP_ENV='test'
$env:POSTGRES_USER='postgres'
$env:POSTGRES_PASSWORD=[guid]::NewGuid().ToString('N')
$env:POSTGRES_DB='trustdesk_test'
$env:POSTGRES_HOST='127.0.0.1'
$env:POSTGRES_PORT='25439'
$env:FIREBASE_AUTH_EMULATOR_HOST='127.0.0.1:19099'
$env:ALLOWED_ORIGINS='http://localhost:5173,http://127.0.0.1:5173,http://127.0.0.1:15173'
$env:TRUSTDESK_STORAGE_ROOT="$env:TEMP/td-qa-storage"
$env:TD_FIXTURES="$env:TEMP/td-qa-fixtures"
$env:TD_TEST_PASSWORD=[guid]::NewGuid().ToString('N')
docker run --rm --name trustdesk-qa-25439 -d -e POSTGRES_PASSWORD -e POSTGRES_DB -p 127.0.0.1:25439:5432 pgvector/pgvector:pg17
Set-Location backend
# Wait until the test container accepts connections.
docker exec trustdesk-qa-25439 pg_isready -U postgres
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m alembic check
.venv/Scripts/python -m pytest -q
$env:TRUSTDESK_SUPERADMIN_FIREBASE_UID='e2e-admin'
.venv/Scripts/python -m scripts.browser_fixtures
$api=Start-Process -FilePath .venv/Scripts/python.exe -ArgumentList '-m uvicorn app.main:app --host 127.0.0.1 --port 18081' -WindowStyle Hidden -PassThru
Set-Location ../frontend
npx.cmd playwright install chromium
# Wait for the isolated API to report ready before starting the browser suite.
Invoke-RestMethod http://127.0.0.1:18081/health/ready
npm.cmd run test:e2e
```

Stop the isolated API and emulator after tests, then stop only the disposable database with `docker stop trustdesk-qa-25439`. Close the test shell to clear its environment. Browser screenshots and generated PDFs are in `TD_FIXTURES`. The browser suite uses the Firebase demo project, loopback-only API and emulator. It runs on Chromium and uses real uploads. Do not use existing user documents for fixtures.

## Production build and deployment

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd audit
npm.cmd run build
```

Build from a clean workspace with the public HTTPS API URL and Firebase web configuration set at build time. Serve only the newly generated `dist/` with HTTPS, an SPA rewrite to `index.html` for direct routes, and appropriate security headers. Keep source, environment files, private storage and model artifacts outside the static root.

- Review [Render's blueprint settings](https://render.com/docs/blueprint-spec) before applying `render.yaml`. The template proposes a paid standard service and 10 GB disk, disables automatic deploys and requires private inputs. Review cost and capacity first. No deployment is needed for local development.
- Use a persistent private volume for `TRUSTDESK_STORAGE_ROOT`. The template expects documents under `/var/data/documents` and the complete V2.1 artifact under `/var/data/sentinel_v2_improved_distilbert`. Stage these privately before the first readiness check. Migrate existing stored bytes with their relative tenant keys. Back up database and file versions together and rehearse restoration.
- Configure production `APP_ENV`, exact HTTPS `ALLOWED_ORIGINS`, trusted TLS proxy addresses in `FORWARDED_ALLOW_IPS`, PostgreSQL credentials and TLS certificate verification, Firebase credentials and administrator UID. Block direct traffic to the origin. Enforce per-IP and per-account throttling at the provider and proxy. Bound request sizes, read timeouts and worker resources. Set the proxy upload cap slightly above `MAX_UPLOAD_BYTES` for multipart overhead. The browser uses a five-minute transfer timeout. Native parsing and inference need host-level resource isolation for hostile workloads.
- Start with one API worker per model and volume. The worker admits two file requests by default and serializes calls to each shared native runtime. Queue limits and status are available at `/api/uploads/limits` and `/api/uploads/{request_id}`. Progress is process-local. A retry should reuse its UUID. Closing a tab cannot recall bytes already processed by the server.
- Install backend dependencies, run `alembic upgrade head` once and start Uvicorn. Verify readiness, remote sign-in, MFA, reset, suspension, tenant isolation, published/unpublished access and storage durability on staging before release. The readiness endpoint does not test real Firebase sign-in or disk persistence across redeploys.
- Sentinel screens extracted text for prompt injection. Apply independent antivirus and document sanitization controls as required before accepting untrusted files. Download-disabled visitors receive text extracts instead of the original. A member can re-upload missing historical files from Documents → View → Versions.
