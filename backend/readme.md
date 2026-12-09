# NASC

NASC is an AI-powered support assistant for parents and caregivers of autistic children.

## Technology Stack

- Python and FastAPI
- PostgreSQL and SQLAlchemy
- Pydantic AI and Google Gemini
- Telegram Bot API
- AWS and Terraform
- Docker and GitHub Actions
- FFmpeg (audio conversion)

## Patient Registration

Patients are registered and managed exclusively by administrators through the FastAPI Swagger UI (`/docs`).

### Patient Data

| Field        | Required | Description                                          |
| ------------ | -------- | ---------------------------------------------------- |
| `name`       | Yes      | Patient's name, up to 255 characters                 |
| `birth_date` | Yes      | Date of birth, which cannot be in the future         |
| `nickname`   | No       | Nickname, up to 100 characters                       |
| `sex`        | No       | `male` or `female`                                   |
| `race_color` | No       | `white`, `black`, `brown`, `yellow`, or `indigenous` |

Each patient has a unique UUID and automatically managed creation and update timestamps.

Names do not need to be unique. Age is calculated from the date of birth rather than stored in the database.

Optional demographic information must be provided by caregivers and must not be inferred by the application.

Registering a patient also links it to a user: `user_id` (optional; the logged-in user when omitted) and `relationship` (required) are sent with the patient data.

### Caregiver Associations

Patients and users have a many-to-many relationship:

- A patient can be associated with multiple caregivers.
- A caregiver can be associated with multiple patients.
- Duplicate associations are prevented by database constraints.
- Each association stores the user's `relationship` to the patient: `self` (the user is the patient), `child`, `sibling`, `grandchild`, `nephew_niece` or `ward` (a child in the user's care). Values are gender-neutral, stored as text and validated in code; links created before this field were migrated as `child`.
- A user is at most one patient and a patient is at most one user: a second `self` link for either returns 409, also enforced by partial unique indexes.
- `PUT /patients/{patient_id}/users/{user_id}` takes `{"relationship": ...}`; repeating it changes the relationship. The association listings return it.
- Removing an association does not delete the patient or the user.
- Deleting a patient or user automatically removes their associations.

### Administrative Endpoints

| Method | Endpoint                                 | Description                    |
| ------ | ---------------------------------------- | ------------------------------ |
| POST   | `/patients`                              | Register a patient             |
| GET    | `/patients`                              | List patients                  |
| GET    | `/patients/{patient_id}`                 | Retrieve a patient             |
| PUT    | `/patients/{patient_id}`                 | Update a patient               |
| PATCH  | `/patients/{patient_id}`                 | Partially update a patient     |
| DELETE | `/patients/{patient_id}`                 | Delete a patient               |
| PUT    | `/patients/{patient_id}/users/{user_id}` | Associate a caregiver          |
| DELETE | `/patients/{patient_id}/users/{user_id}` | Remove a caregiver association |
| GET    | `/patients/{patient_id}/users`           | List associated caregivers     |
| GET    | `/users/{user_id}/patients`              | List associated patients       |

All endpoints require administrator authentication.

### Registration Workflow

1. Access the Swagger UI of the corresponding environment.
2. Authenticate as an administrator using `POST /auth`.
3. Register a patient using `POST /patients`, with the user to link and the relationship.
4. Retrieve existing users using `GET /users`.
5. Associate other caregivers using `PUT /patients/{patient_id}/users/{user_id}` with their `relationship`.
6. Verify the associations using the corresponding GET endpoints.

Patient records and caregiver associations are stored independently in each environment's database.

Patient registration is currently administrative only. Patient profiles, conversation context integration, and registration through Telegram are outside the scope of this implementation.

## Clinical Conditions

Administrators maintain a catalog of clinical conditions (`/clinical-conditions`, admin page "Condições"). Each row is one code of one classification (`system` and `code`, unique together), with name, abbreviation, category, active flag, and a `guidance` field: reference text written for the language model, with its `guidance_source`.

The same condition in CID-10 and CID-11 is two rows, so a patient can be linked to the code each external system uses. The code system is stored as text and validated in code, so a new classification (such as a future CID-12) needs no migration.

Categories live in their own table, managed under `/clinical-conditions/categories`. A category in use by a condition cannot be deleted.

