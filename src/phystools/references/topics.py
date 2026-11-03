"""Explicit topic assignments and descriptive comparisons of a local corpus."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import re
import unicodedata

UNTAGGED = "\x00untagged"
SOURCES = {"Mis temas": "manual", "INSPIRE": "inspire", "OpenAlex": "openalex",
           "Temas OA": "openalex_topics", "Todas": "all", "Ambos": "both"}


def topic_key(label):
    return " ".join(unicodedata.normalize("NFKC", label).split()).casefold()


def clean_topics(labels):
    if isinstance(labels, str):
        labels = re.split(r"[;\n]", labels)
    result = {}
    for label in labels:
        label = " ".join(unicodedata.normalize("NFKC", label).split())
        if not label:
            continue
        if len(label) > 120 or any(unicodedata.category(c).startswith("C") for c in label):
            raise ValueError("Cada tema debe tener hasta 120 caracteres, sin caracteres de control.")
        result.setdefault(topic_key(label), label)
    return result


def inspire_keywords(paper):
    """Keep provenance; vocabulary codes (PACS/PDG) are not silently called topics."""
    result = []
    for item in paper.metadata.get("keywords", []) or []:
        value = item.get("value")
        if not isinstance(value, str) or not value.strip():
            continue
        schema = item.get("schema", "")
        source = item.get("source", "")
        result.append((value.strip(), " · ".join(str(v) for v in (schema, source) if v) or "Sin vocabulario indicado"))
    return tuple(sorted(set(result), key=lambda item: (topic_key(item[0]), item[1])))


def openalex_labels(paper, kind="keywords"):
    data = paper.enrichments.get("openalex", {})
    if data.get("status") != "ok":
        return ()
    values = data.get("keywords", []) if kind == "keywords" else [data.get("primary_topic")]
    return tuple(item for item in values if item and item.get("score") is not None and item["score"] >= .5)


def external_keywords(paper):
    result = [(value, "INSPIRE · " + source) for value, source in inspire_keywords(paper)]
    for kind, name in (("keywords", "palabra automática"), ("topics", "tema principal automático")):
        result.extend((item["display_name"], f"OpenAlex · {name} · puntuación {item['score']:.2f}")
                      for item in openalex_labels(paper, kind))
    return tuple(result)


def enrichment_status(paper):
    snapshot = paper.enrichments.get("openalex", {})
    status = snapshot.get("status")
    if status == "ok":
        return "OpenAlex consultado " + snapshot.get("fetched_at", "")[:10]
    if status == "no_doi":
        return "OpenAlex: falta DOI para una coincidencia exacta"
    if status == "not_found":
        return "DOI no encontrado en OpenAlex"
    if status == "doi_mismatch":
        return "OpenAlex: DOI diferente; coincidencia rechazada (" + snapshot.get("received_doi", "") + ")"
    return "OpenAlex pendiente de consultar"


def assignments(papers, personal, source="manual"):
    if source not in SOURCES.values():
        raise ValueError("Fuente de temas no válida.")
    result = {}
    for key, paper in papers.items():
        labels = {}
        if source in ("inspire", "both", "all"):
            for item in paper.metadata.get("keywords", []) or []:
                value = item.get("value")
                if isinstance(value, str) and value.strip() and item.get("schema") not in ("PACS", "PDG"):
                    labels.setdefault(topic_key(value), " ".join(value.split()))
        if source in ("openalex", "all", "openalex_topics"):
            kinds = ("keywords", "topics") if source == "all" else (("topics",) if source == "openalex_topics" else ("keywords",))
            for kind in kinds:
                for item in openalex_labels(paper, kind):
                    labels.setdefault(topic_key(item["display_name"]), item["display_name"])
        if source in ("manual", "both", "all"):
            labels.update(personal.get(key, {}))
        result[key] = labels
    return result


def topic_catalog(topics):
    counts = Counter()
    names = {}
    for labels in topics.values():
        keys = labels or {UNTAGGED: "Sin tema"}
        counts.update(keys.keys())
        for key, label in keys.items():
            names.setdefault(key, label)
    return [(key, names[key], count) for key, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]


def filter_topics(papers, edges, topics, selected=(), match="any", query=""):
    if match not in ("any", "all"):
        raise ValueError("La coincidencia debe ser cualquiera o todos los temas.")
    selected = set(selected)
    query = topic_key(query)
    visible = {}
    for key, paper in papers.items():
        labels = topics.get(key, {})
        keys = set(labels) or {UNTAGGED}
        matches = not selected or (bool(selected & keys) if match == "any" else selected <= keys)
        haystack = topic_key(" ".join((paper.title, " ".join(paper.authors), paper.abstract, " ".join(labels.values()))))
        if matches and (not query or query in haystack):
            visible[key] = paper
    return visible, {(a, b) for a, b in edges if a in visible and b in visible}


def thematic_layout(papers, topics, preferred=()):
    """One glyph per paper. Overlaps remain explicit in filters and comparisons."""
    groups = defaultdict(list)
    names = {}
    preferred = set(preferred)
    for key, paper in papers.items():
        labels = topics.get(key, {}) or {UNTAGGED: "Sin tema"}
        group = min(preferred & labels.keys() or labels.keys())
        names.setdefault(group, labels[group])
        groups[group].append(paper)
    positions, columns = {}, {}
    cursor = 50
    for key in sorted(groups, key=lambda key: (key == UNTAGGED, key)):
        column_count = (len(groups[key]) + 4) // 5
        columns[cursor + 65 + (column_count - 1) * 55] = names[key]
        ordered = sorted(groups[key], key=lambda p: (p.year or "9999", p.title.casefold(), p.inspire_id))
        for index, paper in enumerate(ordered):
            positions[paper.inspire_id] = (cursor + 65 + (index // 5) * 110, 120 + (index % 5) * 60)
        cursor += max(250, column_count * 110 + 100)
    return positions, columns


@dataclass(frozen=True)
class TopicComparison:
    a: frozenset
    b: frozenset
    shared: frozenset
    a_to_b: frozenset
    b_to_a: frozenset


def compare_topics(papers, edges, topics, key_a, key_b):
    if key_a == key_b or UNTAGGED in (key_a, key_b):
        raise ValueError("Selecciona dos temas distintos; «Sin tema» no es un tema de investigación.")
    a = frozenset(key for key in papers if key_a in topics.get(key, {}))
    b = frozenset(key for key in papers if key_b in topics.get(key, {}))
    only_a, only_b = a - b, b - a
    return TopicComparison(a, b, a & b,
                           frozenset((s, t) for s, t in edges if s in only_a and t in only_b),
                           frozenset((s, t) for s, t in edges if s in only_b and t in only_a))
