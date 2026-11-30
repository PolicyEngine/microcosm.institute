"""Check the progress page offline with Python Playwright and Chromium."""

import json
import os
import re
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGE_URL = "https://microcosm.institute/dynamics/progress"
UPSTREAM = "https://raw.githubusercontent.com/PolicyEngine/microcosm-dynamics/master/docs/progress"
PROGRESS_URL = f"{UPSTREAM}/progress.json"
SCORECARD_URL = f"{UPSTREAM}/scorecard.json"
HTML = (Path(__file__).resolve().parents[1] / "dynamics/progress.html").read_text(
    encoding="utf-8"
)


def baked(name):
    literal = re.search(rf"^  var {name} = (.*);$", HTML, re.MULTILINE)[1]
    return json.loads(literal)


class ProgressPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(
            executable_path=os.getenv("CHROMIUM_EXECUTABLE")
        )
        cls.addClassCleanup(cls.browser.close)

    def load(self, responses=None, javascript=True):
        page = self.browser.new_page(java_script_enabled=javascript)
        self.addCleanup(page.close)
        page.set_default_timeout(3000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        responses = responses or {}

        def respond(route):
            url = route.request.url
            if url == PAGE_URL:
                route.fulfill(content_type="text/html; charset=utf-8", body=HTML)
            elif url in responses and responses[url] is None:
                route.fulfill(status=500, headers={"Access-Control-Allow-Origin": "*"})
            elif url in responses:
                route.fulfill(
                    json=responses[url], headers={"Access-Control-Allow-Origin": "*"}
                )
            else:
                route.abort()

        page.route("**/*", respond)
        page.goto(PAGE_URL, wait_until="networkidle")
        self.assertEqual(errors, [])
        return page

    def test_baked_and_static_archive_match(self):
        baked_page = self.load()
        static_page = self.load(javascript=False)
        for selector in (
            "#archived-text",
            "#asof",
            "#lede-campaign",
            "#built-note",
            "#snapshot-source",
        ):
            self.assertEqual(
                baked_page.locator(selector).inner_text(),
                static_page.locator(selector).inner_text(),
            )
        progress_date = baked("BAKED")["as_of"][:10]
        scorecard_date = baked("BAKED_SCORECARD")["as_of"][:10]
        self.assertEqual(
            baked_page.locator("#asof").inner_text(),
            f"Snapshot of {progress_date} (UTC).",
        )
        self.assertEqual(
            baked_page.locator("#scorecard-asof").inner_text(),
            f"Scorecard as of {scorecard_date}.",
        )
        self.assertFalse(static_page.locator("#scorecard-section").is_visible())
        self.assertNotIn(
            "live", baked_page.locator("#snapshot-source").inner_text().lower()
        )

    def test_http_errors_preserve_the_baked_sections(self):
        page = self.load({PROGRESS_URL: None, SCORECARD_URL: None})
        baked_page = self.load()
        self.assertEqual(
            page.locator("main").inner_text(), baked_page.locator("main").inner_text()
        )

    def test_fetched_archive_and_scorecard_have_independent_dates(self):
        progress = baked("BAKED")
        progress["as_of"] = "2030-01-01T00:00Z"
        progress["archived"]["note"] = (
            "<em>Snapshot</em> [ledger](<parity-ledger.md>) [external](https://example.org/)"
        )
        scorecard = baked("BAKED_SCORECARD")
        scorecard["as_of"] = "2030-01-03"
        page = self.load({PROGRESS_URL: progress, SCORECARD_URL: scorecard})
        note = page.locator("#archived-text")
        self.assertEqual(
            note.inner_text(), "Historical snapshot. <em>Snapshot</em> ledger external"
        )
        self.assertEqual(note.locator("em").count(), 0)
        self.assertEqual(note.locator("a").count(), 1)
        self.assertEqual(
            note.locator("a").get_attribute("href"),
            "https://github.com/PolicyEngine/microcosm-dynamics/blob/master/docs/parity-ledger.md",
        )
        self.assertEqual(
            page.locator("#asof").inner_text(),
            "Snapshot of 2030-01-01 (UTC) · from the repository.",
        )
        self.assertEqual(page.locator(".live-dot").count(), 0)
        self.assertEqual(
            page.locator("#scorecard-asof").inner_text(), "Scorecard as of 2030-01-03."
        )

    def test_unarchived_progress_and_undated_scorecard(self):
        progress = baked("BAKED")
        del progress["archived"]
        scorecard = baked("BAKED_SCORECARD")
        del scorecard["as_of"]
        page = self.load({PROGRESS_URL: progress, SCORECARD_URL: scorecard})
        self.assertFalse(page.locator("#archived").is_visible())
        self.assertEqual(page.locator(".live-dot").count(), 1)
        self.assertIn("campaign running", page.locator("#lede-campaign").inner_text())
        self.assertIn("repository today", page.locator("#built-note").inner_text())
        self.assertTrue(page.locator("#scorecard-section").is_visible())
        self.assertFalse(page.locator("#scorecard-asof").is_visible())

    def test_incomplete_fetches_preserve_the_baked_sections(self):
        progress = baked("BAKED")
        del progress["archived"], progress["links"]
        progress["as_of"] = "2026-09-10"
        scorecard = {
            "as_of": "2026-10-25",
            "gates": [],
            "headline": "Incomplete scorecard",
        }
        page = self.load({PROGRESS_URL: progress, SCORECARD_URL: scorecard})
        baked_page = self.load()
        self.assertEqual(
            page.locator("main").inner_text(), baked_page.locator("main").inner_text()
        )


if __name__ == "__main__":
    unittest.main()
