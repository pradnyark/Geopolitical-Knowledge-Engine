from pathlib import Path

COLUMNS = [
    "article_id", "title", "source_id", "source_name", "url", "canonical_url",
    "published_at", "collected_at", "summary", "language", "topics",
    "collection_method", "content_fingerprint"
]


def ensure_schema(con):
    con.execute("""
    CREATE TABLE IF NOT EXISTS articles (
      article_id VARCHAR PRIMARY KEY,
      title VARCHAR, source_id VARCHAR, source_name VARCHAR, url VARCHAR,
      canonical_url VARCHAR, published_at TIMESTAMP WITH TIME ZONE,
      collected_at TIMESTAMP WITH TIME ZONE, summary VARCHAR, language VARCHAR,
      topics VARCHAR, collection_method VARCHAR, content_fingerprint VARCHAR
    )
    """)


def save_articles(articles, database_path, parquet_dir):
    import duckdb
    import pandas as pd

    Path(database_path).parent.mkdir(parents=True, exist_ok=True)
    Path(parquet_dir).mkdir(parents=True, exist_ok=True)
    rows = [a.to_dict() if hasattr(a, "to_dict") else dict(a) for a in articles]
    if not rows:
        return 0
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["published_at"] = pd.to_datetime(df["published_at"], utc=True, errors="coerce")
    df["collected_at"] = pd.to_datetime(df["collected_at"], utc=True, errors="coerce")
    con = duckdb.connect(database_path)
    try:
        ensure_schema(con)
        before = con.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
        con.register("incoming_df", df)
        con.execute("""
          INSERT INTO articles
          SELECT * FROM incoming_df
          WHERE article_id NOT IN (SELECT article_id FROM articles)
        """)
        inserted = con.execute("SELECT COUNT(*) FROM articles").fetchone()[0] - before
    finally:
        con.close()
    day = pd.Timestamp.now(tz="UTC").strftime("%Y/%m/%d")
    out = Path(parquet_dir) / day
    out.mkdir(parents=True, exist_ok=True)
    target = out / "articles.parquet"
    if target.exists():
        old = pd.read_parquet(target)
        df = pd.concat([old, df], ignore_index=True).drop_duplicates("article_id")
    df.to_parquet(target, index=False)
    return int(inserted)


def parquet_archive_stats(parquet_dir):
    """Count unique articles across durable Parquet partitions, not the ephemeral DB."""
    import pandas as pd

    files = sorted(Path(parquet_dir).glob("**/*.parquet"))
    if not files:
        return {"articles": 0, "sources": 0, "partitions": 0}
    frames = [pd.read_parquet(path, columns=["article_id", "source_id"]) for path in files]
    frame = pd.concat(frames, ignore_index=True)
    frame = frame.dropna(subset=["article_id"]).drop_duplicates("article_id")
    return {
        "articles": int(len(frame)),
        "sources": int(frame["source_id"].nunique()),
        "partitions": len(files)
    }


def query_articles(database_path, limit=500):
    import duckdb
    import pandas as pd

    if not Path(database_path).exists():
        return pd.DataFrame(columns=COLUMNS)
    con = duckdb.connect(database_path, read_only=True)
    try:
        return con.execute(
            "SELECT * FROM articles ORDER BY collected_at DESC LIMIT ?", [int(limit)]
        ).df()
    finally:
        con.close()


def database_stats(database_path):
    import duckdb

    if not Path(database_path).exists():
        return {"articles": 0, "sources": 0}
    con = duckdb.connect(database_path, read_only=True)
    try:
        count = con.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
        sources = con.execute("SELECT COUNT(DISTINCT source_id) FROM articles").fetchone()[0]
        return {"articles": int(count), "sources": int(sources)}
    finally:
        con.close()
