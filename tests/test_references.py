"""Bibliography membership, identity, persistence and API failure regressions."""
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from phystools.references.inspire import InspireClient, InspireError, Paper, normalize_doi, paper_from_record
from phystools.references.store import BibliographyStore


DOI = "10.1103/physrevlett.19.1264"
RECORD = {"id": DOI, "metadata": {
    "control_number": 51188, "titles": [{"title": "A Model of Leptons"}],
    "authors": [{"full_name": "Weinberg, Steven"}], "dois": [{"value": DOI}],
    "publication_info": [{"year": 1967, "journal_title": "Phys.Rev.Lett."}],
}}


class InspireTests(unittest.TestCase):
    def test_normalization_and_actual_endpoint_identity(self):
        for value in (DOI.upper(), " doi: " + DOI, "https://doi.org/" + DOI, "http://dx.doi.org/" + DOI):
            self.assertEqual(normalize_doi(value), DOI)
        for value in ("", "no-doi", "10.1234/has spaces", "https://example.org/10.1234/test"):
            with self.assertRaises(InspireError):
                normalize_doi(value)
        with patch("phystools.references.inspire.urlopen", return_value=BytesIO(json.dumps(RECORD).encode())) as request:
            paper = InspireClient().fetch_doi(DOI)
        self.assertEqual(paper.inspire_id, "51188")
        self.assertEqual(paper.year, "1967")
        self.assertEqual(paper.authors, ("Weinberg, Steven",))
        self.assertEqual(request.call_args.args[0].full_url, "https://inspirehep.net/api/doi/" + DOI)

    def test_errors_and_mismatched_metadata(self):
        for error, expected in ((HTTPError("url", 404, "", {}, None), "no está en INSPIRE"),
                                (HTTPError("url", 429, "", {}, None), "5 segundos"),
                                (HTTPError("url", 503, "", {}, None), "HTTP 503"),
                                (URLError("offline"), "conectar"), (TimeoutError(), "conectar")):
            with self.subTest(error=error), patch("phystools.references.inspire.urlopen", side_effect=error):
                with self.assertRaisesRegex(InspireError, expected):
                    InspireClient().fetch_doi(DOI)
        with patch("phystools.references.inspire.urlopen", return_value=BytesIO(b"not JSON")):
            with self.assertRaisesRegex(InspireError, "JSON"):
                InspireClient().fetch_doi(DOI)
        with self.assertRaisesRegex(InspireError, "no corresponde"):
            paper_from_record(RECORD, "10.1234/another")
        for record in ({}, {"metadata": {}}, {"metadata": None}):
            with self.assertRaises(InspireError):
                paper_from_record(record, DOI)


class BibliographyTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "library.sqlite3"
        self.store = BibliographyStore(self.path)
        self.addCleanup(lambda: self.store.close())
        self.a = self.store.create_bibliography("Tesis")
        self.b = self.store.create_bibliography("QCD")
        self.p = paper_from_record(RECORD, DOI)
        self.q = Paper("4328", "Partial Symmetries of Weak Interactions", dois=("10.1016/0029-5582(61)90469-2",))

    def test_merge_subset_copy_and_reopen(self):
        self.assertEqual(self.store.add_paper(self.a, self.p), 1)
        self.assertEqual(self.store.add_paper(self.a, self.p), 0)
        self.store.add_paper(self.b, self.p)
        self.store.add_paper(self.b, self.q)
        union = self.store.merge_bibliographies("Unión", [self.a, self.b])
        subset = self.store.create_bibliography("Selección", [self.p.inspire_id])
        self.assertEqual(self.store.copy_papers([self.p.inspire_id, self.q.inspire_id], subset), 1)
        self.assertEqual(len(self.store.papers(union)), 2)
        self.assertEqual(len(self.store.papers(self.a)), 1)
        self.assertEqual(len(self.store.papers(self.b)), 2)
        self.store.close()
        self.store = BibliographyStore(self.path)
        self.assertEqual(self.store.find_doi("https://doi.org/" + DOI), self.p)
        self.assertEqual({p.inspire_id for p in self.store.papers(subset)}, {"51188", "4328"})

    def test_removal_and_deletion_do_not_change_other_bibliographies(self):
        self.store.add_paper(self.a, self.p)
        self.store.add_paper(self.b, self.p)
        self.store.remove_papers(self.a, [self.p.inspire_id])
        self.assertEqual(self.store.papers(self.a), [])
        self.assertEqual(self.store.papers(self.b), [self.p])
        self.store.delete_bibliography(self.b)
        self.assertEqual(self.store.find_doi(DOI), self.p)

    def test_invalid_actions_are_atomic(self):
        self.store.add_paper(self.a, self.p)
        for name in (" ", "tesis"):
            with self.assertRaises(ValueError):
                self.store.create_bibliography(name)
        with self.assertRaises(ValueError):
            self.store.create_bibliography("Broken", [self.p.inspire_id, "missing"])
        with self.assertRaises(ValueError):
            self.store.merge_bibliographies("Broken merge", [self.a, 999])
        with self.assertRaises(ValueError):
            self.store.copy_papers([self.p.inspire_id, "missing"], self.b)
        self.assertEqual(len(self.store.bibliographies()), 2)
        self.assertEqual(self.store.papers(self.b), [])

    def test_doi_aliases_and_conflicting_records(self):
        alias = "10.1234/another"
        paper = Paper("51188", "Paper", dois=(DOI, alias))
        self.store.add_paper(self.a, paper)
        self.assertEqual(self.store.find_doi(alias).inspire_id, "51188")
        with self.assertRaises(ValueError):
            self.store.add_paper(self.b, Paper("999", "Conflicting", dois=(DOI,)))
        self.assertEqual(self.store.papers(self.b), [])
        self.assertEqual(self.store.find_doi(DOI), paper)

    def test_deleted_id_is_not_reused_for_inflight_import(self):
        self.store.delete_bibliography(self.b)
        new = self.store.create_bibliography("Nueva")
        self.assertNotEqual(new, self.b)
        with self.assertRaises(ValueError):
            self.store.add_paper(self.b, self.p)
        self.assertEqual(self.store.papers(new), [])


if __name__ == "__main__":
    unittest.main()
