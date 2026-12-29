# TrustDesk

TrustDesk is a multi-tenant document workspace. Approved organizations manage members, publish screened documents and privately review outside submissions. Visitors can browse the library and ask for relevant passages with citations.

## Phase 1 trust engine

Each Firebase identity gets a personal dashboard at `/personal`. Use Applications to save a draft, verify the applicant mailbox by four-digit OTP and submit for manual Superadmin approval. Organization permissions come from active memberships. The independent reviewer signs in at `/superadmin`. See the [Phase 1 implementation report](docs/PHASE1.md) for API changes, access rules, rollout checks and limitations.

Before serving traffic, back up PostgreSQL and storage, install the updated requirements and run Alembic as shown below. Revision `f120260001ab` is forward-only. Existing workspaces keep their members and documents but start as legacy. Public discovery and public file access resume only after an owner selects verification on the workspace dashboard and completes review. Legacy pending applicants must complete the new form. Direct platform provisioning also creates a private workspace.

Set `TRUST_SMTP_HOST`, `TRUST_SMTP_PORT` (default 587), `TRUST_SMTP_USER`, `TRUST_SMTP_PASSWORD` and `TRUST_SMTP_FROM` in the backend environment. Use authenticated STARTTLS. Missing email credentials block delivery with HTTP 503. Keep verification files in persistent private storage. Never serve the storage directory as static files.

## Phase 2 document exchange

Apply Alembic revision `70b39fc41eef` before starting the updated API. It adds six tables and two nullable notification columns. Request and submission codes use PostgreSQL sequences. Each submission inherits its tenant through its request. Published requirements and policies are immutable. Duplicate a request to change them. The original direct upload and inbox remain available.

- Owners, admins and document managers build requests at `/organization/requests`. Publication requires a future deadline and a named mandatory document. Only verified, active, publicly discoverable portals can offer public requests. Start and expiry are computed on access. Times are stored in UTC and displayed locally.
- Share `/apply/{id}` for public requests. Private invitations use an expiring grant for one verified email. Email links carry a random token in the URL fragment. Resending rotates its digest. Matching signed-in recipients can also open the grant through `/invited`. Revocation or expiry blocks access, including corrections. Renew access when extending a correction deadline.
- Applicants discover requests at `/available` or on public profiles. Each account has one application per request at `/my-submissions`. Capacity counts initial submissions, including subsequent withdrawals. Corrections consume no extra slot. Save contact details before leaving. Uploads persist independently.
- Owners and admins inspect flagged text at `/organization/incoming/security`. Suspicious or unreadable files require replacement. Sentinel and extraction settings are shared with Phase 1. External files have private storage keys and never create library documents or search chunks. Preserve storage alongside the database, including prior versions.
- Owners, admins and reviewers use `/organization/incoming`. Owners and admins assign reviewers. Start review, accept files or mark individual replacements with feedback, then decide. An explicit correction deadline may extend beyond expiry. Closing, pausing or archiving blocks further uploads. Stale decisions require refreshing the page.
- API routes under `/api/exchange` cover `available`, `invited`, `apply`, `mine`, `stats`, `notifications` and organization-scoped `requests`, `invitations`, `incoming`, `security` and `stats`. See the Document exchange group at `/docs` for payloads.
- Set the first `ALLOWED_ORIGINS` entry to the frontend URL used in email links. Configure the existing SMTP credentials. In-app notices commit with the action. From `backend`, run `.venv/Scripts/python -m scripts.retry_exchange` periodically to retry up to 100 pending notices per run, with five attempts per notice. Use Resend on the request for failed invitations. SMTP delivery is separate from the database transaction.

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

### Sentinel 2.0 setup

Use Python 3.11. The backend requirements select one libmagic binding per OS, install Presidio Analyzer and the English spaCy model, and pin scikit-learn 1.6.1, joblib 1.6.0 and NumPy 2.4.6 for Experiment A. Use a clean environment if another magic binding was previously installed. Linux hosts need the system library. From the repository root on Debian or Ubuntu run

