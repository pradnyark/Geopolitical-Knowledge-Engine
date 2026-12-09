import pandas as pd

from gke.storage import parquet_archive_stats


def test_parquet_archive_stats_counts_unique_articles_across_partitions(tmp_path):
    first = tmp_path / "2026" / "12" / "08"
    second = tmp_path / "2026" / "12" / "09"
    first.mkdir(parents=True)
    second.mkdir(parents=True)

    pd.DataFrame([
        {"article_id": "a1", "source_id": "bbc"},
        {"article_id": "a2", "source_id": "un"},
    ]).to_parquet(first / "articles.parquet", index=False)
    pd.DataFrame([
        {"article_id": "a2", "source_id": "un"},
        {"article_id": "a3", "source_id": "bbc"},
    ]).to_parquet(second / "articles.parquet", index=False)

    assert parquet_archive_stats(tmp_path) == {
        "articles": 3, "sources": 2, "partitions": 2
    }


def test_parquet_archive_stats_handles_empty_archive(tmp_path):
    assert parquet_archive_stats(tmp_path) == {
        "articles": 0, "sources": 0, "partitions": 0
    }
