import os
from pathlib import Path

import httpx
import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
import streamlit as st


SCHEMA = "public"
TABLE = "merged_qa_768"
SCHEMA_QUERY = """
    select
        a.attname as column_name,
        pg_catalog.format_type(a.atttypid, a.atttypmod) as data_type,
        not a.attnotnull as nullable,
        exists (
            select 1
            from pg_catalog.pg_index i
            where i.indrelid = t.oid
              and i.indisprimary
              and a.attnum = any(i.indkey)
        ) as primary_key,
        pg_catalog.pg_get_expr(d.adbin, d.adrelid) as default_value
    from pg_catalog.pg_attribute a
    join pg_catalog.pg_class t on t.oid = a.attrelid
    join pg_catalog.pg_namespace n on n.oid = t.relnamespace
    left join pg_catalog.pg_attrdef d
      on d.adrelid = t.oid and d.adnum = a.attnum
    where n.nspname = %s and t.relname = %s
      and a.attnum > 0 and not a.attisdropped
      and t.relkind in ('r', 'p')
    order by a.attnum
"""


def read_api_columns(url: str, key: str) -> list[dict]:
    headers = {"apikey": key, "Accept": "application/openapi+json"}
    if key.count(".") == 2:
        headers["Authorization"] = f"Bearer {key}"
    response = httpx.get(f"{url.rstrip('/')}/rest/v1/", headers=headers, timeout=8)
    response.raise_for_status()
    spec = response.json()
    definitions = spec.get("definitions") or spec.get("components", {}).get("schemas", {})
    return [
        {"column_name": name, "data_type": field.get("format") or field.get("type")}
        for name, field in definitions.get(TABLE, {}).get("properties", {}).items()
    ]


def main() -> None:
    st.set_page_config(page_title=f"{TABLE} 資料表結構")
    st.title(f"{TABLE} 資料表結構")
    st.caption(f"Supabase · {SCHEMA}.{TABLE}")

    load_dotenv(Path(__file__).with_name(".env"))
    api_url = os.getenv("SUPABASE_URL", "").strip()
    api_key = os.getenv("SUPABASE_KEY", "").strip() or os.getenv("SUPABASE_API_KEY", "").strip()
    database_url = os.getenv("SUPABASE_DB_URL", "").strip()
    use_api = bool(api_url and api_key)
    if not use_api and not database_url:
        st.info("請在專案的 .env 設定 SUPABASE_URL 和 SUPABASE_KEY。")
        return

    if not st.button("讀取資料表結構", type="primary"):
        return

    try:
        if use_api:
            columns = read_api_columns(api_url, api_key)
        else:
            with psycopg.connect(
                database_url, connect_timeout=8, sslmode="require", row_factory=dict_row
            ) as connection:
                connection.read_only = True
                columns = connection.execute(SCHEMA_QUERY, (SCHEMA, TABLE)).fetchall()
    except (httpx.HTTPError, httpx.InvalidURL):
        st.error("無法讀取 Supabase API 結構。請確認專案 URL 與 API 金鑰的結構讀取權限。")
        return
    except (psycopg.Error, ValueError):
        st.error("無法讀取資料表結構。請確認 PostgreSQL 連線 URI、帳密及網路連線。")
        return

    if not columns:
        st.warning(f"目前連線看不到 {SCHEMA}.{TABLE} 的欄位。請確認專案、資料表名稱及存取權限。")
        return

    if use_api:
        st.caption("顯示 API 公開的欄位與型別。完整資料表結構可透過 PostgreSQL 連線查看。")
    st.dataframe(
        columns,
        hide_index=True,
        column_config={
            "column_name": "欄位",
            "data_type": "PostgreSQL 型別",
            "nullable": "允許 NULL",
            "primary_key": "主鍵",
            "default_value": "預設值",
        },
    )


if __name__ == "__main__":
    main()
