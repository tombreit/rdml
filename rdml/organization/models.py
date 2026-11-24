# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import re

from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models.functions import Lower

from ..core.models import SingletonBaseModel, TimeStampedBaseModel, UUIDBaseModel


def validate_coneid(value):
    CONEID_REGEX = r"^persons\d{6}$"
    regex = re.compile(CONEID_REGEX, re.IGNORECASE)
    if not regex.match(value):
        raise ValidationError('PuRe person CoNE ID does not match format "persons123456"')


# 16 characters; the last one is a checksum digit or "X".
ORCID_REGEX = re.compile(r"^https://orcid\.org/(\d{4}-\d{4}-\d{4}-\d{3}[\dX])$")


def orcid_checksum(base_digits):
    """The check character (ISO 7064 MOD 11-2) for the first 15 digits of an ORCID iD."""
    total = 0
    for digit in base_digits:
        total = (total + int(digit)) * 2
    result = (12 - total % 11) % 11
    return "X" if result == 10 else str(result)


def validate_orcid(value):
    """
    Ref: https://support.orcid.org/hc/en-us/articles/360006897674-Structure-of-the-ORCID-Identifier
    """
    match = ORCID_REGEX.match(value)
    if not match:
        raise ValidationError(
            'ORCID does not match format "https://orcid.org/xxxx-xxxx-xxxx-xxxx"; the last character may be X'
        )
    digits = match.group(1).replace("-", "")
    if orcid_checksum(digits[:-1]) != digits[-1]:
        raise ValidationError(f"{value} is not a valid ORCID iD: the checksum (last character) does not match")


# A leading 0, six Crockford base32 characters (no i, l, o, u), a 2-digit checksum.
# Ref: https://ror.readme.io/docs/identifier
ROR_ID_REGEX = re.compile(r"^https://ror\.org/0[0-9a-hjkmnp-tv-z]{6}[0-9]{2}$")
ROR_ID_LOOSE_REGEX = re.compile(
    r"^(?:(?:https?://)?(?:www\.)?ror\.org/)?(0[0-9a-hjkmnp-tv-z]{6}[0-9]{2})/?$", re.IGNORECASE
)


def normalize_ror_id(value):
    """Return the canonical ROR URL for a ROR ID in any common notation, else the value unchanged.

    "04a8rd767", "ror.org/04a8rd767" and "http://ror.org/04A8RD767" all
    become "https://ror.org/04a8rd767".
    """
    match = ROR_ID_LOOSE_REGEX.match(value.strip())
    if not match:
        return value
    return f"https://ror.org/{match.group(1).lower()}"


def validate_ror_id(value):
    if not ROR_ID_REGEX.match(value):
        raise ValidationError(
            'ROR ID does not match format "https://ror.org/0xxxxxx00", e.g. "https://ror.org/04a8rd767"'
        )


class OrganizationBaseModel(TimeStampedBaseModel, UUIDBaseModel):
    class Meta:
        abstract = True


class Organization(OrganizationBaseModel):
    name = models.CharField(
        max_length=255,
        blank=False,
    )
    slug = models.SlugField(
        max_length=255,
        allow_unicode=False,
        null=True,
        unique=True,
    )
    abbr = models.CharField(
        max_length=255,
        blank=True,
        verbose_name="Abbreviation",
        help_text="Abbreviation for this Organization",
    )
    url = models.URLField(
        blank=True,
        verbose_name="URL",
    )
    ror_id = models.CharField(
        max_length=255,
        blank=True,
        verbose_name="ROR ID",
        help_text="Full ROR URL, e.g. https://ror.org/04a8rd767. Sent to DataCite as publisher and affiliation identifier.",
        validators=[validate_ror_id],
    )

    def __str__(self):
        return f"{self.name}{f' ({self.abbr})' if self.abbr else ''}"

    class Meta:
        ordering = [Lower("name")]


