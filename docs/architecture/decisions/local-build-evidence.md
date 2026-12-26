# Local preview evidence

### Local operator adapter, 2026-12-24

[Pair design and diagrams](../../development/college-report.md) describe a separate path for a trusted local clone. Git worktrees preserve edits. Docker builds run in disposable stages on the operator host. Per-app internal networks and loopback gateways isolate HTTP routing. The local browser reads a user-selected snapshot. It cannot invoke Docker or authorize releases. No source code executes in the API or queue worker. Web-imported and third-party repositories still require an isolated builder before automatic execution.

Accepted for the local preview on 2026-12-21.

```mermaid
flowchart LR
  Projects -->|Add new project| Wizard
  Wizard -->|authorize| GitHubApp
  GitHubApp -->|workspace and session bound callback| API
  API -->|user installation grants| RepositoryPicker
  RepositoryPicker -->|repository and branch| Wizard
  Wizard -->|branch| API
  API -->|resolve SHA| GitHub
  GitHub -->|tree and manifest at SHA| API
  API -->|reviewed SHA and plan| Wizard
  Wizard -->|ref and reviewed SHA| Guard
  Guard -->|branch changed| ReviewAgain
  Guard -->|authorized active preview and matching SHA| Archive
  Guard -->|rehearsal only| LocalQueue
  Projects -->|Preview HTML at release SHA| Snapshot
  Snapshot -->|authenticated file requests| API
  Snapshot -->|filtered markup and local CSS| Sandbox
  Archive -->|pinned ZIP| Builder
  Builder -->|image ID and loopback mapping| Validate
  Validate -->|accepted evidence| LocalPreview
```

The wizard sends the reviewed SHA. Older API callers without that field receive a build of the commit resolved at dispatch. A project slug belongs to one workspace and cannot select another repository. The API checks project management permission before creating projects or environments. An existing local environment must be an active preview.

The optional builder scopes image tags and container names to deployment UUIDs. Image inspection must succeed and the preview must have a loopback port. The API returns stage summaries because raw build output is controlled by repository authors. A local image ID is distinct from a registry manifest digest. Neither a mapped port nor an image ID proves application health, scan completion or production eligibility.

On 2026-12-24 the web client gained a read-only snapshot for successful releases with a full Git commit and repository binding. Only an explicit click loads index.html and up to four distinct repository CSS paths through the authenticated file endpoint. All responses must match the requested path and commit. The browser reconstructs a limited set of elements and attributes in a sandboxed iframe with a restrictive content security policy. Scripts, forms, remote styles, images and fonts are unavailable. Missing CSS leaves the snapshot readable. No deployment status or build evidence changes.

The default stack provides no Docker socket to the service. Keep real customer builds disabled pending a disposable runtime with cleanup, egress controls, health verification and trusted scan evidence. The local scratch test only exercises OCI export and integrity verification.

## Private static delivery and branch review

Local decision, 2026-12-24. Use the existing project, preview environment, deployment and event records. No schema change. Uploads use a deterministic content digest and the folder label. GitHub imports use the exact reviewed SHA. The API handles bytes only. Customer JavaScript runs in the visiting browser.

```mermaid
flowchart LR
    Folder[Published folder] --> Validate[Validate paths, formats and sizes]
    GitHub[GitHub commit archive] --> Validate
    Validate --> Cache[Redis site with 15 minute TTL]
    Validate --> History[PostgreSQL deployment history]
    Developer[Signed-in developer] --> Grant[One-use access grant]
    Grant --> Host[Separate localhost subdomain]
    Cache --> Host
    Host --> Test[Developer opens site and reports testing]
    Test --> PR[GitHub develop to main pull request]
    PR --> Approval[Owner or admin checks tested SHA]
    Approval --> Merge[GitHub merge subject to repository rules]
```

Use http://127.0.0.1:3100 for CloudPilot. Every site gets its own random localhost subdomain on the API loopback port. Chromium exchanges a bearer fragment for a host-only HttpOnly cookie. Treat unused links as credentials. The preview URL alone after exchange grants no access. New grants require workspace preview permission. Existing access can last until expiry after logout, role removal or archival. Redis expiration limits access time, not physical deletion from persistence. Preview content must contain no secrets. Remote assets, service workers, framing and form submissions are blocked. Use trusted local test content only.

Success records file preparation. There is no compilation, malware scan, automatic application test, hosted production release or runtime health guarantee. Testing is self-reported. Review state is temporary and the PR remains on GitHub. GitHub repository rules must enforce checks and protect main outside CloudPilot. Live writes require the user's GitHub permissions and the App's Contents and Pull requests write permissions. See [Git references](https://docs.github.com/en/rest/git/refs) and [pull requests](https://docs.github.com/en/rest/pulls/pulls).

Ocean Cup required 7.5 MiB of static assets. Limit accepted GitHub archive entries to 12 MiB in total before extraction and keep the direct upload cap at 2 MiB. Files remain in memory and the temporary Redis cache.

## Operator-managed Pages release

An approved static production release uses a pinned public GitHub commit. Stage only accepted files in a fresh public directory. The generated Dockerfile and checksums remain outside that directory. The operator compares the served files with the staged files. Cloudflare never receives a developer preview or a Docker image in this workflow.

```mermaid
flowchart LR
    Main[Approved main SHA] --> Export[Filtered static export]
    Export --> Check[Temporary local Docker build and file checks]
    Check --> Publish[Approved Pages direct upload]
    Publish --> Verify[Compare files over HTTPS]
    Verify --> Register[Configure project ID, repository, host and SHA]
    Develop[develop] --> Private[Private local preview only]
```

The registration is operator-provided metadata. It does not poll Cloudflare, enable auto-deploy or mark a rehearsal as published. An archive action only affects the control plane. An actual public removal needs separate provider action. A repository change hides stale release metadata. No cloud credentials belong in the app or Git.

## Proposed multi-service extension

The [graduation plan](../../development/graduation-plan.md) describes a restricted profile for Campus Seats. Direct Compose verification is separate from control-plane release evidence.
