"""Persistence (ORM) definitions for the files app.

``owner_id`` holds the *integer external identifier* of the owning user. It is a
plain integer, not a cross-app ForeignKey: the files service must not depend on
the authentication service's schema (microservice boundary).

``content_key`` is the key of the object in the object store (S3/MinIO), not a
filesystem path. The bytes themselves never go into the relational database:
blobs belong in object storage, which is what makes the system scale.
"""

from tortoise import fields, models


class File(models.Model):
    id = fields.IntField(pk=True)
    filename = fields.CharField(max_length=255)
    description = fields.TextField(null=True)
    owner_id = fields.IntField(index=True)
    content_key = fields.CharField(max_length=512, null=True)
    content_type = fields.CharField(max_length=128, null=True)

    class Meta:
        table = "files"