class OrganizationalUnit(OrganizationBaseModel):
    name = models.CharField(
        max_length=255,
        blank=False,
    )
    slug = models.SlugField(
        max_length=255,
        allow_unicode=False,
        null=True,
        unique=True,
    )
    abbr = models.CharField(
        max_length=255,
        blank=True,
        verbose_name="Abbreviation",
        help_text="Abbreviation for this Organizational Unit.",
    )
    url = models.URLField(
        blank=True,
        verbose_name="URL",
    )

    def __str__(self):
        return f"{self.name}{f' ({self.abbr})' if self.abbr else ''}"

    class Meta:
        ordering = [Lower("name")]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="unique_ou_name",
            ),
            models.UniqueConstraint(
                Lower("slug"),
                name="unique_ou_slug",
            ),
        ]


class Person(OrganizationBaseModel):
    first_name = models.CharField(
        max_length=255,
        blank=False,
    )
    last_name = models.CharField(
        max_length=255,
        blank=False,
    )
    name_slug = models.SlugField(
        max_length=255,
        allow_unicode=False,
        unique=True,
        null=True,
    )
    email = models.EmailField(
        blank=True,
        null=True,
        unique=True,
    )
    organization = models.ForeignKey(
        "organization.Organization",
        blank=False,
        null=True,
        on_delete=models.PROTECT,
    )
    cone_id = models.CharField(
        max_length=13,
        blank=True,
        null=True,
        verbose_name="PuRe person CoNE ID",
        help_text="PuRe Person CoNE ID, eg: `persons123456`",
        validators=[validate_coneid],
    )
    orcid_id = models.URLField(
        blank=True,
        null=True,
        verbose_name="ORCID ID",
        help_text="Format: full https URI: https://orcid.org/xxxx-xxxx-xxxx-xxxx, complete with the protocol (https://), and with hyphens in the identifier (xxxx-xxxx-xxxx-xxxx). The last character may be X.",
        validators=[validate_orcid],
    )
    gnd_id = models.CharField(
        max_length=10,
        blank=True,
        null=True,
        verbose_name="GND ID",
        help_text="Gemeinsame Normdatei, eg: `13015461X`",
        # TODO: Validator https://de.wikipedia.org/wiki/Gemeinsame_Normdatei#Entit%C3%A4tsidentifikator
    )

    @property
    def get_full_name(self):
        return f"{self.last_name}, {self.first_name}"

    def __str__(self):
        return f"{self.last_name}, {self.first_name}"

    class Meta:
        ordering = ["name_slug", "last_name", "first_name"]
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                name="unique_email",
            ),
            models.UniqueConstraint(
                fields=("first_name", "last_name"),
                name="unique_name",
            ),
            models.UniqueConstraint(
                Lower("cone_id"),
                name="unique_coneid",
            ),
            models.UniqueConstraint(
                Lower("orcid_id"),
                name="unique_orcid",
            ),
        ]


class Branding(SingletonBaseModel):
    organization_name = models.CharField(
        max_length=255,
        blank=False,
        default="ACME Institute",
    )
    organization_abbr = models.CharField(
        max_length=255,
        blank=False,
        default="ACME",
        verbose_name="Organization abbreviation",
    )
    organization_logo = models.FileField(
        null=True,
        blank=True,
        upload_to="branding/",
        validators=[FileExtensionValidator(["svg"])],
        verbose_name="Logo file",
        help_text="Logo file (SVG)",
    )
    organization_figurative_mark = models.FileField(
        null=True,
        blank=True,
        upload_to="branding/",
        validators=[FileExtensionValidator(["svg"])],
        verbose_name='Figurative Mark/"Bildmarke"',
    )
    organization_affiliation = models.CharField(
        max_length=255,
        blank=True,
        verbose_name="Affiliation",
        help_text="E.g. the name of a higher-level institution. Displayed in the footer of the website.",
    )

    def __str__(self):
        return "Branding configuration"

    class Meta:
        verbose_name = "Branding"
        verbose_name_plural = "Branding"
