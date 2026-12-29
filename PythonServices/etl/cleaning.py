from typing import Any, Dict, List, Tuple
import pandas as pd
from etl.validation import REQUIRED_COLUMNS, NUMERIC_RANGES


def clean_dataframe(
    df: pd.DataFrame, failed_rows: List[Dict[str, Any]]
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Clean raw DataFrame according to documented rules:
    1. Exclude rows that failed required-field or range validation (tracked in failed_rows).
    2. Trim whitespace from string columns.
    3. Impute missing optional numeric columns with column median (or 0.0 if all null).
    4. Impute missing optional categorical columns with 'UNKNOWN' / 'AMBIENT'.
    5. Remove duplicate rows.
    """
    initial_rows = len(df)
    failed_indices = {r["rowIndex"] - 1 for r in failed_rows if r.get("rowIndex", 0) >= 1}

    cleaned = df.drop(index=list(failed_indices), errors="ignore").copy()
    dropped_invalid_count = initial_rows - len(cleaned)

    # Trim string columns
    for col in cleaned.select_dtypes(include=["object"]).columns:
        cleaned[col] = cleaned[col].apply(
            lambda x: x.strip() if isinstance(x, str) else x
        )

    # Cast numeric columns
    imputed_fields: Dict[str, int] = {}
    for num_col in NUMERIC_RANGES.keys():
        if num_col in cleaned.columns:
            cleaned[num_col] = pd.to_numeric(cleaned[num_col], errors="coerce")
            missing_before = int(cleaned[num_col].isna().sum())
            if missing_before > 0 and num_col not in REQUIRED_COLUMNS:
                median_val = cleaned[num_col].median()
                fill_val = float(median_val) if not pd.isna(median_val) else 0.0
                cleaned[num_col] = cleaned[num_col].fillna(round(fill_val, 2))
                imputed_fields[num_col] = missing_before

    # Impute optional categorical columns
    categorical_defaults = {
        "storage_condition": "AMBIENT",
        "location": "UNKNOWN",
    }
    for cat_col, default_val in categorical_defaults.items():
        if cat_col in cleaned.columns:
            missing_before = int(cleaned[cat_col].isna().sum())
            if missing_before > 0:
                cleaned[cat_col] = cleaned[cat_col].fillna(default_val)
                imputed_fields[cat_col] = missing_before

    # Remove duplicates
    before_dedup = len(cleaned)
    cleaned = cleaned.drop_duplicates().reset_index(drop=True)
    duplicates_removed = before_dedup - len(cleaned)

    cleaning_summary = {
        "initialRows": int(initial_rows),
        "droppedInvalidRows": int(dropped_invalid_count),
        "duplicatesRemoved": int(duplicates_removed),
        "imputedFields": imputed_fields,
        "cleanedRows": int(len(cleaned)),
    }

    return cleaned, cleaning_summary
