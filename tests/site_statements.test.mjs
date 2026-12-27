// Tests for statements on the site that its own code or figures can check.
// Run them by hand from the repository root with Node 18 or later; they need
// no dependencies:
//
//   node --test tests/site_statements.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const SITE_ROOT = new URL("../", import.meta.url);
const readSource = (path) => readFile(new URL(path, SITE_ROOT), "utf8");
// Collapses line breaks, so a statement matches however the source wraps it.
const readText = async (path) => (await readSource(path)).replace(/\s+/g, " ");

test("the donor statements allow for the IRS tax file, which is not a survey", async () => {
  const sources = await readText("sources.js");
  assert.match(sources, /name: "IRS SOI Public Use File/);
  for (const text of [await readText("index.html"), sources]) {
    assert.doesNotMatch(text, /every donor is a primary survey/i);
    assert.match(
      text,
      /every donor is a primary source: a survey or the IRS public-use tax file/i
    );
  }
});

test("the support page doesn't call the IRS tax file a survey", async () => {
  const support = await readText("support/index.html");
  assert.doesNotMatch(support, /observed survey record|observed-survey|observed<\/strong> survey record/i);
  assert.doesNotMatch(support, /own survey didn't observe|not yet integrated/);
  const described = {
    card: /<h3>Multispine<\/h3>\s*<p>(.*?)<\/p>/,
    diagram: /<desc id="support-flow-desc">(.*?)<\/desc>/,
    caption: /<figcaption>(.*?)<\/figcaption>/,
  };
  for (const [part, pattern] of Object.entries(described)) {
    assert.match(pattern.exec(support)[1], /IRS public-use tax file/, part);
  }
  const summary = /<meta name="description" content="([^"]*)"/.exec(support)[1];
  assert.match(summary, /survey and tax-return records/);
});

test("the hero calls its points an illustration, since field.js draws them at random", async () => {
  const field = await readText("field.js");
  assert.match(field, /const weight = Math\.pow\(u, /);
  assert.doesNotMatch(field, /fetch\(/);

  const home = await readText("index.html");
  const caption = /<p class="hero-foot[^>]*>(.*?)<\/p>/.exec(home)[1];
  assert.match(caption, /illustration/);
  assert.match(caption, /at random/);
});

test("the Build M diagram carries a date and doesn't present the build as current", async () => {
  const home = await readText("index.html");
  const label = /<div class="pipeline-state-label mono">([^<]*Build M[^<]*)<\/div>/.exec(home)[1];
  assert.match(label, /as of 21 July 2026 — certified Build M \(98bf731\)/);
  assert.doesNotMatch(home, /shipping today|spine today|<title>Today:/);
});

test("the anywhere page doesn't say that calibration makes totals match", async () => {
  const anywhere = await readText("anywhere/index.html");
  const paragraph = /<strong>Calibration moves target-geography totals(.*?)<\/p>/.exec(anywhere)[1];
  assert.match(paragraph, /mean absolute relative error against 568 UK targets was still 0\.309 after/);
  const card = /<h3>Transferred MARE ([\d.]+)<\/h3>/.exec(anywhere)[1];
  assert.equal(card, "0.309");
  assert.doesNotMatch(anywhere, /match by construction|match almost by definition/);
});

test("the anywhere page doesn't read one cause out of the UK benchmark's gap", async () => {
  const anywhere = await readText("anywhere/index.html");
  assert.match(anywhere, /gains entered no calibration target/);
  assert.match(anywhere, /can't say how large each one is/);
  assert.match(anywhere, /The score doesn't separate missed totals and wrong mappings/);
  assert.doesNotMatch(anywhere, /The residual is the inherited|turns that sentence into a number/);
});

test("figures of the June 2026 release aren't called current or live", async () => {
  const { release } = JSON.parse(await readSource("data/calibration.json"));
  const build = release.replace(/-\d{8}$/, "");
  for (const page of ["calibration/index.html", "evaluation/index.html"]) {
    const text = await readText(page);
    assert.ok(text.includes(build), page);
    assert.match(text, /June 2026 release/, page);
    assert.doesNotMatch(text, /same release registry|breakdown below/, page);
    assert.doesNotMatch(text, /current release\b(?! now)|read live|live release registry/i, page);
  }
});

test("the homepage's link to the remaining errors leads to a list of every target", async () => {
  const { targets, headline } = JSON.parse(await readSource("data/calibration.json"));
  assert.equal(targets.length, headline.n_targets);
  assert.ok(targets.every((target) => Number.isFinite(target.signed_rel_err)));
  const home = await readText("index.html");
  assert.match(home, /3,704 targets is in <a href="\/data\/calibration\.json">/);
  assert.equal(headline.n_targets, 3704);
});

test("the calibration page's loss is the uncapped mean squared relative error of the released targets", async () => {
  const { headline, targets } = JSON.parse(await readSource("data/calibration.json"));
  assert.equal(targets.length, headline.n_targets);
  // The release data has per-target errors at the calibrated weights only, so
  // only the final loss can be recomputed here.
  const meanSquaredError =
    targets.reduce((sum, target) => sum + target.signed_rel_err ** 2, 0) /
    targets.length;
  assert.equal(meanSquaredError.toFixed(3), headline.loss_final.toFixed(3));

  const page = await readText("calibration/index.html");
  const metric = /calibration loss<\/span>(.*?)<\/div>/.exec(page)[1];
  assert.ok(metric.includes(headline.loss_final.toFixed(3)));
  assert.ok(metric.includes(headline.loss_initial.toFixed(3)));
  assert.match(metric, /mean squared relative error, uncapped/);

  const diagram = /<desc id="calib-hier-desc">(.*?)<\/desc>/.exec(page)[1];
  assert.match(diagram, /uncapped mean squared relative error drops from 1\.831 at design weights to 0\.022/);
  assert.match(page, />mean squared<\/text>\s*<text[^>]*>relative error<\/text>/);
  assert.match(page, /mean squared relative error, measured without the cap, falls from 1\.831 to 0\.022/);
});
