"""Estimate a team's luxury tax bill. Rule M8."""

from .data import League
from .facts import seasons_before

LOOK_BACK, REPEAT_AFTER = 4, 3  # over the line in 3 of the last 4 seasons
WHY_ESTIMATE = "Tax is counted when the regular season ends, with the bonuses players really earned."


def _bands(over_by: int, rates: list[float], figures: dict) -> list[dict]:
    """How many dollars are taxed at each rate. Past the listed rates, each band costs one step more."""
    bands, left = [], over_by
    while left > 0:
        number = len(bands)
        extra = max(0, number + 1 - len(rates))
        rate = rates[min(number, len(rates) - 1)] + extra * figures["tax_rate_step"]
        bands.append({"rate": rate, "dollars": min(left, figures["tax_band"])})
        left -= figures["tax_band"]
    return bands


def _bill(bands: list[dict]) -> int:
    """To the nearest dollar. Rates are in quarters, so counting quarters keeps it exact."""
    quarters = sum(int(band["rate"] * 4) * band["dollars"] for band in bands)
    return (quarters + 2) // 4


def tax_bill(league: League, team: str, figures: dict | None, salary: dict) -> dict | None:
    """salary is the tax total. Without the season's figures there is no bill."""
    if not figures:
        return None
    seasons = seasons_before(league.season, LOOK_BACK)
    over = [season for season in seasons if league.tax_history.get((team, season))]
    unknown = [season for season in seasons if (team, season) not in league.tax_history]
    if len(over) >= REPEAT_AFTER:
        rate = "repeat"
    elif len(over) + len(unknown) < REPEAT_AFTER:
        rate = "normal"
    else:
        rate = "unknown"
    over_by = max(0, salary["at_least"] - figures["tax"])
    both = {
        "normal": _bands(over_by, figures["tax_rates"], figures),
        "repeat": _bands(over_by, figures["repeat_tax_rates"], figures),
    }
    bills = {name: _bill(bands) for name, bands in both.items()}
    at_least = bills["repeat" if rate == "repeat" else "normal"]
    certain = not salary["missing"] and (rate != "unknown" or over_by == 0)
    return {
        "amount": at_least if certain else None,
        "at_least": at_least,
        "over_by": None if salary["missing"] else over_by,
        "rate": rate,
        "bands": both.get(rate, []),
        "if_normal": bills["normal"],
        "if_repeat": bills["repeat"],
        "seasons_over": over,
        "seasons_unknown": unknown,
        "estimate": True,
        "why_estimate": WHY_ESTIMATE,
        "rule": "M8",
    }
