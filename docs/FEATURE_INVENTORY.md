# TrustDesk baseline inventory

Inspected before implementation, with a clean Git worktree. The original Vite production build passed. The original Python suite passed 18 of 20 tests against a fresh isolated pgvector PostgreSQL 17 instance.

| Area | Existing path and status |
| --- | --- |
| Identity | Firebase Web SDK Google, email, verification and reset, FastAPI verified bearer and PostgreSQL sync, active account checks. Working under identity fixtures. No dedicated admin login, enrollment or setup command. |
| Organizations | Admin-only direct creation, user request, admin review, active memberships, owner controls and invitations. Foundation and concurrency tests pass. Direct create view has no route. Organization and invitation queries both depend on new Tenant columns in 9c4e71a2b3d0. |
| Documents | Private disk storage, version and safe chunk records, single upload, categories and publication APIs. Initial and revision screening duplicated. Missing server-side publisher checks on upload, exact version checks on manual publication, scoped archive, submissions, per-file retries and list pagination. |
| Library | Public directory, reader, download, search, extractive keyword Q&A with citations. No generative chat or vector retrieval implementation. Directory counts issue one additional query per organization. |
| ML | Local V1 joblib and original and improved V2 weights present. Real improved model produced suspicious probabilities 0.1137 and 0.9651 for baseline probes. V1 API test selects wrong model and V2 assertion expects obsolete label. |
| UI | Eager routes, dark-only utility styles, several very large views, unused PlaceholderView, no browser tests, no standalone notifications beyond pending invitations. |
| Operations | Compose PostgreSQL, Render Python blueprint, unpinned Python dependencies, no managed persistent volume or tracked V2 weights. Firebase dependency tree reports four high findings in npm audit. |
