# VoxScribe-AI architecture

VoxScribe-AI uses a React frontend hosted by Firebase Hosting and a Python FastAPI backend running on Cloud Run.

## Workflow

1. A user signs in through Firebase Authentication.
2. React obtains a Firebase ID token and calls FastAPI.
3. FastAPI authorizes a direct resumable upload to Google Cloud Storage.
4. FastAPI records video metadata in Cloud SQL.
5. FastAPI publishes a processing message to the `video-processing` Pub/Sub topic.
6. An authenticated Pub/Sub push subscription sends the message to the dispatcher Cloud Run Service.
7. The dispatcher validates the message and starts a Cloud Run Job.
8. The worker downloads the video from Cloud Storage.
9. FFmpeg extracts mono 16 kHz WAV audio.
10. Open-source Whisper generates the transcript.
11. The worker saves the transcript and processing status to Cloud SQL.
12. React displays status, transcript text, keyword search results, and word frequency.

## Pub/Sub push authentication

Pub/Sub should deliver push requests to the dispatcher using an OIDC identity token. The push identity must have `roles/run.invoker` on the dispatcher Cloud Run Service. The Pub/Sub subscription configuration must use the dispatcher HTTPS endpoint as its audience and delivery URL.

The dispatcher should verify the OIDC issuer, audience, and authenticated delivery identity. Cloud Run itself should require authentication so unauthenticated HTTP requests are rejected.

The existing `voxscribe-dispatcher` service account may be appropriate for application operations, but Pub/Sub push delivery should use a dedicated delivery service account when least privilege requires separation.

## Alembic migrations

Database migrations will use Alembic in `backend/app/db/migrations`.

After database models and database configuration are implemented and verified, migrations use this order:

```powershell
cd backend
alembic revision --autogenerate -m "create initial schema"
alembic upgrade head
```

No migration commands are run as part of this initial scaffold.
