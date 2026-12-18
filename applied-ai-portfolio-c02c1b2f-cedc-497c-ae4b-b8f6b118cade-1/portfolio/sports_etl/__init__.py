"""Synthetic multi-source sports event ETL into an SQLite star schema.

Stages: seeded source generation -> extract -> validate/deduplicate -> idempotent
partition load -> SQL data-quality checks -> analytics/report -> read-only SQL
tool exposed to a bounded agent loop and an MCP-style JSON-RPC stdio server.

All data is synthetic. No network access or model weights are needed on import.
"""
