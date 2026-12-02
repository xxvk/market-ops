"""Private holdings as READ-ONLY context (exposure, concentration, what to look at first).

Hard boundary: nothing in validation/, weighting/ or aggregation/ may import or mention this package. A weight is
trusted only after it survives out-of-sample tests, and those must not know what the user owns. tests/test_portfolio.py
enforces it. Holdings never go into an outside request (Perplexity, GDELT, `x`) and never into a tracked file."""
