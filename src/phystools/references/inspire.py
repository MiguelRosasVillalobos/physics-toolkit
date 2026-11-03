"""Small, read-only INSPIRE client. No network access occurs on import."""
from dataclasses import dataclass, field
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlencode
from urllib.request import Request, urlopen


class InspireError(ValueError):
    """An actionable lookup or metadata error."""
    def __init__(self, message, stop_batch=False):
        super().__init__(message)
        self.stop_batch = stop_batch


def normalize_doi(value: str) -> str:
    value = value.strip()
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value, flags=re.I)
    value = re.sub(r"^doi:\s*", "", value, flags=re.I)
    value = unquote(value).strip().lower()
    if not re.fullmatch(r"10\.\d{4,9}/[^\s]+", value):
        raise InspireError("Introduce un DOI válido, por ejemplo 10.1103/PhysRevLett.19.1264.")
    return value


@dataclass(frozen=True)
class Paper:
    inspire_id: str
    title: str
    authors: tuple[str, ...] = ()
    year: str = ""
    journal: str = ""
    dois: tuple[str, ...] = ()
    abstract: str = ""
    metadata: dict = field(default_factory=dict)
    enrichments: dict = field(default_factory=dict)

    @property
    def url(self):
        return f"https://inspirehep.net/literature/{self.inspire_id}"


def paper_from_record(record: dict, requested_doi: str | None = None) -> Paper:
    """Use control_number: the DOI endpoint's top-level id is itself a DOI."""
    try:
        meta = record["metadata"]
        recid = str(meta["control_number"])
        title = next(item["title"].strip() for item in meta["titles"] if item.get("title", "").strip())
        if not recid.isdigit():
            raise ValueError("invalid control number")
        dois = {normalize_doi(item["value"]) for item in meta.get("dois", [])}
        if requested_doi is not None and requested_doi not in dois:
            raise InspireError("INSPIRE devolvió un registro que no corresponde al DOI solicitado.")
        publications = meta.get("publication_info", [])
        year = next((str(p["year"]) for p in publications if p.get("year")), "")
        year = year or str(meta.get("preprint_date", ""))[:4]
        year = year or next((str(p["date"])[:4] for p in meta.get("imprints", []) if p.get("date")), "")
        journal = next((p["journal_title"] for p in publications if p.get("journal_title")), "")
        return Paper(
            inspire_id=recid, title=title,
            authors=tuple(a["full_name"] for a in meta.get("authors", []) if a.get("full_name")),
            year=year, journal=journal, dois=tuple(sorted(dois)),
            abstract=next((a["value"] for a in meta.get("abstracts", []) if a.get("value")), ""),
            metadata=meta,
        )
    except InspireError:
        raise
    except (KeyError, TypeError, ValueError, StopIteration, AttributeError) as exc:
        raise InspireError("INSPIRE devolvió metadatos incompletos o no válidos.") from exc


@dataclass(frozen=True)
class RelatedPage:
    papers: tuple[Paper, ...]
    total: int
    next_page: int | None


class InspireClient:
    def _get_json(self, path):
        request = Request(
            "https://inspirehep.net/api/" + path,
            headers={"Accept": "application/json", "User-Agent": "PhysicsToolkit-ReferenceLab/0.1"},
        )
        try:
            with urlopen(request, timeout=25) as response:
                return json.load(response)
        except HTTPError as exc:
            exc.close()
            if exc.code == 404:
                raise InspireError("Este DOI o registro no está en INSPIRE. No significa que el artículo no exista.") from exc
            if exc.code == 429:
                raise InspireError("INSPIRE ha limitado las consultas. Espera al menos 5 segundos y reintenta.", stop_batch=True) from exc
            raise InspireError(f"INSPIRE no pudo completar la consulta (HTTP {exc.code}). Reintenta más tarde.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise InspireError("No se pudo conectar con INSPIRE. Comprueba tu conexión y reintenta.", stop_batch=True) from exc
        except (ValueError, UnicodeError) as exc:
            raise InspireError("INSPIRE no devolvió una respuesta JSON válida.") from exc

    def fetch_doi(self, value: str) -> Paper:
        doi = normalize_doi(value)
        return paper_from_record(self._get_json("doi/" + quote(doi, safe="/")), doi)

    def fetch_record(self, inspire_id: str) -> Paper:
        if not str(inspire_id).isdigit():
            raise InspireError("Identificador INSPIRE no válido.")
        paper = paper_from_record(self._get_json("literature/" + str(inspire_id)))
        if paper.inspire_id != str(inspire_id):
            raise InspireError("INSPIRE devolvió otro registro.")
        return paper

    def fetch_keywords(self, inspire_id: str) -> Paper:
        if not str(inspire_id).isdigit():
            raise InspireError("Identificador INSPIRE no válido.")
        data = self._get_json("literature?" + urlencode({"q": f"recid:{inspire_id}", "size": 1,
                                                       "fields": "control_number,titles,keywords"}))
        try:
            record = data["hits"]["hits"][0]
            paper = paper_from_record(record)
            if paper.inspire_id != str(inspire_id):
                raise InspireError("INSPIRE devolvió otro registro.")
            # An explicit empty list marks a checked record, rather than an old sparse cache.
            paper.metadata.setdefault("keywords", [])
            return paper
        except (KeyError, TypeError, IndexError) as exc:
            raise InspireError("INSPIRE no devolvió la ficha de palabras clave solicitada.") from exc

    def fetch_related(self, inspire_id: str, direction: str, page: int = 1) -> RelatedPage:
        if direction not in ("references", "citations") or not str(inspire_id).isdigit() or page < 1:
            raise InspireError("Consulta de relaciones no válida.")
        operator = "citedby" if direction == "references" else "refersto"
        query = urlencode({
            "q": f"{operator}:recid:{inspire_id}", "size": 25, "page": page, "sort": "mostrecent",
            "fields": "control_number,titles,authors,dois,publication_info,preprint_date,imprints,abstracts,arxiv_eprints,keywords",
        })
        data = self._get_json("literature?" + query)
        try:
            hits = data["hits"]
            total = hits["total"]
            if isinstance(total, dict):
                total = total["value"]
            total = int(total)
            records = hits["hits"]
            papers = tuple(paper_from_record(record) for record in records)
            # INSPIRE's search window stops at 10,000 even if the total is larger.
            has_next = bool(data.get("links", {}).get("next")) and page * 25 < min(total, 10000)
            if has_next and not records:
                raise ValueError("empty intermediate page")
            return RelatedPage(papers, total, page + 1 if has_next else None)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise InspireError("INSPIRE devolvió una página de relaciones no válida.") from exc
