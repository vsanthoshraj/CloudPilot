# Run local apps from Projects

Sign in to [Projects](http://127.0.0.1:3100/projects) as a workspace owner or administrator. Open an existing project or use **Add new project** and **Create empty project** for an unlinked local repository.

1. Under **Local Docker**, choose **Connect computer**. Copy the one-time code. Keep it private.
2. On your own computer, right-click scripts\agent.ps1 in the CloudPilot folder and choose **Run with PowerShell**. Choose the root of a trusted Git clone. The folder must have a committed main branch. For GitHub projects the origin must match the connected repository. Only use a code from your own signed-in dashboard.
3. Paste the code into the hidden prompt within three minutes. Keep that window open. The agent prepares a separate develop worktree if needed and prints its path. It uses Git for Windows, uv, Python from the locked API project, Docker Desktop in Linux mode, and the local API on port 8100.
4. Choose **Deploy develop** or **Deploy main**. Open the running app from its card after the HTTP check passes. You can stop, rebuild, restart or roll back a running app under **Manage**. Stopped apps can be started again. A replacement gets a new local URL.
5. Edit the develop worktree in your preferred editor and commit. The dashboard detects local branch changes. Deploy the new revision and compare it with main. Use the existing pull request workflow for shared changes. No browser action in Local Docker merges or pushes Git commits.
6. Use **Deployment activity** for recent requests and outcomes. Disconnect there when finished. Stop apps first if you want them offline. Disconnecting ends control, but running containers and work already in progress can continue.

## Local choices and limits

The agent runs on the host and initiates requests to CloudPilot. It does not listen on a port. The dashboard cannot supply commands, host paths, credentials, Dockerfiles, network options or arbitrary container names. Source selection and dependency access belong to the person running the agent. Only use trusted repositories without secrets. Do not run arbitrary uploads. The existing folder upload remains a static preview.

For projects that need dependency installation or a different health endpoint, launch the agent from CloudPilot in PowerShell with reviewed options.

    .\scripts\agent.ps1 'C:\Projects\my-app' --allow-downloads --health /health

Without this option build steps run without outbound networking. Docker may still retrieve base images. A FastAPI service needs uvicorn in requirements.txt. The default probe is GET / and must return a 2xx response. Raw application output stays on the host. Use the local pair script for logs and statistics. See [demo and cleanup](college-demo.md).

## Recovery

- **Code expired** — request a fresh code. Codes are single-use. The agent credential lasts at most four hours, and depends on the associated login and role remaining valid.
- **Disconnected** — check the agent window and Docker Desktop. An inactive heartbeat disappears after 25 seconds. A command that reached the agent can finish after a disconnect. Check actual state before reissuing it.
- **Changed commit** — wait for the next local refresh and inspect the new SHA. Updating a remote GitHub branch does not update your local clone automatically.
- **Build failed** — inspect the agent terminal. Check the expected start command, port and health endpoint. Verify that the app runs as a non-root user with a read-only filesystem. The previous healthy container is retained if the replacement fails its check.
- **Manual snapshots** — Local branches remains available for comparing saved preview.json reports. A snapshot cannot control Docker.

## Security and deployment model

Only the pairing code is presented to the operator. The session token stays in agent memory. Redis stores hashed capability lookups, the workspace, project, repository, signed-in session, current heartbeat, one job and up to ten recent outcomes. The agent polls every four seconds and accepts only fixed actions and validated branch names and commit IDs. The server rechecks membership, project ownership, archival and session status before handing off work. The application serializes requests using the project row lock, a Redis pending job and the host pair lock. A claimed job is not automatically retried. A pending request expires in 25 seconds and the claimed job lease lasts ten minutes.

The local agent and app URLs are intended for a single-user development computer. Loopback URLs are reachable by other processes on that computer. Use the normal local Compose origin. No public ingress, paid cloud resources or database schema changes are required.

## Start both branches together

Run from the CloudPilot root with your own trusted single-app clone checked out on main.

    .\scripts\agent.ps1 'C:\Projects\my-app' --start-pair

After connection the agent builds missing slots. Existing slots, including stopped apps, are preserved. Edit the printed develop worktree, commit, choose Deploy develop and test its URL. Record the full tested SHA from the build output. For an operator-owned local demo only, use a second terminal after review.

    .\scripts\pair.ps1 'C:\Projects\my-app' promote --tested FULL_TESTED_SHA

This reuses the tested image and fast-forwards local main only after a healthy candidate and clean checkouts. No push occurs. Use pull requests for shared repositories.

## Campus Seats dashboard - 2026-12-26

For Campus Seats run .\scripts\agent.ps1 C:\Projects\campus-seats --campus --allow-downloads from CloudPilot with a trusted clone and a fresh pairing code. Both stacks use the reviewed profile. Older stacks without revision labels need campus-down before reconnecting. Commit supported frontend edits in the develop worktree. Choose Deploy develop when the new commit appears. Main stays read-only.
