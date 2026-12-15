"""
Restocking recommendation logic for the Factory Inventory Management System.

Kept separate from main.py per server/CLAUDE.md's guidance that complex
business logic should live in its own module rather than inline in a route.
"""

# Lower number = higher priority. Items with rising demand are restocked
# before stable items, which are restocked before items whose demand is
# already falling.
TREND_PRIORITY = {"increasing": 0, "stable": 1, "decreasing": 2}


def rank_forecasts(forecasts: list) -> list:
    """Sort demand forecasts by urgency: trend first (increasing > stable >
    decreasing), then by the size of the unmet demand gap (largest first),
    then by SKU as a tiebreaker so the ordering is deterministic."""
    def sort_key(forecast):
        gap = forecast["forecasted_demand"] - forecast["current_demand"]
        need = max(gap, 0)
        return (
            TREND_PRIORITY.get(forecast["trend"], len(TREND_PRIORITY)),
            -need,
            forecast["item_sku"],
        )

    return sorted(forecasts, key=sort_key)


def allocate_budget(forecasts: list, budget: float) -> dict:
    """Greedily allocate a budget across demand-forecast items.

    Walks the ranked forecasts in priority order and buys as much of each
    item's unmet demand gap (forecasted_demand - current_demand) as the
    remaining budget allows, then moves to the next item. Items with no
    positive gap, or no cost data, are skipped entirely.
    """
    remaining = budget
    items = []

    for forecast in rank_forecasts(forecasts):
        need = max(forecast["forecasted_demand"] - forecast["current_demand"], 0)
        unit_cost = forecast.get("unit_cost", 0)

        if need <= 0 or unit_cost <= 0:
            continue

        affordable = int(remaining // unit_cost)
        quantity = min(need, affordable)

        if quantity <= 0:
            continue

        line_total = round(quantity * unit_cost, 2)
        items.append({
            "item_sku": forecast["item_sku"],
            "item_name": forecast["item_name"],
            "category": forecast.get("category"),
            "warehouse": forecast.get("warehouse"),
            "trend": forecast["trend"],
            "current_demand": forecast["current_demand"],
            "forecasted_demand": forecast["forecasted_demand"],
            "demand_gap": forecast["forecasted_demand"] - forecast["current_demand"],
            "unit_cost": unit_cost,
            "recommended_quantity": quantity,
            "line_total": line_total,
        })
        remaining -= line_total

    total_cost = round(sum(item["line_total"] for item in items), 2)

    return {
        "budget": budget,
        "total_cost": total_cost,
        "remaining_budget": round(budget - total_cost, 2),
        "items": items,
    }
