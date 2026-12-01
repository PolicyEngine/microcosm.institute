"""Check the Dynamics progress page (dynamics/progress.html).

StaticPageTest reads the file with the standard library alone. ProgressPageTest
loads the page in headless Chromium through Python Playwright, answering or
refusing every request itself, so it needs no network; it is skipped when
Playwright is not installed. Nothing runs this file automatically: the site has
no CI. Run it from the repository root before changing the page:

    python3 scripts/check-dynamics-progress.py StaticPageTest
    uv run --with playwright python -m playwright install chromium
    uv run --with playwright python scripts/check-dynamics-progress.py

The first command runs only the static checks; the last runs both.
CHROMIUM_EXECUTABLE names a Chromium binary to use instead of Playwright's.
Set PROGRESS_JSON and SCORECARD_JSON to local copies of upstream's
docs/progress/progress.json and scorecard.json to check that the baked copies
equal them.
"""

import json
import os
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # StaticPageTest still runs.
    sync_playwright = None

PAGE_URL = "https://microcosm.institute/dynamics/progress"
UPSTREAM = "https://raw.githubusercontent.com/PolicyEngine/microcosm-dynamics/master/docs/progress"
PROGRESS_URL = f"{UPSTREAM}/progress.json"
SCORECARD_URL = f"{UPSTREAM}/scorecard.json"
HTML = (Path(__file__).resolve().parents[1] / "dynamics/progress.html").read_text(
    encoding="utf-8"
)


# The base the page's noteHref resolves relative note targets against.
UPSTREAM_DOCS = re.search(r'var UPSTREAM_DOCS =\s*"([^"]+)";', HTML)[1]
NOTE_LINK = re.compile(r"\[([^\]]+)\]\(([^()\s]+)\)")
FORECAST_ENDINGS = {
    "stopped": ", as of the snapshot. Dates are point-in-time forecasts, not commitments.",
    # master's wording, which the running state keeps
    "running": ". Dates are point-in-time forecasts, not commitments; the ledger"
    " records every revision with its reasons.",
}
COPY_SELECTORS = {
    "lede": "#lede-campaign",
    "built": "#built-note",
    "source": "#snapshot-source",
    "milestones": "#milestones-heading",
}


def baked_literal(name):
    return re.search(rf"^  var {name} = (.*);$", HTML, re.MULTILINE)[1]


def baked(name):
    return json.loads(baked_literal(name))


def copy_state(state):
    """COPY[state]'s string fields, read from the page's script."""
    block = re.search(
        rf"^    {state}: \{{\n(.*?)\n    \}},?$", HTML, re.MULTILINE | re.DOTALL
    )[1]
    return dict(re.findall(r'^      (\w+): "([^"\\]*)",?$', block, re.MULTILINE))


def forecast_note(state):
    """The forecast note the page should render from the baked forecast."""
    forecast = baked("BAKED")["forecast"]
    return (
        f"From the pre-registered timeline ledger, entry {forecast['ledger_entry']}"
        f" (registered {forecast['registered_at']}){FORECAST_ENDINGS[state]}"
    )


class StaticElement(HTMLParser):
    """Text and (label, target) links of the first element with a given id."""

    def __init__(self, element_id):
        super().__init__(convert_charrefs=True)
        self.element_id = element_id
        self.depth = 0
        self.parts = []
        self.links = []
        self.anchor = None
        self.found = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.depth:
            self.depth += 1
            if tag == "a":
                self.anchor = (attrs.get("href"), [])
        elif attrs.get("id") == self.element_id and not self.found:
            self.depth = 1
            self.found = True

    def handle_endtag(self, tag):
        if self.depth:
            self.depth -= 1
            if tag == "a" and self.anchor:
                href, parts = self.anchor
                self.links.append((" ".join("".join(parts).split()), href))
                self.anchor = None

    def handle_data(self, data):
        if self.depth:
            self.parts.append(data)
            if self.anchor:
                self.anchor[1].append(data)

    @property
    def text(self):
        return " ".join("".join(self.parts).split())


