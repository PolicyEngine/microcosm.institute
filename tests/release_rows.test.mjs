// Tests for the home page's release rows (releases.js). Run them by hand from
// the repository root with Node 18 or later; they need no dependencies:
//
//   node --test tests/release_rows.test.mjs
//
// Each test loads us-releases.js and then releases.js into one node:vm
// context, in the order index.html loads them, with stand-ins for the page's
// window, document and fetch. The stand-in fetch serves the files in
// tests/fixtures/release-rows/ by their path after resolve/main/, answers
// every other request with a 404 (with no X-Error-Code header), and records
// each URL it is asked for.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

const SITE_ROOT = new URL("../", import.meta.url);
const FIXTURES = new URL("./fixtures/release-rows/", import.meta.url);
const REPOSITORY_FILES =
  "https://huggingface.co/datasets/policyengine/populace-us/resolve/main/";
const FILE_PATH_MARKER = "/resolve/main/";
const PAGE_SCRIPTS = ["us-releases.js", "releases.js"];

const LOCAL_BUILD =
  "populace-us-2024-buildo-acs-local-766b7c7-20261017T030317Z";
const LOCAL_BUILD_FOLDER =
  "releases/microcosm-us-2024-local/" + LOCAL_BUILD + "/";

// A release row as index.html has it: hidden, with an "id" and a "meta" slot.
const standInRow = () => {
  const slots = { id: { textContent: "" }, meta: { textContent: "" } };
  return {
    hidden: true,
    slots,
    querySelector: (selector) => {
      const match = /^\[data-slot="([a-z]+)"\]$/.exec(selector);
      return match && Object.hasOwn(slots, match[1]) ? slots[match[1]] : null;
    },
  };
};

// Loads the page's release scripts against the fixtures and returns the
// page's elements and the URLs requested once every request has been
// answered and every answered body read. `unreadablePaths` lists fixture
// paths (relative to resolve/main/) that answer 404 as if they were missing.
const loadReleaseRows = async ({ unreadablePaths = [] } = {}) => {
  const requestedUrls = [];
  const pendingWork = [];
  const track = (promise) => {
    pendingWork.push(promise);
    return promise;
  };

  // Every body read is tracked, so the test waits for the scripts to finish.
  const trackedResponse = (response) => {
    const readJson = response.json.bind(response);
    response.json = () => track(readJson());
    return response;
  };
  const notFound = () => trackedResponse(new Response("Not found", { status: 404 }));

  const answer = async (url) => {
    const markerAt = url.indexOf(FILE_PATH_MARKER);
    if (markerAt === -1) return notFound();
    const filePath = url.slice(markerAt + FILE_PATH_MARKER.length);
    if (unreadablePaths.includes(filePath)) return notFound();
    const fixtureUrl = new URL(filePath, FIXTURES);
    if (!fixtureUrl.href.startsWith(FIXTURES.href)) return notFound();
    try {
      const body = await readFile(fixtureUrl, "utf8");
      return trackedResponse(
        new Response(body, {
          status: 200,
          headers: { "content-type": "application/json" },
        })
      );
    } catch (error) {
      if (error.code === "ENOENT" || error.code === "EISDIR") return notFound();
      throw error;
    }
  };

  const standInFetch = (url) => {
    requestedUrls.push(String(url));
    return track(answer(String(url)));
  };

  const elements = {
    "release-row-latest": standInRow(),
    "release-row-certified": standInRow(),
    "release-row-local": standInRow(),
    "release-local-note": { hidden: true },
  };
  const standInDocument = {
    getElementById: (id) => (Object.hasOwn(elements, id) ? elements[id] : null),
  };

  const context = vm.createContext({
    window: {},
    document: standInDocument,
    fetch: standInFetch,
    console,
  });
  for (const script of PAGE_SCRIPTS) {
    const source = await readFile(new URL(script, SITE_ROOT), "utf8");
    vm.runInContext(source, context, { filename: script });
  }

  // Wait until no request or body read is outstanding and none started
  // after the last one settled.
  let settledCount = -1;
  while (settledCount !== pendingWork.length) {
    settledCount = pendingWork.length;
    await Promise.allSettled(pendingWork);
    await new Promise((resolve) => setImmediate(resolve));
  }

  return { elements, requestedUrls };
};

test("the local-area row shows its build's households, targets and share within 10%", async () => {
  const page = await loadReleaseRows();
  const row = page.elements["release-row-local"];

  assert.equal(row.hidden, false);
  assert.equal(row.slots.id.textContent, LOCAL_BUILD);
  assert.equal(
    row.slots.meta.textContent,
    "2026-10-17 · 1,586,908 households · 4,765 targets · 96% of targets within 10%"
  );
  assert.equal(page.elements["release-local-note"].hidden, false);
});

test("the local-area row requests no older check results file and no diagnostics file", async () => {
  const page = await loadReleaseRows();
  const buildFolderUrl = REPOSITORY_FILES + LOCAL_BUILD_FOLDER;
  const filesRequestedFromBuild = page.requestedUrls
    .filter((url) => url.startsWith(buildFolderUrl))
    .map((url) => url.slice(buildFolderUrl.length))
    .sort();

  assert.deepEqual(filesRequestedFromBuild, [
    "build_manifest.json",
    "release_manifest.json",
  ]);
});

test("the local-area row stays hidden when its build manifest cannot be read", async () => {
  const page = await loadReleaseRows({
    unreadablePaths: [LOCAL_BUILD_FOLDER + "build_manifest.json"],
  });

  // The row found its build and requested both manifests before hiding.
  const buildFolderUrl = REPOSITORY_FILES + LOCAL_BUILD_FOLDER;
  assert.ok(page.requestedUrls.includes(buildFolderUrl + "release_manifest.json"));
  assert.ok(page.requestedUrls.includes(buildFolderUrl + "build_manifest.json"));
  assert.equal(page.elements["release-row-local"].hidden, true);
  assert.equal(page.elements["release-local-note"].hidden, true);
});
