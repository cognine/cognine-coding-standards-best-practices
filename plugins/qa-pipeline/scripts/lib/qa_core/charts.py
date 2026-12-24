"""Traceability charts. There is exactly ONE chart for a traceability result: the coverage pie (covered / partially covered / not covered), drawn natively
on the 'Requirements Traceability' sheet of the run workbook (audit.py + build_run_report.py). No separate image charts are written, so the same numbers are
never charted twice. This module stays so that `trace --charts` keeps working: it reports where the chart is instead of drawing a duplicate."""


def available():
    return False


def make_charts(result, out_dir, stamp):
    """Returns {'charts': [], 'skipped': [reason]}: no image files; the single pie lives in the run workbook."""
    return {"charts": [], "skipped": ["the coverage pie chart is in the run workbook, sheet 'Requirements Traceability' (one chart only, no duplicate images)"]}
