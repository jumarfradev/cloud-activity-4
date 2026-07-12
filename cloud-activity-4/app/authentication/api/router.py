"""Authentication API router.

The API layer is deliberately thin: it defines the HTTP routes and Pydantic
schemas, delegates all logic to the domain controllers (obtained from the DI
container) and lets the central ``DomainError`` handler translate business
errors into HTTP status codes. Tokens are always received in the ``Auth`` header.
"""

from fastapi import APIRouter, Header, status
from pydantic import BaseModel, EmailStr, Field

from ..dependency_injection.container import container

router = APIRouter(tags=["authentication"])


# --------------------------------------------------------------------------
# Schemas (API layer only)
# --------------------------------------------------------------------------
class RegisterRequest(BaseModel):
    email: EmailStr = Field(..., description="Unique e-mail, used as login id.")
    password: str = Field(..., min_length=1)
    name: str | None = None
    address: str | None = None


class RegisterResponse(BaseModel):
    external_id: int
    email: EmailStr
    message: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    token: str
    message: str


class IntrospectResponse(BaseModel):
    external_id: int
    email: EmailStr
    name: str | None = None
    address: str | None = None


class MessageResponse(BaseModel):
    message: str


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------
@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=RegisterResponse,
    summary="Register a new user",
    responses={409: {"description": "A user with this e-mail already exists."}},
)
async def register(payload: RegisterRequest) -> RegisterResponse:
    user = await container.register_controller()(
        email=payload.email,
        password=payload.password,
        name=payload.name,
        address=payload.address,
    )
    return RegisterResponse(
        external_id=user.external_id,
        email=user.email,
        message="User registered successfully.",
    )


@router.post(
    "/login",
    response_model=LoginResponse,
    summary="Open a session and obtain a token",
    responses={401: {"description": "Invalid credentials."}},
)
async def login(payload: LoginRequest) -> LoginResponse:
    token = await container.login_controller()(email=payload.email, password=payload.password)
    return LoginResponse(token=token, message="Login successful.")


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Close a session",
    responses={401: {"description": "Invalid session token."}},
)
async def logout(
    auth: str = Header(..., alias="Auth", description="Session token."),
) -> MessageResponse:
    await container.logout_controller()(token=auth)
    return MessageResponse(message="Logout successful.")


@router.get(
    "/introspect",
    response_model=IntrospectResponse,
    summary="Validate a token and return its user",
    responses={401: {"description": "Invalid session token."}},
)
async def introspect(
    auth: str = Header(..., alias="Auth", description="Session token."),
) -> IntrospectResponse:
    user = await container.introspect_controller()(token=auth)
    return IntrospectResponse(
        external_id=user.external_id,
        email=user.email,
        name=user.name,
        address=user.address,
    )
