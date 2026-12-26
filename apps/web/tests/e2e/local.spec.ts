import { test, expect } from "@playwright/test";

test("branch snapshot stays local, rejects remote links and supports retry", async ({
  page,
}) => {
  await page.goto("/local");
  const picker = page.getByLabel("Open snapshot");
  const slot = {
    branch: "main",
    url: "http://cp-pair-1111111111111111-main-1111111111.localhost:41234",
    framework: "FastAPI",
    sha: "a".repeat(40),
    healthy: true,
    image: "sha256:" + "b".repeat(64),
  };
  const choose = (url: string) =>
    picker.setInputFiles({
      name: "preview.json",
      mimeType: "application/json",
      buffer: Buffer.from(
        JSON.stringify({
          version: 1,
          checked: 1798100000,
          slots: [{ ...slot, url }],
        }),
      ),
    });
  await choose("https://example.invalid/");
  await expect(page.getByText(/Invalid snapshot/)).toBeVisible();
  await choose(slot.url);
  const link = page.getByRole("link", { name: "Open main" });
  await expect(link).toHaveAttribute("href", slot.url);
  await expect(page.getByText("No container recorded")).toBeVisible();
  await link.focus();
  await expect(link).toBeFocused();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - innerWidth,
    ),
  ).toBeLessThanOrEqual(1);
  await choose("http://localhost:8100");
  await expect(link).toHaveCount(0);
});
