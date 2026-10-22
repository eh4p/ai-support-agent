import { test, expect } from "@playwright/test";

test("real FastAPI retrieval and calculator flow, then isolated new chat", async ({ page }, testInfo) => {
  await page.goto("/");
  await expect(page.getByText("Local mock demo", { exact: true })).toBeVisible();
  await page.screenshot({ path: `../../artifacts/ui-empty-${testInfo.project.name}.png`, fullPage: true });
  const input = page.getByRole("textbox", { name: "Message Fern support" });
  await input.fill("If I upgrade to Pro for three months, how much will it cost?");
  await input.press("Enter");
  const answer = page.getByRole("article", { name: "Assistant response" });
  await expect(answer).toContainText("USD 87.00", { timeout: 60000 });
  await expect(answer).toContainText("Documentation search");
  await expect(answer).toContainText("Price calculator");
  await expect(answer.getByText("Sources from this answer")).toBeVisible();
  await answer.locator("summary").first().click();
  await expect(answer.locator("details[open] code")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  await page.screenshot({ path: `../../artifacts/ui-${testInfo.project.name}.png`, fullPage: true });
  const reset = testInfo.project.name === "mobile" ? page.getByRole("button", { name: "New conversation", exact: true }) : page.getByRole("button", { name: "New conversation" });
  await reset.click();
  await expect(answer).not.toBeVisible();
  await input.fill("What will it cost for three months?");
  await input.press("Enter");
  await expect(page.getByRole("article", { name: "Assistant response" })).toContainText("Which plan");
  await expect(page.getByRole("article", { name: "Assistant response" })).not.toContainText("87.00");
});
