"""
Input and preprocessing utilities for numerical data.
"""
from pathlib import Path
import re
import numpy as np
import pandas as pd

def load_table(
    filename,
    *,
    detect_header: bool = False,
) -> pd.DataFrame:
    """
    Load CSV/TXT/DAT data. Header detection is opt-in to preserve callers
    that let the user decide whether the first row contains column names.

    The separator is detected automatically.
    Lines beginning with # are treated as comments.
    """
    filename = Path(filename)
    if not filename.exists():
        raise FileNotFoundError(
            f"File does not exist: {filename}"
        )

    try:
        data = pd.read_csv(
            filename,
            header=None,
            sep=None,
            engine="python",
            comment="#",
        )

    except Exception as exc:
        raise ValueError(
            f"Could not read data file: {exc}"
        ) from exc

    if data.shape[1] < 2:
        raise ValueError(
            "The file must contain at least two columns."
        )

    if detect_header and len(data) >= 3:
        first_row = data.iloc[0]
        first_numeric = pd.to_numeric(first_row, errors="coerce")
        has_text = first_numeric.isna().any()
        remaining_numeric = data.iloc[1:].apply(pd.to_numeric, errors="coerce")
        usable_rows = int((remaining_numeric.notna().sum(axis=1) >= 2).sum())
        if has_text and usable_rows >= 2:
            names = []
            used = set()
            for index, value in enumerate(first_row):
                name = str(value).strip()
                if not name or name.lower() == "nan":
                    name = f"column {index + 1}"
                candidate = name
                suffix = 2
                while candidate in used:
                    candidate = f"{name} ({suffix})"
                    suffix += 1
                names.append(candidate)
                used.add(candidate)
            data = data.iloc[1:].copy().reset_index(drop=True)
            data.columns = names

    return data

def column_labels(
    data: pd.DataFrame,
    *,
    include_index: bool = False,
) -> tuple[str, ...]:
    """
    Return labels that show both a column name and its one-based index.
    """
    return tuple(
        f"column {i + 1}" if isinstance(label, (int, np.integer))
        else f"{label} [column {i + 1}]" if include_index
        else str(label)
        for i, label in enumerate(data.columns)
    )

def column_index_from_label(
    label: str,
) -> int:
    """
    Convert 'column 1' or 'momentum [column 1]' -> 0, etc.
    """
    try:
        match = re.search(r"(?:\[column\s+(\d+)\]|column\s+(\d+))\s*$", str(label), re.IGNORECASE)
        if match is None:
            raise ValueError
        index = int(match.group(1) or match.group(2)) - 1

    except Exception as exc:
        raise ValueError(
            f"Invalid column label: {label}"
        ) from exc

    return index

def prepare_xy(
    data: pd.DataFrame,
    x_column: int,
    y_column: int,
    x_scale: float = 1.0,
    y_scale: float = 1.0,
):
    """
    Extract, scale, clean and sort x-y data.
    """
    if x_column < 0:
        raise ValueError(
            "x_column must be non-negative."
        )

    if y_column < 0:
        raise ValueError(
            "y_column must be non-negative."
        )

    if x_column >= data.shape[1]:
        raise ValueError(
            "x_column is outside the data table."
        )

    if y_column >= data.shape[1]:
        raise ValueError(
            "y_column is outside the data table."
        )

    x_scale = float(x_scale)
    y_scale = float(y_scale)
    x = pd.to_numeric(
        data.iloc[:, x_column],
        errors="coerce",
    ).to_numpy(
        dtype=float,
    )
    y = pd.to_numeric(
        data.iloc[:, y_column],
        errors="coerce",
    ).to_numpy(
        dtype=float,
    )
    x = x_scale * x
    y = y_scale * y
    mask = (
        np.isfinite(x)
        & np.isfinite(y)
    )
    x = x[mask]
    y = y[mask]
    if len(x) < 2:
        raise ValueError(
            "At least two valid numeric points are required."
        )

    order = np.argsort(x)
    return (
        x[order],
        y[order],
    )