```sh
sudo apt-get install libmagic1 libgl1 libglib2.0-0
python3.11 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
cd backend
.venv/bin/python -m pip check
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Windows uses the bundled DLL through the requirements command below. Keep the application checkout and its virtual environment together. Deploy `ml/document_classifier/{A_tfidf.joblib,labels.json,run.json}` with the backend. Classifier paths are relative to the trusted project ML folder. Never put uploads there. The comparison reports are under `ml/evaluation/document_classifier`. The model operates independently of Sentinel V2 and returns advisory top-three probabilities. The 0.80 threshold is provisional given the small real-world evaluation. Choose an expected type in the request builder or leave it unset for custom documents. This does not change published requests.

Start the database and the [official ClamAV container](https://docs.clamav.net/manual/Installing/Docker.html) at the repository root before testing uploads. Allow time and memory for the initial signature update.

```powershell
docker compose config --quiet
docker compose up -d db clamav
docker compose ps
docker compose logs --tail 20 clamav
docker compose exec clamav clamdscan --version
```

The daemon accepts streams on loopback port 3310. FreshClam maintains a separate persistent signature volume. Use `CLAMAV_HOST=clamav` for an API on the same private Compose network. Use a private daemon address on hosted deployments and install libmagic in the runtime image. Never expose clamd on a public interface. The application defaults to 15 MiB and refuses to clear streams above the configured container ceiling of 32 MiB. Exceeded scanner limits, incomplete responses, disabled mandatory checks and unavailable services restrict access. Signatures older than 72 hours block release. Check loaded signatures and service availability under Superadmin ? Document screening. If FreshClam has downloaded updates and clamd still reports old signatures, run `docker compose exec clamav clamdscan --reload` and recheck.

See `backend/.env.example` for all settings. Override only the required values in an existing environment. Classifier settings use `DOCUMENT_CLASSIFIER_ENABLED`, `DOCUMENT_CLASSIFIER_MODEL_PATH`, `DOCUMENT_CLASSIFIER_LABELS_PATH` and `DOCUMENT_CLASSIFIER_CONFIDENCE_THRESHOLD`. Scanner settings use `CLAMAV_ENABLED`, `CLAMAV_HOST`, `CLAMAV_PORT` and `CLAMAV_TIMEOUT_SECONDS`. Privacy settings are `PII_DETECTION_ENABLED` and `PII_LANGUAGE=en`. Only aggregate privacy findings are cached in worker memory, limited to 256 entries, scoped by tenant/application, actor, fingerprint and engine versions. Configure `DOCUMENT_SCAN_CACHE_ENABLED` and `DOCUMENT_SCAN_CACHE_TTL_HOURS` (default 24). ClamAV and Sentinel run for each new version. A duplicate never transfers an approval.

The synchronous upload request uses bounded worker threads. Progress is local to the worker. If a request is interrupted before commit, retry the upload with the same request ID where supported. Stored pending or failed versions can be retried after recovery. Quarantine is enforced by private storage and access checks. Public contact or name findings require publisher review. Replace financial or government identifier findings with a redacted copy. Private submissions retain their original bytes. Findings are estimates and cannot establish authenticity. Existing versions keep their prior state and show unscanned until explicitly rescanned. Back up private storage and PostgreSQL before applying additive migration `b743d17a62ff`.

Use the organization overview for filtered reports and incidents. The protected API exposes

- `GET /api/organizations/{organization_id}/security/overview` with page, q, source, match, status and incidents filters.
- `GET /api/organizations/{organization_id}/documents/{document_id}/security-report` and `POST .../rescan` with optional version UUID. Privacy confirmation requires the UUID and `confirm_privacy=true`.
- Existing `GET /api/exchange/mine/{sid}` and `GET /api/exchange/organizations/{organization_id}/incoming/{sid}` return applicant validation and reviewer reports respectively. Append `/files/{fid}/rescan` and POST to retry an eligible version.
- `POST /api/applications/{id}/evidence/{eid}/rescan` for eligible private verification files.
- `GET /api/superadmin/security/health` with the independent administrator session. Only aggregate metrics and engine health are returned.

#### Advisory document matching

The builder suggests a type from whole words in the requirement name. An explicit selection survives renaming. Select `ANY_TYPE` to opt out of matching. A legacy empty field means the type was never recorded. Ambiguous names require a selection before publication. For published requests, the owner can open **Adjust document matching** in the request preview. This changes only advisory matching. Finalized applications keep their previous requirements and decisions.

Policy `hybrid-v1` uses all readable pages, preserving line boundaries for section analysis. The TF-IDF pipeline receives whitespace-normalized text. Reports retain all eight original probabilities and display the three highest. The following settings are provisional.

| Setting | Default | Meaning |
|---|---:|---|
| `DOCUMENT_CLASSIFIER_CONFIDENCE_THRESHOLD` | 0.80 | Minimum for identification by model alone |
| `DOCUMENT_CLASSIFIER_MIN_MARGIN` | 0.12 | Required lead over the runner-up for either identification path |
| `DOCUMENT_CLASSIFIER_MIN_GROUPS` | 3 | Minimum independent groups for structural support, with category-specific anchors |

Strong structure can support the model's first choice below 0.80. A close result, conflicting structural evidence or insufficient text leads to uncertainty. OTHER requires strong model support without competing recognized structure. The expected type is compared only after identification. A type match cannot clear a security restriction or approve an application. These are advisory rules and require independent accuracy evaluation.

After migrating, run from `backend` with the backend environment active.

```sh
python -m scripts.refresh_matching
python -m scripts.refresh_matching --apply
```

The first command previews counts. The second audits unambiguous missing types and refreshes eligible current submissions. The operation skips finalized applications, old file versions and restricted files. Existing security reports and business decisions remain in place. Only classification history and derived advisory fields change. A new policy or changed thresholds invalidate previous identification. Current-policy results can be rematched without reading the original. For stale results the application verifies the stored fingerprint and extracts text privately again because full submission text is not retained.

The owner endpoint is `PUT /api/exchange/organizations/{organization_id}/requests/{rid}/requirements/{index}/type` with zero-based index, previous and expected_type. The applicant and reviewer file routes support `POST .../files/{fid}/reclassify`. Use **Refresh document type** on eligible older files. Use a full security rescan for legacy files lacking mandatory checks.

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

Open http://127.0.0.1:5173. Apply under Applications or accept an invitation. The workspace switcher lists active memberships. Owners and admins control public settings. Reviewers can also see and process external submissions. Regular members can upload internal files. An internal file needs an explicit publishing action to become public.

## Independent Super Admin setup & emergency recovery

TrustDesk uses a completely independent, singleton Super Admin stored in `platform_admins` (`id = 1`) with an Argon2id password hash and server-side revocable sessions with a memory-only X-SuperAdmin-Token header (`platform_admin_sessions`). It is NOT linked to the regular `users` table or Firebase Authentication.

### First-time setup

1. Add a strong, unique one-time setup key to `backend/.env`:
   ```env
   SUPERADMIN_SETUP_KEY=<your-one-time-setup-key>
   ADMIN_SESSION_SECONDS=1800
   ADMIN_IDLE_SECONDS=300
   ```
   Never commit a real setup key to Git.
2. Start the backend and frontend, then manually visit `/superadmin`.
3. Enter the one-time setup key and choose a strong passphrase (minimum 16 characters).
4. Click **Initialize Super Admin**. Once initialized, setup is permanently disabled and `/superadmin` displays only the password unlock modal.
5. After initialization, you may remove or blank out `SUPERADMIN_SETUP_KEY` from the environment.

### Emergency password reset (server-side CLI only)

There is no change-password, forgot-password, or password reset API/UI for Super Admin. To reset the password with authorized shell access to the backend environment:

```powershell
Set-Location backend
.venv\Scripts\python.exe scripts\reset_superadmin_password.py
```

The script reads the new password securely via `getpass`, validates the password policy (minimum 16 characters), replaces the Argon2id hash on the singleton record, immediately revokes **all** active Super Admin sessions, and records a `superadmin.password_reset` audit event.

## Isolated regression testing

Use a new disposable terminal. Keep the same terminal for the API and environment assignments in this section. Start ClamAV first. The suite streams the harmless EICAR fixture from memory and uses real local engines plus explicit failure simulations. The pytest guard expects `APP_ENV=test` and a database name ending in `_test`. Never point it at a real environment. The tests use database writes and controlled Firebase identities. The suite also initializes the configured Admin SDK. To avoid needing real credentials use the emulator environment below.

In a separate terminal start the local Firebase Auth emulator with Node 24 and Java 21 or newer.

```powershell
Set-Location frontend/tests
npx.cmd --yes firebase-tools emulators:start --only auth --project demo-trustdesk --config firebase.json
```

In the disposable terminal at repository root, start a fresh PostgreSQL instance and prepare both suites.

```powershell
$env:APP_ENV='test'
$env:TRUST_SMTP_HOST=' ' # disable live delivery in browser tests
$env:SENTINEL_ACTIVE_VERSION='v2'
$env:TD_TEST_ADMIN_PASSWORD=[guid]::NewGuid().ToString('N')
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
.venv/Scripts/python -m scripts.browser_fixtures
$env:TD_START_TEST_API='1'
$env:PATH="$PWD\.venv\Scripts;$env:PATH"
Set-Location ../frontend
npx.cmd playwright install chromium
npx.cmd playwright test tests/trust.spec.js tests/exchange.spec.js
```

The focused browser test uses the independent test administrator and approved applications from pytest. The older `workflows.spec.js` expects Firebase administrator login and needs updating. Stop the emulator after tests and stop the disposable database with `docker stop trustdesk-qa-25439`. Close the disposable terminal to clear environment settings.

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
- Configure production `APP_ENV`, exact HTTPS `ALLOWED_ORIGINS`, trusted TLS proxy addresses in `FORWARDED_ALLOW_IPS`, PostgreSQL credentials and TLS certificate verification, Firebase credentials and the one-time superadmin setup key. Block direct traffic to the origin. Enforce per-IP and per-account throttling at the provider and proxy. Bound request sizes, read timeouts and worker resources. Set the proxy upload cap slightly above `MAX_UPLOAD_BYTES` for multipart overhead. The browser uses a five-minute transfer timeout. Native parsing and inference need host-level resource isolation for hostile workloads.
- Start with one API worker per model and volume. The worker admits two file requests by default and serializes calls to each shared native runtime. Queue limits and status are available at `/api/uploads/limits` and `/api/uploads/{request_id}`. Progress is process-local. A retry should reuse its UUID. Closing a tab cannot recall bytes already processed by the server.
- Install backend dependencies, run `alembic upgrade head` once and start Uvicorn. Verify readiness, remote sign-in, MFA, reset, suspension, tenant isolation, published/unpublished access and storage durability on staging before release. The readiness endpoint does not test real Firebase sign-in or disk persistence across redeploys.
- Sentinel screens extracted text for prompt injection. ClamAV independently checks the original bytes. The application does not sanitize or rewrite the original. Download-disabled visitors receive text extracts instead of the original. A member can re-upload missing historical files from Documents → View → Versions.
