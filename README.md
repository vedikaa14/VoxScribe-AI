# VoxScribe-AI

VoxScribe-AI is a cloud-native video transcription and search application.

## Technology

- React frontend hosted with Firebase Hosting
- Python FastAPI backend on Cloud Run
- Firebase Authentication
- Google Cloud Storage
- Cloud SQL PostgreSQL
- Pub/Sub push delivery
- Cloud Run dispatcher and worker
- Open-source Whisper
- FFmpeg

## Repository layout

- `frontend/`: React application and Firebase Hosting configuration
- `backend/`: FastAPI API, database models, repositories, and Alembic migrations
- `dispatcher/`: authenticated Pub/Sub push receiver
- `worker/`: Cloud Run Job for audio extraction and transcription
- `shared/`: schemas and constants shared by Python components
- `infra/`: existing GCP resource and future infrastructure documentation
- `docs/`: architecture, development, deployment, API, and security documentation

## Local development

See [docs/local-development.md](docs/local-development.md). Local development does not require deploying or modifying GCP resources.

## Database migrations

Database migrations will use Alembic. After models and database configuration are implemented and verified, use:

```powershell
cd backend
alembic revision --autogenerate -m "create initial schema"
alembic upgrade head
```

Do not run migration commands until the database setup is implemented and verified.
