# Existing GCP resources

## Project

- Project ID: `voxscribe-ai`
- Region: `asia-south1` (Mumbai)

## Google Cloud Storage

- Bucket: `voxscribe-ai-storage`
- Region: `asia-south1`
- Standard storage class
- Uniform bucket-level access enabled
- Public access prevention enabled

## Cloud SQL

- Instance: `voxscribe-postgres`
- Database: `voxscribe`
- Application user: `voxscribe_app`
- Custom database role: `voxscribe_app_role`
- The application user has database access and schema creation permissions without superuser privileges.

## Pub/Sub

- Topic: `video-processing`
- Subscription: `video-processing-sub`

## Artifact Registry

- Repository: `voxscribe-images`
- Region: `asia-south1`

## Cloud Build

- API enabled

## Cloud Run

- API enabled
- No services or jobs deployed yet

## Secret Manager

- API enabled
- No secrets have been created

## Firebase

- Firebase is connected to the existing GCP project
- Authentication enabled
- Email/Password provider enabled
- Authorized domains include `localhost`, `voxscribe-ai.firebaseapp.com`, and `voxscribe-ai.web.app`

## Service accounts

- `voxscribe-backend`
- `voxscribe-dispatcher`
- `voxscribe-worker`

## Existing IAM

### Backend

- Storage Object Admin on `voxscribe-ai-storage`
- Pub/Sub Publisher on `video-processing`
- Cloud SQL Client

### Dispatcher

- Pub/Sub Subscriber on `video-processing-sub`

### Worker

- Storage Object Viewer on `voxscribe-ai-storage`
- Storage Object Creator on `voxscribe-ai-storage`
- Cloud SQL Client
- Logs Writer

## Billing

A monthly budget alert of INR 500 is configured. It is an alert, not a spending cap.
