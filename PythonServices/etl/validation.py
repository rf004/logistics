from typing import Any, Dict, List, Tuple
import pandas as pd

REQUIRED_COLUMNS = [
    "farm_id",
    "crop_type",
    "quantity",
    "harvest_date",
    "shelf_life_days",
]

OPTIONAL_COLUMNS = [
    "temperature",
    "humidity",
    "storage_condition",
    "transport_duration_hours",
    "historical_demand",
    "location",
]

NUMERIC_RANGES = {
    "quantity": (0.0001, 1_000_000),
    "shelf_life_days": (0.1, 3650),
    "temperature": (-25.0, 65.0),
    "humidity": (0.0, 100.0),
    "transport_duration_hours": (0.0, 720.0),
    "historical_demand": (0.0, 10_000_000),
}


def validate_dataframe(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Validate schema, missing values, duplicates, and numerical ranges.
    Returns a structured validation report without mutating the DataFrame.
    """
    columns = list(df.columns)
    missing_columns = [col for col in REQUIRED_COLUMNS if col not in columns]
    present_optional = [col for col in OPTIONAL_COLUMNS if col in columns]

    if missing_columns:
        return {
            "schemaValid": False,
            "missingColumns": missing_columns,
            "presentOptionalColumns": present_optional,
            "totalRows": int(len(df)),
            "missingValueStats": {},
            "duplicateRowCount": 0,
            "invalidRowCount": int(len(df)),
            "failedRows": [
                {
                    "rowIndex": 0,
                    "reason": f"Missing required columns: {', '.join(missing_columns)}",
                }
            ],
        }

    if len(df) == 0:
        return {
            "schemaValid": True,
            "missingColumns": [],
            "presentOptionalColumns": present_optional,
            "totalRows": 0,
            "missingValueStats": {},
            "duplicateRowCount": 0,
            "invalidRowCount": 0,
            "failedRows": [
                {"rowIndex": 0, "reason": "Dataset has valid headers but 0 data rows."}
            ],
        }

    missing_value_stats = {
        col: int(df[col].isna().sum())
        for col in df.columns
        if int(df[col].isna().sum()) > 0
    }

    duplicate_count = int(df.duplicated().sum())

    failed_rows: List[Dict[str, Any]] = []
    invalid_indices = set()

    for idx, row in df.iterrows():
        reasons: List[str] = []

        # Critical required fields cannot be missing
        for req_col in REQUIRED_COLUMNS:
            val = row.get(req_col)
            if pd.isna(val) or str(val).strip() == "":
                reasons.append(f"Missing required value for '{req_col}'")

        # Date validation
        if not pd.isna(row.get("harvest_date")) and str(row.get("harvest_date")).strip() != "":
            parsed_date = pd.to_datetime(row.get("harvest_date"), errors="coerce")
            if pd.isna(parsed_date):
                reasons.append(f"Invalid date format for 'harvest_date': {row.get('harvest_date')}")

        # Numeric range validation
        for num_col, (min_v, max_v) in NUMERIC_RANGES.items():
            if num_col in df.columns:
                raw_val = row.get(num_col)
                if pd.isna(raw_val) or str(raw_val).strip() == "":
                    continue
                try:
                    num_val = float(raw_val)
                    if num_val < min_v or num_val > max_v:
                        reasons.append(
                            f"'{num_col}'={num_val} out of valid range [{min_v}, {max_v}]"
                        )
                except (ValueError, TypeError):
                    reasons.append(f"'{num_col}' must be numeric, got '{raw_val}'")

        if reasons:
            invalid_indices.add(idx)
            failed_rows.append(
                {
                    "rowIndex": int(idx) + 1,
                    "farm_id": None if pd.isna(row.get("farm_id")) else str(row.get("farm_id")),
                    "reasons": reasons,
                }
            )

    return {
        "schemaValid": True,
        "missingColumns": [],
        "presentOptionalColumns": present_optional,
        "totalRows": int(len(df)),
        "missingValueStats": missing_value_stats,
        "duplicateRowCount": duplicate_count,
        "invalidRowCount": len(invalid_indices),
        "failedRows": failed_rows,
    }
