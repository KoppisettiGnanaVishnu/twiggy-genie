"""Delivery fee and delivery time."""

from math import ceil

from .geo import distance_km

DELIVERY_FEE = 30     # rupees, the same for every order
SPEED_KM_PER_HOUR = 25


def travel_minutes(restaurant: dict, address: dict) -> int:
    km = distance_km(restaurant["lat"], restaurant["lng"], address["lat"], address["lng"])
    return ceil(km / SPEED_KM_PER_HOUR * 60)
