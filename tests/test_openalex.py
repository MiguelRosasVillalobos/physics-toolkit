"""Exact-DOI free lookups, provenance and independent external cache regressions."""
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from phystools.references.inspire import InspireClient, Paper
from phystools.references.openalex import OpenAlexClient, OpenAlexError, snapshot_from_work
from phystools.references.store import BibliographyStore
from phystools.references.topics import assignments, external_keywords


DOI = "10.1103/physrevlett.19.1264"
WORK = {"id": "https://openalex.org/W2070151728", "doi": "https://doi.org/" + DOI,
        "title": "A Model of Leptons",
        "keywords": [{"id": "https://openalex.org/keywords/leptons", "display_name": "leptons", "score": .89},
                     {"id": "https://openalex.org/keywords/noise", "display_name": "Noise", "score": .01}],
        "primary_topic": {"id": "https://openalex.org/T10048", "display_name": "Particle physics", "score": .98},
        "topics": [{"display_name": "Tiny secondary topic", "score": .001}]}


class OpenAlexTests(unittest.TestCase):
    def setUp(self):
        self.paper = Paper("51188", "A Model of Leptons", dois=(DOI,))

    def test_lookup_is_by_exact_doi_and_keeps_scores_ids_and_date(self):
        with patch("phystools.references.openalex.urlopen", return_value=BytesIO(json.dumps(WORK).encode())) as get:
            snapshot = OpenAlexClient().fetch_paper(self.paper)
        self.assertEqual(get.call_args.args[0].full_url, "https://api.openalex.org/works/https://doi.org/" + DOI)
        self.assertEqual(snapshot["doi"], DOI)
        self.assertEqual(snapshot["id"], WORK["id"])
        self.assertEqual(snapshot["keywords"][0]["score"], .89)
        self.assertTrue(snapshot["fetched_at"])

    def test_mismatched_doi_and_invalid_scores_are_rejected(self):
        with self.assertRaises(OpenAlexError) as raised:
            snapshot_from_work({**WORK, "doi": "https://doi.org/10.1234/wrong"}, [DOI])
        self.assertEqual(raised.exception.kind, "doi_mismatch")
        self.assertEqual(raised.exception.expected_dois, [DOI])
        for data in ({**WORK, "doi": "https://doi.org/10.1234/wrong"},
                     {**WORK, "keywords": [{"display_name": "X", "score": float("nan")}]},
                     {**WORK, "id": "https://example.org/W1"}, {}):
            with self.assertRaises(OpenAlexError):
                snapshot_from_work(data, [DOI])

    def test_no_doi_does_not_trigger_a_title_search_or_network_request(self):
        with patch("phystools.references.openalex.urlopen") as get:
            result = OpenAlexClient().fetch_paper(Paper("1", "A very similar title"))
        get.assert_not_called()
        self.assertEqual(result["status"], "no_doi")

    def test_not_found_and_aliases(self):
        error = HTTPError("url", 404, "", {}, None)
        with patch("phystools.references.openalex.urlopen", side_effect=error):
            result = OpenAlexClient().fetch_paper(self.paper)
        self.assertEqual(result["status"], "not_found")
        self.assertEqual(result["dois"], [DOI])
        with patch("phystools.references.openalex.urlopen", side_effect=[HTTPError("url", 404, "", {}, None), BytesIO(json.dumps(WORK).encode())]):
            paper = Paper("51188", "Paper", dois=("10.1234/alias", DOI))
            self.assertEqual(OpenAlexClient().fetch_paper(paper)["status"], "ok")

    def test_rate_limits_network_errors_and_bad_json(self):
        for error in (HTTPError("url", 429, "", {}, None), URLError("offline")):
            with patch("phystools.references.openalex.urlopen", side_effect=error):
                with self.assertRaises(OpenAlexError) as raised:
                    OpenAlexClient().fetch_paper(self.paper)
            self.assertTrue(raised.exception.stop_batch)
        with patch("phystools.references.openalex.urlopen", return_value=BytesIO(b"not JSON")):
            with self.assertRaises(OpenAlexError):
                OpenAlexClient().fetch_paper(self.paper)

    def test_keyword_and_primary_topic_sources_are_distinct_and_thresholded(self):
        from dataclasses import replace
        paper = replace(self.paper, enrichments={"openalex": snapshot_from_work(WORK, [DOI])})
        self.assertEqual(assignments({"51188": paper}, {}, "openalex")["51188"], {"leptons": "leptons"})
        self.assertEqual(assignments({"51188": paper}, {}, "openalex_topics")["51188"], {"particle physics": "Particle physics"})
        self.assertEqual(assignments({"51188": paper}, {}, "inspire")["51188"], {})
        words = external_keywords(paper)
        self.assertTrue(any("OpenAlex" in provider and name == "leptons" for name, provider in words))
        self.assertNotIn("noise", assignments({"51188": paper}, {}, "all")["51188"])

    def test_external_cache_survives_inspire_refresh_and_does_not_change_raw_payload(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "library.sqlite3"
            store = BibliographyStore(path)
            try:
                a = store.create_bibliography("A")
                store.add_paper(a, self.paper)
                store.set_topics(["51188"], "My label")
                original = store.db.execute("SELECT payload FROM papers").fetchone()[0]
                store.save_enrichment(a, "51188", snapshot_from_work(WORK, [DOI]))
                self.assertEqual(store.db.execute("SELECT payload FROM papers").fetchone()[0], original)
                store.refresh_metadata(a, "51188", self.paper)
            finally:
                store.close()
            store = BibliographyStore(path)
            try:
                self.assertEqual(store.papers(a)[0].enrichments["openalex"]["status"], "ok")
                self.assertIn("my label", store.personal_topics()["51188"])
                self.assertNotIn("enrichments", json.loads(store.db.execute("SELECT payload FROM papers").fetchone()[0]))
                with self.assertRaises(ValueError):
                    store.save_enrichment(a, "51188", {"status": "ok", "doi": "10.1234/wrong"})
            finally:
                store.close()

    def test_sparse_inspire_keyword_lookup_validates_identity_and_marks_empty(self):
        record = {"metadata": {"control_number": 51188, "titles": [{"title": "Paper"}]}}
        with patch.object(InspireClient, "_get_json", return_value={"hits": {"hits": [record]}}):
            paper = InspireClient().fetch_keywords("51188")
        self.assertEqual(paper.metadata["keywords"], [])
