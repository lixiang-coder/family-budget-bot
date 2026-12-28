import yaml

from db import household, pool


async def export_household_to_yaml() -> str:
    """
    Exports the household (users, accounts, aliases, merchant rules and names) in the
    household-file format, so it can be loaded back with scripts/load_household.py.
    The result is private household data.
    """
    async with pool.connection() as conn:
        data = await household.export(conn)
    return "# PRIVATE household backup. Load with scripts/load_household.py (dry run first).\n" + yaml.safe_dump(
        data, allow_unicode=True, default_flow_style=None, sort_keys=False, width=120
    )
