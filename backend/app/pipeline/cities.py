"""German cities with coordinates, and a matcher that finds one in free text.

Location strings from the job boards are messy ("Köln     •  über LinkedIn",
"Munich (DEU)", "Berlin, Barcelona", "Augsburg, Bayern, BAYERN"). `city_of`
reduces them to one display name so the fingerprint and the dashboard agree.
States and country words ("Bayern", "Deutschland", "Remote") are not cities.
"""

from __future__ import annotations

import re
import unicodedata

#: display name -> (lat, lon)
CITIES: dict[str, tuple[float, float]] = {
    "Berlin": (52.520, 13.405), "Hamburg": (53.551, 9.994), "München": (48.137, 11.575),
    "Köln": (50.938, 6.960), "Frankfurt am Main": (50.110, 8.682), "Stuttgart": (48.776, 9.183),
    "Düsseldorf": (51.228, 6.774), "Dortmund": (51.514, 7.468), "Essen": (51.456, 7.012),
    "Leipzig": (51.340, 12.375), "Bremen": (53.079, 8.802), "Dresden": (51.050, 13.738),
    "Hannover": (52.375, 9.732), "Nürnberg": (49.452, 11.077), "Duisburg": (51.435, 6.763),
    "Bochum": (51.482, 7.216), "Wuppertal": (51.256, 7.150), "Bielefeld": (52.021, 8.533),
    "Bonn": (50.737, 7.098), "Münster": (51.961, 7.629), "Karlsruhe": (49.007, 8.404),
    "Mannheim": (49.488, 8.466), "Augsburg": (48.371, 10.898), "Wiesbaden": (50.082, 8.240),
    "Mönchengladbach": (51.196, 6.436), "Gelsenkirchen": (51.518, 7.086),
    "Braunschweig": (52.269, 10.521), "Chemnitz": (50.833, 12.919), "Kiel": (54.323, 10.123),
    "Aachen": (50.776, 6.084), "Halle": (51.483, 11.970), "Magdeburg": (52.131, 11.640),
    "Freiburg": (47.999, 7.842), "Krefeld": (51.339, 6.585), "Lübeck": (53.865, 10.687),
    "Oberhausen": (51.470, 6.852), "Erfurt": (50.978, 11.029), "Rostock": (54.092, 12.099),
    "Kassel": (51.312, 9.480), "Hagen": (51.361, 7.474), "Potsdam": (52.391, 13.065),
    "Saarbrücken": (49.240, 6.997), "Hamm": (51.680, 7.815),
    "Ludwigshafen am Rhein": (49.481, 8.446), "Mülheim": (51.431, 6.883),
    "Oldenburg": (53.143, 8.214), "Osnabrück": (52.279, 8.047), "Solingen": (51.171, 7.083),
    "Heidelberg": (49.399, 8.672), "Herne": (51.538, 7.219), "Neuss": (51.198, 6.692),
    "Darmstadt": (49.873, 8.651), "Paderborn": (51.719, 8.754), "Regensburg": (49.013, 12.102),
    "Ingolstadt": (48.763, 11.425), "Würzburg": (49.791, 9.953), "Fürth": (49.477, 10.989),
    "Wolfsburg": (52.423, 10.787), "Offenbach am Main": (50.095, 8.766), "Ulm": (48.401, 9.988),
    "Heilbronn": (49.142, 9.219), "Pforzheim": (48.892, 8.694), "Göttingen": (51.533, 9.935),
    "Bottrop": (51.524, 6.929), "Trier": (49.756, 6.642), "Recklinghausen": (51.614, 7.197),
    "Reutlingen": (48.491, 9.204), "Bremerhaven": (53.540, 8.581), "Koblenz": (50.360, 7.589),
    "Bergisch Gladbach": (50.993, 7.133), "Jena": (50.927, 11.589), "Remscheid": (51.180, 7.193),
    "Erlangen": (49.590, 11.004), "Moers": (51.451, 6.626), "Siegen": (50.875, 8.024),
    "Hildesheim": (52.151, 9.951), "Salzgitter": (52.150, 10.359), "Cottbus": (51.757, 14.329),
    "Eschborn": (50.143, 8.571), "Walldorf": (49.306, 8.643),
}

#: casefolded spelling -> display name (the names themselves plus aliases)
_ALIASES: dict[str, str] = {name.casefold(): name for name in CITIES}
_ALIASES.update({
    "munich": "München", "muenchen": "München", "cologne": "Köln", "koeln": "Köln",
    "nuremberg": "Nürnberg", "nuernberg": "Nürnberg", "dusseldorf": "Düsseldorf",
    "duesseldorf": "Düsseldorf", "hanover": "Hannover", "muenster": "Münster",
    "luebeck": "Lübeck", "saarbruecken": "Saarbrücken", "osnabrueck": "Osnabrück",
    "wuerzburg": "Würzburg", "fuerth": "Fürth", "goettingen": "Göttingen",
    "moenchengladbach": "Mönchengladbach", "frankfurt": "Frankfurt am Main",
    "frankfurt a. m.": "Frankfurt am Main", "frankfurt a.m.": "Frankfurt am Main",
    "frankfurt/main": "Frankfurt am Main", "frankfurt main": "Frankfurt am Main",
    "offenbach": "Offenbach am Main", "ludwigshafen": "Ludwigshafen am Rhein",
    "mülheim an der ruhr": "Mülheim", "muelheim": "Mülheim", "halle (saale)": "Halle",
    "halle saale": "Halle", "freiburg im breisgau": "Freiburg",
})

_ALT = "|".join(re.escape(a) for a in sorted(_ALIASES, key=len, reverse=True))
_CITY_RE = re.compile(rf"(?<!\w)(?:{_ALT})(?!\w)")


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").casefold().replace("_", " ")


def city_of(text: str) -> str | None:
    """Display name of the first known city mentioned in `text`, else None."""
    match = _CITY_RE.search(_norm(text))
    return _ALIASES[match.group(0)] if match else None


def is_city(text: str) -> bool:
    """True when `text` is nothing but a city name (e.g. a title's trailing segment)."""
    stripped = re.sub(r"^\W+|\W+$", "", _norm(text))
    return stripped in _ALIASES