Seed the categories and the most common conditions (TEA, TDAH, TOD, intellectual disability) with:

```bash
uv run python -m scripts.seed_clinical_conditions
```

The seed only creates missing categories and codes and never overwrites existing ones. TEA and TDAH guidance summarizes public-domain NIMH publications; TOD guidance summarizes CDC and MedlinePlus; intellectual disability guidance summarizes a CC BY 4.0 BCcampus open textbook and MedlinePlus.

### Patient Conditions

A patient can be associated with one or more clinical conditions (`GET /patients/{id}/conditions`, `PUT/DELETE /patients/{id}/conditions/{condition_id}`, card "Condições" on the patient page). Each association stores the user who made it (`created_by`) and when (`created_at`); associating an existing pair again keeps the original record. Only active conditions can be associated, and a condition associated with a patient cannot be deleted.

The routes are admin-only for now. Access rules live in `PatientConditionService`: an administrator manages any patient and a user linked to the patient manages that patient's conditions, so user-facing entry points can reuse the service as is.

## Telegram Integration

The Telegram integration supports:

- Private conversations with the bot.
- Account linking and user authorization.
- Incoming text and voice messages.
- Audio transcription using Google Gemini.
- Conversation history and context preservation.
- Text responses to incoming text messages.
- Voice responses with accompanying text for normal agent replies to incoming voice messages.
- Text-only responses for commands and processing errors.
- Text fallback when audio synthesis or conversion fails before delivery.

### Incoming Voice Message Limits

| Parameter                       | Default     |
| ------------------------------- | ----------- |
| Audio format                    | OGG/Opus    |
| Maximum file size               | 5 MiB       |
| Maximum duration                | 300 seconds |
| Download timeout                | 30 seconds  |
| Transcription timeout per model | 60 seconds  |
| Total transcription timeout     | 180 seconds |
| Chat timeout per model          | 60 seconds  |
| Total chat timeout              | 180 seconds |

Audio attachments, documents, and videos are not supported.

Audio files are processed in memory without permanent audio storage. Transcriptions are stored as text in the conversation history.

### Outgoing Voice Responses

The backend synthesizes speech using Google Gemini and converts WAV audio to OGG/Opus using FFmpeg. Audio is processed in memory; the conversation history and SQS response payloads remain textual.

| Parameter                         | Default                 |
| --------------------------------- | ----------------------- |
| Output format                     | OGG/Opus, mono, 32 kbps |
| Maximum synthesis input           | 4096 characters         |
| Maximum file size                 | 5 MiB                   |
| Maximum duration                  | 300 seconds             |
| Synthesis timeout per model       | 30 seconds              |
| Total synthesis timeout           | 60 seconds              |
| Conversion timeout                | 10 seconds              |
| Lambda Send API timeout           | 80 seconds              |
| Lambda Send timeout               | 120 seconds             |
| Outbound queue visibility timeout | 720 seconds             |

The Lambda Send function calls the internal `POST /audio/synthesize` endpoint using the `X-Channel-API-Key` header. The request is JSON with a `text` field, and a successful response contains binary `audio/ogg`. Invalid input returns 422, invalid authentication returns 401, synthesis or conversion failures return 502, and processing timeouts return 504.

Voice responses include the original text as a caption when it fits within 1024 UTF-16 code units. Longer text is sent separately, split into messages of at most 4096 UTF-16 code units. If synthesis fails, the response is delivered as text instead. Telegram delivery failures are retried through SQS; occasional duplicate or partially repeated deliveries are possible.

The synthesis limits are provisional pending validation with longer responses.

## AI Configuration

Chat, transcription, and speech synthesis use independent, ordered lists of Gemini models:

- `GEMINI_CHAT_MODELS`
- `GEMINI_TRANSCRIPTION_MODELS`
- `GEMINI_TTS_MODELS`

The first model is the primary model. Subsequent models are fallback options.

Speech synthesis defaults to `gemini-3.8-flash-tts` with `gemini-3.8-flash-lite-tts` as fallback, using the `Charon` voice configured through `GEMINI_TTS_VOICE`.

See `backend/.env.example` for available environment variables and default processing limits.

## Tests

Run from `backend/`.

PostgreSQL is the only database, in tests too: both suites start a disposable Postgres with testcontainers (`tests/conftest.py`), so they need a Docker daemon.

