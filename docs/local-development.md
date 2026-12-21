# Local development

This scaffold does not require deploying to GCP.

## Frontend

Install the frontend dependencies and start the development server from `frontend/` after the React application is implemented.

Firebase Authentication may use the Firebase Emulator Suite for local authentication.

## Backend

Run PostgreSQL locally and configure `DATABASE_URL` in a local environment file.

Do not use real GCP credentials for local development.

## Emulators and local substitutes

Use local substitutes or emulators for:

- Firebase Authentication
- PostgreSQL
- Google Cloud Storage
- Pub/Sub
- FFmpeg
- Whisper

Docker Compose is available only as local infrastructure support and should not deploy to GCP.
