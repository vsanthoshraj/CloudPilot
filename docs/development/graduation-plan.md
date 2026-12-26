# CloudPilot graduation plan

## Decision

For the evaluation, run CloudPilot on the laptop with Docker Desktop. Use Orbit to demonstrate a static site and Campus Seats to demonstrate a three-tier system. Keep the local demo independent of internet availability. The first optional cloud step is a free static publication on Cloudflare Pages. A second optional step is a short EC2 demonstration of the reviewed Campus Seats release. Do not migrate the control plane or use any AWS service before separate approval.

## Demonstration projects

| Example | Stable version | Development change | How it runs today |
| --- | --- | --- | --- |
| [Orbit](https://github.com/prashanth9894/cloudpilot-grad-showcase) | Six sample exhibits with category filters | [Search by title, room or topic](https://github.com/prashanth9894/cloudpilot-grad-showcase/tree/develop) | Static folder upload, GitHub review or local pair runner |
| [Campus Seats](https://github.com/prashanth9894/cloudpilot-campus-seats) | Anonymous booking using Nginx, FastAPI and PostgreSQL | [My bookings only](https://github.com/prashanth9894/cloudpilot-campus-seats/tree/develop) | Two separate Docker Compose projects, one per branch |

The demos directory holds stable source copies. The GitHub repositories contain the branch histories. Use fresh clones in separate folders for durable edits. The current dashboard agent runs one app per slot. It cannot yet deploy arbitrary Compose repositories. Do not treat a static preview of the booking page as a working three-tier deployment.

## Target experience and acceptance criteria

1. **Public home.** Explain the three actions in one sentence. Import a project, preview changes and release a tested version. Show one primary sign-in action and a read-only example. Keep sample deployments distinct from user projects. The visitor should reach sign-in without knowing container terminology.
2. **Personal dashboard.** After sign-in, open Projects in the user's workspace. Show a single Add project action and cards with source, current revision, environment, last successful release and health. No projects from another account should appear, even with a copied URL.
3. **Source.** Accept a local static folder or a GitHub App repository and branch. For a local application needing execution, pair the trusted local Git clone. Do not upload .env files. Show the exact source SHA before a build. A public repository may still need to be added to the user's GitHub App installation.
4. **Analysis.** Detect static HTML first when there is no service manifest. For a multi-service project, inspect the service manifest before choosing a recipe. Show the browser entry point, API, database, volumes and health checks. Support one reviewed Campus Seats profile first. Refuse unknown or privileged manifests, host mounts, Docker sockets, host networking and host command overrides. Never pass an arbitrary uploaded Compose file to Docker.
5. **Deployment.** Build from a pinned revision in a disposable builder. Assign each workspace, project and branch separate resource names, data volumes, credentials and loopback ports. Keep only Nginx reachable. Run migrations and wait for database, API and application checks. Failures keep the previous healthy release online. A 200 response from a static index alone is insufficient.
6. **Review.** Compare main and develop side by side, make a change in the develop worktree, commit and retest. Block stale reviews and require a successful trusted check on the tested commit. The samples have no independent reviewer or CloudPilot workflow configured yet. Add a Compose-specific CI job before using the shared merge gate. Do not merge the sample features before the presentation.
7. **Release.** Promote reviewed application images. Never copy a development database into production. Require backward-compatible migrations and a tested recovery plan before release. Restoring an image does not undo database migrations. Only display Live after verifying the target URL.

## Architecture

~~~mermaid
flowchart LR
  Visitor --> Home --> SignIn --> Projects
  Projects --> Folder[Static folder]
  Projects --> GitHub[GitHub App and SHA]
  GitHub --> Inspect[Inspect source and manifest]
  Folder --> Local[Local static preview]
  Inspect --> Local
  Inspect --> Agent[Trusted local agent]
  Agent --> Single[Existing one-app runner]
  Agent -. proposed .-> Profile[Reviewed three-service profile]
  Profile --> Main[main network and volume]
  Profile --> Dev[develop network and volume]
  Dev --> Check[Health checks and independent review]
  Check -. approved release .-> Main
  Main -. optional .-> EC2[Temporary EC2 demo]
  Local -. optional .-> Pages[Static Pages site]
~~~

## Five-minute presentation

1. Start with the public product page and sign in. Explain that Google identifies the person and GitHub grants repository access.
2. Import demos/grad-showcase as a folder. Then show the GitHub repository and both Orbit branches. Search for 'seat' on develop. The original main page has only category filters.
3. Open both Campus Seats URLs. Reserve a seat on develop and check that the main database is unchanged. Use My bookings only to show the branch-specific change.
4. Restart the demo API and database and refresh after readiness. Show the saved booking. Explain the unique reservation key and row lock. Cancel the booking afterwards.
5. Finish with a failed candidate health check or stale commit rejection in the local runner. Demonstrate that the earlier version is still available. Describe the optional remote target clearly as planned work.

## Paired Campus Seats launcher

From CloudPilot use a trusted clone of the demo with both branches available. The local operator must allow downloads. Use a fresh clone for this workflow to keep it independent of existing manual Compose projects.

    .\scripts\pair.ps1 C:\Projects\campus-seats campus-init --allow-downloads

Open the two loopback addresses printed after health checks. Edit web/index.html, web/app.js or web/style.css in the printed develop worktree and commit. Rebuild only develop and use its newly printed URL.

    .\scripts\pair.ps1 C:\Projects\campus-seats campus-develop --allow-downloads

Re-running initialization preserves existing containers. To remove both stacks while retaining their volumes and passwords run the following.

    .\scripts\pair.ps1 C:\Projects\campus-seats campus-down

Keep branch credentials under the operator's .cloudpilot folder. This CLI profile checks both snapshots before initial launch. Service definitions, backend and build instructions come from the reviewed CloudPilot template. There is no automatic promotion, blue-green replacement or dashboard control for these stacks yet.

## Repeatable local start

Start CloudPilot from its repository root. In a separate parent directory for the demonstration clones, run these PowerShell commands once.

~~~powershell
git clone https://github.com/prashanth9894/cloudpilot-grad-showcase.git orbit
git clone https://github.com/prashanth9894/cloudpilot-campus-seats.git seats-main
git clone --branch develop https://github.com/prashanth9894/cloudpilot-campus-seats.git seats-dev
~~~

Use [agent pairing](local-agent.md) with orbit. For the booking application run the following from the clones' parent folder on a clean machine. If ports 8188 or 8189 are already in use, choose two unused ports instead.

~~~powershell
try {
    $env:COMPOSE_PROJECT_NAME = 'graduation-seats-main'
    $env:CAMPUS_PORT = '8188'
    .\seats-main\start.ps1
    $env:COMPOSE_PROJECT_NAME = 'graduation-seats-dev'
    $env:CAMPUS_PORT = '8189'
    .\seats-dev\start.ps1
} finally {
    Remove-Item Env:COMPOSE_PROJECT_NAME, Env:CAMPUS_PORT -ErrorAction SilentlyContinue
}
~~~

For cleanup use docker compose -p graduation-seats-main -f .\seats-main\compose.yaml down and the equivalent dev command. Retain the two .env files and volumes for later use. The commands create only local resources.

## Personal AWS account plan

The supplied screenshot shows $100 remaining and an April 19, 2027 credit expiration. Confirm the account plan, available services, actual balance, region and expiry before provisioning. A credit balance is not a spending cap. Do not rely on the four-hour Learner Lab shutdown in this account.

**Before approval** use only local testing. **After explicit approval** deploy only the synthetic, reviewed Campus Seats main version for a single timed session. Keep CloudPilot and develop on the laptop. Prebuild Linux amd64 images locally. Transfer the reviewed images and deployment definition to one Linux t3.small instance in us-east-1. Use Standard CPU credits, a 20 GB gp3 root disk set to delete on termination and a temporary IPv4 address. Verify memory and image size first. Keep SSH restricted to the presenter's IP. Use an SSH tunnel to the Nginx loopback port. No inbound database, API, Docker daemon or public app port. No domain is needed. This is a demonstration through a private tunnel. An always-public service would need separate authentication, HTTPS, backups and operations work.

| Illustrative item | Rate | Four hours | 730 hours |
| --- | ---: | ---: | ---: |
| Linux t3.small | $0.0208/hour | $0.0832 | $15.18 |
| One public IPv4 | $0.005/hour | $0.0200 | $3.65 |
| 20 GB gp3 | $0.08/GB-month | about $0.009 if deleted | $1.60 |
| Total | | about $0.11 | about $20.43 |

The estimate excludes taxes, data transfer, logs, backups and other services. Verify in the AWS calculator before approval. Target less than $1 gross for the first experiment and alert at $1 and $3 gross usage before credits. Alerts may be delayed. Set a shutdown timer, arrange termination on instance shutdown, and verify deletion of the instance, root volume and any allocated address. Stopping alone leaves disk charges. Keep only sample data on disposable storage. Avoid managed databases, NAT gateways, load balancers, persistent addresses and registries in this first trial.

References include [AWS credit rules](https://aws.amazon.com/free/free-tier-faqs/), [instance pricing](https://aws.amazon.com/ec2/pricing/on-demand/), [storage](https://aws.amazon.com/ebs/pricing/), [networking](https://aws.amazon.com/vpc/pricing/), [budget delays](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html) and [Cloudflare Pages limits](https://developers.cloudflare.com/pages/platform/limits/).
