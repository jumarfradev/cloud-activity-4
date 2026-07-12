"""Persistence (ORM) definitions for the authentication app.

The activity requires a ``models`` file at the root of each app with the
Tortoise definitions to be stored in the relational database.
"""

from tortoise import fields, models


class User(models.Model):
    """A registered user.

    ``external_id`` is the unique *integer* identifier required by the activity.
    We use it as the primary key (auto-incrementing), so it is guaranteed unique
    and is the value stored next to each file as its owner.
    """

    external_id = fields.IntField(pk=True)
    email = fields.CharField(max_length=320, unique=True, index=True)
    password_hash = fields.CharField(max_length=64)
    name = fields.CharField(max_length=255, null=True)
    address = fields.CharField(max_length=512, null=True)

    class Meta:
        table = "users"
