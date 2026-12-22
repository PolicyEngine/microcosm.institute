// Live release strip. Reads the populace-us release registry and its builds'
// manifests (Hugging Face), and the policyengine.py bundle manifest. Each row
// stays hidden unless its sources load — the strip renders real registry
// data or nothing. Which builds the latest and local rows show, and where
// their files are, comes from us-releases.js: releases.json where the
// repository has one, else latest.json and the -acs-local- tags.
(async () => {
  const PY_MANIFEST =
    "https://raw.githubusercontent.com/PolicyEngine/policyengine.py/main/src/policyengine/data/bundle/manifest.json";
  const releases = window.microcosmUsReleases;

  const day = (iso) => (typeof iso === "string" ? iso.slice(0, 10) : "");
  const getJSON = async (url) => {
    const res = await fetch(url, { cache: "no-store" });
    if (!res.ok) throw new Error(String(res.status));
    return res.json();
  };
  const show = (rowId, id, meta) => {
    const row = document.getElementById(rowId);
    if (!row || !id) return;
    row.querySelector('[data-slot="id"]').textContent = id;
    row.querySelector('[data-slot="meta"]').textContent = meta;
    row.hidden = false;
  };

  // The three rows load at the same time: a slow or failing request for one
  // row never delays or hides another.
  (async () => { try {
    const build = await releases.latestBuild();
    if (!build) throw new Error("no current build");
    let meta = day(build.publishedAt);
    try {
      if (!build.buildManifest) throw new Error("no build manifest");
      const bm = await getJSON(releases.fileUrl(build.buildManifest));
      const def = (bm.dataset && bm.dataset.default) || {};
      const cal = (bm.gates && bm.gates.calibration) || {};
      const bits = [day(bm.created_at) || day(build.publishedAt)];
      if (def.n_exported_households)
        bits.push(def.n_exported_households.toLocaleString("en-US") + " households");
      const loss = def.final_loss ?? cal.final_loss;
      if (typeof loss === "number") bits.push("calibration loss " + loss.toFixed(3));
      if (typeof cal.fraction_within_10pct === "number")
        bits.push(Math.round(cal.fraction_within_10pct * 100) + "% of targets within 10%");
      meta = bits.join(" · ");
    } catch (_) {}
    show("release-row-latest", build.id, meta);
  } catch (_) {} })();

  (async () => { try {
    const manifest = await getJSON(PY_MANIFEST);
    const us = manifest.data_releases && manifest.data_releases.us;
    if (us && us.build_id) {
      const cert = us.certification || {};
      const bits = ["policyengine.py " + (manifest.bundle_version || "")];
      if (cert.certified_for_model_version)
        bits.push("policyengine-us " + cert.certified_for_model_version);
      show("release-row-certified", us.build_id, bits.join(" · "));
    }
  } catch (_) {} })();

  // Local-area (non-default) row. Same cannot-go-stale contract as the rows
  // above: find the local-area build, then read its release manifest (the
  // build date) and its build manifest (households, targets and the share of
  // targets within 10%). If no local build is published, or either manifest
  // is missing, the row and its note stay hidden.
  (async () => { try {
    const build = await releases.localAreaBuild();
    if (!build) throw new Error("no local build");
    const [rm, bm] = await Promise.all([
      getJSON(releases.fileUrl(build.folder + "release_manifest.json")),
      getJSON(releases.fileUrl(build.buildManifest)),
    ]);
    const dataset = bm.dataset || {};
    const cal = bm.calibration || {};

    const bits = [];
    // A build-folder release manifest records built_at at its top level (its
    // `build` is the build's name); a tagged one, in its `build` object.
    const builtAt =
      rm.built_at || (rm.build && rm.build.built_at) || build.publishedAt;
    const date = day(builtAt || "");
    if (date) bits.push(date);
    if (typeof dataset.households === "number")
      bits.push(dataset.households.toLocaleString("en-US") + " households");
    if (typeof cal.n_targets === "number")
      bits.push(cal.n_targets.toLocaleString("en-US") + " targets");
    if (typeof cal.fraction_within_10pct === "number")
      bits.push(
        Math.round(cal.fraction_within_10pct * 100) + "% of targets within 10%"
      );

    show("release-row-local", build.id, bits.join(" · "));
    const note = document.getElementById("release-local-note");
    if (note) note.hidden = false;
  } catch (_) {} })();
})();