- `tests/unit`: no network calls or Gemini. The schema is created from the models once per run and every table is emptied after each test. Default target of `uv run pytest`.
- `tests/integration`: real FastAPI app through HTTP, the Postgres with migrations applied, real Gemini calls from `backend/.env.test`, and responses graded with pydantic-evals (deterministic evaluators plus a Gemini `LLMJudge`).

```bash
uv run pytest --docker-host ssh://<user>@192.168.1.9
uv run pytest tests/integration -s --docker-host ssh://<user>@192.168.1.9
```

`--docker-host` (or `NASC_TEST_DOCKER_HOST`) selects the Docker daemon; without it the local Docker is used. SSH hosts need key-based login, and the notebook must accept connections on the random port published for Postgres. `--judge-model` (or `NASC_TEST_JUDGE_MODEL`, default `gemini-3.8-flash`) selects the grading model. Unit and integration suites must run in separate commands because the app reads settings at import time.

## Infrastructure

AWS infrastructure is managed through Terraform using reusable modules and independent environment configurations.

### Directory Structure

```text
infra/
├── bootstrap/
├── modules/
│   └── common/
├── dev/
├── test/
└── prod/

deploy/
└── common/
```

- `bootstrap`: shared infrastructure, Terraform state storage, ECR repository, IAM provisioning roles, OIDC integration, and permissions boundaries.
- `modules/common`: reusable application infrastructure.
- `dev`: development environment configuration.
- `test`: testing environment configuration.
- `prod`: production environment configuration, not yet provisioned.
- `deploy/common`: reusable deployment scripts and Docker Compose configuration.

### Environments

| Environment | Purpose                            | VPC CIDR      | Status          |
| ----------- | ---------------------------------- | ------------- | --------------- |
| `dev`       | Development and initial validation | `10.0.0.0/16` | Active          |
| `test`      | Functional testing and acceptance  | `10.1.0.0/16` | Active          |
| `prod`      | Production                         | `10.2.0.0/16` | Not provisioned |

Each provisioned environment has its own:

- VPC, subnets, route tables, and security groups.
- EC2 instance running the FastAPI application.
- RDS PostgreSQL database.
- Lambda functions for receiving, processing, and sending Telegram messages.
- SQS FIFO queues and dead-letter queues.
- API Gateway and Telegram webhook.
- Telegram bot and account associations.
- Secrets Manager secret.
- IAM execution and provisioning roles.
- Terraform state and state lock.

The ECR repository, Terraform state bucket, and administrative infrastructure are shared.

### Application Architecture

```mermaid
flowchart TD
    Telegram[Telegram Bot]
    Gateway[API Gateway]
    Receive[Receive Lambda]
    Inbound[Inbound SQS]
    Process[Process Lambda]
    Backend[FastAPI on EC2]
    Database[(PostgreSQL RDS)]
    Gemini[Google Gemini]
    Outbound[Outbound SQS]
    Send[Send Lambda]

    Telegram --> Gateway
    Gateway --> Receive
    Receive --> Inbound
    Inbound --> Process
    Process <--> Backend
    Backend <--> Database
    Backend <--> Gemini
    Process --> Outbound
    Outbound --> Send
    Send <-->|Audio synthesis| Backend
    Send --> Telegram
```

This architecture is independently provisioned for each active environment. The Process and Send Lambdas use the private subnet and existing EC2 NAT routing. The Send Lambda requests audio from the private FastAPI endpoint only for voice responses.

### Terraform State

Terraform state is stored in a shared S3 bucket with versioning and state locking enabled.

Each environment uses an independent state key:

| Configuration | State key                     |
| ------------- | ----------------------------- |
| Bootstrap     | `bootstrap/terraform.tfstate` |
| Development   | `dev/terraform.tfstate`       |
| Testing       | `test/terraform.tfstate`      |
| Production    | `prod/terraform.tfstate`      |

Environment-specific IAM policies restrict access to the corresponding application state and lock files.

## Deployment

Application and infrastructure deployments are managed through GitHub Actions.

### Workflows

| Workflow        | Purpose                                       |
| --------------- | --------------------------------------------- |
| `dev.yml`       | Automated development deployment              |
| `test.yml`      | Manual promotion from development to testing  |
| `terraform.yml` | Reusable infrastructure provisioning workflow |
| `deploy.yml`    | Reusable application deployment workflow      |

