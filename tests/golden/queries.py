"""The 100 golden queries (spec 07, ticket 7.14), grouped by the intent they should reach.

Each query has a golden file `queries/NNN.json` with its parse (see `test_query_golden.py`).
Names and places belong to the fixed seed database in that test.
"""

WHO_WITH = [
    "who was with me at Blue Tokai Cafe",
    "who was with Ravi yesterday",
    "who was I with last weekend",
    "who was with me at Cubbon Park last week",
    "with whom did I go to Phoenix Mall",
    "mere saath kaun tha Cubbon Park",
    "who were with Asha in November",
    "who was with me on 15 Aug 2025",
    "who was with me at diwali 2025",
    "who was with Meera last friday",
    "who was there this morning",
    "who was with me last night",
    "who was with mom last month",
    "who was with Ravi at Blue Tokai Cafe",
]
COUNT_EVENTS = [
    "how many times was I at Blue Tokai Cafe",
    "how many times did I meet Ravi",
    "how many events last month",
    "how many times did I go to Cubbon Park last year",
    "how many times was I with Asha",
    "kitne baar Phoenix Mall",
    "count my events in November",
    "how many times with mom",
    "how many outings this week",
    "how many times did I visit Blue Tokai Cafe in March",
    "how many events last weekend",
    "how many days did I go out last month",
    "how many times with Meera",
    "how many events yesterday",
]
LAST_SEEN = [
    "when did I last see Ravi",
    "when did I last see Asha",
    "last seen Meera",
    "when did I last see mom",
    "when was Ravi last seen",
    "when did I last meet Asha at Blue Tokai Cafe",
    "last time I saw Ravi",
    "when did I last see Meera in March",
    "when did I last see Ravi at Cubbon Park",
    "when did I last see Asha last year",
    "when did I last see Meera at Phoenix Mall",
    "last seen mom",
]
WHERE_WAS_I = [
    "where was I yesterday",
    "where was I last weekend",
    "where was I on 15 Aug 2025",
    "where did I go last friday",
    "where was I on diwali 2025",
    "where was I last night",
    "where was I in November",
    "where was I this morning",
    "where was I with Ravi last week",
    "where was I on 1/2",
    "where was I on christmas",
    "where did I go last month",
]
TIMELINE = [
    "what did I do yesterday",
    "timeline of last week",
    "what happened last weekend",
    "what did I do in November",
    "timeline for March 2026",
    "what did I do on diwali 2025",
    "what happened last night",
    "what did I do with Asha last month",
    "timeline of this week",
    "what did I do last friday",
]
FIND_PHOTOS_BY_MEANING = [
    "a dog on the grass",
    "food on a table",
    "a red car on the road",
    "kids playing in the snow",
    "mountains covered in snow",
    "a crowded market",
    "a birthday party with balloons",
    "a wedding dinner",
    "rain on the window",
    "a cat sleeping on a sofa",
    "a boat on the lake",
    "people dancing on stage",
]
FIND_PHOTOS = [
    "photos of Ravi",
    "pictures at Cubbon Park",
    "photos from last weekend",
    "Ravi at Blue Tokai Cafe",
    "sunset photos",
    "beach photos",
    "photos with Asha last month",
    "kayak",
    "birthday cake",
    "photos from diwali 2025",
    "invoice screenshot",
    "photos of mom",
    "photos from 15 Aug",
    "Meera in November",
]
ABOUT_ENTITY = [
    "tell me about Ravi",
    "tell me about Blue Tokai Cafe",
    "tell me about Cubbon Park",
    "tell me about Asha",
    "tell me about Meera",
    "what do you know about Ravi",
    "tell me about Phoenix Mall",
    "about mom",
]
ODD = [
    "blorp zing wibble",
    "what is the weather",
    "kal",
    "ravy",
]

QUERIES: list[str] = [
    *WHO_WITH,
    *COUNT_EVENTS,
    *LAST_SEEN,
    *WHERE_WAS_I,
    *TIMELINE,
    *FIND_PHOTOS_BY_MEANING,
    *FIND_PHOTOS,
    *ABOUT_ENTITY,
    *ODD,
]

# The intent each query should reach, set by hand from the group it is listed in. The golden files
# are made from the parse; this list is the independent check that the parse is right.
_GROUPS = [
    ("who_with", WHO_WITH),
    ("count_events", COUNT_EVENTS),
    ("last_seen_person", LAST_SEEN),
    ("where_was_i", WHERE_WAS_I),
    ("timeline", TIMELINE),
    ("find_photos", FIND_PHOTOS_BY_MEANING),
    ("find_photos", FIND_PHOTOS),
    ("about_entity", ABOUT_ENTITY),
    ("find_photos", ODD),  # unclear queries fall back to find_photos, then to fact search
]
EXPECTED_INTENT: list[str] = [intent for intent, group in _GROUPS for _ in group]
