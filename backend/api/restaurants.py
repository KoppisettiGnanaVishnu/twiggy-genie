"""Search and menus."""

from typing import Annotated

from fastapi import APIRouter, Query

from core import catalogue
from core.catalogue import DishList, ListFilters, Menu, SearchFilters, SearchResult
from db import transaction

from .deps import CurrentUser

router = APIRouter(prefix="/api/restaurants")


@router.get("")
def search_restaurants(
    user_id: CurrentUser, filters: Annotated[SearchFilters, Query()]
) -> SearchResult:
    with transaction() as conn:
        return catalogue.search(conn, user_id, filters)


@router.get("/{restaurant_id}/menu")
def get_menu(restaurant_id: str, user_id: CurrentUser) -> Menu:
    with transaction() as conn:
        return catalogue.get_menu(conn, user_id, restaurant_id)


all_dishes = APIRouter(prefix="/api/dishes")


@all_dishes.get("")
def list_dishes(user_id: CurrentUser, filters: Annotated[ListFilters, Query()]) -> DishList:
    with transaction() as conn:
        return catalogue.list_dishes(conn, user_id, filters)
