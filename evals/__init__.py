"""Behavioral evaluation suite (spec §42-44).

Labeled fixtures across roles and material shapes run through the real
pipeline with the deterministic in-process provider; deterministic
metrics score the delivered artifacts against explicit targets. No
network, no credentials — the suite is a regression gate, not a
sampling tool.
"""
