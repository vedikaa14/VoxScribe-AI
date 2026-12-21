# Security

No credentials or service-account keys are stored in this repository.

Firebase ID tokens must be verified by the backend. GCS uploads must be authorized and constrained. Pub/Sub push requests must use OIDC authentication and Cloud Run IAM.
