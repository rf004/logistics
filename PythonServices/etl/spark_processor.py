from pathlib import Path
from typing import Any, Dict
import pandas as pd
from app.utils.logger import get_logger

logger = get_logger(__name__)

try:
    from pyspark.sql import SparkSession  # type: ignore[import-not-found]
    from pyspark.sql import functions as F  # type: ignore[import-not-found]
    PYSPARK_AVAILABLE = True
except ImportError:
    PYSPARK_AVAILABLE = False
    SparkSession = None
    F = None


def run_distributed_aggregation(csv_path: Path) -> Dict[str, Any]:
    """
    Demonstrate distributed data processing using PySpark on a processed CSV dataset.
    Falls back cleanly to Pandas if PySpark/JVM is not available in the host environment.
    """
    if not csv_path.exists():
        raise FileNotFoundError(f"Processed dataset file not found: {csv_path}")

    if PYSPARK_AVAILABLE:
        try:
            spark = (
                SparkSession.builder.appName("AgroLogix-Distributed-ETL")
                .master("local[*]")
                .config("spark.ui.enabled", "false")
                .getOrCreate()
            )
            sdf = spark.read.csv(str(csv_path), header=True, inferSchema=True)
            agg_df = (
                sdf.groupBy("crop_type")
                .agg(
                    F.count("*").alias("record_count"),
                    F.round(F.sum("quantity"), 2).alias("total_quantity"),
                    F.round(F.avg("shelf_life_days"), 2).alias("avg_shelf_life_days"),
                )
                .orderBy(F.desc("total_quantity"))
            )
            rows = [row.asDict() for row in agg_df.collect()]
            partitions = sdf.rdd.getNumPartitions()
            spark.stop()
            return {
                "engine": "pyspark",
                "partitions": partitions,
                "cropSummary": rows,
            }
        except Exception as exc:
            logger.warning(f"PySpark execution failed ({exc}); falling back to Pandas.")

    # Clean Pandas fallback when PySpark/Java is not installed locally
    df = pd.read_csv(csv_path)
    if df.empty:
        return {"engine": "pandas_fallback", "partitions": 1, "cropSummary": []}

    grouped = (
        df.groupby("crop_type", as_index=False)
        .agg(
            record_count=("quantity", "count"),
            total_quantity=("quantity", "sum"),
            avg_shelf_life_days=("shelf_life_days", "mean"),
        )
        .sort_values(by="total_quantity", ascending=False)
    )
    grouped["total_quantity"] = grouped["total_quantity"].round(2)
    grouped["avg_shelf_life_days"] = grouped["avg_shelf_life_days"].round(2)

    return {
        "engine": "pandas_fallback",
        "note": "PySpark/JVM not available in local runtime; executed equivalent aggregation via Pandas.",
        "partitions": 1,
        "cropSummary": grouped.to_dict(orient="records"),
    }
