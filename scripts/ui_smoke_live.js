#!/usr/bin/env node
/*
 * Live browser smoke for the Struk UI.
 *
 * Requires a running Struk server (default http://127.0.0.1:8010) and a valid
 * session cookie token minted after a real Google sign-in or, for local
 * verification, with app.auth.create_session_token. There is no login bypass in
 * app code; this script only sets the same cookie a signed-in browser would
 * carry.
 *
 * Usage:
 *   NODE_PATH=/home/solution/ciro/node_modules \
 *   STRUK_SESSION_TOKEN="$(cat /tmp/struk-ui-token.txt)" \
 *   STRUK_BASE_URL=http://127.0.0.1:8010 \
 *   node scripts/ui_smoke_live.js
 */

const { chromium, firefox } = require("playwright");
const fs = require("fs");
const path = require("path");

const BASE = process.env.STRUK_BASE_URL || "http://127.0.0.1:8010";
const TOKEN = process.env.STRUK_SESSION_TOKEN || "";
const OUT = process.env.STRUK_UI_OUT || path.join(__dirname, "..", "docs", "evidence", "day2", "ui");
const PAUSE = Number(process.env.STRUK_UI_PAUSE_MS || "8000");

if (!TOKEN) {
  console.error("STRUK_SESSION_TOKEN is required");
  process.exit(2);
}
fs.mkdirSync(OUT, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  const engine = process.env.STRUK_UI_BROWSER === "firefox" ? firefox : chromium;
  const browser = await engine.launch({
    headless: true,
    ...(engine === chromium
      ? {
          args: ["--no-sandbox"],
          ...(process.env.STRUK_UI_LD_LIBRARY_PATH
            ? { env: { ...process.env, LD_LIBRARY_PATH: process.env.STRUK_UI_LD_LIBRARY_PATH } }
            : {}),
        }
      : {}),
  });
  const checks = {};
  const details = {};
  const pageErrors = [];
  const consoleErrors = [];
  let exitCode = 0;
  let debugPage = null;

  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    const host = new URL(BASE).hostname;
    await context.addCookies([
      { name: "struk_session", value: TOKEN, domain: host, path: "/", httpOnly: true, sameSite: "Lax" },
    ]);
    const page = await context.newPage();
    debugPage = page;
    page.on("pageerror", (err) => pageErrors.push(String(err)));
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });

    const shot = async (name) => {
      await page.screenshot({ path: path.join(OUT, name) });
    };

    await page.goto(BASE + "/", { waitUntil: "domcontentloaded" });
    await page.waitForSelector("#mainApp:not(.hidden)", { timeout: 20000 });
    checks.signed_in_shell_rendered = true;
    checks.signin_gate_hidden = !(await page.isVisible("#signinGate"));

    const tenantOptions = await page.$$eval("#tenantSelect option", (els) =>
      els.map((el) => ({ value: el.value, label: el.textContent }))
    );
    details.tenants = tenantOptions;
    checks.tenant_selector_has_both_desks =
      tenantOptions.map((t) => t.value).join(",") === "retail,cortensor";
    checks.retail_is_default =
      (await page.inputValue("#tenantSelect")) === "retail" &&
      (await page.textContent("#chatLabel")).includes("RETAIL DESK");
    checks.quick_prompts_rendered =
      (await page.$$eval("#quickRow .quick", (els) => els.length)) === 3;
    checks.retail_scope_note_shown =
      (await page.textContent("#tenantNote")).includes("Retail desk (demo fixtures)");
    await shot("ui_01_home.png");

    // ---------------- answer from tool evidence ----------------
    const metaCount = async () => page.$$eval(".msg.bot .msg-meta", (els) => els.length);
    const send = async (text, { viaQuick = null } = {}) => {
      const before = await metaCount();
      if (viaQuick) {
        await page.click(`#quickRow .quick:has-text("${viaQuick}")`);
      } else {
        await page.fill("#chatInput", text);
        await page.click("#sendBtn");
      }
      await page.waitForFunction(
        (n) => document.querySelectorAll(".msg.bot .msg-meta").length > n,
        before,
        { timeout: 180000, polling: 500 }
      );
      return page.evaluate(() => {
        const bots = Array.from(document.querySelectorAll(".msg.bot"));
        const last = bots[bots.length - 1];
        return {
          text: last.querySelector(".bot-text > div")?.textContent || "",
          chips: Array.from(last.querySelectorAll(".msg-meta .chip")).map((c) => c.textContent.trim()),
          full: last.innerText,
        };
      });
    };

    const order = await send("Where is order 1042?");
    details.order_reply = order.text;
    details.order_chips = order.chips;
    checks.order_reply_grounded =
      order.text.includes("1042") && order.text.includes("2026-12-10");
    checks.order_shows_routed_chip = order.chips.some((c) => c.includes("ROUTED"));
    checks.order_shows_grounding_chip = order.chips.some((c) => c.toLowerCase().includes("grounded"));
    checks.order_shows_evidence_chip = order.chips.some((c) => c.includes("evidence: lookup_order"));
    await shot("ui_02_order_answer.png");

    // ---------------- receipt drawer: verified + tamper ----------------
    await page.click(".msg.bot:last-of-type button.chip-btn[data-receipt]");
    await page.waitForSelector("#drawerOverlay:not(.hidden)", { timeout: 10000 });
    await page.waitForSelector("#drawerOverlay .integrity-box.ok", { timeout: 15000 });
    const verifiedText = await page.innerText("#drawerOverlay .integrity-box");
    details.receipt_verified = verifiedText;
    checks.receipt_drawer_opens = true;
    checks.receipt_verified_in_browser =
      verifiedText.includes("VERIFIED") &&
      verifiedText.includes("Ed25519") &&
      verifiedText.includes("ML-DSA-65") &&
      !verifiedText.includes("FAILED");
    checks.receipt_shows_grounding_claims =
      (await page.$$eval("#drawerOverlay .table tbody tr", (els) => els.length)) >= 2;
    await shot("ui_03_receipt_verified.png");

    await page.click("#drawerTamper");
    await page.waitForSelector("#drawerOverlay .integrity-box.bad", { timeout: 15000 });
    const tamperedText = await page.innerText("#drawerOverlay .integrity-box");
    details.receipt_tampered = tamperedText;
    checks.tamper_detected_in_browser =
      tamperedText.includes("VERIFICATION FAILED") &&
      tamperedText.includes("merkle root mismatch") &&
      tamperedText.includes("Ed25519") &&
      tamperedText.includes("FAILED");
    await shot("ui_04_receipt_tampered.png");
    await page.click("#drawerClose");
    await page.waitForFunction(() => document.querySelector("#drawerOverlay").classList.contains("hidden"), null, { timeout: 5000, polling: 250 });

    // ---------------- approval-gated refund ----------------
    await sleep(PAUSE);
    const refund = await send("Please refund order 1042 for $84.50 because it arrived damaged.", {
      viaQuick: "refund",
    });
    details.refund_reply = refund.text;
    details.refund_chips = refund.chips;
    checks.refund_shows_approval_required = refund.chips.some((c) => c.includes("APPROVAL REQUIRED"));
    const card = page.locator(".msg.bot").last().locator(".approval-card");
    await card.waitFor({ state: "visible", timeout: 10000 });
    const approvalArgs = await card.locator(".approval-args").innerText();
    details.approval_args = approvalArgs;
    checks.approval_card_lists_exact_args =
      approvalArgs.includes('"order_id": "1042"') && approvalArgs.includes('"amount": 84.5');
    await shot("ui_05_approval_pending.png");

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
    const approvalStatus = await page.locator(".approval-card").last().locator(".approval-status").innerText();
    details.approval_status = approvalStatus;
    checks.approval_approve_executed_once =
      approvalStatus.includes("issued") && approvalStatus.includes("rf_");
    const botsAfterApprove = await page.$$eval(".msg.bot", (els) =>
      els.map((el) => ({ text: el.innerText }))
    );
    const lastBot = botsAfterApprove[botsAfterApprove.length - 1];
    checks.action_receipt_chip_rendered = lastBot.text.includes("ACTION APPROVED") && lastBot.text.includes("action receipt");
    await shot("ui_06_approval_resolved.png");

    await page.click(".msg.bot:last-of-type button.chip-btn[data-receipt]");
    await page.waitForSelector("#drawerOverlay:not(.hidden)", { timeout: 10000 });
    await page.waitForSelector("#drawerOverlay .integrity-box.ok", { timeout: 15000 });
    const actionReceipt = await page.innerText("#drawerOverlay");
    details.action_receipt_verified = (await page.innerText("#drawerOverlay .integrity-box")).split("\n").slice(0, 3).join(" | ");
    checks.action_receipt_verified_in_browser =
      actionReceipt.includes("VERIFIED") &&
      actionReceipt.includes("refund_id") &&
      actionReceipt.includes("issue_refund") &&
      actionReceipt.includes("APPROVED");
    await shot("ui_07_action_receipt.png");
    await page.click("#drawerClose");
    await page.waitForFunction(() => document.querySelector("#drawerOverlay").classList.contains("hidden"), null, { timeout: 5000, polling: 250 });

    // ---------------- ledger + usage ----------------
    await sleep(500);
    const ledgerEntries = await page.$$eval("#ledgerScroll .entry", (els) =>
      els.map((el) => el.innerText.replace(/\s+/g, " ").slice(0, 180))
    );
    details.ledger_entries = ledgerEntries;
    checks.ledger_has_answer_and_action =
      ledgerEntries.length >= 2 &&
      ledgerEntries.some((e) => e.includes("ROUTED")) &&
      ledgerEntries.some((e) => e.includes("ACTION APPROVED"));
    checks.usage_stats_rendered = (await page.innerText("#usageNote")).includes("requests");
    await shot("ui_08_ledger.png");

    // ---------------- tenant switch (read-only Cortensor desk) ----------------
    await page.selectOption("#tenantSelect", "cortensor");
    await page.waitForFunction(() => document.querySelector("#chatLabel").textContent.includes("CORTENSOR"), null, { timeout: 10000, polling: 250 });
    const cortensor = {
      label: await page.textContent("#chatLabel"),
      mode: await page.textContent("#tenantMode"),
      placeholder: await page.getAttribute("#chatInput", "placeholder"),
      quick: await page.$$eval("#quickRow .quick", (els) => els.map((e) => e.textContent)),
    };
    details.cortensor_desk = cortensor;
    checks.cortensor_desk_switches =
      cortensor.label.includes("CORTENSOR") &&
      cortensor.mode.includes("READ-ONLY") &&
      cortensor.quick.some((q) => q.toLowerCase().includes("network status"));
    await shot("ui_09_cortensor_desk.png");

    // ---------------- signed-out gate, consent modal, cookie banner ----------------
    const fresh = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    const gate = await fresh.newPage();
    gate.on("pageerror", (err) => pageErrors.push("gate: " + String(err)));
    await gate.goto(BASE + "/", { waitUntil: "domcontentloaded" });
    await gate.waitForSelector("#signinGate", { timeout: 15000 });
    checks.signed_out_gate_visible =
      (await gate.isVisible("#signinGate")) && !(await gate.isVisible("#mainApp"));
    await gate.waitForSelector("#cookieBanner:not(.hidden)", { timeout: 10000 });
    checks.cookie_banner_first_visit = await gate.isVisible("#cookieBanner");
    await gate.click("#cookieAccept");
    checks.cookie_banner_dismissed = !(await gate.isVisible("#cookieBanner"));
    await gate.reload({ waitUntil: "domcontentloaded" });
    await gate.waitForSelector("#signinGate", { timeout: 15000 });
    checks.cookie_choice_persisted = !(await gate.isVisible("#cookieBanner"));

    await gate.evaluate(() => {
      // Drive the same callback Google Sign-In calls after a real credential.
      // The fake credential is never sent because both boxes are left unchecked.
      window.handleCredentialResponse({ credential: "fake-credential" });
    });
    await gate.waitForSelector("#consentModal:not(.hidden)", { timeout: 5000 });
    await gate.click("#consentContinue");
    const consentError = await gate.textContent("#consentError");
    details.consent_error = consentError;
    checks.consent_modal_requires_both_boxes =
      consentError.includes("Both boxes are required") && (await gate.isVisible("#consentModal"));
    await shot2(gate, "ui_10_signin_consent.png");
    await gate.click("#consentCancel");
    checks.consent_modal_cancels = !(await gate.isVisible("#consentModal"));
    await fresh.close();

    async function shot2(p, name) {
      await p.screenshot({ path: path.join(OUT, name) });
    }
  } catch (err) {
    pageErrors.push("script: " + String(err && err.stack ? err.stack : err));
    exitCode = 1;
    if (debugPage) {
      try {
        await debugPage.screenshot({ path: path.join(OUT, "ui_failure.png") });
      } catch (_) {}
    }
  } finally {
    await browser.close();
  }

  details.page_errors = pageErrors;
  details.console_errors = consoleErrors;
  checks.no_page_errors = pageErrors.length === 0;
  const ok = exitCode === 0 && Object.values(checks).every(Boolean);
  const report = { ok, checks, details };
  fs.writeFileSync(path.join(OUT, "ui_smoke_summary.json"), JSON.stringify(report, null, 2) + "\n");
  console.log(JSON.stringify({ ok, checks, page_errors: pageErrors, console_errors: consoleErrors }, null, 2));
  process.exit(ok ? 0 : 1);
})();
