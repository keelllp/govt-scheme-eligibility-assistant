"""Ingestion pipeline: fetch, extract, ground, review.

This package is the only place in the project allowed to touch the network
or an LLM. The engine and models packages stay pure so eligibility stays
deterministic and testable.
"""
