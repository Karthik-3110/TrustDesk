# TrustDesk

Secure multi-tenant trust, verification, and document intelligence platform built with **FastAPI**, **PostgreSQL 17 (pgvector)**, **SQLAlchemy**, **Alembic**, **Firebase Authentication**, and **React + Vite + Tailwind CSS v4**.

## Architecture

- **Backend (`backend/`)**: FastAPI application with Firebase Admin ID token verification, PostgreSQL user synchronization (`POST /api/auth/session`, `GET /api/auth/me`), and sequential `U001`-style user primary keys.
- **Database (`docker-compose.yml`)**: PostgreSQL 17 with `pgvector` extension (`users`, `platform_admins`, `tenants`, `organization_requests`, `memberships`, `invitations`, `audit_log`).
- **Frontend (`frontend/`)**: React (JSX), Vite, Tailwind CSS v4, React Router DOM, Axios, and Firebase Web SDK (Google & Email/Password sign-in, email verification, password reset, and protected routes).

## Local Setup

### 1. Start PostgreSQL
```bash
cp .env.example .env
docker compose up -d
```

### 2. Backend
```bash
cd backend
python -m venv .venv
# Activate .venv, then:
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
Configure `backend/.env` with `FIREBASE_SERVICE_ACCOUNT_PATH` pointing to your Firebase service-account JSON file (kept outside Git).

### 3. Frontend
```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```
Populate `frontend/.env` with your `VITE_FIREBASE_*` web app configuration.
