# AWS Deployment — Optional, Documentation Only

> **No AWS resource is created automatically.** Every command below that changes
> AWS state requires explicit human approval of the exact account, region, stack names,
> image tag, CORS origin and teardown plan. Never paste AWS access keys into a prompt,
> terminal log, source file or chat.

Only the FastAPI backend and the static web build are cloud candidates. The Private
Business Assistant, Ollama, contracts, ledger, inbox and mock mailbox stay on the laptop.
Do not upload `private_assistant/data/` anywhere.

## Target and trade-offs

**Selected target: AWS App Runner + private ECR, with an optional S3/CloudFront static
site.** It is the smallest managed path for a single container and a static build, and it
avoids VPC, load-balancer and container-orchestration setup for a demo.

| Option | Pros | Cons |
| --- | --- | --- |
| **App Runner (selected)** | Managed TLS URL, simple image deploy, no VPC required, easy teardown | Stateless container storage; no scale-to-zero; single-instance limit needed for the demo database |
| ECS/Fargate + ALB | More control, familiar production pattern | VPC, subnets, ALB, target groups, more cost and config to explain |
| Single EC2 + Docker | Cheapest small footprint, durable EBS possible | Patching, TLS, backups and uptime become the operator's job |
| Lambda + API Gateway | Scale-to-zero | FastAPI needs an adapter; cold starts and local parity are worse for teaching |

**Persistence decision: stateless seeded demo, explicitly not durable.** The container
writes SQLite to `/tmp/myparcel.db`, which is ephemeral. On restart, redeploy or instance
replacement the database is recreated and reseeded from `fixtures/seed/seed.json`. Data
created during the demo — new shipments, assignments, status changes, Scout campaigns,
leads and conversations — is lost. The service is capped at **one instance** so two
instances cannot show different databases.

This is acceptable for a synthetic teaching demo and is **not** presented as production
persistence. If durable demo data is required, use a managed PostgreSQL instance (RDS)
with private subnets, a security group that allows only the App Runner VPC connector, and
credentials in AWS Secrets Manager or SSM Parameter Store; that path is **not implemented
or tested here**, and its cost is materially higher. Do not put SQLite on EFS or on
ephemeral container storage and call it durable.

## Files

| File | Purpose |
| --- | --- |
| `backend.Dockerfile` | Backend image: FastAPI, Partner Scout, selected fixtures; non-root user; port 8000 |
| `entrypoint.sh` | Seeds the ephemeral database, then runs Uvicorn with `APP_ENV=demo` |
| `ecr.yaml` | Private, immutable, scan-on-push ECR repository with a five-image lifecycle policy |
| `service.yaml` | App Runner service, single-instance auto scaling, ECR access role, health check, environment variables |
| `../../.dockerignore` | Excludes `.venv`, node modules, private assistant, docs, `.env`, databases and mock-sent state |

The image must be built from the **project root**, not from `infra/aws/`, because it copies
`backend/`, `partner_scout/` and only the backend fixtures (`seed`, `partner-websites`,
`simulated-emails/inbox.json`). Private Assistant contracts, ledger, correspondence and
its local data are not copied.

## Prerequisites

- AWS CLI v2. Verified command surface for **2.38.5**; both
  `aws apprunner create-service help` and `aws cloudformation deploy help` are available.
- Docker or another OCI builder. **Docker was not installed on the development machine**,
  so the image was not built. Use a local Docker install or a CI image-build job.
- An existing named profile or IAM Identity Center session, in a **dedicated demo
  account**. Prefer short-lived SSO credentials; never create long-lived access keys for
  this demo.
- Region chosen in advance; examples use `<region>`.
- Docker (or equivalent) and `git` for an immutable image tag.

Human approval must cover: account ID, region, profile, stack names, image tag, CORS
origin, owner demo credentials, estimated cost and the teardown plan.

## 1. Read-only preflight

These commands do not create or change resources:

```powershell
aws --version
aws sts get-caller-identity --profile <profile> --region <region>
aws cloudformation list-stacks --profile <profile> --region <region> `
  --stack-status-filter CREATE_COMPLETE UPDATE_COMPLETE
```

`get-caller-identity` prints an account ID and principal ARN, never a secret key. Confirm
it is the dedicated demo account before continuing.

## 2. Create the ECR repository (state-changing)

After approval, review the change set first, then execute it:

```powershell
aws cloudformation deploy `
  --template-file infra/aws/ecr.yaml `
  --stack-name myparcel-demo-ecr `
  --region <region> --profile <profile> `
  --no-execute-changeset

