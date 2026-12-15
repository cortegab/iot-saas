import { expect, test } from "@playwright/test";
import { chooseWorkspaceIfAsked } from "./fixtures";

// DESIGN.md §10: the public site. Signed-out pages, both languages, the
// header menus, the rule simulation and the old one-page anchors.

const PAGES: [string, RegExp, RegExp][] = [
  ["/", /Your sensors report\./, /Tus sensores reportan\./],
  ["/industries", /Real sites, the same three steps\./, /Sitios reales/],
  ["/industries/greenhouses", /Greenhouses/, /Invernaderos/],
  ["/industries/tanks", /Tanks and pumps/, /Tanques y bombas/],
  ["/industries/cold-rooms", /Cold rooms/, /Cámaras frigoríficas/],
  ["/industries/machines", /Machines and lines/, /Máquinas y líneas/],
  ["/try", /Drive a rule yourself\./, /Maneja una regla/],
  ["/how-it-works", /Four steps/, /Cuatro pasos/],
  ["/hardware", /Connect what you have/, /Conecta lo que tienes/],
  ["/deployment", /Run it where your data needs to live\./, /Opéralo donde/],
  ["/for/site-teams", /See your site at a glance/, /Ve tu sitio/],
  ["/for/integrators", /You set it up/, /Tú lo configuras/],
  ["/for/developers", /A small, stable contract/, /Un contrato pequeño/],
  ["/photo-credits", /Pictures on this site/, /Las imágenes de este sitio/],
];

test.describe("public site, signed out", () => {
  for (const lang of ["en", "es"] as const) {
    test(`every page answers in ${lang}`, async ({ page, baseURL }) => {
      // 14 pages in one test; a dev server compiles each on first visit.
      test.setTimeout(120_000);
      await page.context().addCookies([{ name: "iod.lang", value: lang, url: baseURL ?? "http://localhost:3000" }]);
      for (const [path, en, es] of PAGES) {
        const res = await page.goto(path);
        expect(res?.status(), path).toBe(200);
        await expect(page.getByRole("heading", { level: 1 }), path).toContainText(lang === "en" ? en : es);
        expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${path} scrolls sideways`).toBeLessThanOrEqual(0);
      }
    });
  }

  test("an unknown industry is a 404", async ({ page }) => {
    const res = await page.goto("/industries/barns");
    expect(res?.status()).toBe(404);
  });

  test("the Industries and Who it's for menus open, link, and close", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto("/");
    const site = page.getByRole("navigation", { name: "Site" }).first();
    await site.getByRole("button", { name: "Industries" }).click();
    await expect(page.locator("#nav-industries")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.locator("#nav-industries")).toBeHidden();
    await site.getByRole("button", { name: "Who it's for" }).click();
    await page.locator("#nav-who").getByRole("link", { name: /I install automation systems/ }).click();
    await expect(page).toHaveURL("/for/integrators");
    await expect(site.getByRole("button", { name: "Who it's for" })).toHaveAttribute("aria-current", "page");
  });

  test("the Menu panel works on a phone", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.getByRole("button", { name: "Menu" }).click();
    const menu = page.locator("#site-menu");
    await expect(menu).toBeVisible();
    await menu.getByRole("link", { name: "Cold rooms" }).click();
    await expect(page).toHaveURL("/industries/cold-rooms");
    await expect(menu).toBeHidden();
  });

  test("?scenario= opens that situation on Try it", async ({ page }) => {
    await page.goto("/try?scenario=tank");
    await expect(page.getByRole("tab", { selected: true })).toContainText("Tank and pump");
    await page.getByRole("tab", { name: /Cold room alarm/ }).click();
    await expect(page).toHaveURL(/scenario=coldroom/);
  });

  test("the machine line stops on vibration and only a person restarts it", async ({ page }) => {
    test.setTimeout(90_000);
    await page.goto("/industries/machines");
    await page.getByRole("button", { name: "Bearing wears" }).click();
    // Hold time 10 s at 0.7 s per simulated second, then the drop below the reset level.
    await expect(page.getByText("Stopped", { exact: true })).toBeVisible({ timeout: 40_000 });
    await expect(page.getByText("Email to maintenance: vibration on line 2.")).toBeVisible();
    const restart = page.getByRole("button", { name: "Restart the line" });
    await expect(restart).toBeVisible({ timeout: 40_000 });
    await restart.click();
    await expect(page.getByText("Running", { exact: true })).toBeVisible();
  });

  test("the safeguard switches change the switch count", async ({ page }) => {
    await page.goto("/how-it-works");
    const group = page.getByRole("group", { name: "Safeguards on this chart" });
    await expect(page.getByText("2 switches")).toBeVisible();
    for (const s of await group.getByRole("switch").all()) await s.click();
    await expect(page.getByText("24 switches")).toBeVisible();
  });

  test("old one-page links land on the page that took them over", async ({ page }) => {
    await page.goto("/#how");
    await expect(page).toHaveURL("/how-it-works");
    await page.goto("/#deployment");
    await expect(page).toHaveURL("/deployment");
  });

  test("sitemap.xml lists the public pages", async ({ request }) => {
    const xml = await (await request.get("/sitemap.xml")).text();
    for (const [path] of PAGES) expect(xml).toContain(`https://iodriven.tech${path === "/" ? "" : path}<`);
  });
});

test("signed in, the header offers Open console instead of Create a workspace", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill(process.env.E2E_EMAIL!);
  await page.getByLabel("Password", { exact: true }).fill(process.env.E2E_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await chooseWorkspaceIfAsked(page);
  await page.goto("/");
  await expect(page.getByRole("link", { name: "Open console" }).first()).toBeVisible();
  await expect(page.getByRole("link", { name: /Create a workspace/ })).toHaveCount(0);
});

