from app.pipeline.cities import city_of
from app.pipeline.normalize import fingerprint

import pytest

@pytest.mark.parametrize("text,city", [
    ("Köln     •  über LinkedIn", "Köln"), ("Munich (DEU)", "München"),
    ("Augsburg, Bayern, BAYERN", "Augsburg"), ("Ludwigshafen am Rhein, RHEINLAND_PFALZ", "Ludwigshafen am Rhein"),
    ("Berlin, Barcelona", "Berlin"), ("Frankfurt am Main", "Frankfurt am Main"),
    ("München, BAYERN", "München"), ("Deutschland", None), ("Remote", None), ("BAYERN", None), ("", None),
])
def test_city_of(text, city):
    assert city_of(text) == city

SAME = [  # (title, company, location) pairs that are one job
    (("AI-Engineer (m/w/d) - Generative AI, LLM & KI-Konzepte", "Green IT Das Systemhaus GmbH", "Dortmund, NORDRHEIN_WESTFALEN"),
     ("AI-Engineer (m/w/d) - Generative AI, LLM & KI-Konzepte", "GREEN IT Das Systemhaus", "Dortmund, NORDRHEIN_WESTFALEN")),
    (("NTT DATA Deutschland SE: Forward Deployed Engineer (w/m/x) - AI & Enterprise Solutions 1 1", "NTT DATA Deutschland SE", "Berlin, BERLIN"),
     ("Forward Deployed Engineer (w/m/x) - AI & Enterprise Solutions", "NTT DATA Deutschland SE", "Berlin")),
    (("Software & DevOps Engineer - AI Automation (m/w/d).", "Bertrandt AG", "München, BAYERN"),
     ("Software & DevOps Engineer - AI Automation (m/w/d)", "Bertrandt AG", "Munich (DEU)")),
    (("Software / AI Engineer", "Interzero", "Köln     •  über LinkedIn"),
     ("Software / AI Engineer (m/w/d)", "Interzero", "Köln, NORDRHEIN_WESTFALEN")),
    (("Data Engineer – Berlin", "Acme GmbH", "Berlin"), ("Data Engineer (all genders)", "Acme", "Berlin, Germany")),
    (("Backend Developer (m/w/div.)", "N.O.C Engineering GmbH", "Offenbach am Main, HESSEN"),
     ("Backend Developer", "N.O.C Engineering GmbH", "Offenbach am Main")),
]
DIFFERENT = [
    (("Security Engineer (ITSec) (m,f,x)", "HelloFresh", "Berlin, Berlin, Germany"),
     ("Security Engineer (SOC) (m,f,x)", "HelloFresh", "Berlin, Berlin, Germany")),
    (("Backend Engineer - Payments", "N26", "Berlin, Barcelona"), ("Backend Engineer - Engagement", "N26", "Berlin, Barcelona")),
    (("AI Engineer / KI-Entwickler – LLM & RAG (m/w/d)", "PTA", "München, BAYERN"),
     ("AI Engineer / KI-Entwickler – LLM & RAG (m/w/d)", "PTA GmbH", "Berlin, BERLIN")),
]

@pytest.mark.parametrize("a,b", SAME)
def test_variants_share_fingerprint(a, b):
    assert fingerprint(*a) == fingerprint(*b)

@pytest.mark.parametrize("a,b", DIFFERENT)
def test_distinct_jobs_keep_distinct_fingerprints(a, b):
    assert fingerprint(*a) != fingerprint(*b)


def test_in_city_tail_is_stripped():
    assert fingerprint("Data Engineer in Berlin", "Acme", "Berlin") == fingerprint("Data Engineer", "Acme", "Berlin")


def test_remote_tail_is_stripped():
    assert fingerprint("Data Engineer | Remote", "Acme", "Berlin") == fingerprint("Data Engineer", "Acme", "Berlin")


@pytest.mark.parametrize("title", ["Data Engineer (remote)", "Data Engineer (Remote)", "Data Engineer - Remote (Germany)",
                                   "Data Engineer (100% remote)", "Data Engineer [remote]"])
def test_bracketed_remote_marker_is_stripped(title):
    assert fingerprint(title, "Acme", "Berlin") == fingerprint("Data Engineer", "Acme", "Berlin")


def test_other_brackets_are_kept():
    assert fingerprint("Data Engineer (Payments)", "Acme", "Berlin") != fingerprint("Data Engineer", "Acme", "Berlin")


def test_decomposed_umlaut_city_matches():
    assert city_of("Köln") == "Köln"
    assert city_of("München, BAYERN") == "München"
