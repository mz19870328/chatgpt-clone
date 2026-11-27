"""Welke tools de connector aanbiedt: alleen lezen, nooit schrijven."""

from garmin_mcp.tool_annotations import READ_ONLY_TOOLS
from garmin_mcp.tool_profiles import resolve_tool_profile

DEFAULT_PROFILE = "health,training,activities"


def allowed_tools(profile: str | None) -> list[str]:
    """Tools in het gekozen profiel die upstream als alleen-lezen zijn gemarkeerd.

    Alles wat iets toevoegt, wijzigt, verwijdert of bestanden wegschrijft valt
    af, ook als het in het profiel zit. Een tool zonder classificatie valt ook af.
    """
    selected = resolve_tool_profile(profile or DEFAULT_PROFILE)
    names = READ_ONLY_TOOLS if selected is None else selected & READ_ONLY_TOOLS
    return sorted(names)
