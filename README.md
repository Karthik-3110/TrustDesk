# TrustDesk

TrustDesk is a multi-tenant document workspace. Approved organizations manage members, publish screened documents and privately review outside submissions. Visitors can browse the library and ask for relevant passages with citations.

Organizations need to separate public resources from confidential applications while tracking who reviewed each version. TrustDesk keeps publication, file screening and submission decisions separate.

## Workspaces

After signing in, use the selector at the top of the sidebar to switch between **Personal Workspace** and your active organizations. Open the menu on small screens or use the panel button to collapse the desktop sidebar. Organization links include `?org=<organization_id>` so refresh and browser history restore the same workspace. The API checks membership and permissions independently for every protected operation.

| Workspace | Navigation | Common tasks |
| --- | --- | --- |
| Personal | Overview, Explore, Requests, My Submissions | Accept a team invitation, apply for a workspace, find a verified organization, submit an application or replace a document. |
| Organization | Dashboard, Documents, Requests, Submissions, Team, Settings | Publish documents, collect applications, review submissions and manage people and visibility. Available sections depend on role. |

- **Overview** shows deadlines, feedback, organization applications and team invitations. Use **Requests** to switch between **Available** and **Invited**. A private request invitation grants access to that request only.
- **Documents** provides search, categories, visibility and security filters. Open a document for preview, security and version history. Authorized admins can open **Manage Knowledge Base** here. Visitors can use **Ask AI** on public organization profiles.
- **Team** contains Members and Pending invitations. Invite a registered user, renew an expired invitation or cancel a pending one. Members without management rights can open the read-only directory from Dashboard.
- **Settings** contains the organization name, profile and visibility controls. Only owners can rename an organization. Public discovery also requires verification. Private settings disable anonymous reading.
- The header bell opens recent notifications and read controls. The avatar opens Profile and Sign out.
- Existing bookmarks for `/available`, `/invited`, `/requests`, `/invitations`, `/organization/members`, `/organization/knowledge`, `/organization/submissions` and `/outsider` redirect to their corresponding sections. Existing public document and application links still work.

## Organization verification and discovery

Each Firebase identity gets a personal dashboard at `/personal`. Select **Apply for an organization** on Overview to save a draft, verify the applicant mailbox by four-digit OTP and submit for manual Superadmin approval. Organization permissions come from active memberships. The independent reviewer signs in at `/superadmin`.

Before serving traffic, back up PostgreSQL and storage, install the updated requirements and run Alembic as shown below. Revision `f120260001ab` is forward-only. Revision `28a58ced39ff` carries existing approvals forward for eligible active workspaces. Other legacy organizations must complete verification before public discovery and access. Legacy pending applicants must complete the new form. Direct platform provisioning also creates a private workspace.

Set a dedicated random `TRUST_OTP_SECRET` and keep it stable across workers. Set `TRUST_SMTP_HOST`, `TRUST_SMTP_PORT` (default 587), `TRUST_SMTP_USER`, `TRUST_SMTP_PASSWORD` and `TRUST_SMTP_FROM` in the backend environment. Use authenticated STARTTLS. Missing email credentials block delivery with HTTP 503. Keep verification files in persistent private storage. Never serve the storage directory as static files.

## Document exchange

Request and submission codes use PostgreSQL sequences. Each submission inherits its tenant through its request. Published requirements and policies are immutable. Duplicate a request to change them. For unsolicited files without a request, use **Submit files privately** on an organization profile. Applicants track these files under **My Submissions → Direct uploads**. Reviewers use **Submissions → Direct file inbox**. These files keep their own review status and history.

