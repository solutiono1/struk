#!/usr/bin/env node
/*
 * Capture the mobile view (390x844 @2x) from the hosted Struk site.
 *
 * Usage:
 *   NODE_PATH=/home/solution/ciro/node_modules \
 *   STRUK_SESSION_TOKEN="$(cat /tmp/struk-hosted-mobile-token.txt)" \
 *   STRUK_BASE_URL=https://struk-production.up.railway.app \
 *   node scripts/capture_mobile_screenshots.js
 */

const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const BASE = process.env.STRUK_BASE_URL || "https://struk-production.up.railway.app";
const TOKEN = process.env.STRUK_SESSION_TOKEN || "";
const OUT = process.env.STRUK_SHOTS_OUT || path.join(__dirname, "..", "docs", "screenshots", "raw");
const QUESTION = process.env.STRUK_MOBILE_QUESTION || "Where is order 1187?";
const VIEW = { width: 390, height: 844 };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

if (!TOKEN) {
  console.error("STRUK_SESSION_TOKEN is required");
  process.exit(2);
}
fs.mkdirSync(OUT, { recursive: true });

(async () => {
  const browser = await chromium.launch({
    headless: true,
    args: ["--no-sandbox"],
    env: { ...process.env, LD_LIBRARY_PATH: "/home/solution/.cache/ms-playwright/firefox-1572/firefox" },
  });
  const errors = [];
  const ctx = await browser.newContext({ viewport: VIEW, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  await ctx.addCookies([{ name: "struk_session", value: TOKEN, url: BASE }]);
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push("pageerror: " + e));
  page.on("console", (m) => { if (m.type() === "error") errors.push("console: " + m.text().slice(0, 200)); });

  await page.goto(BASE + "/", { waitUntil: "domcontentloaded" });
  await page.waitForSelector("#mainApp:not(.hidden)", { timeout: 20000 });
  await page.evaluate(() => {
    try { localStorage.setItem("struk_cookie_notice", "1"); } catch (e) {}
    document.querySelector("#cookieBanner")?.classList.add("hidden");
  });
  await sleep(700);

  // Menu open / closed.
  await page.click("#menuBtn");
  await sleep(350);
  await page.screenshot({ path: path.join(OUT, "12_mobile_menu.png") });
  await page.click("#menuBtn");
  await sleep(250);

  const before = await page.$$eval(".msg.bot .msg-meta", (els) => els.length);
  await page.fill("#chatInput", QUESTION);
  await page.click("#sendBtn");
  await page.waitForFunction(
    (n) => document.querySelectorAll(".msg.bot .msg-meta").length > n,
    before,
    { timeout: 180000, polling: 500 }
  );
  await sleep(1000);
  await page.screenshot({ path: path.join(OUT, "11_mobile.png") });
  await page.screenshot({ path: path.join(OUT, "15_mobile_full.png"), fullPage: true });

  // Receipt drawer on mobile.
  await page.click(".msg.bot:last-of-type button.chip-btn[data-receipt]");
  await page.waitForSelector("#drawerOverlay:not(.hidden)", { timeout: 10000 });
  await page.waitForSelector("#drawerOverlay .integrity-box.ok", { timeout: 20000 });
  await sleep(800);
  await page.screenshot({ path: path.join(OUT, "13_mobile_receipt.png") });
  await page.evaluate(() => { const d = document.querySelector(".drawer"); d.scrollTop = 560; });
  await sleep(500);
  await page.screenshot({ path: path.join(OUT, "14_mobile_receipt_mid.png") });
  await page.click("#drawerClose");

  // Overflow checks.
  const overflow = await page.evaluate(() => ({
    doc: document.documentElement.scrollWidth,
    win: window.innerWidth,
    body: document.body.scrollWidth,
  }));
  console.log(JSON.stringify({ overflow, errors }, null, 2));
  await ctx.close();
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
