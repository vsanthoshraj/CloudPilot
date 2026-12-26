# Session-scoped local Docker agent

Accepted 2026-12-25 for trusted local development.

The interactive path now uses an outbound host agent. Only the operator can choose source directories and allow dependency downloads. Keep the snapshot reader for offline comparison. Never expose a Docker socket or host command listener.

```mermaid
sequenceDiagram
    actor Owner
    Owner->>Web: Connect computer
    Web->>API: Project, signed session and CSRF
    API-->>Web: Single-use code
    Owner->>Agent: Trusted Git root and code
    Agent->>API: Exchange code for session capability
    Agent->>API: Report local branch heads and health
    Web->>API: Request fixed action and local SHA
    API->>Redis: Store one pending action
    Agent->>API: Poll again
    API->>API: Recheck account, role and project
    API-->>Agent: Claim action once
    Agent->>Docker: Run pair tool against pinned commit
    Agent->>API: Report outcome and refreshed slots
    Web->>API: Read status and recent activity
```

The scope is a user session, organization, project and repository. Redis stores temporary state. Account audit events record connection and command requests. Runtime state on the host remains authoritative. Raw container output and source remain local. Disconnecting prevents new actions. It cannot cancel work already running.

The operator, Docker daemon and local clone are trusted. Untrusted uploads must not run here. Hosted previews and pull requests retain separate access checks. See the [operator guide](../../development/local-agent.md).

Operator-selected --start-pair initializes missing slots after connection. Promotion remains a local operator action outside the browser command set. Store edits in Git worktrees so replacing containers preserves the source.

## Paired Campus Seats launcher - 2026-12-25

The Campus Seats profile is operator-only. Use pinned Git inputs and stage approved template files in temporary folders. Keep secrets outside build contexts. Each branch owns its Compose project, internal networks and persistent volume. The agent cannot issue these commands.

## Campus Seats dashboard - 2026-12-26

The operator can opt in with --campus. The agent reports service health and the web revision label. The API and agent restrict Campus Seats commands to development builds. Main changes remain outside this workflow.
