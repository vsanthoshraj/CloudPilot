# CloudPilot college demonstration and local sharing guide

For live controls, create an empty CloudPilot project and use the [agent setup](local-agent.md) with the disposable demo repository printed below. The snapshot flow is an optional offline alternative.

## Start with a working example

Use Windows PowerShell with Docker Desktop running Linux containers, Git, uv and CloudPilot Compose. From the CloudPilot root run

```powershell
.\scripts\demo-pair.ps1
```

Each run makes a fresh repository under the Windows temporary directory. Copy the printed repository path and preview.json path. The demo needs Docker base images. The first run may download them. No cloud hosting account is needed. Open [Local branches](http://127.0.0.1:3100/local), select **Open snapshot**, then choose preview.json. Files are read in the browser. Main opens a static page. Develop opens a Node endpoint. Refresh it to see the changing time.

## Use your own application

1. Use a separate trusted local Git clone checked out on main. For a downloaded ZIP, extract it outside CloudPilot, inspect all files, exclude credentials and initialize a new Git repository with a main commit. Never initialize a repository containing a .git directory supplied by someone else.
2. Choose the application root with index.html, requirements.txt, package.json plus package-lock.json, or an existing reviewed Dockerfile. FastAPI expects main.py exporting app and uvicorn installed. Node expects npm start listening on all interfaces. A custom Dockerfile should declare one EXPOSE port and run without root or persistent writes. Use a stateless app that returns HTTP 2xx at the health path.
3. From CloudPilot run the commands below. Adjust the path. Append --allow-downloads to init and build only if reviewed dependency installation needs networking. For a FastAPI app with a health endpoint add --health /health to both commands.

```powershell
$repo = 'C:\Projects\my-app'
.\scripts\pair.ps1 $repo init
git -C $repo worktree list
```

Init uses local develop when available, then origin/develop if already fetched, otherwise creates develop from main. It prints a separate editable worktree. No remote fetch, push or external publishing occurs. Only committed files enter the build. Dotfiles are omitted, including .dockerignore. Use a small sanitized project with no private files, dependency credentials or secrets. Both working trees must be trusted. The tool is unsuitable for arbitrary public uploads.

## Test, promote and recover

Edit the develop worktree in your editor and commit the changes there. Update only the development container.

```powershell
.\scripts\pair.ps1 $repo build develop
.\scripts\pair.ps1 $repo status
.\scripts\pair.ps1 $repo logs develop
.\scripts\pair.ps1 $repo stats develop
```

Open the fresh snapshot and confirm both versions. Compare the exact 40-character commit against your test notes. Check API behavior and error cases manually. A green HTTP check only proves that one endpoint responded. The following operator action changes the local main branch. Use it only for a disposable or personally owned local repository. Shared repositories should use an independently reviewed GitHub PR instead.

```powershell
.\scripts\pair.ps1 $repo promote --tested FULL_TESTED_SHA
.\scripts\pair.ps1 $repo rollback main
.\scripts\pair.ps1 $repo stop develop
.\scripts\pair.ps1 $repo start develop
.\scripts\pair.ps1 $repo restart develop
```

Promotion requires a clean main checkout at the previously deployed main revision, a running develop endpoint and an exact tested commit. A successful candidate starts before the fast-forward. A divergent history needs manual Git review. Rollback runs the previous image without changing Git history. Use build main to realign after rollback. URLs change on replacement. Reopen preview.json each time. Once finished run

```powershell
.\scripts\pair.ps1 $repo clean
```

Clean removes the tracked app and gateway containers, their networks and matching image tags. It retains your Git worktrees, local metadata and Docker build cache. The two services run until stopped or removed. After an interruption inspect docker ps -a and docker network ls for the printed pair prefix before manually recovering an abandoned busy directory under the pair folder. Do not prune shared Docker resources.

## Share locally at college

Use a projector or share the browser window on the presentation computer. Never forward ports, expose Docker Desktop, run a public tunnel or distribute the snapshot as an access credential. The localhost URLs only work on that computer. Other local users may also reach them. This is machine-local access, not individual authentication. Present from a clean browser profile. Keep private repositories, credentials, other tabs and raw logs off screen.

## Five-minute demonstration

1. Show the two Git commits, running app containers and separate localhost origins.
2. Edit only develop and commit. Rebuild, refresh the report and show main is unchanged.
3. Use build develop --health /missing on a fixture that returns 404 there. Confirm the old URL remains healthy. The supplied Node example responds on every path, so use the FastAPI fixture described in the report for this negative test.
4. Promote the tested revision in the disposable repository. Compare image IDs and open both endpoints. Roll back main and demonstrate that Git history is preserved.
5. End with clean. Explain that the remote approval gate was tested with mocks. Never merge a real project for a classroom demonstration.
