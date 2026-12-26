import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { StaticPreview, staticDocument } from "./static-preview";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("limits stylesheets to four unique repository files and keeps partial previews", async () => {
  const sha = "b".repeat(40);
  const html =
    [
      "/site.css",
      "./site.css",
      "../up.css",
      "https://example.org/remote.css",
      "//example.org/c.css",
      "one.css",
      "two.css",
      "missing.css",
      "five.css",
    ]
      .map((path) => `<link rel="stylesheet" href="${path}">`)
      .join("") + "<h1>Test</h1>";
  const fetcher = vi.fn(async (url: string) => {
    const path = new URL(url, "http://localhost").searchParams.get("path");
    if (path === "missing.css") return Response.json({}, { status: 404 });
    return Response.json({
      path,
      ref: sha,
      size: 80,
      content: path === "index.html" ? html : "h1 {color:blue}",
    });
  });
  vi.stubGlobal("fetch", fetcher);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <StaticPreview orgId="org" repository="owner/site" sha={sha} />
    </QueryClientProvider>,
  );
  await userEvent.click(screen.getByText("Preview HTML"));
  expect(await screen.findByText(/Some repository stylesheets/)).toBeVisible();
  expect(
    fetcher.mock.calls.map(([url]) =>
      new URL(url, "http://localhost").searchParams.get("path"),
    ),
  ).toEqual(["index.html", "site.css", "one.css", "two.css", "missing.css"]);
  expect(
    screen
      .getByTitle(/^Static HTML/)
      .getAttribute("srcdoc")
      ?.match(/color:blue/g),
  ).toHaveLength(3);
});

it("keeps headings and inline styles in an inert document", () => {
  const html = staticDocument(
    '<style>h1{color:blue}</style><h1>Ocean</h1><script>run()</script><img src="photo.png"><a href="/page">Read</a>',
  );
  expect(html).toContain("<h1>Ocean</h1>");
  expect(html).toContain("color:blue");
  expect(html).toContain("default-src 'none'");
  expect(html).not.toMatch(/script|photo.png|href=/);
});

it("loads the exact commit on keyboard request, retries and closes", async () => {
  const sha = "a".repeat(40);
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(Response.json({}, { status: 404 }))
    .mockResolvedValueOnce(
      Response.json({
        path: "index.html",
        ref: sha,
        size: 12,
        content: "<p>Ocean</p>",
      }),
    );
  vi.stubGlobal("fetch", fetcher);
  const user = userEvent.setup();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <StaticPreview orgId="org" repository="owner/site" sha={sha} />
    </QueryClientProvider>,
  );
  expect(fetcher).not.toHaveBeenCalled();
  await user.tab();
  await user.keyboard("{Enter}");
  expect(await screen.findByRole("alert")).toBeVisible();
  await user.click(screen.getByText("Retry"));
  const frame = await screen.findByTitle(/^Static HTML/);
  expect(frame).toHaveAttribute("sandbox", "");
  expect(frame.getAttribute("srcdoc")).toContain("Ocean");
  expect(fetcher.mock.calls[0][0]).toBe(
    `/api/auth/github/repos/org/owner/site/file?ref=${sha}&path=index.html`,
  );
  await user.click(screen.getByText("Close preview"));
  expect(frame).not.toBeInTheDocument();
});
