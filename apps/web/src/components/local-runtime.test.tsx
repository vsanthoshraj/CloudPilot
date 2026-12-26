import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import userEvent from "@testing-library/user-event";
import { LocalRuntime } from "./local-runtime";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows three-tier health and restricts controls to development", async () => {
  const services = { web: true, api: true, db: true };
  const main = {
    head: "a".repeat(40),
    commit: "a".repeat(40),
    state: "running",
    rollback: false,
    services,
    url: "http://cp-pair-1111111111111111-main-aaaaaaaaaa.localhost:32778",
  };
  const develop = {
    ...main,
    head: "b".repeat(40),
    services: { ...services, db: false },
    state: "unhealthy",
    url: null,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async () =>
      Response.json({ branches: { main, develop }, events: [], job: null }),
    ),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <LocalRuntime org="org" project="demo" csrf="fixture" />
    </QueryClientProvider>,
  );
  expect(
    await screen.findByRole("link", { name: "Open main" }),
  ).toHaveAttribute("href", main.url);
  expect(
    within(screen.getByLabelText("develop services")).getByText(
      /Database.*Unavailable/,
    ),
  ).toBeVisible();
  expect(screen.queryByText("Open develop")).toBeNull();
  expect(screen.queryByText("Manage main")).toBeNull();
  expect(screen.getByRole("button", { name: "Deploy develop" })).toBeEnabled();

  const deploy = screen.getByRole("button", { name: "Deploy develop" });
  deploy.focus();
  await userEvent.keyboard("{Enter}");
  expect(fetch).toHaveBeenCalledWith(
    expect.stringContaining("/runtime"),
    expect.objectContaining({
      method: "POST",
      body: JSON.stringify({
        action: "build",
        branch: "develop",
        sha: develop.head,
      }),
    }),
  );
});
