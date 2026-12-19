"""Fixed tables used across the engine.

Sources are named next to each table. Where a table is the common modern
tabulation of a classical rule and the exact verse is not yet checked, it is
marked "verify".
"""
from __future__ import annotations

SIGNS = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]
SIGNS_SA = [
    "Mesha", "Vrishabha", "Mithuna", "Karka", "Simha", "Kanya",
    "Tula", "Vrischika", "Dhanu", "Makara", "Kumbha", "Meena",
]
SIGN_SHORT = ["Ar", "Ta", "Ge", "Cn", "Le", "Vi", "Li", "Sc", "Sg", "Cp", "Aq", "Pi"]

# Planet keys used everywhere. Order is the classical weekday-lord order + nodes.
PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
PLANET_SHORT = {"Sun": "Su", "Moon": "Mo", "Mars": "Ma", "Mercury": "Me", "Jupiter": "Ju",
                "Venus": "Ve", "Saturn": "Sa", "Rahu": "Ra", "Ketu": "Ke", "Lagna": "As"}
SEVEN = PLANETS[:7]

SIGN_LORD = ["Mars", "Venus", "Mercury", "Moon", "Sun", "Mercury",
             "Venus", "Mars", "Jupiter", "Saturn", "Saturn", "Jupiter"]

# Dignity (BPHS ch. 3). Signs are 0-based indexes.
EXALTATION = {"Sun": 0, "Moon": 1, "Mars": 9, "Mercury": 5, "Jupiter": 3, "Venus": 11,
              "Saturn": 6, "Rahu": 1, "Ketu": 7}  # node exaltation varies by school
EXALT_DEGREE = {"Sun": 10, "Moon": 3, "Mars": 28, "Mercury": 15, "Jupiter": 5, "Venus": 27, "Saturn": 20}
MOOLATRIKONA = {"Sun": (4, 0, 20), "Moon": (1, 3, 30), "Mars": (0, 0, 12), "Mercury": (5, 15, 20),
                "Jupiter": (8, 0, 10), "Venus": (6, 0, 15), "Saturn": (10, 0, 20)}
OWN_SIGNS = {p: [i for i, lord in enumerate(SIGN_LORD) if lord == p] for p in SEVEN}

# Natural friendship (BPHS ch. 3): friends / neutrals; the rest are enemies.
NATURAL_FRIENDS = {
    "Sun": {"Moon", "Mars", "Jupiter"}, "Moon": {"Sun", "Mercury"},
    "Mars": {"Sun", "Moon", "Jupiter"}, "Mercury": {"Sun", "Venus"},
    "Jupiter": {"Sun", "Moon", "Mars"}, "Venus": {"Mercury", "Saturn"},
    "Saturn": {"Mercury", "Venus"},
}
NATURAL_NEUTRALS = {
    "Sun": {"Mercury"}, "Moon": {"Mars", "Jupiter", "Venus", "Saturn"},
    "Mars": {"Venus", "Saturn"}, "Mercury": {"Mars", "Jupiter", "Saturn"},
    "Jupiter": {"Saturn"}, "Venus": {"Mars", "Jupiter"}, "Saturn": {"Jupiter"},
}
NATURAL_BENEFICS = {"Jupiter", "Venus", "Mercury", "Moon"}  # Moon/Mercury conditional
NATURAL_MALEFICS = {"Sun", "Mars", "Saturn", "Rahu", "Ketu"}

NAKSHATRAS = [
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashira", "Ardra", "Punarvasu",
    "Pushya", "Ashlesha", "Magha", "Purva Phalguni", "Uttara Phalguni", "Hasta",
    "Chitra", "Swati", "Vishakha", "Anuradha", "Jyeshtha", "Mula", "Purva Ashadha",
    "Uttara Ashadha", "Shravana", "Dhanishta", "Shatabhisha", "Purva Bhadrapada",
    "Uttara Bhadrapada", "Revati",
]
NAK_SPAN = 360.0 / 27.0  # 13deg20'

# Vimshottari (BPHS ch. 46): lord order from Ashwini and years.
VIMSHOTTARI_ORDER = ["Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"]
VIMSHOTTARI_YEARS = {"Ketu": 7, "Venus": 20, "Sun": 6, "Moon": 10, "Mars": 7,
                     "Rahu": 18, "Jupiter": 16, "Saturn": 19, "Mercury": 17}
NAK_LORD = [VIMSHOTTARI_ORDER[i % 9] for i in range(27)]

TITHIS = ["Pratipada", "Dwitiya", "Tritiya", "Chaturthi", "Panchami", "Shashthi", "Saptami",
          "Ashtami", "Navami", "Dashami", "Ekadashi", "Dwadashi", "Trayodashi", "Chaturdashi"]
YOGAS = [
    "Vishkambha", "Priti", "Ayushman", "Saubhagya", "Shobhana", "Atiganda", "Sukarma",
    "Dhriti", "Shula", "Ganda", "Vriddhi", "Dhruva", "Vyaghata", "Harshana", "Vajra",
    "Siddhi", "Vyatipata", "Variyan", "Parigha", "Shiva", "Siddha", "Sadhya", "Shubha",
    "Shukla", "Brahma", "Indra", "Vaidhriti",
]
MOVABLE_KARANAS = ["Bava", "Balava", "Kaulava", "Taitila", "Gara", "Vanija", "Vishti"]
VARA = ["Ravivara", "Somavara", "Mangalavara", "Budhavara", "Guruvara", "Shukravara", "Shanivara"]
VARA_LORD = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]  # Sunday = 0

# Hora sequence (Chaldean order, descending speed). Each hora's lord is the next in this list.
HORA_SEQUENCE = ["Saturn", "Jupiter", "Mars", "Sun", "Venus", "Mercury", "Moon"]

# Day split in 8 parts from sunrise; 1-based part number by weekday (Sunday first).
RAHU_KAAL_PART = [8, 2, 7, 5, 6, 4, 3]
YAMAGANDA_PART = [5, 4, 3, 2, 1, 7, 6]
GULIKA_KAAL_PART = [7, 6, 5, 4, 3, 2, 1]

# Combustion distance from the Sun in degrees (Surya Siddhanta tradition; verify).
COMBUSTION_ORB = {"Moon": 12.0, "Mars": 17.0, "Mercury": 14.0, "Jupiter": 11.0,
                  "Venus": 10.0, "Saturn": 15.0}
COMBUSTION_ORB_RETRO = {"Mercury": 12.0, "Venus": 8.0}

# Graha drishti (BPHS ch. 26): houses counted from the planet, full aspects.
SPECIAL_ASPECTS = {"Mars": [4, 7, 8], "Jupiter": [5, 7, 9], "Saturn": [3, 7, 10]}
NODE_ASPECTS = [5, 7, 9]  # school-dependent; switchable in config

TARA_NAMES = ["Janma", "Sampat", "Vipat", "Kshema", "Pratyak", "Sadhana", "Naidhana",
              "Mitra", "Parama Mitra"]

AREAS = ["work", "money", "relationships", "communication", "travel", "energy"]