aws cloudformation list-change-sets --stack-name myparcel-demo-ecr `
  --region <region> --profile <profile>
# Inspect the change set, then execute the printed name:
aws cloudformation execute-change-set --stack-name myparcel-demo-ecr `
  --change-set-name <change-set-name> --region <region> --profile <profile>
```

Read the repository URI:

```powershell
aws cloudformation describe-stacks --stack-name myparcel-demo-ecr `
  --region <region> --profile <profile> `
  --query "Stacks[0].Outputs[?OutputKey=='RepositoryUri'].OutputValue" --output text
```

## 3. Build and push an immutable image

Use a git commit or date tag. Do not use `latest`; the repository rejects mutable tags.

```powershell
docker build -f infra/aws/backend.Dockerfile -t myparcel-backend:<tag> .

aws ecr get-login-password --region <region> --profile <profile> |
  docker login --username AWS --password-stdin <account>.dkr.ecr.<region>.amazonaws.com

docker tag myparcel-backend:<tag> <account>.dkr.ecr.<region>.amazonaws.com/myparcel-backend:<tag>
docker push <account>.dkr.ecr.<region>.amazonaws.com/myparcel-backend:<tag>
```

The login password is piped, not printed. Do not echo it or save it to a file.

## 4. Create the App Runner service (state-changing)

Set `CorsOrigins` to the exact browser origin that will call the API, for example
`https://<distribution>.cloudfront.net` or `http://<bucket>.s3-website-<region>.amazonaws.com`.
Change the demo owner credentials for any shared deployment.

```powershell
aws cloudformation deploy `
  --template-file infra/aws/service.yaml `
  --stack-name myparcel-demo-service `
  --region <region> --profile <profile> `
  --capabilities CAPABILITY_IAM `
  --parameter-overrides `
    ImageUri=<account>.dkr.ecr.<region>.amazonaws.com/myparcel-backend:<tag> `
    CorsOrigins=<web-origin> `
    OwnerAccessCode=<demo-owner-code> `
    OwnerToken=<demo-owner-token> `
  --no-execute-changeset
# Review, then execute the generated change set as in step 2.
```

The stack creates an ECR access role only. The running application has **no AWS instance
role**, so a compromise of the demo cannot call AWS APIs.

Read the URL:

```powershell
aws cloudformation describe-stacks --stack-name myparcel-demo-service `
  --region <region> --profile <profile> `
  --query "Stacks[0].Outputs[?OutputKey=='ServiceUrl'].OutputValue" --output text
```

## 5. Smoke test

Replace `<service-url>` with the HTTPS URL from step 4.

```powershell
curl.exe https://<service-url>/api/health/ready
curl.exe https://<service-url>/api/version

$shipment = @'
{"origin":"Prague","destination":"Rotterdam","pickup_date":"2026-11-25","pickup_window":"08:00-12:00","cargo_description":"Synthetic pallets","volume_m3":30,"weight_kg":4200,"contact_name":"Demo Contact","contact_email":"demo@example.test"}
'@
curl.exe -X POST https://<service-url>/api/shipments `
  -H "Content-Type: application/json" -d $shipment
```

Then confirm public tracking with the returned token:

```powershell
curl.exe https://<service-url>/api/tracking/<public-token>
```

Expected: `status: ok`, demo date `2026-11-20`, a `REQUESTED` shipment and tracking that
does not expose the contact email. Also confirm that `/api/dev/reset` returns `403
DEV_ONLY` (the server runs as `APP_ENV=demo`) and that `/docs` is not served.

## 6. Optional web hosting

No web infrastructure template is provided. If you deploy the static build, a minimal
path is a private S3 bucket behind CloudFront with Origin Access Control:

1. Build with the API URL baked in:

   ```powershell
   cd web
   $env:VITE_API_BASE_URL = "https://<service-url>/api"
   npm run build
   ```

2. Create the bucket and distribution through your organization's approved IaC or the
   console. Keep the bucket private; allow only CloudFront via OAC; set the default root
   object to `index.html` and route 403/404 to `index.html` for client-side routes.
3. Set `CorsOrigins` in the service stack to the CloudFront origin and redeploy.
4. Upload `web/dist/` with `aws s3 sync web/dist s3://<bucket> --delete` and invalidate
   CloudFront.

The web portal is a public synthetic demo with a demo-only owner login. Do not put real
customer data in it, and do not reuse the demo credentials for anything else.

## 7. Rollback

- **Bad application release:** update the service stack's `ImageUri` to the previous
  immutable tag and execute the reviewed change set. The ephemeral database reseeds.
