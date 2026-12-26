import { expect, test } from "@playwright/test";
test("private pages keep the workspace sidebar and selected section", async ({
  page,
}) => {
  await page.goto("/projects");
  for (const [label, path] of [
    ["Local branches", "local"],
    ["Activity", "operations"],
    ["Team settings", "workspaces"],
    ["Trash", "trash"],
    ["Account", "account"],
    ["Projects", "projects"],
  ]) {
    const nav = page.getByRole("navigation", { name: "Workspace navigation" });
    await nav.getByRole("link", { name: label, exact: true }).press("Enter");
    await expect(page).toHaveURL(new RegExp("/" + path + "$"));
    await expect(
      nav.getByRole("link", { name: label, exact: true }),
    ).toHaveAttribute("aria-current", "page");
    await expect(
      page.getByRole("heading", { level: 1, name: label }),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth - innerWidth,
      ),
    ).toBeLessThanOrEqual(1);
  }
});
