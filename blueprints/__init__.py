"""Flask blueprints for Treeside Deal Finder v2.

Each module owns one section of the IA (today, deals, pipeline, listings,
saved, activity, settings, admin, mobile) plus auth and a shared api module
for JSON endpoints + HTMX partials.

Shared helpers live in ``_helpers`` to avoid circular imports.
"""
