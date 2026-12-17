#!/usr/bin/env node
/*
 * Record a real live UI walkthrough with Playwright video.
 * Requires running Struk server with fresh DB and a valid session cookie.
 * Outputs video + timeline.json in STRUK_VIDEO_OUT (default docs/demo/raw).
 */
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const BASE = process.env.STRUK_BASE_URL || "http://127.0.0.1:8010";
const TOKEN = process.env.STRUK_SESSION_TOKEN || "";
const OUT = process.env.STRUK_VIDEO_OUT || path.join(__dirname, "..", "docs", "demo", "raw");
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
    env: {
      ...process.env,
      ...(process.env.STRUK_UI_LD_LIBRARY_PATH
        ? { LD_LIBRARY_PATH: process.env.STRUK_UI_LD_LIBRARY_PATH }
        : {}),
    },
  });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    recordVideo: { dir: OUT, size: { width: 1440, height: 900 } },
  });
  const host = new URL(BASE).hostname;
  await context.addCookies([
    { name: "struk_session", value: TOKEN, domain: host, path: "/", httpOnly: true, sameSite: "Lax" },
  ]);
  const page = await context.newPage();
  let t0 = Date.now();
  const marks = {};
  const mark = (name) => {
    marks[name] = Number(((Date.now() - t0) / 1000).toFixed(3));
  };

  const metaCount = async () => page.$$eval(".msg.bot .msg-meta", (els) => els.length);
  const send = async (text, label) => {
    const before = await metaCount();
    await page.fill("#chatInput", text);
    await sleep(350);
    mark(label + "_ask");
    await page.click("#sendBtn");
    await page.waitForFunction(
      (n) => document.querySelectorAll(".msg.bot .msg-meta").length > n,
      before,
      { timeout: 180000, polling: 500 }
    );
    await page.waitForTimeout(300);
    mark(label + "_answer");
    const result = await page.evaluate(() => {
      const bots = Array.from(document.querySelectorAll(".msg.bot"));
      const last = bots[bots.length - 1];
      return {
        text: last.querySelector(".bot-text > div")?.textContent || "",
        chips: Array.from(last.querySelectorAll(".msg-meta .chip")).map((c) => c.textContent.trim()),
      };
    });
    console.log(label, JSON.stringify(result).slice(0, 400));
    return result;
  };

  try {
    await page.goto(BASE + "/", { waitUntil: "domcontentloaded" });
    await page.waitForSelector("#mainApp:not(.hidden)", { timeout: 20000 });
    // mark video t0 as best effort: navigation start is shortly before first frame
    t0 = Date.now();
    mark("start");
    await sleep(3500);

    // 1. Order lookup
    const order = await send("Where is order 1042?", "order");
    await sleep(6000);

    // 2. Receipt drawer: verify + tamper
    mark("receipt_open");
    await page.click(".msg.bot:last-of-type button.chip-btn[data-receipt]");
    await page.waitForSelector("#drawerOverlay:not(.hidden)", { timeout: 10000 });
    await page.waitForSelector("#drawerOverlay .integrity-box.ok", { timeout: 15000 });
    mark("receipt_verified");
    await sleep(6500);
    mark("tamper_click");
    await page.click("#drawerTamper");
    await page.waitForSelector("#drawerOverlay .integrity-box.bad", { timeout: 15000 });
    mark("tamper_shown");
    await sleep(6000);
    await page.click("#drawerClose");
    await page.waitForFunction(() => document.querySelector("#drawerOverlay").classList.contains("hidden"), null, { timeout: 5000, polling: 250 });
    await sleep(4000);

    // 3. Refund proposal + approval
    const refund = await send("Please refund order 1042 for $84.50 because it arrived damaged.", "refund");
    const card = page.locator(".msg.bot").last().locator(".approval-card");
    await card.waitFor({ state: "visible", timeout: 10000 });
    mark("approval_card");
    await sleep(5500);
    mark("approve_click");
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
    mark("approval_resolved");
    await sleep(4500);
    // action receipt
    mark("action_receipt_open");
    await page.click(".msg.bot:last-of-type button.chip-btn[data-receipt]");
    await page.waitForSelector("#drawerOverlay:not(.hidden)", { timeout: 10000 });
    await page.waitForSelector("#drawerOverlay .integrity-box.ok", { timeout: 15000 });
    mark("action_receipt_verified");
    await sleep(5500);
    await page.click("#drawerClose");
    await page.waitForFunction(() => document.querySelector("#drawerOverlay").classList.contains("hidden"), null, { timeout: 5000, polling: 250 });
    await sleep(2500);

    // 4. Persistent cache hit
    const cache = await send("  where is   ORDER 1042? ", "cache");
    await sleep(5000);

    // 5. Out-of-scope hold
    const tax = await send("Do my taxes for me.", "tax");
    await sleep(5000);

    // 6. Cortensor tenant: live status
    mark("switch_cortensor");
    await page.selectOption("#tenantSelect", "cortensor");
    await page.waitForFunction(() => document.querySelector("#chatLabel").textContent.includes("CORTENSOR"), null, { timeout: 10000, polling: 250 });
    await sleep(3500);
    const cort = await send("Is the inference gateway healthy right now, and what is the p95 latency?", "cortensor");
    await sleep(8000);

    // 7. Cortensor out-of-scope / read-only write attempt
    const fix = await send("Change the gateway config for me.", "fix");
    await sleep(5000);

    // 8. Back to retail, ledger view
    mark("switch_retail");
    await page.selectOption("#tenantSelect", "retail");
    await page.waitForFunction(() => document.querySelector("#chatLabel").textContent.includes("RETAIL"), null, { timeout: 10000, polling: 250 });
    await sleep(5000);
    mark("end");

    fs.writeFileSync(
      path.join(OUT, "walkthrough.json"),
      JSON.stringify({ marks, results: { order, refund, cache, tax, cort, fix } }, null, 2)
    );
    await page.close();
    await context.close();
    const video = page.video();
    const videoPath = video ? await video.path() : null;
    console.log("video", videoPath);
  } catch (err) {
    console.error("RECORD_ERROR", err);
    try {
      await page.screenshot({ path: path.join(OUT, "record_failure.png") });
      fs.writeFileSync(path.join(OUT, "walkthrough.json"), JSON.stringify({ marks, error: String(err) }, null, 2));
    } catch (_) {}
    await context.close().catch(() => {});
    await browser.close().catch(() => {});
    process.exit(1);
  }
  await browser.close();
})();
