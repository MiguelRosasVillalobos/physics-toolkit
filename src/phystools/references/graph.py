"""Pure graph filtering and chronological layout, independent of Tk and networking."""
from collections import defaultdict
import re


def year_number(paper):
    return int(paper.year) if re.fullmatch(r"\d{4}", paper.year) else None


def filter_graph(papers, edges, lower="", upper="", include_unknown=True):
    bounds = []
    for value in (lower.strip(), upper.strip()):
        if value and not re.fullmatch(r"\d{4}", value):
            raise ValueError("Los límites de año deben tener cuatro cifras o estar vacíos.")
        bounds.append(int(value) if value else None)
    start, end = bounds
    if start is not None and end is not None and start > end:
        raise ValueError("El año inicial no puede ser mayor que el final.")
    visible = {}
    for key, paper in papers.items():
        year = year_number(paper)
        if year is None:
            keep = include_unknown
        else:
            keep = (start is None or year >= start) and (end is None or year <= end)
        if keep:
            visible[key] = paper
    return visible, {(source, target) for source, target in edges if source in visible and target in visible}


def chronological_layout(papers):
    """Chronological year bands; wrap dense years instead of making tall towers."""
    groups = defaultdict(list)
    for paper in papers.values():
        groups[year_number(paper)].append(paper)
    positions = {}
    columns = {}
    cursor = 50
    for year in sorted(groups, key=lambda value: (value is None, value or 0)):
        column_count = (len(groups[year]) + 4) // 5
        columns[cursor + 45 + (column_count - 1) * 45] = str(year) if year is not None else "Sin año"
        for row, paper in enumerate(sorted(groups[year], key=lambda p: (p.title.casefold(), p.inspire_id))):
            positions[paper.inspire_id] = (cursor + 45 + (row // 5) * 90, 100 + (row % 5) * 85)
        cursor += max(160, column_count * 90 + 60)
    return positions, columns
