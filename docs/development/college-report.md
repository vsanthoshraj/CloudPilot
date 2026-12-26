# CloudPilot · Local application deployment with branch previews

**December 25 update.** The [local agent](local-agent.md) now connects a trusted operator's repository to Projects for authenticated deployment commands. The original offline snapshot design and test results below describe the preceding milestone. See [updated sequence](../architecture/decisions/0004-local-agent.md) and [current evidence](../PROJECT_STATUS.md).

## Abstract

A developer needs to test a feature without disturbing a working application. CloudPilot uses Git worktrees to separate source changes, Docker images to preserve tested application versions, and HTTP checks to decide when a candidate can replace a running container. The local prototype supports one trusted operator on a development computer. It complements the existing authenticated GitHub and static preview workflows.

## Software requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| F1 | Build two branches from separate commits | Both endpoints respond simultaneously with distinct content |
| F2 | Keep uncommitted edits outside running containers | Git object export test excludes the working copy |
| F3 | Preserve the old version on failed readiness | A missing FastAPI endpoint fails the candidate without changing the running URL |
| F4 | Promote the tested image only | An incorrect SHA fails, a matching SHA permits a local fast-forward |
| F5 | Restore a previous image | Main returns the earlier static page after rollback |
| F6 | Inspect deployment evidence | Browser shows branch, SHA, image ID, framework and timestamp from validated JSON |
| F7 | Keep GitHub approval separate | Mocked tests block missing, stale, dismissed or author approval and unsuccessful checks |
| N1 | Bound resource consumption | Each app has 384 MiB, half a CPU, a PID limit and a read-only filesystem |
| N2 | Keep demonstration local | Loopback publishing, separate internal networks, no cloud credentials |
| N3 | Preserve accessibility | Browser tests cover keyboard access, invalid snapshots and mobile layout |

## Use cases

```mermaid
flowchart LR
  Operator --> Init([Create branch environments])
  Developer --> Edit([Edit develop worktree])
  Developer --> Test([Test a specific commit])
  Operator --> Promote([Fast-forward local main])
  Operator --> Recover([Roll back running image])
  Reviewer --> Review([Review shared GitHub PR])
  Maintainer --> Merge([Request approved GitHub merge])
```

## Data flow and trust boundaries

```mermaid
flowchart LR
  Git[Local Git refs] -->|Committed blobs| CLI[Operator CLI]
  CLI -->|Filtered tar and recipe| Build[Docker build stages]
  Build --> Images[(Local images)]
  Images --> Main[Main app]
  Images --> Dev[Develop app]
  Browser -->|Loopback| G1[Main gateway] --> Main
  Browser -->|Loopback| G2[Develop gateway] --> Dev
  CLI --> State[(Private state.json)]
  CLI -->|preview.json| Browser
  Browser -->|Separate authenticated workflow| API[CloudPilot API]
  API --> DB[(PostgreSQL)]
  API --> GitHub
```

The CLI imports the existing analyzer and recipe policy. FastAPI and Celery never receive the Docker socket. Each branch has a dedicated nginx gateway because Docker Desktop withheld published ports on internal-only networks. Only the gateway joins a second network. A new candidate temporarily adds another app and gateway. No database schema changes are needed.

## Logical data model

```mermaid
erDiagram
  ORGANIZATION ||--o{ PROJECT : owns
  PROJECT ||--o{ ENVIRONMENT : contains
  ENVIRONMENT ||--o{ DEPLOYMENT : tracks
  DEPLOYMENT ||--o{ RELEASE_EVENT : records
  LOCAL_PAIR ||--o{ BRANCH_SLOT : has
  BRANCH_SLOT ||--o{ LOCAL_RELEASE : current_and_previous
  LOCAL_RELEASE }o--|| IMAGE : references
```

The last three relationships are local file and Docker concepts. A snapshot is user-supplied evidence. It has no authority to modify PostgreSQL, merge code or initiate a build.

## Promotion sequence

```mermaid
sequenceDiagram
  actor User
  User->>CLI: Promote with tested SHA
  CLI->>Git: Check develop and clean main
  CLI->>Develop: Probe tested deployment
  CLI->>Docker: Start candidate from tested image ID
  CLI->>Candidate: Probe health endpoint
  alt Healthy and refs match
    CLI->>Git: Fast-forward main only
    CLI->>CLI: Write release state
    CLI->>Docker: Remove previous running instance
  else Failed or stale
    CLI->>Docker: Remove candidate
    CLI-->>User: Keep existing main
  end
```

## Evaluation

The Windows Docker Desktop exercise ran an HTML page alongside FastAPI, then repeated promotion and rollback with a Node HTTP endpoint. The FastAPI fixture used fastapi==0.115.12 and uvicorn==0.34.2 in requirements.txt and this main.py file.

```python
from fastapi import FastAPI
app = FastAPI()

@app.get("/")
def hello():
    return {"branch": "feature"}
```

All 141 API tests passed at 89.50% coverage. Three additional pair tests, 31 web unit tests and 26 browser checks passed. Browser fixtures include malformed links and failed private launches. Chromium also loaded the real main and develop responses. These checks establish the demonstrated behavior on this computer. They do not establish scalability, penetration resistance or third-party production availability.

## Limitations and future work

Git and Docker state are separate. A machine crash after Git fast-forward and before local state replacement requires reconciliation. Static source must be sanitized because files may become accessible on the local site. Host-level Docker access belongs exclusively to the operator. BuildKit stages are disposable but share the local Docker daemon and cache. This design is for trusted code. Multitenant builds require stronger isolation, source scanning and signed evidence. Stable URLs, an authenticated command broker, live status streaming, multi-service databases and automatic GitHub push deployments remain future work.

## Viva preparation

- **Why two containers?** Each runs one version with separate process state and networking. Replacing develop leaves main serving its last successful release.
- **Why edit a worktree?** Containers are replaceable. A Git commit preserves edits and identifies the version tested.
- **Why keep both SHA and image ID?** The SHA names the source revision. The image ID identifies the built artifact including dependencies.
- **Is this blue-green deployment?** It uses candidate checks before replacement. Ports change, so this prototype does not provide seamless traffic switching.
- **Is local promotion an independent approval?** No. The operator confirms the tested SHA. Shared repository review uses the separate GitHub gate.
- **Why avoid AWS?** The demonstration requires only local Docker, Git and a browser. External hosting is outside the scope.
- **Does HTTP 200 prove correct behavior?** It verifies one endpoint. Functional tests and independent review cover other behavior.
