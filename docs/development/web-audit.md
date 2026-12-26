# CloudPilot web review and implementation plan

Reviewed on 2026-12-24. The primary task is to import a project, test a particular change privately and promote only the approved change. Keep the public demo as a secondary path.

## What was checked

Chromium loaded all nine routes on local Compose at 375 and 1440 pixels. All returned HTTP 200 with no document overflow in the signed-out baseline. Home, Docs, Analyze and Dashboard had no visible Projects link at 375 pixels. The review also covered the import, preview, build and release code. Authenticated fixtures cannot establish that live GitHub review, Cloudflare session expiry or production publishing works.

| Page | Finding | Change or next decision |
| --- | --- | --- |
| Home | Primary action went to examples and copy advertised AWS releases | Changed primary action to Projects. Keep the sample explicitly labeled. |
| Projects | Hosted and local previews had similar labels, different lifetimes and different review capabilities | Clarified labels and loading feedback. Next show commit, expiry, check result and review state together. |
| Activity | Workspace health and audit data need context when investigating one deploy | Link from a project to that project's filtered timeline. Preserve workspace and filters on Back. |
| Team settings | Operators need to know who can test and who can merge | Show effective permissions beside each role before saving. Test administrator and viewer boundaries against the API. |
| Account | Google identity and GitHub repository access are managed in different places | Show connection state and a link back to the correct workspace import flow. Keep repository grants workspace-specific. |
| Trash | Archive and restore affect project visibility independently of hosting | Show the published hostname and explain what stays online before archive. Verify restore cannot cross workspaces. |
| Analyze | A standalone manifest check does not tell users which commit was tested | Link results to the selected revision. Keep standalone analysis optional. |
| Docs | GitHub was described as planned | Added import, preview, review and publishing instructions. Add a short troubleshooting section for expired grants and missing permissions. |
| Dashboard | Public sample workspace could look like the destination after sign-in | Added a direct route to real projects. Retain sample labeling and read-only fixtures. |

## Delivery order

### 1. Protect the release path

The merge handler checks the pull request and commit, then calls GitHub. It relies on repository rules to prevent an unapproved merge. The later release workflow can block publication but cannot undo a merge. The new label accurately describes the action.

- First write API tests for missing, dismissed and stale approvals, pending or failed checks, wrong repository and changed branch head. Assert no merge request is sent for each failure.
- Require an independent current approval and successful trusted check on the tested SHA. Fail closed on unavailable evidence. Keep the SHA in the merge request and enforce the same rules on GitHub for merges outside CloudPilot.
- Verify private access with the signed-in project owner, an unauthorized member, an expired session and a direct anonymous URL. Test that a changed head requires retesting. Keep main untouched during verification.
- Exit when a controlled test PR passes only for its reviewed revision and the UI names the blocking condition.

### 2. Make Projects the deployment workspace

- Start with two choices, GitHub and folder. Keep manual creation and Docker settings under advanced controls. Preserve selection after GitHub authorization or a failed import. Handle empty repositories, missing index.html, oversized files and expired access inline.
- Show Development and Production together with branch, short SHA, last verified time and one primary action each. Keep secrets, rollback and environment editing behind contextual controls.
- Record the hosted commit opened for review. Require an explicit test confirmation, then allow a review request for that exact commit without reopening a local preview. Recheck access on the server.
- Exit when a keyboard user can import, open, recover from failure and request review on mobile and desktop without entering an installation ID or SHA.

### 3. Show real build and publish evidence

- Distinguish generated recipe, rehearsal, container check and verified release. Display the runner result and logs for the selected commit. Keep repository execution off the API and Celery worker.
- Check referenced CSS assets and nested paths in the static image. Test a broken image and failed Dockerfile. Keep the previous verified production link after failure.
- Replace manually registered production metadata with a verified release record tied to project, branch, SHA and URL. Use an idempotent event handler, an Alembic migration and isolated upgrade and downgrade tests. Verify the resulting URL before marking it live.
- Exit when a failed build cannot appear published and repeated or out-of-order delivery cannot overwrite the newest verified release.

### 4. Complete workspace management

Implement the Activity, Team settings, Account and Trash items in the table. Test session expiry during editing, permission changes, archive and restore, empty states, keyboard focus and narrow layouts. Run the full signed-in disposable suite before release. Retain standalone Analyze and sample Dashboard outside the main deployment flow.

## Release boundary

Use local Compose and disposable test data. No paid infrastructure is required for this plan. Ocean-Cup production remains on its current commit until environment configuration, independent review and a separately authorized merge. No hosted preview can make a public source repository private.
