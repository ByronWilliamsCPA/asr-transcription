// Usage: node scoring/axe_audit.mjs <html-file> <out-json>
// Runs axe-core (WCAG 2.0/2.1 A and AA rules) against a local file using system Chrome.
// Verified in a smoke run during the study: puppeteer-core and axe-core run against a file URL with the system
// Chrome (CHROME_PATH or /usr/bin/google-chrome).
import puppeteer from "puppeteer-core";
import axe from "axe-core";
import { pathToFileURL } from "node:url";
import { writeFileSync } from "node:fs";

const [, , htmlPath, outPath] = process.argv;
if (!htmlPath || !outPath) {
  console.error("usage: node axe_audit.mjs <html-file> <out-json>");
  process.exit(2);
}

const browser = await puppeteer.launch({
  executablePath: process.env.CHROME_PATH || "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox"],
});
try {
  const page = await browser.newPage();
  await page.goto(pathToFileURL(htmlPath).href);
  await page.evaluate(axe.source);
  const results = await page.evaluate(() =>
    axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } })
  );
  writeFileSync(outPath, JSON.stringify(results, null, 2));
} finally {
  await browser.close();
}
