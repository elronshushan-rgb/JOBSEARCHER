"""Israeli place names in Hebrew and English.

Used to phrase English queries (JSearch expects the location inside the query text) and,
later, to compare locations during deduplication. Unknown names pass through unchanged.
"""

from __future__ import annotations

HE_TO_EN: dict[str, str] = {
    "תל אביב": "Tel Aviv", "תל אביב-יפו": "Tel Aviv", "ירושלים": "Jerusalem", "חיפה": "Haifa",
    "באר שבע": "Beer Sheva", "הרצליה": "Herzliya", "רמת גן": "Ramat Gan", "פתח תקווה": "Petah Tikva",
    "ראשון לציון": "Rishon LeZion", "רעננה": "Ra'anana", "נתניה": "Netanya", "כפר סבא": "Kfar Saba",
    "רחובות": "Rehovot", "הוד השרון": "Hod Hasharon", "מודיעין": "Modiin", "יקנעם": "Yokneam",
    "חולון": "Holon", "ראש העין": "Rosh HaAyin", "אשדוד": "Ashdod", "נס ציונה": "Ness Ziona",
    "קיסריה": "Caesarea", "בני ברק": "Bnei Brak", "בת ים": "Bat Yam", "אור יהודה": "Or Yehuda",
    "גבעתיים": "Givatayim", "אילת": "Eilat", "נצרת": "Nazareth", "עפולה": "Afula",
    "ישראל": "Israel", "מרכז": "Central Israel", "צפון": "Northern Israel", "דרום": "Southern Israel",
}
EN_TO_HE: dict[str, str] = {v.casefold(): k for k, v in HE_TO_EN.items()}


def to_english(place: str) -> str:
    return HE_TO_EN.get(place.strip(), place.strip())


def to_hebrew(place: str) -> str:
    return EN_TO_HE.get(place.strip().casefold(), place.strip())
