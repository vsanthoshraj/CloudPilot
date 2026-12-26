import { test, expect } from "@playwright/test";

test("preview renders the selected commit in a sandbox", async ({ page }) => {
  const id = "11111111-1111-4111-8111-111111111111";
  const sha = "b".repeat(40);
  const now = "2026-12-21T12:00:00Z";
  const base = `/api/v1/organizations/${id}/projects`;
  const env = `${base}/${id}/environments`;
  const fixtures: Record<string, unknown> = {
    "/api/auth/session": {
      google_enabled: false,
      account: {
        display_name: "Ada",
        email: "ada@example.org",
        csrf: "csrf-token",
        fresh: true,
        identities: [],
        sessions: [],
      },
    },
    "/api/auth/workspaces": {
      spaces: [
        {
          id,
          name: "Test",
          personal: false,
          role: "owner",
          members: [],
          pending: [],
        },
      ],
      invitations: [],
    },
    [base]: [
      {
        id,
        organization_id: id,
        slug: "ocean",
        preview_hostname: "fixture-dev.pages.dev",
        production: { hostname: "fixture.pages.dev", commit: sha },
        config: { github_repository_full_name: "fixture/ocean" },
        created_at: now,
        archived_at: null,
      },
    ],
    [env]: [
      {
        id,
        project_id: id,
        name: "local",
        kind: "preview",
        created_at: now,
        expires_at: null,
      },
    ],
    [`${env}/${id}/deployments`]: [
      {
        id,
        environment_id: id,
        source_id: null,
        request_key: id,
        operation: "preview",
        commit_sha: sha,
        branch: "main",
        image_digest: null,
        status: "successful",
        rehearsal: true,
        created_at: now,
        finished_at: now,
      },
    ],
  };
  await page.route("**/api/**", (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/runtime")) {
      if (route.request().method() === "POST") {
        expect(route.request().headers()["x-csrf-token"]).toBe("csrf-token");
        expect(route.request().postDataJSON()).toEqual({
          action: "build",
          branch: "develop",
          sha,
        });
        return route.fulfill({
          status: 409,
          json: { detail: "Branch changed. Refresh and try again." },
        });
      }
      const slot = {
        head: sha,
        commit: null,
        state: "empty",
        rollback: false,
        url: null,
      };
      return route.fulfill({
        json: {
          branches: { main: slot, develop: slot },
          job: null,
          events: [],
        },
      });
    }
    if (url.pathname === base + "/" + id + "/development") {
      expect(route.request().method()).toBe("POST");
      expect(route.request().postDataJSON()).toEqual({ action: "hosted" });
      expect(route.request().headers()["x-csrf-token"]).toBe("csrf-token");
      return route.fulfill({
        json: { host: "fixture-dev.pages.dev", grant: "fixture-only" },
      });
    }
    if (url.pathname.endsWith("/fixture/ocean/auto-analyze")) {
      expect(url.searchParams.get("ref")).toBe("main");
      return route.fulfill({
        json: {
          commit_sha: sha,
          detected_file: "index.html",
          file_tree: [],
          policy: null,
          plan: {
            framework: "Static HTML",
            runtime: "NGINX",
            manager: "None",
            port: 8080,
            build: "None",
            start: "Image default",
            dependencies: 0,
            dockerfile:
              "FROM nginxinc/nginx-unprivileged:stable-alpine\nCOPY img/ /usr/share/nginx/html/img/\nUSER 101\nEXPOSE 8080\n",
            notes: [],
            cpu: 0.25,
            memory_mib: 512,
            reason: "Static site",
            cost_inr: null,
            over_budget: false,
          },
        },
      });
    }
    if (
      url.pathname.endsWith("/fixture/ocean/file") &&
      url.searchParams.get("ref") === sha &&
      url.searchParams.get("path") === "styles/site.css"
    ) {
      return route.fulfill({
        json: {
          ref: sha,
          path: "styles/site.css",
          size: 14,
          content: "h1{color:blue}",
        },
      });
    }
    if (
      url.pathname.endsWith("/fixture/ocean/file") &&
      url.searchParams.get("ref") === sha &&
      url.searchParams.get("path") === "index.html"
    )
      return route.fulfill({
        json: {
          ref: sha,
          path: "index.html",
          size: 32,
          content:
            '<link rel="stylesheet" href="./styles/site.css?v=2"><h1>Ocean</h1>',
        },
      });
    return route.fulfill({ json: fixtures[url.pathname] ?? [] });
  });
  await page.goto("/projects");
  await page.getByRole("tab", { name: /ocean/ }).press("Enter");
  await page
    .getByRole("button", { name: "Deploy develop", exact: true })
    .press("Enter");
  await expect(
    page.getByText("Branch changed. Refresh and try again."),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - innerWidth,
    ),
  ).toBeLessThanOrEqual(1);
  await expect(
    page.getByRole("link", { name: /fixture.pages.dev/ }),
  ).toHaveAttribute("href", "https://fixture.pages.dev/");
  await page
    .getByText("Advanced build settings", { exact: true })
    .press("Enter");
  await expect(page.getByText(/COPY img/)).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download Dockerfile" }).click();
  expect((await download).suggestedFilename()).toBe("Dockerfile");
  await page.getByRole("button", { name: "Preview HTML" }).press("Enter");
  const heading = page
    .frameLocator("iframe[sandbox]")
    .getByRole("heading", { name: "Ocean" });
  await expect(heading).toBeVisible();
  await expect(heading).toHaveCSS("color", "rgb(0, 0, 255)");
  expect(
    await page
      .locator("iframe")
      .evaluate((el) => el.getBoundingClientRect().right),
  ).toBeLessThanOrEqual(page.viewportSize()!.width);
  await page.getByRole("button", { name: "Close preview" }).click();
  await expect(page.locator("iframe")).toHaveCount(0);
  await page.route("https://fixture-dev.pages.dev/**", (route) => {
    expect(route.request().url()).toBe("https://fixture-dev.pages.dev/_access");
    expect(route.request().method()).toBe("POST");
    expect(route.request().postData()).toBe("grant=fixture-only");
    return route.fulfill({
      contentType: "text/plain",
      body: "Private preview accepted",
    });
  });
  const launch = page.getByRole("button", { name: "Open private site" });
  let release!: () => void;
  const waiting = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route(
    "**/development",
    async (route) => {
      await waiting;
      await route.fulfill({
        status: 503,
        json: { detail: "Preview unavailable" },
      });
    },
    { times: 1 },
  );
  await launch.press("Enter");
  await expect(
    page.getByRole("button", { name: "Opening private site…" }),
  ).toBeDisabled();
  release();
  await expect(
    page.getByRole("alert").filter({ hasText: "Preview unavailable" }),
  ).toBeVisible();
  await launch.press("Enter");
  await expect(page.getByText("Private preview accepted")).toBeVisible();
});
