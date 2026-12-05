"""Feedback the agent learns from: ratings, results, edits.

Every signal lands in one ``feedback_events`` table with its source, the metric,
a value, an optional confidence and whether a person confirmed it. Learning
reads confirmed events only. Numbers read from analytics screenshots by a
vision model start unconfirmed and are stored only after the author checks
them, because one misread digit would skew a dataset this small.
"""