- **Bad stack update:** use CloudFormation rollback as usual
  (`aws cloudformation rollback-stack --stack-name myparcel-demo-service ...`) or redeploy
  the previous template revision.
- **Bad first deployment:** delete the service stack (step 8), fix, and redeploy. There is
  no data to preserve because the demo is stateless.

## 8. Teardown

Destructive and approval-gated. Confirm the account, region and stack names first.

```powershell
aws cloudformation delete-stack --stack-name myparcel-demo-service `
  --region <region> --profile <profile>
aws cloudformation wait stack-delete-complete --stack-name myparcel-demo-service `
  --region <region> --profile <profile>

# Empty the private repository, then delete the repository stack.
aws ecr delete-repository --repository-name myparcel-backend --force `
  --region <region> --profile <profile>
aws cloudformation delete-stack --stack-name myparcel-demo-ecr `
  --region <region> --profile <profile>
```

If you created the optional S3 bucket and CloudFront distribution, empty and delete them
too. Check the Billing console, AWS Budgets and CloudWatch for lingering resources. App
Runner stops charging when the service is deleted; ECR storage and CloudFront requests
may continue if left behind.

## Cost considerations

Do not rely on hardcoded prices; they change by region and over time. Use:

- [App Runner pricing](https://aws.amazon.com/apprunner/pricing/)
- [ECR pricing](https://aws.amazon.com/ecr/pricing/)
- [S3 pricing](https://aws.amazon.com/s3/pricing/)
- [CloudFront pricing](https://aws.amazon.com/cloudfront/pricing/)
- [RDS for PostgreSQL pricing](https://aws.amazon.com/rds/postgresql/pricing/) (durable alternative)
- [AWS Pricing Calculator](https://calculator.aws/)
- [AWS Budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html)

App Runner bills for provisioned compute and memory while the service exists; it does not
scale to zero. Create a budget alarm before the first deploy, keep the service at 0.25
vCPU / 0.5 GB and one instance, and delete the stack after the demo. ECR charges for
stored images; the lifecycle policy keeps five. CloudFront and S3 charges depend on
traffic. An RDS instance is the largest recurring cost and is not needed for this demo.

## AWS Agent Toolkit and agents

AWS Agent Toolkit capabilities are **concepts here**, not a requirement for this demo:

- **MCP tools** expose typed AWS operations to an agent. Treat write tools as privileged:
  separate read-only discovery from state-changing calls, scope credentials per tool, and
  require a human to approve the exact plan before create/update/delete.
- **Agent Skills** package instructions and scripts for a task. They must not contain
  credentials; they should call the same approved CLI/IaC path a human uses.
- **Plugins** bundle skills, agents and commands. Review them like code, pin versions and
  keep them out of the credential path.
- **IAM** is the boundary, not the prompt: use a dedicated demo account, short-lived SSO
  credentials, least-privilege roles, CloudTrail and budgets. Never paste access keys into
  a prompt; never let an agent read `~/.aws/credentials` or environment secrets.
- **Human approval** applies to every state-changing AWS action: show the account, region,
  resources, cost and rollback/teardown first.

If the AWS MCP server is unavailable, use the manual fallback: the CloudFormation/CLI
path above. Verify tool names and flags against installed versions and official
documentation rather than trusting a stale command:

- [AWS CloudFormation `deploy`](https://docs.aws.amazon.com/cli/latest/reference/cloudformation/deploy.html)
- [App Runner `create-service`](https://docs.aws.amazon.com/cli/latest/reference/apprunner/create-service.html)
- [`AWS::AppRunner::Service`](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/aws-resource-apprunner-service.html)
- [App Runner User Guide](https://docs.aws.amazon.com/apprunner/latest/dg/)
- [Amazon ECR User Guide](https://docs.aws.amazon.com/AmazonECR/latest/userguide/)
- [IAM best practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html)
- [Model Context Protocol](https://modelcontextprotocol.io/)
- [AWS MCP servers](https://github.com/awslabs/mcp)

## What was and was not verified

Verified locally: YAML syntax of both CloudFormation templates and the Dockerfile's text
structure; AWS CLI 2.38.5 and the `apprunner`/`cloudformation` command surface; the image
build context files exist.

Not verified: Docker image build/run (Docker is absent), CloudFormation template validation
against AWS (`cfn-lint` is absent and no AWS call was made), deployment, smoke test against
a real service, costs, and teardown. Do not claim a deployment succeeded until you have a
real stack ID and smoke-test output.
