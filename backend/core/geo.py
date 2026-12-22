"""Cities and distances."""

from math import asin, cos, radians, sin, sqrt

from psycopg import Connection

from .errors import TwiggyError

MAX_KM_FROM_CENTRE = 40
_CITY_WORDS = {
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "new delhi": "Delhi",
    "madras": "Chennai",
    "poona": "Pune",
}


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Straight-line distance over the Earth's surface (the haversine formula)."""
    lat1, lng1, lat2, lng2 = map(radians, (lat1, lng1, lat2, lng2))
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(a))


def find_city(conn: Connection, value: str) -> dict:
    """Returns the city's name and its centre: the average of its restaurants' locations."""
    word = " ".join(value.lower().split())
    city = conn.execute(
        """SELECT city AS name, avg(lat) AS lat, avg(lng) AS lng
           FROM restaurants WHERE lower(city) = lower(%s) GROUP BY city""",
        (_CITY_WORDS.get(word, word),),
    ).fetchone()
    if city is None:
        rows = conn.execute("SELECT DISTINCT city FROM restaurants ORDER BY city").fetchall()
        names = ", ".join(row["city"] for row in rows)
        raise TwiggyError("CITY_NOT_SERVED", f"Twiggy delivers only in: {names}.", 422)
    return city


def check_in_city(city: dict, lat: float, lng: float) -> None:
    if distance_km(city["lat"], city["lng"], lat, lng) > MAX_KM_FROM_CENTRE:
        raise TwiggyError("LOCATION_OUTSIDE_CITY", f"That location is not in {city['name']}.", 422)