def static(element_id):
    parser = StaticElement(element_id)
    parser.feed(HTML)
    if not parser.found:
        raise AssertionError(f"no element with id {element_id!r}")
    return parser


class StaticPageTest(unittest.TestCase):
    def test_baked_blobs_parse_and_cannot_end_the_inline_script(self):
        for name in ("BAKED", "BAKED_SCORECARD"):
            self.assertIsNone(
                re.search(r"</script|<!--", baked_literal(name), re.IGNORECASE), name
            )
            value = baked(name)
            self.assertIsInstance(value, dict, name)
            self.assertTrue(value.get("as_of"), name)

    def test_static_notice_equals_the_baked_note(self):
        note = baked("BAKED")["archived"]["note"]
        notice = static("archived-text")
        self.assertEqual(
            notice.text, "Historical snapshot. " + NOTE_LINK.sub(r"\1", note)
        )
        # Every link in today's note is relative, so the page resolves it
        # against upstream's docs/ folder (noteHref); each label keeps its link.
        self.assertTrue(NOTE_LINK.findall(note))
        self.assertEqual(
            notice.links,
            [
                (label, urljoin(UPSTREAM_DOCS, target))
                for label, target in NOTE_LINK.findall(note)
            ],
        )

    def test_static_copy_equals_copy_stopped(self):
        copy = copy_state("stopped")
        self.assertEqual(set(COPY_SELECTORS) | {"forecast"}, set(copy))
        for field, selector in COPY_SELECTORS.items():
            self.assertEqual(static(selector[1:]).text, copy[field], field)

    def test_forecast_note_endings_and_its_empty_static_target(self):
        for state, ending in FORECAST_ENDINGS.items():
            self.assertEqual(copy_state(state)["forecast"], ending, state)
        self.assertEqual(copy_state("running")["milestones"], "Recent milestones")
        self.assertEqual(static("forecast-note").text, "")

    def test_static_as_of_line_gives_the_baked_date(self):
        self.assertEqual(
            static("asof").text,
            f"Snapshot of {baked('BAKED')['as_of'][:10]} (UTC).",
        )

    def test_baked_copies_equal_upstream_when_given(self):
        checked = 0
        for name, variable in (
            ("BAKED", "PROGRESS_JSON"),
            ("BAKED_SCORECARD", "SCORECARD_JSON"),
        ):
            path = os.getenv(variable)
            if path:
                upstream = json.loads(Path(path).read_text(encoding="utf-8"))
                self.assertEqual(baked(name), upstream, name)
                checked += 1
        if not checked:
            self.skipTest(
                "set PROGRESS_JSON or SCORECARD_JSON to compare with upstream"
            )


class ProgressPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise unittest.SkipTest("Playwright is not installed")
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
            "#milestones-heading",
        ):
            self.assertEqual(
                baked_page.locator(selector).inner_text(),
                static_page.locator(selector).inner_text(),
            )
        links = "links => links.map(a => [a.textContent, a.href])"
        self.assertEqual(
            baked_page.locator("#archived-text a").evaluate_all(links),
            static_page.locator("#archived-text a").evaluate_all(links),
        )
        self.assertEqual(
            baked_page.locator("#forecast-note").inner_text(), forecast_note("stopped")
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
        self.assertEqual(
            page.locator("#milestones-heading").inner_text(), "Recent milestones"
        )
        self.assertEqual(
            page.locator("#forecast-note").inner_text(), forecast_note("running")
        )
        self.assertTrue(page.locator("#scorecard-section").is_visible())
        self.assertFalse(page.locator("#scorecard-asof").is_visible())

    def test_incomplete_fetches_preserve_the_baked_sections(self):
        # The fetched progress has no links, so render() throws at
        # data.links.forEach after rewriting the sections above it. The fetch
        # chain's .catch then renders BAKED again, and this test checks that
        # every section comes back as baked.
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
