"""Multi-source log events (JSONL and CSV) loaded into an SQLite star schema.

Record validation and de-duplication reuse ``portfolio.telemetry.validate_event`` and
``normalize``. All data is synthetic; no network access or model weights are used.
"""
