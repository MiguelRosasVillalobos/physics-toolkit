"""Free exact-DOI OpenAlex lookups; no text inference or paid search endpoints."""
from datetime import datetime, timezone
import json
import math
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .inspire import normalize_doi


class OpenAlexError(ValueError):
    def __init__(self, message, stop_batch=False, kind=None):
        super().__init__(message)
        self.stop_batch = stop_batch
        self.kind = kind


def _labels(items):
    result = []
    for item in items or []:
        if not isinstance(item, dict) or not isinstance(item.get("display_name"), str):
            raise OpenAlexError("OpenAlex devolvió etiquetas no válidas.")
        score = item.get("score")
        if score is not None:
            if not isinstance(score, (int, float)) or not math.isfinite(score) or not 0 <= score <= 1:
                raise OpenAlexError("OpenAlex devolvió una puntuación no válida.")
        name = " ".join(item["display_name"].split())
        if name:
            result.append({"id": item.get("id"), "display_name": name, "score": score})
    return result


def snapshot_from_work(data, expected_dois):
    expected_dois = tuple(expected_dois)
    try:
        doi = normalize_doi(data.get("doi") or data.get("ids", {}).get("doi") or "")
        if doi not in {normalize_doi(value) for value in expected_dois}:
            error = OpenAlexError("El DOI devuelto por OpenAlex no corresponde al artículo solicitado.", kind="doi_mismatch")
            error.expected_dois = list(expected_dois)
            error.received_doi = doi
            raise error
        identifier = data["id"]
        if not re.fullmatch(r"https://openalex\.org/W\d+", identifier):
            raise OpenAlexError("OpenAlex devolvió un identificador de artículo no válido.")
        primary = data.get("primary_topic")
        return {
            "status": "ok", "id": identifier, "doi": doi,
            "title": data.get("display_name") or data.get("title") or "",
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "keywords": _labels(data.get("keywords")),
            "topics": _labels(data.get("topics")),
            "primary_topic": _labels([primary])[0] if primary else None,
        }
    except OpenAlexError:
        raise
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise OpenAlexError("OpenAlex devolvió metadatos incompletos o no válidos.") from exc


class OpenAlexClient:
    def fetch_paper(self, paper):
        if not paper.dois:
            return {"status": "no_doi", "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "keywords": [], "topics": [], "primary_topic": None}
        headers = {"Accept": "application/json", "User-Agent": "PhysicsToolkit-ReferenceLab/0.1"}
        api_key = os.environ.get("OPENALEX_API_KEY")
        if api_key:
            headers["Authorization"] = "Bearer " + api_key
        for value in paper.dois:
            doi = normalize_doi(value)
            url = "https://api.openalex.org/works/https://doi.org/" + quote(doi, safe="/")
            try:
                with urlopen(Request(url, headers=headers), timeout=25) as response:
                    data = json.load(response)
                return snapshot_from_work(data, paper.dois)
            except HTTPError as exc:
                exc.close()
                if exc.code == 404:
                    continue
                if exc.code in (401, 403):
                    raise OpenAlexError("OpenAlex rechazó el acceso. Puedes configurar una clave gratuita con OPENALEX_API_KEY.", stop_batch=True) from exc
                if exc.code == 429:
                    raise OpenAlexError("OpenAlex ha limitado las consultas. Espera y vuelve a intentarlo.", stop_batch=True) from exc
                raise OpenAlexError(f"OpenAlex no pudo completar la consulta (HTTP {exc.code}).",
                                    stop_batch=exc.code == 402 or exc.code >= 500) from exc
            except (URLError, TimeoutError, OSError) as exc:
                raise OpenAlexError("No se pudo conectar con OpenAlex. Comprueba la conexión.", stop_batch=True) from exc
            except (ValueError, UnicodeError) as exc:
                if isinstance(exc, OpenAlexError):
                    raise
                raise OpenAlexError("OpenAlex no devolvió JSON válido.") from exc
        return {"status": "not_found", "fetched_at": datetime.now(timezone.utc).isoformat(),
                "dois": list(paper.dois), "keywords": [], "topics": [], "primary_topic": None}
