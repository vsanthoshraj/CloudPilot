import { expect, type Page } from "@playwright/test";
import { execFileSync, spawn } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

export async function checkLocalAgent(page: Page) {
  if (!/^cp-browser-[a-f0-9]{12}$/.test(process.env.CP_BROWSER_PROJECT ?? ""))
    throw Error("Disposable stack only");
  const repo = mkdtempSync(join(tmpdir(), "cp-branch-test-"));
  const git = (...args: string[]) =>
    execFileSync("git", ["-C", repo, ...args], { stdio: "ignore" });
  git("init", "-b", "main");
  writeFileSync(join(repo, "index.html"), "<h1>Local Docker fixture</h1>");
  git("add", "index.html");
  git(
    "-c",
    "user.name=Fixture",
    "-c",
    "user.email=test@example.invalid",
    "commit",
    "-m",
    "Browser test",
  );
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  await button("Connect computer").press("Enter");
  const code = await page.getByLabel("Connection code").inputValue();
  const cwd = resolve("../api");
  const python = join(
    cwd,
    ".venv",
    process.platform === "win32" ? "Scripts/python.exe" : "bin/python",
  );
  const agent = spawn(
    python,
    [
      "-c",
      [
        "import sys,pathlib",
        "sys.path.insert(0,'../builder')",
        "import agent",
        "agent.BASE='http://127.0.0.1:8310/api/local-agent/'",
        "agent.serve(pathlib.Path(sys.argv[1]),input(),[])",
      ].join(";"),
      repo,
    ],
    { cwd, stdio: ["pipe", "ignore", "ignore"] },
  );
  agent.stdin.end(code + "\n");
  try {
    await button("Deploy develop").click({ timeout: 25000 });
    const link = page.getByRole("link", { name: "Open develop" });
    await expect(link).toBeVisible({ timeout: 85000 });
    const popup = page.waitForEvent("popup");
    await link.click();
    const app = await popup;
    await expect(
      app.getByRole("heading", { name: "Local Docker fixture" }),
    ).toBeVisible();
    await app.close();
    await page.getByText("Manage develop", { exact: true }).click();
    await button("Stop").press("Enter");
    await expect(button("Start develop")).toBeVisible({ timeout: 30000 });
    await page.getByText("Deployment activity", { exact: true }).click();
    await button("Disconnect computer").click();
    await expect(button("Connect computer")).toBeVisible();
  } finally {
    agent.kill();
    execFileSync(python, ["../builder/pair.py", repo, "clean"], {
      cwd,
      timeout: 60000,
    });
  }
}
