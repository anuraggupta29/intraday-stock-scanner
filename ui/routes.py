import logging

from flask import Blueprint, render_template, request

from backend.market import find_matching_stocks

ui_bp = Blueprint(
    "ui",
    __name__,
    template_folder="templates",
    static_folder="static",
    static_url_path="/ui/static",
)
logger = logging.getLogger(__name__)


@ui_bp.route("/")
def index():
    try:
        threshold = float(request.args.get("threshold", "0.2"))
        period = int(request.args.get("period", "2"))
        if threshold < 0 or threshold > 2 or round(threshold * 10) != threshold * 10:
            raise ValueError("Threshold must be between 0.0 and 2.0 percent in 0.1 steps")
        if period not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15, 20, 30, 60):
            raise ValueError("Choose a period from 1 through 10, 15, 20, 30, or 60 minutes")
        check_ema9 = request.args.get("ema9") == "on" if request.args else True
        check_ema20 = request.args.get("ema20") == "on" if request.args else True
        check_vwap = request.args.get("vwap") == "on" if request.args else True
        check_day_gap = request.args.get("day_gap") == "on" if request.args else True
        groups, category_counts, match_count, updated_at, error = find_matching_stocks(
            threshold=threshold,
            period=period,
            check_ema9=check_ema9,
            check_ema20=check_ema20,
            check_vwap=check_vwap,
            check_day_gap=check_day_gap,
        )
        return render_template(
            "index.html", groups=groups, category_counts=category_counts,
            match_count=match_count,
            updated_at=updated_at, error=error,
            threshold=threshold, period=period,
            check_ema9=check_ema9, check_ema20=check_ema20,
            check_vwap=check_vwap, check_day_gap=check_day_gap,
        )
    except Exception as exc:
        logger.exception("Stock scan failed")
        return render_template(
            "index.html", groups={}, category_counts={}, match_count=0,
            updated_at=None, error=str(exc),
            threshold=request.args.get("threshold", "0.2"),
            period=request.args.get("period", "2"),
            check_ema9=request.args.get("ema9") == "on",
            check_ema20=request.args.get("ema20") == "on",
            check_vwap=request.args.get("vwap") == "on",
            check_day_gap=request.args.get("day_gap") == "on",
        ), 502
