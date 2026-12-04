"""把策略結果寫成 Postgres 的 report.<slug>__<dataset> 表，並登記到 report.meta。"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re

import numpy as np
import pandas as pd
import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from .base import Report

MAX_IDENT = 63  # Postgres 識別字長度上限


class AlreadyPublished(RuntimeError):
    pass


def make_slug(name: str, game: str, as_of: int, params: dict, defaults: dict) -> str:
    short = {"super638": "s638", "lotto649": "l649"}[game]
    changed = {k: v for k, v in params.items() if defaults.get(k) != v}

    def enc(v) -> str:
        # 保留能區分值的字元：1.5 → 1p5、-1 → m1，避免 1.5 和 15 撞名
        return str(v).lower().replace(".", "p").replace("-", "m")

    suffix = "".join(f"_{k}{enc(v)}" for k, v in sorted(changed.items()))
    slug = re.sub(r"[^a-z0-9_]+", "", f"{name}_{short}_{as_of}{suffix}".lower())
    if len(slug) > 44:  # 留空間給 __<dataset>
        h = hashlib.sha1(slug.encode()).hexdigest()[:6]
        slug = f"{slug[:37]}_{h}"
    return slug


def _pg_type(s: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(s):
        return "boolean"
    if pd.api.types.is_integer_dtype(s):
        return "bigint"
    if pd.api.types.is_float_dtype(s):
        return "double precision"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "timestamptz"
    non_null = s.dropna()
    if len(non_null) and all(isinstance(v, dt.date) and not isinstance(v, dt.datetime) for v in non_null):
        return "date"
    return "text"


def _py(v):
    if v is None or v is pd.NA or v is pd.NaT or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, np.generic):
        return v.item()
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)
    return v


def write_report(
    conn: psycopg.Connection, slug: str, title: str, game: str | None, report: Report,
    *, source: str | None, kind: str, params: dict, as_of: int | None, overwrite: bool = False,
    hidden: bool = False, private_datasets: list[str] | tuple[str, ...] = (),
) -> list[str]:
    """寫入結果表與 report.meta，回傳建立的表名。已發布過的報表預設不覆蓋（報表是凍結的）。

    hidden：隱藏報表（策略 META["hidden"]），網站清單不列，只能從隱藏入口打開。
    private_datasets：站主專用的 dataset 名稱（策略 META["private_datasets"]，例如對下一期的輸出），
    公開 API 不回傳。只記這份報表實際有的（大樂透的 ml_predict 沒有第二區）。
    """
    row = conn.execute("SELECT published_at, datasets FROM report.meta WHERE slug = %s", (slug,)).fetchone()
    if row and row[0] and not overwrite:
        raise AlreadyPublished(f"報表 {slug} 已在 {row[0]:%Y-%m-%d %H:%M} 發布過；要覆蓋請加 --overwrite")

    private = [n for n in report.datasets if n in set(private_datasets)]
    tables = []
    charts = []
    with conn.transaction():
        for old in (row[1] if row else []):
            conn.execute(sql.SQL("DROP TABLE IF EXISTS report.{}").format(sql.Identifier(old)))
        for name, df in report.datasets.items():
            table = f"{slug}__{name}"
            if len(table) > MAX_IDENT:
                raise ValueError(f"表名太長（{len(table)} > {MAX_IDENT}）：{table}")
            cols = [str(c) for c in df.columns]
            ddl = sql.SQL("CREATE TABLE report.{} ({})").format(
                sql.Identifier(table),
                sql.SQL(", ").join(sql.SQL("{} {}").format(sql.Identifier(c), sql.SQL(_pg_type(df[c]))) for c in df.columns),
            )
            conn.execute(sql.SQL("DROP TABLE IF EXISTS report.{}").format(sql.Identifier(table)))
            conn.execute(ddl)
            with conn.cursor().copy(sql.SQL("COPY report.{} ({}) FROM STDIN").format(
                    sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, cols)))) as cp:
                for rec in df.itertuples(index=False, name=None):
                    cp.write_row([_py(v) for v in rec])
            tables.append(table)
        for c in report.charts:
            c = dict(c)
            if "dataset" in c:
                c["table"] = f"report.{slug}__{c.pop('dataset')}"
            charts.append(c)
        conn.execute(
            """
            INSERT INTO report.meta (slug, title, game, description, charts, source, kind, params, as_of_period, datasets, hidden,
                                     private_datasets)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (slug) DO UPDATE SET
                title = EXCLUDED.title, game = EXCLUDED.game, description = EXCLUDED.description,
                charts = EXCLUDED.charts, source = EXCLUDED.source, kind = EXCLUDED.kind,
                params = EXCLUDED.params, as_of_period = EXCLUDED.as_of_period, datasets = EXCLUDED.datasets,
                hidden = EXCLUDED.hidden, private_datasets = EXCLUDED.private_datasets,
                created_at = now(), published_at = NULL   -- 內容變了：要重新 publish 才會更新網站
            """,
            (slug, title, game, report.description, Jsonb(charts), source, kind, Jsonb(params), as_of, tables, bool(hidden), Jsonb(private)),
        )
    return tables
