"""Django mappings for the existing MongoDB collections.

The collections are created and loaded outside Django (see
``Analytics/Data/Database.py``), so every model here is unmanaged: Django
never creates, alters or drops them. Field names and ``db_column`` values
mirror the cleaned StatsBomb CSV headers in
``Analytics/Data/Clean_Statsbomb_Data`` and the documents in Atlas
(``xg_database``). ``api/test_models.py`` fails if a model drifts from those
headers.

Fields documented as optional in the CSV are ``null=True``: the cleaned CSV
leaves them empty, and an empty value must stay ``None`` rather than become 0.
"""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django_mongodb_backend.fields import ArrayField

XG_STATUS_CALCULATED = "calculated"
XG_STATUS_UNSUPPORTED = "unsupported"
XG_STATUS_PENDING = "pending"
XG_STATUS_CHOICES = [
    (XG_STATUS_CALCULATED, "Calculated"),
    (XG_STATUS_UNSUPPORTED, "Unsupported"),
    (XG_STATUS_PENDING, "Pending"),
]

PERCENT = [MinValueValidator(0), MaxValueValidator(100)]
PROBABILITY = [MinValueValidator(0), MaxValueValidator(1)]


def optional(field_type, **kwargs):
    return field_type(null=True, blank=True, **kwargs)


class Match(models.Model):
    # MongoDB's own ``_id`` is the primary key; MatchID is the football ID.
    match_id = models.BigIntegerField(db_column="MatchID", unique=True)
    match_date = models.CharField(max_length=10, db_column="MatchDate")
    home_score = models.PositiveIntegerField(db_column="HomeScore")
    away_score = models.PositiveIntegerField(db_column="AwayScore")
    home_team_name = models.CharField(max_length=150, db_column="HomeTeamName")
    home_team_country = optional(
        models.CharField, max_length=100, db_column="HomeTeamCountry"
    )
    away_team_name = models.CharField(max_length=150, db_column="AwayTeamName")
    away_team_country = optional(
        models.CharField, max_length=100, db_column="AwayTeamCountry"
    )
    stadium_name = optional(
        models.CharField, max_length=200, db_column="StadiumName"
    )
    referee_name = optional(
        models.CharField, max_length=200, db_column="RefereeName"
    )

    class Meta:
        db_table = "matchCollection"
        managed = False

    def __str__(self):
        return f"{self.home_team_name} vs {self.away_team_name}"


class Shot(models.Model):
    # The StatsBomb event UUID is stored as ``id``; MongoDB's ``_id`` is the pk.
    shot_id = models.CharField(max_length=36, db_column="id")
    # Logical reference to Match.match_id (no database-enforced foreign key).
    match_id = models.BigIntegerField()
    period = models.PositiveSmallIntegerField()
    timestamp = models.CharField(max_length=32)
    minute = models.PositiveSmallIntegerField()
    second = models.PositiveSmallIntegerField()
    typename = models.CharField(max_length=50)
    possession_team_name = models.CharField(
        max_length=150, db_column="possessionteamname"
    )
    team = models.CharField(max_length=150)
    player = models.CharField(max_length=200)
    position_name = models.CharField(max_length=100, db_column="positionName")
    outcome = models.CharField(max_length=50)
    body_part = models.CharField(max_length=50)
    assist_type = models.CharField(max_length=50)

    # Pitch coordinates run 0-100 and every shot attacks toward x = 100.
    x = models.FloatField(validators=PERCENT)
    y = models.FloatField(validators=PERCENT)
    location = ArrayField(models.FloatField())
    shot_end_location = optional(
        ArrayField, base_field=models.FloatField(), db_column="ShotEndLocation"
    )

    # Project xG. ``statsbomb_xg`` is the original reference value and must
    # never replace ``xg``. A shot the model cannot score keeps ``xg`` null
    # with ``xg_status="unsupported"``; ``0`` is a real calculated value.
    xg = optional(models.FloatField, validators=PROBABILITY)
    xg_status = models.CharField(
        max_length=11, choices=XG_STATUS_CHOICES, default=XG_STATUS_PENDING
    )
    statsbomb_xg = optional(models.FloatField, validators=PROBABILITY)

    shot_type_name = optional(
        models.CharField, max_length=100, db_column="ShotTypeName"
    )
    shot_technique_name = optional(
        models.CharField, max_length=100, db_column="ShotTechniqueName"
    )
    shot_deflected = optional(models.BooleanField, db_column="ShotDeflected")
    shot_first_time = optional(models.BooleanField, db_column="ShotFirstTime")
    shot_one_on_one = optional(models.BooleanField, db_column="ShotOneOnOne")
    shot_redirect = optional(models.BooleanField, db_column="ShotRedirect")
    shot_open_goal = optional(models.BooleanField, db_column="ShotOpenGoal")
    block_save_block = optional(models.BooleanField, db_column="BlockSaveBlock")

    # Optional source columns. The current shot CSV leaves them empty.
    pass_recipient_name = optional(
        models.CharField, max_length=200, db_column="PassRecipientName"
    )
    pass_length = optional(models.FloatField, db_column="PassLength")
    pass_angle = optional(models.FloatField, db_column="PassAngle")
    pass_end_location = optional(
        ArrayField, base_field=models.FloatField(), db_column="PassEndLocation"
    )
    pass_type_name = optional(
        models.CharField, max_length=100, db_column="PassTypeName"
    )
    pass_body_part_name = optional(
        models.CharField, max_length=100, db_column="PassBodyPartName"
    )
    pass_outcome_name = optional(
        models.CharField, max_length=100, db_column="PassOutcomeName"
    )
    ball_receipt_outcome_name = optional(
        models.CharField, max_length=100, db_column="BallReceiptOutcomeName"
    )
    dribble_outcome_name = optional(
        models.CharField, max_length=100, db_column="DribbleOutcomeName"
    )
    pass_cross = optional(models.BooleanField, db_column="PassCross")
    pass_shot_assist = optional(models.BooleanField, db_column="PassShotAssist")
    pass_aerial_won = optional(models.BooleanField, db_column="PassAerialWon")
    pass_goal_assist = optional(models.BooleanField, db_column="PassGoalAssist")
    goalkeeper_position_name = optional(
        models.CharField, max_length=100, db_column="GoalkeeperPositionName"
    )
    goalkeeper_technique_name = optional(
        models.CharField, max_length=100, db_column="GoalkeeperTechniqueName"
    )
    goalkeeper_type_name = optional(
        models.CharField, max_length=100, db_column="GoalkeeperTypeName"
    )
    goalkeeper_body_part_name = optional(
        models.CharField, max_length=100, db_column="GoalkeeperBodyPartName"
    )
    goalkeeper_end_location = optional(
        ArrayField,
        base_field=models.FloatField(),
        db_column="GoalkeeperEndLocation",
    )

    class Meta:
        db_table = "shotCollection"
        managed = False

    def __str__(self):
        return f"{self.player} - {self.minute}' ({self.outcome})"
