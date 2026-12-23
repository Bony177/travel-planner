
from app.engines.day_allocation import allocate_days
from app.engines.day_allocation import allocate_days
from app.engines.route_optimization import optimize_day_route


def allocate_days_tool(
    grouping_result: dict,
    number_of_days: int,
    daily_limit_minutes: int = 360
) -> dict:
    return allocate_days(
        grouping_result=grouping_result,
        number_of_days=number_of_days,
        daily_limit_minutes=daily_limit_minutes
    )


def optimize_day_route_tool(locations: list[dict]) -> dict:
    return optimize_day_route(locations=locations)

def allocate_days_tool(
    grouping_result: dict,
    number_of_days: int,
    daily_limit_minutes: int = 360
) -> dict:

    return allocate_days(
        grouping_result=grouping_result,
        number_of_days=number_of_days,
        daily_limit_minutes=daily_limit_minutes
    )
