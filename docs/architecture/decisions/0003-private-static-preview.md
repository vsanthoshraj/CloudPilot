# Private static previews for public repositories

Use a separate Pages hostname with only an access Worker deployed. Never upload the application files to a public fallback. Bind the CloudPilot project ID, repository, origin and hostname before enabling access. The GitHub source itself remains public.

```mermaid
sequenceDiagram
    Developer->>API: Open private site
    API->>API: Check project and preview permission
    API->>GitHub: Resolve develop with developer access
    API-->>Developer: Signed commit grant
    Developer->>Worker: POST grant within 45 seconds
    Worker-->>Developer: Redirect with secure HTTP-only cookie
    Developer->>Worker: Request static file
    Worker->>GitHub: Read public file at pinned SHA without credentials
```

Grants are bearer credentials. The handoff can be replayed within its acceptance window. Removing access prevents new grants but existing sessions can last ten minutes. Replace the Worker with a denial response for emergency shutdown. A private source repository requires a different retrieval mechanism.

Keep builds outside the API and Celery. The branch workflow uses a disposable GitHub runner. It builds a root Dockerfile or checks local HTML references and compares the static container response to index.html. The static release workflow publishes separately from the merged tree. It does not run the container in production.