### Development Deployment

Relevant changes merged into the `main` branch automatically trigger the Development workflow.

The workflow:

1. Detects infrastructure and application changes.
2. Builds Lambda deployment packages when infrastructure provisioning is required.
3. Plans and applies Terraform changes when required.
4. Builds or reuses the backend Docker image associated with the commit SHA.
5. Stores new backend images in the shared ECR repository.
6. Deploys the application to the development EC2 instance.
7. Executes database migrations.
8. Verifies application health.

### Promotion to Testing

Testing deployments are manually triggered using a commit SHA that has already been successfully deployed to development.

```mermaid
flowchart TD
    Main[Merge into main]
    Dev[Development Deployment]
    Validation{Development Validation}
    Promotion[Manual Promotion]
    Verify[Verify SHA and Deployment]
    Terraform[Testing Infrastructure]
    Deploy[Testing Application Deployment]
    Health[Health Check]
    Test[Testing Environment]

    Main --> Dev
    Dev --> Validation
    Validation -->|Approved| Promotion
    Promotion --> Verify
    Verify --> Terraform
    Terraform --> Deploy
    Deploy --> Health
    Health --> Test
```

To promote a version:

1. Open the repository's GitHub Actions page.
2. Select the **Development** workflow.
3. Identify the full commit SHA of a successfully deployed and functionally validated version.
4. Select the **Testing** workflow.
5. Click **Run workflow**.
6. Select the `main` branch.
7. Enter the commit SHA in the `source_sha` field.
8. Run the workflow and monitor its execution.

The Testing workflow verifies that the selected commit has a successful development deployment before provisioning infrastructure or deploying the application.

The backend Docker image is reused from ECR without rebuilding it. Lambda packages are rebuilt from the selected commit SHA.

The shared ECR repository uses immutable image tags to prevent existing tags from being overwritten.

Functional approval is performed manually before promotion. The automated validation verifies deployment success.

### Rollback

A previously deployed development version can be promoted again to testing using its original commit SHA, provided that:

- Its backend image remains available in ECR.
- The commit contains a compatible testing infrastructure configuration.
- Its infrastructure and application versions remain compatible with the current environment.
- Its application version is compatible with the current database schema.

Database migrations are not automatically reversed during rollback.

Infrastructure changes must be reviewed before promoting an older version because Terraform may modify, replace, or remove resources.

Database backups and explicit migration rollback procedures may be required.

## Environment Configuration

### GitHub Environments

Each active environment has its own GitHub Environment and environment-specific variables.

| Variable                      | Purpose                                    |
| ----------------------------- | ------------------------------------------ |
| `AWS_ROLE_ARN`                | Environment-specific AWS provisioning role |
| `AWS_REGION`                  | AWS deployment region                      |
| `GEMINI_CHAT_MODELS`          | Ordered list of chat models                |
| `GEMINI_TRANSCRIPTION_MODELS` | Ordered list of transcription models       |
| `GEMINI_TTS_MODELS`           | Ordered list of speech synthesis models    |
| `GEMINI_TTS_VOICE`            | Speech synthesis voice                     |

GitHub Actions authenticates with AWS through OIDC, without requiring permanent AWS access keys in GitHub Secrets.

### AWS Secrets Manager

Sensitive application configuration is stored independently for each environment.

| Environment | Secret name               |
| ----------- | ------------------------- |
| Development | `nasc/dev/app`            |
| Testing     | `nasc/test/app`           |
| Production  | `nasc/prod/app` (planned) |

Each active environment requires the following secret keys:

| Key                                 | Purpose                             |
| ----------------------------------- | ----------------------------------- |
| `DB_PASSWORD`                       | PostgreSQL password                 |
| `JWT_SECRET_KEY`                    | JWT signing key                     |
| `TELEGRAM_BOT_TOKEN`                | Telegram bot authentication         |
| `TELEGRAM_BOT_USERNAME`             | Telegram bot username               |
| `TELEGRAM_WEBHOOK_SECRET`           | Telegram webhook authentication     |
| `GEMINI_API_KEY`                    | Google Gemini authentication        |
| `CHANNEL_API_KEY`                   | Internal channel API authentication |
| `CHANNEL_LINK_TOKEN_EXPIRE_MINUTES` | Account linking token expiration    |