- Owners, admins and document managers build requests at `/organization/requests`. Publication requires a future deadline and a named mandatory document. Only verified, active, publicly discoverable portals can offer public requests. Start and expiry are computed on access. Times are stored in UTC and displayed locally.
- Share `/apply/{id}` for public requests. Private invitations use an expiring grant for one verified email. Email links carry a random token in the URL fragment. Resending rotates its digest. Matching signed-in recipients can also open the grant through `/personal/requests/invited`. Revocation or expiry blocks access, including corrections. Renew access when extending a correction deadline.
- Applicants discover requests at `/personal/requests/available` or on public profiles. Each account has one application per request at `/my-submissions`. Capacity counts initial submissions, including subsequent withdrawals. Corrections consume no extra slot. Save contact details before leaving. Uploads persist independently.
- Owners and admins inspect flagged text at `/organization/incoming/security`. Suspicious or unreadable files require replacement. Library uploads and private submissions share the screening pipeline. External files have private storage keys. Application files stay in the private submission workflow. Phase 4 does not index them. Preserve storage alongside the database, including prior versions.
- Owners, admins and reviewers use `/organization/incoming`. Owners and admins assign reviewers. Start review, accept files or mark individual replacements with feedback, then decide. An explicit correction deadline may extend beyond expiry. Closing, pausing or archiving blocks further uploads. Stale decisions require refreshing the page.
- API routes under `/api/exchange` cover `available`, `invited`, `apply`, `mine`, `stats`, `notifications` and organization-scoped `requests`, `invitations`, `incoming`, `security` and `stats`. See the Document exchange group at `/docs` for payloads.
- Set the first `ALLOWED_ORIGINS` entry to the frontend URL used in email links. Configure the existing SMTP credentials. In-app notices commit with the action. From `backend`, run `.venv/Scripts/python -m scripts.retry_exchange` periodically to retry up to 100 pending notices per run, with five attempts per notice. Use Resend on the request for failed invitations. SMTP delivery is separate from the database transaction.

## Document security

Each upload goes through file type validation, ClamAV, structural checks and text extraction. A bounded worker screens the content with Sentinel and identifies the document category. SHA-256 fingerprints support duplicate checks and verification before rescans. Reviewers can inspect reports, request replacements and review eligible flags. A clean result alone does not publish a document.

## Architecture

- `frontend/src` contains the React 19 and JavaScript app, Vite, Tailwind CSS 4, React Router, Axios, Firebase Web SDK and Lucide. `routes` lazy-loads pages. `components` holds shared layout and controls, `features/documents` holds the queue, forms, details and file viewer, and `contexts` manages identity and workspace selection.
- `backend/app` contains FastAPI routes in `api`, access checks and configuration in `core`, SQLAlchemy models and sessions in `db`, and business logic in `services`. `backend/migrations` contains Alembic revisions. `backend/scripts` contains setup utilities.
- PostgreSQL 17 stores identities, tenants, requests, invitations, memberships, audit events, settings, documents, versions and safe member-document chunks. Sequences generate U, T, O and D identifiers. Sequence gaps are normal. The public organization assistant combines structured records, exact pgvector cosine distance and PostgreSQL full-text search. It works without provider credentials.
- PyMuPDF, python-docx and RapidOCR extract text. Sentinel V3.1 uses local PyTorch and Transformers DistilBERT weights in advisory review mode. `ml/` holds the active models, dataset utilities and evaluation results. Private files stay outside frontend assets.
- `backend/tests` covers identity, tenant access, onboarding, screening and publication. `frontend/tests` contains local browser workflows.

### Repository layout

```text
backend/
  app/             API, access controls, models and services
  migrations/      Alembic environment and revision history
  scripts/         Operator commands and local test setup
  storage/         Local private documents, ignored by Git
  tests/           Pytest integration and regression tests
frontend/
  public/          Static assets
  src/             React application
  tests/           Playwright workflows and emulator configuration
ml/
  datasets/        Research utilities and local data
  document_classifier/
  evaluation/      Classifier comparison reports
  sentinel_distilbert_v3_1/
docker-compose.yml  Local PostgreSQL and ClamAV
render.yaml         API deployment template
```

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

Install the trusted V3.1 export together in `ml/sentinel_distilbert_v3_1/`. It needs `config.json`, `model.safetensors`, `tokenizer.json`, `tokenizer_config.json` and `review_candidate.json`. Copy the weights separately from private storage. Git ignores them. Startup validates the weights digest and loads the export locally. Missing or incompatible files fail readiness.

Sentinel V3.1 uses FP32 DistilBERT with 512 tokens, 800-character chunks and 100-character overlap. Label 0 means benign. Label 1 triggers review at or above 0.9998130202293396. This is an advisory candidate. Keep the release files together and restart workers after installation.

