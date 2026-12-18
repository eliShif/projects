"""Read-only ``sql_query`` tool for agents and MCP clients.

Defence in depth, mirroring the allowlist style of ``agent_eval.parse_action`` and
``retrieval.calculate``:

1. Lexical gate: a single SELECT/WITH statement, no comments, bounded length.
2. The database is opened with ``mode=ro`` and ``PRAGMA query_only = ON``.
3. An SQLite authorizer allows only read, select, function and recursive-CTE actions.
4. A progress handler aborts runaway queries; results are capped at ``max_rows``.
"""
from __future__ import annotations
import re, sqlite3
from pathlib import Path

MAX_SQL_CHARS = 4000
DEFAULT_MAX_ROWS = 50
HARD_MAX_ROWS = 200
DEFAULT_STEP_BUDGET = 2000  # progress-handler callbacks of 10,000 VM instructions each
_ALLOWED_ACTIONS = {getattr(sqlite3, 'SQLITE_READ', 20), getattr(sqlite3, 'SQLITE_SELECT', 21),
                    getattr(sqlite3, 'SQLITE_FUNCTION', 31), getattr(sqlite3, 'SQLITE_RECURSIVE', 33)}
_DENIED_FUNCTIONS = {'load_extension', 'readfile', 'writefile', 'edit', 'fts3_tokenizer'}


class QueryRejected(ValueError):
    """Raised when a query is not allowed or fails inside the sandbox."""


def validate_select(sql):
    """Return the statement without a trailing semicolon, or raise ``QueryRejected``."""
    if not isinstance(sql, str):
        raise QueryRejected('SQL must be a string')
    text = sql.strip()
    if not text:
        raise QueryRejected('SQL is empty')
    if len(text) > MAX_SQL_CHARS:
        raise QueryRejected(f'SQL longer than {MAX_SQL_CHARS} characters')
    if any(ord(c) < 32 and c not in '\t\n\r' for c in text):
        raise QueryRejected('control characters are not allowed')
    skeleton, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in '\'"`':
            j = i + 1
            while True:
                if j >= n:
                    raise QueryRejected('unterminated quoted literal')
                if text[j] == c:
                    if j + 1 < n and text[j + 1] == c:
                        j += 2
                        continue
                    break
                j += 1
            skeleton.append(' ')
            i = j + 1
            continue
        if c == '[':
            j = text.find(']', i + 1)
            if j < 0:
                raise QueryRejected('unterminated bracket identifier')
            skeleton.append(' ')
            i = j + 1
            continue
        if text.startswith('--', i) or text.startswith('/*', i):
            raise QueryRejected('SQL comments are not allowed')
        skeleton.append(c)
        i += 1
    outside = ''.join(skeleton).rstrip()
    if outside.endswith(';'):
        outside = outside[:-1].rstrip()
        text = text[:-1].rstrip()
    if ';' in outside:
        raise QueryRejected('only a single statement is allowed')
    first = re.match(r'\s*([A-Za-z_]+)', outside)
    if not first or first.group(1).lower() not in ('select', 'with'):
        raise QueryRejected('only SELECT queries (optionally starting with WITH) are allowed')
    return text


def _authorizer(action, arg1, arg2, db_name, source):
    if action not in _ALLOWED_ACTIONS:
        return sqlite3.SQLITE_DENY
    if action == getattr(sqlite3, 'SQLITE_FUNCTION', 31) and str(arg2).lower() in _DENIED_FUNCTIONS:
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def open_read_only(db_path, step_budget=DEFAULT_STEP_BUDGET):
    path = Path(db_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f'warehouse not found: {path}')
    conn = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    conn.execute('PRAGMA query_only = ON')
    conn.set_authorizer(_authorizer)
    calls = [0]

    def progress():
        calls[0] += 1
        return 1 if calls[0] > step_budget else 0
    conn.set_progress_handler(progress, 10_000)
    return conn


def _json_value(value):
    return value.hex() if isinstance(value, (bytes, bytearray, memoryview)) else value


def sql_query(db_path, sql, max_rows=DEFAULT_MAX_ROWS, step_budget=DEFAULT_STEP_BUDGET):
    """Run one read-only SELECT; return columns, at most ``max_rows`` rows and a truncation flag."""
    if isinstance(max_rows, bool) or not isinstance(max_rows, int) or not 1 <= max_rows <= HARD_MAX_ROWS:
        raise QueryRejected(f'max_rows must be an integer in [1, {HARD_MAX_ROWS}]')
    statement = validate_select(sql)
    conn = open_read_only(db_path, step_budget)
    try:
        cursor = conn.execute(statement)
        rows = cursor.fetchmany(max_rows + 1)
        columns = [d[0] for d in cursor.description or ()]
    except sqlite3.Error as error:
        raise QueryRejected(f'query failed: {error}') from None
    finally:
        conn.close()
    truncated = len(rows) > max_rows
    rows = [[_json_value(v) for v in r] for r in rows[:max_rows]]
    return {'columns': columns, 'rows': rows, 'row_count': len(rows), 'truncated': truncated}
