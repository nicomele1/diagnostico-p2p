"""Render the SQL in ``sql/`` for DuckDB or BigQuery.

The SQL files are written in the common subset of both dialects plus a few macros, written as
``{{ name(arg, ...) }}``. Each macro has one implementation per dialect, so every dialect
difference is documented here and nowhere else:

=====================  ==================================  =====================================
macro                  DuckDB                              BigQuery
=====================  ==================================  =====================================
create(name)           CREATE OR REPLACE TABLE name AS     CREATE OR REPLACE VIEW `ds.name` AS
ref(name)              name                                `ds.name`
diff_days(a, b)        (epoch(b) - epoch(a)) / 86400.0     TIMESTAMP_DIFF(b, a, SECOND) / 86400.0
month(ts)              CAST(date_trunc('month', ts) AS     DATE_TRUNC(DATE(ts), MONTH)
                       DATE)
ts(literal)            TIMESTAMPTZ 'literal'               TIMESTAMP 'literal'
ts_minus_days(l, n)    TIMESTAMPTZ 'l' - INTERVAL (n) DAY  TIMESTAMP_SUB(TIMESTAMP 'l',
                                                           INTERVAL n DAY)
median(x)              MEDIAN(x)                           APPROX_QUANTILES(x, 100)[OFFSET(50)]
quantile(x, p)         QUANTILE_CONT(x, p)                 APPROX_QUANTILES(x, 100)[OFFSET(p*100)]
to_str(x)              CAST(x AS VARCHAR)                  CAST(x AS STRING)
str_type()             VARCHAR                             STRING
float_type()           DOUBLE                              FLOAT64
int_type()             BIGINT                              INT64
=====================  ==================================  =====================================

Dialect-independent macros: ``in_set(name)`` expands an activity set from ``config/kpis.yaml``
to a SQL list, ``param(dotted.name)`` inserts an assumption value, ``flow_days()`` expands the
per-flow cycle target to a CASE expression. Macros do not nest; instead, the arguments of
``ts`` and ``ts_minus_days`` may be assumption names (``'log.end_of_log'``), which are resolved.
BigQuery's median is approximate (APPROX_QUANTILES); DuckDB's is exact.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from p2p import config

SQL_DIR = config.ROOT / "sql"
DIALECTS = ("duckdb", "bigquery")


def _quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def _split_args(text: str) -> list[str]:
    """Split macro arguments on top-level commas (parentheses and quotes respected)."""
    args, depth, quote, current = [], 0, False, []
    for ch in text:
        if ch == "'" and depth >= 0:
            quote = not quote
        if not quote:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "," and depth == 0:
                args.append("".join(current).strip())
                current = []
                continue
        current.append(ch)
    if current or args:
        args.append("".join(current).strip())
    return [a for a in args if a != ""]


def _strip_quotes(arg: str) -> str:
    return arg[1:-1] if len(arg) >= 2 and arg[0] == arg[-1] == "'" else arg


class Renderer:
    """Expand ``{{ macro(...) }}`` placeholders for one dialect."""

    def __init__(self, dialect: str = "duckdb", dataset: str = "p2p") -> None:
        if dialect not in DIALECTS:
            raise ValueError(f"dialect must be one of {DIALECTS}")
        self.dialect = dialect
        self.dataset = dataset
        bq = dialect == "bigquery"
        self.macros: dict[str, Callable[..., str]] = {
            "create": (
                (lambda n: f"CREATE OR REPLACE VIEW `{dataset}.{n}` AS")
                if bq
                else (lambda n: f"CREATE OR REPLACE TABLE {n} AS")
            ),
            "ref": (lambda n: f"`{dataset}.{n}`") if bq else (lambda n: n),
            "diff_days": (
                (lambda a, b: f"(TIMESTAMP_DIFF({b}, {a}, SECOND) / 86400.0)")
                if bq
                else (lambda a, b: f"((epoch({b}) - epoch({a})) / 86400.0)")
            ),
            "month": (
                (lambda t: f"DATE_TRUNC(DATE({t}), MONTH)")
                if bq
                else (lambda t: f"CAST(date_trunc('month', {t}) AS DATE)")
            ),
            "ts": (lambda v: f"TIMESTAMP {_quote(v)}")
            if bq
            else (lambda v: f"TIMESTAMPTZ {_quote(v)}"),
            "ts_minus_days": (
                (lambda v, n: f"TIMESTAMP_SUB(TIMESTAMP {_quote(v)}, INTERVAL {n} DAY)")
                if bq
                else (lambda v, n: f"(TIMESTAMPTZ {_quote(v)} - INTERVAL ({n}) DAY)")
            ),
            "median": (
                (lambda x: f"APPROX_QUANTILES({x}, 100)[OFFSET(50)]")
                if bq
                else (lambda x: f"MEDIAN({x})")
            ),
            "quantile": (
                (lambda x, p: f"APPROX_QUANTILES({x}, 100)[OFFSET({round(float(p) * 100)})]")
                if bq
                else (lambda x, p: f"QUANTILE_CONT({x}, {p})")
            ),
            "to_str": (lambda x: f"CAST({x} AS STRING)")
            if bq
            else (lambda x: f"CAST({x} AS VARCHAR)"),
            "str_type": (lambda: "STRING") if bq else (lambda: "VARCHAR"),
            "float_type": (lambda: "FLOAT64") if bq else (lambda: "DOUBLE"),
            "int_type": (lambda: "INT64") if bq else (lambda: "BIGINT"),
            "in_set": lambda n: "(" + ", ".join(_quote(a) for a in config.activity_set(n)) + ")",
            "param": self._param,
            "flow_days": self._flow_days,
        }

    @staticmethod
    def _resolve(arg: str) -> str:
        """An assumption name is replaced by its value; anything else is returned unchanged."""
        try:
            return str(config.value(arg))
        except (KeyError, TypeError):
            return arg

    @staticmethod
    def _param(dotted: str) -> str:
        v = config.value(dotted)
        return _quote(v) if isinstance(v, str) else str(v)

    @staticmethod
    def _flow_days(column: str = "flow") -> str:
        days = config.value("sla.cycle_days_by_flow")
        whens = " ".join(f"WHEN {_quote(f)} THEN {d}" for f, d in days.items())
        return f"CASE {column} {whens} END"

    def render(self, sql: str) -> str:
        out, i = [], 0
        while True:
            start = sql.find("{{", i)
            if start < 0:
                out.append(sql[i:])
                return "".join(out)
            end = sql.find("}}", start)
            nested = sql.find("{{", start + 2)
            if 0 <= nested < end:
                raise ValueError("Macros do not nest")
            if end < 0:
                raise ValueError("Unclosed macro")
            out.append(sql[i:start])
            out.append(self._expand(sql[start + 2 : end].strip()))
            i = end + 2

    def _expand(self, body: str) -> str:
        name, _, rest = body.partition("(")
        name = name.strip()
        if name not in self.macros or not rest.endswith(")"):
            raise ValueError(f"Unknown or malformed macro: {{{{ {body} }}}}")
        if "{{" in rest:
            raise ValueError(f"Macros do not nest: {{{{ {body} }}}}")
        args = _split_args(rest[:-1])
        if name in {"create", "ref", "ts", "in_set", "param", "ts_minus_days"}:
            args = [_strip_quotes(a) for a in args]
        if name in {"ts", "ts_minus_days"}:
            args = [self._resolve(a) for a in args]
        return self.macros[name](*args)

    def render_file(self, path: Path) -> str:
        return self.render(path.read_text(encoding="utf-8"))


def kpi_sql_files() -> list[Path]:
    """SQL files that build the KPI model, in execution order (numeric prefix)."""
    return sorted(SQL_DIR.glob("[0-9][0-9]_*.sql"))