For an upgrade to security policy 3.3, back up the database and document store together. After migration, with ClamAV available, run `python -m scripts.rescan_retired_reviews --apply` from the activated backend environment. Restart API workers. Review each affected version and its report history. A failed rescan can take a public version offline. To inspect current versions first, use `python -m scripts.rescan_documents ORG001 D001 D002` with real IDs and the local API running. Add `--apply` only to rescan those versions.

The optional research scripts in `ml/datasets` use `yanismiraoui/prompt_injections_v2`. Verify its license before redistribution. Keep the diagnostic `fp_eval.csv` separate from training augmentation and the original test split. No dataset is required for inference.

### Security services setup

Use Python 3.11. The backend requirements select one libmagic binding per OS and pin scikit-learn 1.6.1, joblib 1.6.0 and NumPy 2.4.6 for Experiment A. Use a clean environment if another magic binding was previously installed. Linux hosts need the system library. From the repository root on Debian or Ubuntu run

```sh
sudo apt-get install libmagic1 libgl1 libglib2.0-0
python3.11 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
cd backend
.venv/bin/python -m pip check
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Windows uses the bundled DLL through the requirements command below. Keep the application checkout and its virtual environment together.

### Document classifier

Experiment A is a scikit-learn TF-IDF vectorizer and logistic regression pipeline. It identifies resumes, certificates, marksheets, offer letters, cover letters, invoices, policies and other documents. Deploy the trusted `ml/document_classifier/A_tfidf.joblib` pipeline and `labels.json` together. The accompanying `run.json` records training metadata. Classifier paths are relative to the trusted project ML folder. Never put uploads there. The comparison reports are under `ml/evaluation/document_classifier`. The model operates independently of Sentinel V3.1 and returns advisory top-three probabilities.

The hybrid-v3 policy uses category-specific indicators alongside the unmodified model probabilities. Certificate predictions at 0.35 or above need a lead of at least 0.15 and corroborating evidence. Predictions at 0.60 or above can use a distinctive cue. A clear certificate title, award statement and separate supporting evidence can resolve weaker predictions when no strong competing structure exists. Other categories retain the configured fallback confidence threshold. These rules are provisional given limited real-world evaluation.

Choose an expected type in the request builder or select **Any type** for custom documents. This does not change published requests. For older submissions, use Re-identify document on a cleared attachment. Reviewers can refresh approved files as a separate advisory result while the original report and approval stay intact. Use Rescan version for library documents.

### Malware screening

Start the database and the [official ClamAV container](https://docs.clamav.net/manual/Installing/Docker.html) at the repository root before testing uploads. Allow time and memory for the initial signature update.

```powershell
docker compose config --quiet
docker compose up -d db clamav
docker compose ps
docker compose logs --tail 20 clamav
docker compose exec clamav clamdscan --version
```

The daemon accepts streams on loopback port 3310. FreshClam maintains a separate persistent signature volume. Use `CLAMAV_HOST=clamav` for an API on the same private Compose network. Use a private daemon address on hosted deployments and install libmagic in the runtime image. Never expose clamd on a public interface. The application defaults to 15 MiB and refuses to clear streams above the configured container ceiling of 32 MiB. Exceeded scanner limits, incomplete responses, disabled mandatory checks and unavailable services restrict access. Signatures older than 72 hours block release. Check loaded signatures and service availability under Superadmin > Document screening. If FreshClam has downloaded updates and clamd still reports old signatures, run `docker compose exec clamav clamdscan --reload` and recheck.

See `backend/.env.example` for all settings. Override only the required values in an existing environment. Classifier settings use `DOCUMENT_CLASSIFIER_ENABLED`, `DOCUMENT_CLASSIFIER_MODEL_PATH`, `DOCUMENT_CLASSIFIER_LABELS_PATH` and `DOCUMENT_CLASSIFIER_CONFIDENCE_THRESHOLD`. Scanner settings use `CLAMAV_ENABLED`, `CLAMAV_HOST`, `CLAMAV_PORT` and `CLAMAV_TIMEOUT_SECONDS`. ClamAV and Sentinel run for each new version. A duplicate never transfers an approval.

The synchronous upload request uses bounded worker threads. Progress is local to the worker. If a request is interrupted before commit, retry the upload with the same request ID where supported. Stored pending or failed versions can be retried after recovery. Quarantine is enforced by private storage and access checks. Private submissions retain their original bytes. Findings are estimates and cannot establish authenticity. Existing versions keep their prior state and show unscanned until explicitly rescanned. Back up private storage and PostgreSQL before applying additive migration `b743d17a62ff`.

Use the organization overview for filtered reports and incidents. The protected API exposes

- `GET /api/organizations/{organization_id}/security/overview` with page, q, source, match, status and incidents filters.
- `GET /api/organizations/{organization_id}/documents/{document_id}/security-report` and `POST .../rescan` with optional version UUID.
- Existing `GET /api/exchange/mine/{sid}` and `GET /api/exchange/organizations/{organization_id}/incoming/{sid}` return applicant validation and reviewer reports respectively. Append `/files/{fid}/rescan` and POST to retry an eligible version.
- `POST /api/applications/{id}/evidence/{eid}/rescan` for eligible private verification files.
- `GET /api/superadmin/security/health` with the independent administrator session. Only aggregate metrics and engine health are returned.

### Advisory document matching

The builder suggests a type from whole words in the requirement name. An explicit selection survives renaming. Select `ANY_TYPE` to opt out of matching. A legacy empty field means the type was never recorded. Ambiguous names require a selection before publication. For published requests, the owner can open **Adjust document matching** in the request preview. This changes only advisory matching. Finalized applications keep their previous requirements and decisions.

Policy `hybrid-v3` uses all readable pages, preserving line boundaries for section analysis. The TF-IDF pipeline receives whitespace-normalized text. Reports retain all eight original probabilities and display the three highest. The following settings are provisional.

| Setting | Default | Meaning |
|---|---:|---|
| `DOCUMENT_CLASSIFIER_CONFIDENCE_THRESHOLD` | 0.80 | Minimum for identification by model alone |
| `DOCUMENT_CLASSIFIER_MIN_MARGIN` | 0.12 | Default lead over the runner-up, with category and evidence exceptions |
| `DOCUMENT_CLASSIFIER_MIN_GROUPS` | 3 | Minimum independent groups for structural support, with category-specific anchors |

Strong structure can support the model's first choice below 0.80. A close result, conflicting structural evidence or insufficient text leads to uncertainty. OTHER requires strong model support without competing recognized structure. The expected type is compared only after identification. A type match cannot clear a security restriction or approve an application. These are advisory rules and require independent accuracy evaluation.

For optional maintenance after a migration, review the dry run before applying changes. Run from `backend` with the backend environment active.

```sh
python -m scripts.refresh_matching
python -m scripts.refresh_matching --apply
```

The first command previews counts. The second audits unambiguous missing types and refreshes eligible current submissions. The operation skips finalized applications, old file versions and restricted files. Existing security reports and business decisions remain in place. Only classification history and derived advisory fields change. A new policy or changed thresholds invalidate previous identification. Current-policy results can be rematched without reading the original. For stale results the application verifies the stored fingerprint and extracts text privately again because full submission text is not retained.

The owner endpoint is `PUT /api/exchange/organizations/{organization_id}/requests/{rid}/requirements/{index}/type` with zero-based index, previous and expected_type. The applicant and reviewer file routes support `POST .../files/{fid}/reclassify`. Use **Re-identify document** on eligible older files. Use a full security rescan for legacy files lacking mandatory checks.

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

Back up any existing database and private storage before migration. The database must provide pgvector. A database administrator can run `CREATE EXTENSION IF NOT EXISTS vector` before migration if the migration role lacks extension privileges. Never reset an existing volume to resolve a schema mismatch. Check `GET /health` for liveness and `GET /health/ready` for migration, vector and Sentinel checks. Use the independent administrator screening dashboard to verify the classifier and ClamAV. The API schema is at `/docs`.

### Phase 4 public organization assistant

Open **Explore organizations**, select an organization and choose **Ask AI**. The same engine serves every public profile. Anonymous sessions are temporary. Signed-in conversations belong to the account and the tenant resolved from the organization code. The former standalone routes redirect to Explore. Private chat history stays in the database and is inaccessible through these APIs.

For an existing installation, stop older API and indexing workers, back up the database and storage, and run `.venv/Scripts/python -m alembic upgrade head` from `backend`. Revision `ab0400000004` retires the submission trigger, restricts legacy private jobs, watches publication and organization changes and adds a conversation index. Run backfill and drain below, then restart the API with `.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`. Skip the model download if the pinned revisions are already cached.

Use the same Hugging Face cache for setup, the API and any standalone worker. Render uses `HF_HOME=/var/data/huggingface`. Model downloads require network access. Normal inference reads the pinned revisions locally.

```powershell
.venv/Scripts/python -m scripts.knowledge download
.venv/Scripts/python -m scripts.knowledge backfill --batch 100
.venv/Scripts/python -m scripts.knowledge drain
```

`download` loads both all-MiniLM-L6-v2 and ms-marco-MiniLM-L-6-v2. Set `AI_DEVICE` to `cpu` or `cuda` with a suitable PyTorch build, or leave it blank for automatic selection. When changing either model update the matching revision, download again and restart all processes. Requeue existing documents after changing the embedding model or chunk policy. Changing the 384-vector width requires a schema migration.

- The worker checks public discovery, publication, member origin, current version, extraction, approval and mandatory screening before generating embeddings. It reuses screened pages or existing page chunks when possible. Changes invalidate outstanding leases. Only ready, included passages matching the current model and chunk policy are searchable. Internal documents and external submissions retain their normal storage and screening workflows.
- The API runs a background worker outside test mode. To run separately, set `AI_INDEX_WORKER=false` on the API and start `.venv/Scripts/python -m scripts.knowledge worker` with access to the same database, files and models. Workers use row locks, 20-minute leases, three attempts and delayed retries. The one-shot drain processes due jobs only. Backfill preserves original files and skips excluded documents. Older files without current screening remain restricted until screened.
- Profile and application questions use authorized database fields first. A public request can be selected by title or code. Ambiguous matches prompt a choice. Document questions use title and keyword matching, vector retrieval, reciprocal rank fusion and cross-encoder reranking. Search, saved answers and source previews use the current visitor's permissions. The public reader enforces its own publication rules.
- Owners and admins manage **Knowledge Base** under Documents at `/organization/documents/knowledge`. Inspect indexing details by expanding a title. Exclusion removes derived passages. Restoring a document cannot bypass approval or screening. Super Admin **AI monitoring** shows aggregate metrics and recent decisions without questions or document text. Availability is based on configuration and local cooldowns, not a live quota guarantee.

#### Privacy and routing

Use `backend/.env.example` for the complete configuration. Set provider keys only in the backend environment. The optional defaults are [Groq](https://console.groq.com/docs/rate-limits) `openai/gpt-oss-20b` and [Gemini](https://ai.google.dev/gemini-api/docs/pricing) `gemini-3.5-flash-lite`. Check account eligibility, retention terms, quotas and billing before enabling a key. The application never configures billing. Set `AI_ROUTER_ENABLED=false` for local-only operation.

A workspace administrator must explicitly approve the current anonymous public version for both providers after reviewing its content and terms. The requester must opt in for each question. Only a limited public vocabulary is eligible. Private files never enter generation. Login-only publications are available to eligible signed-in visitors locally. Without consent or a usable key the assistant selects relevant sentences with numbered citations or reports missing evidence. For approved public material short facts prefer Groq, more complex comparisons prefer Gemini. The router considers context budgets, provider health, reported quota and optional cost weights. One alternative may be attempted. The API verifies structured claims against exact source sentences and allows a conservative set of wording changes that preserve argument order, numbers and qualifications. It builds the response from checked claims, falls back to local evidence when needed and rechecks access before saving. It cannot establish the truth of a document or detect every conflict.

Search defaults to 220 tokens with 40 overlap, 20 candidates per retrieval method, reciprocal rank fusion with k=60, and five deduplicated reranked passages. The cross-encoder threshold is a raw score. Use the isolated database instructions below and run `.venv/Scripts/python -m pytest -qs tests/test_ai_evaluation.py` to compare semantic, hybrid and reranked search. The synthetic evaluation reports gold-document retrieval, cited excerpt relevance, expected text coverage, intent accuracy and timing. It does not measure free-form answer quality. The provider tests intercept transport locally.

#### AI API

See `/docs` for request schemas. Use the usual Firebase bearer token except for anonymous public questions and the independent Super Admin endpoint.

- `GET/POST /api/ai/conversations` and `GET/PATCH/DELETE /api/ai/conversations/{id}` manage public history. Supply `org` for all conversation and feedback operations and `scope=public` when listing or creating chats.
- `POST /api/ai/stream` takes `scope=public`, organization code in `org`, question, signed-in chat ID and per-question consent. Optional `selected_request`, `selected_document` and `previous` provide context and confer no access. Read newline-delimited JSON progress events until a result or error arrives. Disable response buffering at the reverse proxy and enforce a shared perimeter rate limit across processes.
- `GET /api/ai/sources/{id}` requires `org` and `scope=public`. The chat returns compact references. Opening a preview checks authorization again before returning passage text. `POST /api/ai/messages/{id}/feedback` records a helpful vote.
- `GET /api/organizations/{organization_id}/knowledge-base` accepts page, q and status. Append `/{document_id}/{action}` and POST index, reindex, retry, exclude, restore, approve-cloud or disable-cloud.
- `GET /api/admin/ai` combines provider status, usage and routing statistics.

### Frontend

In a separate terminal from the repository root, run

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev -- --host 127.0.0.1
```

