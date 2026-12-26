# Product requirements

Owners and administrators can pair their own signed-in session and a trusted host repository to one active project. Support local main and develop actions from Projects. Check access, source revision and job ownership. Never accept a host path or arbitrary shell command from a browser. Keep offline reports read-only. The local operator chooses whether dependency installation can use the network.

For local college demonstrations, keep two branch environments on loopback. Source changes belong to the develop Git worktree. Build committed revisions, verify the candidate before replacement and reject stale promotion. The operator may fast-forward a local demo only with the tested SHA. Shared GitHub merges require independent review and a successful develop push check. See [requirements and evidence](../development/college-report.md).

Public pages must provide a keyboard-accessible route to Projects on desktop and mobile. Clearly distinguish sample data, local previews, hosted development and verified production. A merge action must not imply it records an independent review.

Local rehearsals must remain distinguishable from real releases. They must respect cancellation, expiry and project archival. Rollback must reuse a successful rehearsal from the same environment. Simulation success provides no evidence of a real build, scan or deployment.

An interrupted local rehearsal must resume from the last committed stage after worker restart. Each transition must appear once in the ordered event history. A cancelled rehearsal must remain cancelled.

## First experience

An anonymous visitor can read the product overview, follow a sample release and check local dependencies. The dashboard is a read-only example with no account privileges. There are no credential forms until real sign-in is available. The first authenticated release should take a developer from a permitted GitHub repository to a healthy preview and an explicitly promoted production release.

## User stories and acceptance criteria

The module IDs map to the [software specification](SRS.md). See [project status](../PROJECT_STATUS.md) for delivered work and outstanding live provider checks.

| ID | As a user, I want to… | Acceptance example |
| --- | --- | --- |
| 01 | assess CloudPilot before signing in | Landing page explains features and workflow. Documentation and dashboard links work on mobile and desktop. |
| 02 | sign in and control linked accounts | Google identity creates one account. I can edit my profile, disconnect a provider safely, sign out or revoke another session. |
| 03 | collaborate without exposing other workspaces | A new user gets a personal workspace. Invites to registered accounts appear in the recipient’s workspace inbox and expire in seven days. The last owner cannot be removed and a viewer cannot write. |
| 04 | diagnose deployment performance | Select a project and status, inspect a failed release and reset an empty result. Health distinguishes real checks from sample data. Eventually show utilization and authorized actions. |
| 05 | connect only selected repositories | GitHub App shows permitted private and public repos and branches. A duplicate signed delivery triggers one job. |
| 06 | configure a project once | Create and edit an owned project, set environment options and archive it. Archived projects reject new work. |
| 07 | review build assumptions | For Node.js, React, Next.js, Python, FastAPI and existing Dockerfiles, show detected settings and explicitly report unsupported inputs. |
| 08 | obtain a reproducible image | Review generated or validated instructions. Isolated build emits logs, scan result and immutable digest. Failed policy blocks promotion. |
| 09 | track and control deployment | Jobs expose progress, retries and cancellation. Timeout produces an actionable failure and redelivery cannot duplicate resources. |
| 10 | test changes safely | An expiring branch preview has its own URL and configuration. Production changes only after authorized manual promotion. |
| 11 | choose affordable capacity | Workload, CPU, memory, assumptions, cost and budget conflicts are explained without a paid AI service. |
| 12 | monitor a running app | Authorized users see build and runtime logs, CPU, memory, availability, duration and errors with timestamps and missing-data indicators. |
| 13 | recover a service | Choose an earlier verified digest for the same environment, confirm the action, verify health and retain history. |
| 14 | manage secrets | Authorized users can rotate a masked, encrypted environment secret. Plaintext never appears in reads, logs or audit records. |
| 15 | know who changed production | Success and failure notifications are deduplicated. Membership, security and deployment actions have an audit trail. |
| 16 | expand commercially later | Billing and plan enforcement stay outside the initial release. |

## Experience rules

Successful repository releases with a full Git commit should offer an on-demand static snapshot. Keep it separate from published previews, use the exact release commit for every file, and report missing styles without blocking the available HTML.

Projects opens on a searchable list. Add new project guides the user through GitHub authorization, repository selection, then branch and build review. The customer never enters installation numbers, client IDs or secrets. Unavailable repositories, missing commits and stale reviews need actionable messages. A rehearsal must be labeled before submission. Empty project creation remains available separately.

Repository review must identify the exact commit used for analysis, file previews and downloads. When the branch moves after review, the wizard must require a fresh review before building. Only an active preview in the authorized workspace may receive a local build. The control plane must reject incomplete builder evidence.

Use original graphics and accessible, responsive controls. Show progress, failure, unavailable capabilities and empty data honestly. All visible actions must work. Confirm destructive mutations. Require authentication, server-side permissions and auditability before connecting real data.

## Developer workflow

Open Projects on a searchable list. Support keyboard selection, dropping a published folder, choosing a folder, selecting a single HTML file or importing from GitHub. Require index.html at the root for local static delivery. Show a private URL with working relative assets. Keep manual environment setup and rehearsals secondary.

For a connected project, preview develop and offer explicit creation from main when missing. Only authorized developers or managers may open the temporary preview. Require testing confirmation before requesting review. Validate repository, branches and tested commit before owner or admin approval. Refuse stale reviews. A successful merge alone must never imply publication.

GitHub static previews accept up to 200 supported files totaling 12 MiB, including asset names with spaces and parentheses. Browser uploads retain the separate 2 MiB cap.

## Hosting and project management

Authenticated workspace pages share a sidebar and highlight the current section. Move archived projects to Trash. Owners and admins can restore a project in its own workspace. Neither operation changes the published site. Show a configured production link only for the matching project ID and repository.

Keep static deployment separate from Docker builds. Expose advanced settings on GitHub import and let project users inspect and download the recipe for the current branch. Label a rehearsal before and during submission. A downloaded Dockerfile must retain its exact name.

For an explicitly configured public repository, let authorized developers open the current develop commit on a stable private hostname. Anonymous requests must fail for every path. Keep production separate and require a reviewed, successfully checked develop commit merged into main before automatic publication.

## Graduation acceptance target (planned)

Import Orbit and Campus Seats from a local folder or GitHub. Detect the approved three-tier profile before static HTML. Show separate healthy main and develop URLs. A develop booking must leave main unchanged. Require the reviewed revision to match passing checks before promotion. See the [plan](../development/graduation-plan.md).

Local single-app development pairs must preserve main while editing develop. Require explicit approval of a healthy tested SHA and clean checkouts before local fast-forward promotion.

## Paired Campus Seats launcher - 2026-12-25

Campus Seats local acceptance requires independent web, API and PostgreSQL services per branch. Reject unreviewed manifests before startup, retain branch data on rebuild and leave main untouched by development changes.

## Campus Seats dashboard - 2026-12-26

For Campus Seats show branch-specific web, API and database health. Require healthy services and a known deployed commit for preview links. Restrict dashboard rebuilds to develop.
