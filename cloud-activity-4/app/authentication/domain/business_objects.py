"""Business objects for the authentication domain.

Business Objects (BO) are the domain's own representation of data. Controllers
work with these, never with the Tortoise models (persistence) nor the Pydantic
schemas (API). This keeps the domain independent of both adapters.
"""

from dataclasses import dataclass


@dataclass
class UserBO:
    external_id: int
    email: str
    password_hash: str
    name: str | None = None
    address: str | None = None