Open http://127.0.0.1:5173. Apply for an organization or accept a membership invitation on Overview. The workspace switcher lists active memberships. Owners and admins control public settings. Reviewers can also see and process external submissions. Regular members can upload internal files. An internal file needs an explicit publishing action to become public.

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
$env:SENTINEL_DEVICE='cpu'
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
.venv/Scripts/python -m ruff check app scripts tests
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m scripts.browser_fixtures
$env:TD_START_TEST_API='1'
$env:PATH="$PWD\.venv\Scripts;$env:PATH"
Set-Location ../frontend
npx.cmd playwright install chromium
npm.cmd run test:e2e
```

The browser suite uses the independent test administrator and approved applications from pytest. Use a fresh test database for each complete run to isolate invitation and membership changes. Stop the emulator after tests and stop the disposable database with `docker stop trustdesk-qa-25439`. Close the disposable terminal to clear environment settings.

## Production build and deployment

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd audit
npm.cmd run build
```

Build from a clean workspace with the public HTTPS API URL and Firebase web configuration set at build time. Serve only the newly generated `dist/` with HTTPS, an SPA rewrite to `index.html` for direct routes, and appropriate security headers. Keep source, environment files, private storage and model artifacts outside the static root.

- Review [Render's blueprint settings](https://render.com/docs/blueprint-spec) before applying `render.yaml`. The template proposes a paid standard service and 10 GB disk, disables automatic deploys and requires private inputs. Review cost and capacity first. No deployment is needed for local development.
- Use a persistent private volume for `TRUSTDESK_STORAGE_ROOT`. The template expects documents under `/var/data/documents` and the complete V3.1 artifact under `/var/data/sentinel_distilbert_v3_1`. Stage these privately before the first readiness check. Migrate existing stored bytes with their relative tenant keys. Back up database and file versions together and rehearse restoration.
- Configure production `APP_ENV`, exact HTTPS `ALLOWED_ORIGINS`, trusted TLS proxy addresses in `FORWARDED_ALLOW_IPS`, PostgreSQL credentials and TLS certificate verification, Firebase credentials and the one-time superadmin setup key. Block direct traffic to the origin. Enforce per-IP and per-account throttling at the provider and proxy. Bound request sizes, read timeouts and worker resources. Set the proxy upload cap slightly above `MAX_UPLOAD_BYTES` for multipart overhead. The library upload timeout is five minutes. Exchange uploads time out after four minutes. Native parsing and inference need host-level resource isolation for hostile workloads.
- Start with one API worker. Each worker loads both models. The worker admits two file requests by default and serializes calls to each shared native runtime. Queue limits and status are available at `/api/uploads/limits` and `/api/uploads/{request_id}`. Progress is process-local. A retry should reuse its UUID. Closing a tab cannot recall bytes already processed by the server.
- Install backend dependencies, run `alembic upgrade head` once and start Uvicorn. Verify readiness, remote sign-in, MFA, reset, suspension, tenant isolation, published/unpublished access and storage durability on staging before release. The readiness endpoint does not test real Firebase sign-in or disk persistence across redeploys.
- Sentinel screens extracted text for prompt injection. ClamAV independently checks the original bytes. The application does not sanitize or rewrite the original. Download-disabled visitors receive text extracts instead of the original. A member can re-upload missing historical files from Documents → View → Versions.
