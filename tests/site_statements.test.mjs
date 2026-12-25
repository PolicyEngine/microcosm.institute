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
  assert.match(label, /as of \d{1,2} [A-Z][a-z]+ \d{4}/);
  assert.doesNotMatch(home, /shipping today|spine today|<title>Today:/);
});

test("the anywhere page doesn't say that calibration makes totals match", async () => {
  const anywhere = await readText("anywhere/index.html");
  assert.match(anywhere, /mean absolute relative error 0\.309/);
  assert.doesNotMatch(anywhere, /match by construction|match almost by definition/);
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
});