Authentication credentials and Telegram bot tokens must not be shared between environments.

### Telegram Configuration

Each environment requires a dedicated Telegram bot.

After provisioning an environment:

1. Create a bot using BotFather.
2. Configure the bot token, username, and webhook secret in AWS Secrets Manager.
3. Retrieve the environment's `telegram_webhook_url` Terraform output.
4. Register the webhook through the Telegram Bot API using the corresponding webhook secret.
5. Create the initial application administrator.
6. Link authorized application users to their Telegram accounts.

The same Telegram account may be independently linked to different environment-specific bots without sharing conversation history or account associations.

### Initial Administrator

Connect to the corresponding EC2 instance through AWS Systems Manager and execute:

```bash
sudo docker exec -it nasc-backend python -m scripts.bootstrap_admin
```

The script prompts for the administrator's email and password.

To create a sample patient linked to the oldest administrator (it skips a patient that already exists):

```bash
uv run python -m scripts.seed_patients
```

Administrators and application users are stored independently in each environment's database.

### Remote API Access

The FastAPI application can be accessed through AWS Systems Manager port forwarding without exposing its application port directly to the public internet.

Development:

```bash
aws ssm start-session \
  --target DEV_INSTANCE_ID \
  --document-name AWS-StartPortForwardingSession \
  --parameters portNumber=8000,localPortNumber=8001 \
  --region us-east-2
```

Testing:

```bash
aws ssm start-session \
  --target TEST_INSTANCE_ID \
  --document-name AWS-StartPortForwardingSession \
  --parameters portNumber=8000,localPortNumber=8002 \
  --region us-east-2
```

Replace the instance ID placeholders with the corresponding Terraform `ec2_instance_id` outputs and use an authorized AWS identity.

| Environment | Swagger UI                 |
| ----------- | -------------------------- |
| Development | http://localhost:8001/docs |
| Testing     | http://localhost:8002/docs |

Local port numbers may be adjusted as needed.

## Security and Environment Isolation

The current MVP uses a single AWS account with environment isolation implemented through:

- Independent VPCs and security groups.
- Independent databases and application resources.
- Environment-specific resource names and tags.
- Independent Terraform states.
- Environment-specific IAM provisioning and execution roles.
- IAM permissions boundaries.
- Independent application credentials and Telegram bots.
- GitHub Environment deployment restrictions.

Application data, account associations, conversation history, and message processing queues are isolated between environments.

IAM isolation is partial because some AWS operations require broader permissions and administrative resources are shared.

Remote access credentials should follow the principle of least privilege. Administrative Terraform credentials must not be used for routine application access.

Separate AWS accounts are recommended before introducing a production environment that handles sensitive user data.

## Infrastructure Costs

Each active environment provisions independent application resources and therefore contributes to the overall AWS infrastructure cost.

The main cost categories include:

- EC2 instances and EBS volumes.
- RDS instances and database storage.
- Lambda invocations.
- API Gateway requests.
- SQS requests.
- Secrets Manager secrets.
- CloudWatch logs.
- ECR image storage.
- S3 Terraform state storage.
- Public IPv4 addresses and network data transfer.

Actual costs depend on resource configuration, usage, region, and available AWS credits.

Google Gemini usage is billed separately according to the applicable Google pricing and quotas.

An aggregate cost assessment should be completed before provisioning production.

## Current Status

- [x] Reusable Terraform infrastructure module.
- [x] Independent development and testing environments.
- [x] Automated development deployments.
- [x] Controlled promotion from development to testing.
- [x] Shared immutable backend image repository.
- [x] Independent Telegram integrations.
- [x] Development and testing functional validation.
- [x] Production infrastructure configuration.
- [x] Telegram voice response implementation.
- [ ] Voice response deployment and functional validation in development.
- [ ] Voice response promotion and validation in testing.
- [x] Administrative patient registration and caregiver association implementation.
- [ ] Patient registration deployment and functional validation in development.
- [ ] Patient registration promotion and validation in testing.
- [ ] Dedicated least-privilege credentials for routine remote access.
- [ ] Production security and infrastructure configuration review.
- [ ] Production provisioning.
