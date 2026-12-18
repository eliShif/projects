"""Minimal MCP-style tool server: JSON-RPC 2.0 over newline-delimited stdio.

Implements ``initialize``, ``notifications/initialized``, ``ping``, ``tools/list`` and
``tools/call`` following the shape of the Model Context Protocol tool interface. It is
a dependency-free, offline implementation for this repository; it does not use the
official MCP SDK and has not been exercised against a third-party MCP client.

Run: ``python -m portfolio.sports_etl.mcp_server --db /tmp/etl-smoke/warehouse.db``
"""
from __future__ import annotations
import argparse, json, re, sqlite3, sys
from .quality import run_quality_checks
from .sql_tool import DEFAULT_MAX_ROWS, HARD_MAX_ROWS, QueryRejected, open_read_only, sql_query
from .warehouse import SCHEMA_DOC

PROTOCOL_VERSION = '2025-06-18'
SERVER_INFO = {'name': 'sports-etl-warehouse', 'version': '0.1.0'}
PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS = -32700, -32600, -32601, -32602

TOOLS = [
    {'name': 'sql_query',
     'description': 'Run one read-only SELECT (or WITH ... SELECT) against the synthetic sports warehouse.',
     'inputSchema': {'type': 'object', 'additionalProperties': False, 'required': ['sql'],
                     'properties': {'sql': {'type': 'string', 'maxLength': 4000},
                                    'max_rows': {'type': 'integer', 'minimum': 1, 'maximum': HARD_MAX_ROWS}}}},
    {'name': 'quality_report',
     'description': 'Run the daily data-quality checks for one date partition without persisting results.',
     'inputSchema': {'type': 'object', 'additionalProperties': False, 'required': ['partition_date'],
                     'properties': {'partition_date': {'type': 'string', 'pattern': r'^\d{4}-\d{2}-\d{2}$'}}}},
    {'name': 'describe_schema',
     'description': 'List warehouse tables and their columns.',
     'inputSchema': {'type': 'object', 'additionalProperties': False, 'properties': {}}},
]


def validate_arguments(schema, args):
    """Small JSON-Schema subset used by the tool definitions above."""
    if not isinstance(args, dict):
        raise ValueError('arguments must be an object')
    props = schema.get('properties', {})
    unknown = sorted(set(args) - set(props))
    if unknown and not schema.get('additionalProperties', True):
        raise ValueError(f'unexpected arguments: {unknown}')
    missing = [k for k in schema.get('required', []) if k not in args]
    if missing:
        raise ValueError(f'missing arguments: {missing}')
    for name, rule in props.items():
        if name not in args:
            continue
        value = args[name]
        if 'enum' in rule and value not in rule['enum']:
            raise ValueError(f'{name} is not an allowed value')
        if rule['type'] == 'string':
            if not isinstance(value, str):
                raise ValueError(f'{name} must be a string')
            if len(value) > rule.get('maxLength', 1 << 30):
                raise ValueError(f'{name} is too long')
            if 'pattern' in rule and not re.search(rule['pattern'], value):
                raise ValueError(f'{name} has an invalid format')
        elif rule['type'] == 'integer':
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f'{name} must be an integer')
            if not rule.get('minimum', value) <= value <= rule.get('maximum', value):
                raise ValueError(f'{name} is out of range')


class WarehouseMCPServer:
    # Subclasses replace these together with ``_call`` to serve another warehouse.
    tools = TOOLS
    server_info = SERVER_INFO
    instructions = 'Synthetic data only. All tools are read-only.'

    def __init__(self, db_path):
        self.db_path = str(db_path)
        self.initialized = False

    # -- JSON-RPC helpers
    @staticmethod
    def _error(request_id, code, message):
        return {'jsonrpc': '2.0', 'id': request_id, 'error': {'code': code, 'message': message}}

    @staticmethod
    def _ok(request_id, result):
        return {'jsonrpc': '2.0', 'id': request_id, 'result': result}

    def handle(self, message):
        """Return the response object, or ``None`` for notifications."""
        if not isinstance(message, dict) or message.get('jsonrpc') != '2.0' or not isinstance(message.get('method'), str):
            rid = message.get('id') if isinstance(message, dict) else None
            return self._error(rid if isinstance(rid, (str, int)) and not isinstance(rid, bool) else None,
                               INVALID_REQUEST, 'expected a JSON-RPC 2.0 request object')
        method = message['method']
        if 'id' not in message:
            if method == 'notifications/initialized':
                self.initialized = True
            return None
        rid = message['id']
        if isinstance(rid, bool) or not isinstance(rid, (str, int)):
            return self._error(None, INVALID_REQUEST, 'id must be a string or integer')
        params = message.get('params', {})
        if not isinstance(params, dict):
            return self._error(rid, INVALID_PARAMS, 'params must be an object')
        if method == 'initialize':
            self.initialized = True
            return self._ok(rid, {'protocolVersion': PROTOCOL_VERSION, 'capabilities': {'tools': {'listChanged': False}},
                                  'serverInfo': self.server_info,
                                  'instructions': self.instructions})
        if method == 'ping':
            return self._ok(rid, {})
        if method not in ('tools/list', 'tools/call'):
            return self._error(rid, METHOD_NOT_FOUND, f'method not found: {method}')
        if not self.initialized:
            return self._error(rid, INVALID_REQUEST, 'server not initialized')
        if method == 'tools/list':
            return self._ok(rid, {'tools': self.tools})
        name, args = params.get('name'), params.get('arguments', {})
        # Compared by equality: a non-string name (list, object) must not crash the server.
        tool = next((t for t in self.tools if t['name'] == name), None)
        if tool is None:
            return self._error(rid, INVALID_PARAMS, f'unknown tool: {name}')
        try:
            validate_arguments(tool['inputSchema'], args)
        except ValueError as error:
            return self._error(rid, INVALID_PARAMS, str(error))
        try:
            payload = self._call(name, args)
        except (QueryRejected, ValueError, FileNotFoundError, sqlite3.Error) as error:
            # Tool execution failures are reported in-band so the calling model can react.
            return self._ok(rid, {'content': [{'type': 'text', 'text': f'{type(error).__name__}: {error}'}],
                                  'isError': True})
        return self._ok(rid, {'content': [{'type': 'text', 'text': json.dumps(payload)}],
                              'structuredContent': payload, 'isError': False})

    def _call(self, name, args):
        if name == 'sql_query':
            return sql_query(self.db_path, args['sql'], args.get('max_rows', DEFAULT_MAX_ROWS))
        if name == 'quality_report':
            conn = open_read_only(self.db_path)
            try:
                return {'checks': run_quality_checks(conn, args['partition_date'])}
            finally:
                conn.close()
        return {'tables': SCHEMA_DOC}

    def serve(self, stdin, stdout):
        for line in stdin:
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except (ValueError, RecursionError):  # also oversized integers and deep nesting
                response = self._error(None, PARSE_ERROR, 'parse error')
            else:
                response = self.handle(message)
            if response is not None:
                stdout.write(json.dumps(response) + '\n')
                stdout.flush()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--db', required=True, help='warehouse.db produced by python -m portfolio.sports_etl')
    args = parser.parse_args(argv)
    WarehouseMCPServer(args.db).serve(sys.stdin, sys.stdout)
    return 0


if __name__ == '__main__':
    sys.exit(main())
