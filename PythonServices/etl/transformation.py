from datetime import datetime, timezone
from typing import Any, Dict, Tuple
import numpy as np
import pandas as pd


def transform_dataframe(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Transform and normalize cleaned agricultural records:
    1. Parse harvest_date into ISO-8601 date strings (YYYY-MM-DD).
    2. Normalize crop_type to Title Case and storage_condition to UPPERCASE.
    3. Compute harvest_age_days relative to current UTC date (clamped >= 0).
    4. Compute shelf_life_remaining_days and quantity_normalized (min-max).
    """
    if df.empty:
        return df.copy(), {
            "normalizedColumns": [],
            "derivedFeatures": [],
            "transformedRows": 0,
        }

    transformed = df.copy()

    # Date normalization
    parsed_dates = pd.to_datetime(transformed["harvest_date"], errors="coerce", utc=True)
    transformed["harvest_date"] = parsed_dates.dt.strftime("%Y-%m-%d")

    now_utc = pd.Timestamp.now(tz="UTC")
    age_days = ((now_utc - parsed_dates).dt.total_seconds() / 86400.0).clip(lower=0.0)
    transformed["harvest_age_days"] = age_days.round(2)

    if "shelf_life_days" in transformed.columns:
        transformed["remaining_shelf_life_days"] = (
            transformed["shelf_life_days"].astype(float) - transformed["harvest_age_days"]
        ).clip(lower=0.0).round(2)

    # Category normalization
    transformed["crop_type"] = (
        transformed["crop_type"].astype(str).str.strip().str.title()
    )
    if "storage_condition" in transformed.columns:
        transformed["storage_condition"] = (
            transformed["storage_condition"]
            .astype(str)
            .str.strip()
            .str.upper()
            .str.replace(" ", "_")
        )
    if "location" in transformed.columns:
        transformed["location"] = (
            transformed["location"].astype(str).str.strip().str.title()
        )

    # Numeric normalization (min-max scaling for quantity)
    qty = transformed["quantity"].astype(float)
    q_min, q_max = float(qty.min()), float(qty.max())
    if q_max > q_min:
        transformed["quantity_normalized"] = ((qty - q_min) / (q_max - q_min)).round(4)
    else:
        transformed["quantity_normalized"] = 1.0 if q_max > 0 else 0.0

    # Derived temperature-humidity stress index if both columns exist
    derived = ["harvest_age_days", "remaining_shelf_life_days", "quantity_normalized"]
    if "temperature" in transformed.columns and "humidity" in transformed.columns:
        temp = transformed["temperature"].astype(float)
        hum = transformed["humidity"].astype(float)
        # Normalized thermal-humidity stress proxy (0 to 1+)
        transformed["thermal_humidity_index"] = np.round(
            (np.maximum(temp, 0.0) / 40.0) * 0.6 + (hum / 100.0) * 0.4, 4
        )
        derived.append("thermal_humidity_index")

    summary = {
        "normalizedColumns": ["harvest_date", "crop_type", "storage_condition", "location"],
        "derivedFeatures": derived,
        "transformedRows": int(len(transformed)),
        "transformedAt": datetime.now(timezone.utc).isoformat(),
    }

    return transformed, summary
