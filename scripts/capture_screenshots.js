#!/usr/bin/env node
/*
 * Capture real screenshots from the hosted Struk site for the README.
 *
 * Signed-out shots use a fresh browser context. Signed-in shots set the same
 * session cookie a signed-in browser carries (operator-minted for the smoke
 * account; there is no login bypass in app code).
 *
 * Usage:
 *   NODE_PATH=/home/solution/ciro/node_modules \
 *   STRUK_SESSION_TOKEN="$(cat /tmp/struk-hosted-token.txt)" \
 *   STRUK_BASE_URL=https://struk-production.up.railway.app \
 *   node scripts/capture_screenshots.js
 */

const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const BASE = process.env.STRUK_BASE_URL || "https://struk-production.up.railway.app";
const TOKEN = process.env.STRUK_SESSION_TOKEN || "";
const OUT = process.env.STRUK_SHOTS_OUT || path.join(__dirname, "..", "docs", "screenshots", "raw");
const PAUSE = Number(process.env.STRUK_UI_PAUSE_MS || "2500");
const VIEW = { width: 1440, height: 900 };

if (!TOKEN) {
  console.error("STRUK_SESSION_TOKEN is required");
  process.exit(2);
}
fs.mkdirSync(OUT, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  const browser = await chromium.launch({
    headless: true,
    args: ["--no-sandbox"],
    ...(process.env.STRUK_UI_LD_LIBRARY_PATH
      ? { env: { ...process.env, LD_LIBRARY_PATH: process.env.STRUK_UI_LD_LIBRARY_PATH } }
      : {}),
  });
  const errors = [];
  let page = null;
  const log = (...a) => console.log(...a);

  try {
    // ---------- signed-out gate ----------
    const fresh = await browser.newContext({ viewport: VIEW, deviceScaleFactor: 2 });
    const gate = await fresh.newPage();
    gate.on("pageerror", (e) => errors.push("gate pageerror: " + e));
    gate.on("console", (m) => {
      if (m.type() === "error") errors.push("gate console: " + m.text().slice(0, 200));
    });
    await gate.goto(BASE + "/", { waitUntil: "domcontentloaded" });
    await gate.waitForSelector("#signinGate", { timeout: 20000 });
    await gate.waitForSelector("#cookieBanner:not(.hidden)", { timeout: 10000 });
    await gate.screenshot({ path: path.join(OUT, "01_signin_cookie_banner.png") });
    await gate.click("#cookieAccept");
    // Google Identity Services renders its button inside #googleBtnContainer
    await gate.waitForSelector("#googleBtnContainer iframe, #googleBtnContainer button", { timeout: 25000 }).catch(() => {});
    await sleep(2500);
    const setupNote = (await gate.textContent("#setupNote")) || "";
    const gisRendered = (await gate.$$("#googleBtnContainer iframe, #googleBtnContainer button")).length > 0;
    log("GIS rendered:", gisRendered, "setupNote:", JSON.stringify(setupNote.trim()));
    await gate.screenshot({ path: path.join(OUT, "02_signin_google.png") });
    await fresh.close();

    // ---------- signed-in desk ----------
    const context = await browser.newContext({ viewport: VIEW, deviceScaleFactor: 2 });
    const host = new URL(BASE).hostname;
    await context.addCookies([
      { name: "struk_session", value: TOKEN, domain: host, path: "/", httpOnly: true, sameSite: "Lax" },
    ]);
    page = await context.newPage();
    page.on("pageerror", (e) => errors.push("pageerror: " + e));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push("console: " + m.text().slice(0, 200));
    });
    await page.goto(BASE + "/", { waitUntil: "domcontentloaded" });
    await page.waitForSelector("#mainApp:not(.hidden)", { timeout: 20000 });
    await page.evaluate(() => {
      try { localStorage.setItem("struk_cookie_notice", "1"); } catch (e) {}
      document.querySelector("#cookieBanner")?.classList.add("hidden");
    });
    await sleep(1200);

    const metaCount = async () => page.$$eval(".msg.bot .msg-meta", (els) => els.length);
    const send = async (text) => {
      const before = await metaCount();
      await page.fill("#chatInput", text);
      await page.click("#sendBtn");
      await page.waitForFunction(
        (n) => document.querySelectorAll(".msg.bot .msg-meta").length > n,
        before,
        { timeout: 180000, polling: 500 }
      );
      await sleep(800);
    };

    // Ask a fresh order question so the latest turn is on screen.
    await send("Where is order 1042?");
    await page.screenshot({ path: path.join(OUT, "03_retail_order.png") });
    await sleep(PAUSE);
    await page.screenshot({ path: path.join(OUT, "04_ledger.png") });

    // Receipt drawer: verified.
    await page.click(".msg.bot:last-of-type button.chip-btn[data-receipt]");
    await page.waitForSelector("#drawerOverlay:not(.hidden)", { timeout: 10000 });
    await page.waitForSelector("#drawerOverlay .integrity-box.ok", { timeout: 20000 });
    await sleep(1000);
    await page.screenshot({ path: path.join(OUT, "05_receipt_verified.png") });

    // Tamper view.
    await page.click("#drawerTamper");
    await page.waitForSelector("#drawerOverlay .integrity-box.bad", { timeout: 20000 });
    await sleep(600);
    await page.screenshot({ path: path.join(OUT, "06_receipt_tampered.png") });
    await page.click("#drawerClose");
    await page.waitForFunction(() => document.querySelector("#drawerOverlay").classList.contains("hidden"), null, { timeout: 5000, polling: 250 });

    // Refund approval card, then approve it.
    await send("Please refund order 1042 for $84.50 because it arrived damaged.");
    const card = page.locator(".msg.bot").last().locator(".approval-card");
    await card.waitFor({ state: "visible", timeout: 15000 });
    await sleep(600);
    await page.screenshot({ path: path.join(OUT, "07_approval_pending.png") });
    const args = await card.locator(".approval-args").innerText();
    const alreadyResolved = (await card.getAttribute("class")).includes("resolved");
    if (!alreadyResolved && args.includes("1042")) {
      await card.locator('button[data-act="approve"]').click();
      await page.waitForFunction(
        () => {
          const cards = document.querySelectorAll(".approval-card");
          const last = cards[cards.length - 1];
          if (!last || !last.classList.contains("resolved")) return false;
          const status = last.querySelector(".approval-status")?.textContent || "";
          return status.includes("issued") || status.includes("error") || status.includes("failed");
        },
        null,
        { timeout: 30000, polling: 500 }
      );
      await sleep(1000);
    }
    await page.screenshot({ path: path.join(OUT, "08_approval_approved.png") });

    // Action receipt drawer.
    await page.click(".msg.bot:last-of-type button.chip-btn[data-receipt]");
    await page.waitForSelector("#drawerOverlay:not(.hidden)", { timeout: 10000 });
    await page.waitForSelector("#drawerOverlay .integrity-box.ok", { timeout: 20000 });
    await sleep(1000);
    await page.screenshot({ path: path.join(OUT, "09_action_receipt.png") });
    await page.click("#drawerClose");
    await page.waitForFunction(() => document.querySelector("#drawerOverlay").classList.contains("hidden"), null, { timeout: 5000, polling: 250 });

    // Cortensor desk.
    await page.selectOption("#tenantSelect", "cortensor");
    await page.waitForFunction(
      () => document.querySelector("#chatLabel").textContent.includes("CORTENSOR"),
      null,
      { timeout: 10000, polling: 250 }
    );
    await sleep(800);
    await page.screenshot({ path: path.join(OUT, "10_cortensor_desk.png") });

    // Mobile viewport.
    const mobile = await browser.newContext({
      viewport: { width: 390, height: 844 },
      deviceScaleFactor: 2,
      isMobile: true,
      hasTouch: true,
    });
    await mobile.addCookies([
      { name: "struk_session", value: TOKEN, domain: host, path: "/", httpOnly: true, sameSite: "Lax" },
    ]);
    const mp = await mobile.newPage();
    await mp.goto(BASE + "/", { waitUntil: "domcontentloaded" });
    await mp.waitForSelector("#mainApp:not(.hidden)", { timeout: 20000 });
    await mp.evaluate(() => {
      try { localStorage.setItem("struk_cookie_notice", "1"); } catch (e) {}
      document.querySelector("#cookieBanner")?.classList.add("hidden");
    });
    await sleep(1500);
    await mp.screenshot({ path: path.join(OUT, "11_mobile.png") });
    await mobile.close();

    await context.close();
    log("screenshots written to", OUT);
    log("errors:", errors.length ? errors : "none");
  } catch (err) {
    errors.push("script: " + (err && err.stack ? err.stack : String(err)));
    if (page) await page.screenshot({ path: path.join(OUT, "capture_failure.png") }).catch(() => {});
    console.error(err);
    process.exitCode = 1;
  } finally {
    await browser.close();
  }
  fs.writeFileSync(path.join(OUT, "capture_log.txt"), errors.join("\n") + "\n");
})();
