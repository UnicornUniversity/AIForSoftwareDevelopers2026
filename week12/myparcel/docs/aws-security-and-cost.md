# AWS Security and Cost — MyParcel Demo

> No AWS resource is created automatically. This document describes the optional
> deployment path in `infra/aws/`. Every state-changing action requires explicit human
> approval of the exact plan.

## What may go to AWS

| Data | Cloud? | Notes |
| --- | --- | --- |
| FastAPI backend image | Yes | Contains the synthetic seed, Scout corpus and mock inbox fixtures |
| Web static build | Yes (optional) | Public synthetic portal; no secrets baked in |
| Demo SQLite database | Ephemeral only | `/tmp` inside the container; lost on restart; reseeded from fixtures |
| Private Assistant, Ollama, contracts, ledger, correspondence | **No** | Stays on the laptop; never copied into the image or a cloud service |
| AWS credentials, `.env`, real customer data | **No** | Never in the repository, image, logs or prompts |

The deployment is a public synthetic demo. It must not contain real people, companies,
carriers, addresses or private documents. The owner area uses demo-only authentication;
do not reuse those credentials anywhere else.

## Least privilege and identity

- Use a dedicated AWS **demo account** or a dedicated OU with guardrails.
- Prefer **IAM Identity Center** (SSO) or an existing named CLI profile. Do not create
  long-lived access keys for this demo, and never paste keys into a prompt or a file.
- Run `aws sts get-caller-identity` and confirm the account before any change. It prints
  an account ID and principal ARN, not a secret.
- The CloudFormation templates create one IAM role: an App Runner **ECR access role**
  (`build.apprunner.amazonaws.com`) with the AWS-managed
  `AWSAppRunnerServicePolicyForECRAccess` policy. This is the only role the service needs
  to pull its private image.
- The running container has **no instance role**, so application code cannot call AWS
  APIs. Do not add one unless a feature actually needs it, and scope it then.
- The human/CI principal that deploys needs ECR push, CloudFormation and limited IAM
  permissions (`CAPABILITY_IAM`) for the service role. Use your organization's approved
  deployment role; do not use root or administrator credentials for routine work.
- Enable MFA, CloudTrail and least-privilege SCPs at the account level.

References:

- [IAM best practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html)
- [IAM Identity Center](https://docs.aws.amazon.com/singlesignon/latest/userguide/what-is.html)
- [App Runner IAM roles](https://docs.aws.amazon.com/apprunner/latest/dg/security-iam.html)

## Network and data exposure

- App Runner provides an HTTPS endpoint. No database port is exposed; the database is a
  local file in the container, not a network service.
- Run one instance. Multiple instances would each have their own SQLite file and show
  inconsistent data.
- Public tracking uses opaque tokens and exposes only allowlisted fields. Internal
  shipment IDs are not valid tracking tokens.
- `/api/dev/*` is refused because the server runs with `APP_ENV=demo`; OpenAPI docs are
  disabled in that environment.
- CORS is restricted to the exact web origin passed as `CorsOrigins`. Do not set `*`.
- If you deploy the web build, keep the S3 bucket private and use CloudFront with Origin
  Access Control over HTTPS.
- There is no WAF in this design. The demo is synthetic and short-lived; do not treat it
  as an internet-facing production service.

## Secrets

- The templates expose demo owner credentials as CloudFormation parameters. They are
  demo-only and marked `NoEcho`, but CloudFormation parameter values are still visible to
  principals with stack access. Change them for any shared deployment.
- Do not put AWS access keys, session tokens, real owner credentials or private document
  contents in the repository, the container image, environment variables you do not
  control, or CloudFormation outputs.
- For a durable deployment, store database credentials in **AWS Secrets Manager** or
  **SSM Parameter Store** and grant the service role read-only access to the specific
  secret. That variant is not implemented here.

## Logging and privacy

- CloudWatch receives App Runner request/health logs. The backend does not log request
  bodies, contact details or private assistant content.
- Do not add request-body logging while debugging; the public shipment form contains
  contact fields.
- The Private Assistant never runs in AWS, so its loopback, local-file and no-cloud
  guarantees are unaffected.
- Do not upload `private_assistant/data/`, `.env` files, databases, mock-sent state,
  APKs, keystores or real documents as build artifacts.

## Cost controls

App Runner bills while the service is provisioned and does not scale to zero. The demo
uses the smallest practical shape: **0.25 vCPU / 0.5 GB / one instance**. ECR stores up to
five images thanks to the lifecycle policy. Optional S3/CloudFront costs depend on traffic.
A managed RDS database would be the largest recurring cost and is not part of the default
path.

Use current official pricing rather than figures copied into this document:

- [App Runner pricing](https://aws.amazon.com/apprunner/pricing/)
- [ECR pricing](https://aws.amazon.com/ecr/pricing/)
- [S3 pricing](https://aws.amazon.com/s3/pricing/)
- [CloudFront pricing](https://aws.amazon.com/cloudfront/pricing/)
- [RDS for PostgreSQL pricing](https://aws.amazon.com/rds/postgresql/pricing/)
- [AWS Pricing Calculator](https://calculator.aws/)

Before deploying:

1. Estimate the monthly cost with the Pricing Calculator for the chosen region.
2. Create an **AWS Budget** with an alert well below the acceptable spend.
3. Enable cost allocation tags (`Project=myparcel-demo`) and check them in Billing.
4. Delete the stack after the demo; confirm the service, repository and any optional
   distribution are gone.
5. Check for lingering ECR images, CloudWatch log groups and CloudFront distributions.

## Approval and rollback

A human must approve the exact account, region, profile, stack names, image tag, CORS
origin, credentials and teardown plan before the first state-changing command. The
deployment README covers change-set review, rollback to a previous image tag and teardown.

No agent or CI job may deploy from a pull request. CI in this repository is read-only and
has no AWS credentials.

## Incident response

If credentials are exposed: stop, revoke the session or key, rotate anything reachable,
check CloudTrail, and do not continue the demo until the account is clean. If the public
demo is abused: delete the App Runner stack; the service is stateless and can be rebuilt.
Report security issues privately as described in `SECURITY.md`.
