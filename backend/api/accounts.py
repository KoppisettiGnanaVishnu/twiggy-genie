"""Sign up, log in, profile, and tokens."""

from typing import Annotated, Self

from fastapi import APIRouter
from pydantic import BaseModel, EmailStr, Field, model_validator

from core import users
from core.errors import TwiggyError
from core.tokens import create_token, delete_token
from db import transaction

from .deps import CurrentToken, CurrentUser

router = APIRouter(prefix="/api")

Budget = Annotated[int, Field(gt=0, le=100_000)]
Address = Annotated[str, Field(min_length=1, max_length=300)]
Allergens = Annotated[list[str], Field(max_length=20)]
Lat = Annotated[float, Field(ge=-90, le=90)]
Lng = Annotated[float, Field(ge=-180, le=180)]


class LocationPair(BaseModel):
    lat: Lat | None = None
    lng: Lng | None = None

    @model_validator(mode="after")
    def both_or_neither(self) -> Self:
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Send both lat and lng, or neither.")
        return self


class SignUp(LocationPair):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    diet: str
    allergens: Allergens = []
    city: str
    address: Address | None = None
    default_budget: Budget | None = None


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class ProfileChanges(LocationPair):
    diet: str | None = None
    allergens: Allergens | None = None
    city: str | None = None
    address: Address | None = None
    default_budget: Budget | None = None


class Profile(BaseModel):
    email: str | None
    diet: str
    allergens: list[str]
    city: str
    address: str
    lat: float
    lng: float
    default_budget: int | None


class EvalProfile(BaseModel):
    diet: str
    allergens: Allergens = []
    city: str = "Bengaluru"
    budget: Budget | None = None


class Token(BaseModel):
    token: str


@router.post("/auth/signup", status_code=201)
def sign_up(body: SignUp) -> Token:
    with transaction() as conn:
        user_id = users.sign_up(conn, body.email, body.password, body.model_dump())
        return Token(token=create_token(conn, user_id, "web"))


@router.post("/auth/login")
def log_in(body: Login) -> Token:
    with transaction() as conn:
        user_id = users.check_login(conn, body.email, body.password)
        token = create_token(conn, user_id, "web") if user_id else None
    if token is None:
        # The same message for both cases, so nobody can test which emails exist.
        raise TwiggyError("WRONG_LOGIN", "The email or password is wrong.", 401)
    return Token(token=token)


@router.post("/auth/logout", status_code=204)
def log_out(user_id: CurrentUser, token: CurrentToken) -> None:
    with transaction() as conn:
        delete_token(conn, token)


@router.get("/profile")
def read_profile(user_id: CurrentUser) -> Profile:
    with transaction() as conn:
        return Profile(**users.get_profile(conn, user_id))


@router.patch("/profile")
def change_profile(body: ProfileChanges, user_id: CurrentUser) -> Profile:
    changes = body.model_dump(exclude_unset=True)
    # Only the budget can be cleared by sending null. Everything else is required.
    changes = {k: v for k, v in changes.items() if v is not None or k == "default_budget"}
    with transaction() as conn:
        return Profile(**users.update_profile(conn, user_id, changes))


@router.post("/tokens", status_code=201)
def create_mcp_token(user_id: CurrentUser) -> Token:
    """A separate, longer-lived token to paste into Claude Desktop, Cursor and so on."""
    with transaction() as conn:
        return Token(token=create_token(conn, user_id, "mcp"))


@router.post("/eval/token")
def create_eval_token(body: EvalProfile) -> Token:
    """Required by the brief: makes a fresh test user and returns its token."""
    profile = body.model_dump(exclude={"budget"}) | {"default_budget": body.budget}
    with transaction() as conn:
        user_id = users.create_eval_user(conn, profile)
        return Token(token=create_token(conn, user_id, "eval"))
