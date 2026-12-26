# CloudPilot

CloudPilot is a local-first developer preview of a self-service application deployment platform. It aims to simplify repository onboarding, configuration review and release management for developers and small teams.

**Status: development preview (0.4.0, unreleased). Not production-ready.** Do not expose the local Compose stack to the internet or run untrusted workloads.

## What you can explore

- Guided GitHub repository and branch selection, commit-bound configuration review and local deployment rehearsals. Optional GitHub App configuration is required; end-to-end live import remains a verification gate.
- Project and environment management, simulated cancellation and rollback, and release event history.
- Optional Google sign-in, workspace membership, in-app invitations and session management. Live Google consent remains unverified.
- Sample public dashboard, dependency readiness checks and rule-based capacity recommendations.

Rehearsals simulate release stages without executing repository code. The optional builder has no host Docker socket and cannot build customer images with default configuration. Live deployment, isolated customer builds, production promotion and AWS provisioning remain pending.

Open [Projects](http://127.0.0.1:3100/projects) and choose **Add new project** for guided import, or **Create empty project** for manual setup. Operators should consult [GitHub App setup](docs/security/github-app.md).

## Local deployment workflows

Open [Projects](http://127.0.0.1:3100/projects), sign in and choose **Connect computer** in a project to run a trusted local repository. The [local agent guide](docs/development/local-agent.md) covers pairing, deploying main and develop, checking health and stopping containers.

For the two-container college demo run `.\scripts\demo-pair.ps1` and open the printed preview.json in [Local branches](http://127.0.0.1:3100/local). See the [walkthrough and local sharing guide](docs/development/college-demo.md), [report and diagrams](docs/development/college-report.md) and [offline presentation](docs/development/college-slides.html). This operator-only path uses real Docker containers for trusted local Git repositories. It is separate from the web import rehearsal and hosted sites.

Start in [Projects](http://127.0.0.1:3100/projects) for your workspace. The [sample dashboard](http://127.0.0.1:3100/dashboard) is read-only. See the [web review and next improvements](docs/development/web-audit.md).

In a successful GitHub rehearsal, select **Preview HTML** beside **Events** to inspect the root `index.html` from that commit. The sandbox shows limited HTML, inline styles and up to four local stylesheets. It does not publish the site or run JavaScript.

Open [Projects](http://127.0.0.1:3100/projects) and select **Add new project** to import from GitHub. Choose a repository and branch, review the detected settings, then run a local rehearsal. **Create empty project** preserves the manual workflow. See [operator setup](docs/security/github-app.md) for the one-time GitHub App configuration.

The default Compose worker advances local deployment rehearsals automatically. These simulate release stages without running repository code. The optional builder has no host Docker socket and cannot build images with the default configuration. See [current verification and next steps](docs/PROJECT_STATUS.md).

CloudPilot is a local developer preview of a self-service deployment platform. Explore sample releases, switch between two sample workspaces and inspect live service readiness. The [account page](http://127.0.0.1:3100/account) supports optional Google sign-in, profile changes and session management. Signed-in users can [manage workspaces](http://127.0.0.1:3100/workspaces), invite registered colleagues and change roles. Invitations are delivered inside CloudPilot only. The public dashboard always uses sample data. GitHub import is available. Ocean-Cup has a separate GitHub Actions build check. General-purpose hosted builds and AWS deployment remain pending.

## Start on Windows

Install Git and Docker Desktop with Linux containers. Open PowerShell in this folder. The first build needs internet access for images and dependencies.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
Invoke-RestMethod http://127.0.0.1:8100/ready
```

Open the [landing page](http://127.0.0.1:3100), [dashboard](http://127.0.0.1:3100/dashboard), [tour](http://127.0.0.1:3100/docs) or [API documentation](http://127.0.0.1:8100/docs). Stop with `docker compose --profile test down`. Named data volumes persist. The default preview needs no AWS or Google credentials. See [Google sign-in setup](docs/security/authentication.md) for the optional provider integration.

## Repository map

| Path | Responsibility |
| --- | --- |
| apps/web | Next.js App Router, shared UI primitives, public examples and browser tests |
| apps/api | FastAPI service, SQLAlchemy schema, Alembic history, Python dependency lock and tests |
| apps/worker | Separate Celery process using the common Python image |
| infrastructure/docker | Python image targets for runtime and integration testing |
| infrastructure/terraform | Future AWS boundary with no provisionable configuration |
| scripts | Windows bootstrap |
| docs | Requirements, design, operation and project state |
| .github/workflows | CI checks, no deployments |

## Engineering handbook

Start with [project status](docs/PROJECT_STATUS.md), [Windows setup](docs/development/windows.md), [tests](docs/development/testing.md), [contributing](CONTRIBUTING.md) and [changelog](CHANGELOG.md).

- [Business goals](docs/requirements/BRD.md), [product requirements](docs/requirements/PRD.md), [software specification](docs/requirements/SRS.md), [phase gates](docs/roadmap.md)
- [System architecture](docs/architecture/system.md), [data model](docs/architecture/database.md), [implementation design](docs/architecture/design.md), [decisions](docs/architecture/decisions/0001-local-first.md)
- [Design system](docs/development/design-system.md), [API contract](docs/api/README.md), [identity flow](docs/security/authentication.md), [threat model](docs/security/threat-model.md), [release checklist](docs/operations/release.md)

See the [graduation demo and hosting plan](docs/development/graduation-plan.md) for the two example repositories and local walkthrough.

## Community and security

- [Contributing](CONTRIBUTING.md)
- [Community standards](CODE_OF_CONDUCT.md)
- [Security reporting](SECURITY.md)
- [Public readiness roadmap](docs/community-roadmap.md)
- [Engineering verification history](docs/PROJECT_STATUS.md)

## Licensing

A repository license is pending maintainer review. Public visibility alone does not grant permission to redistribute or reuse the code.
