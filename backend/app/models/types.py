"""Shared SQLAlchemy column type helpers."""

from sqlalchemy import DateTime
from sqlalchemy.dialects.mysql import DATETIME as MYSQL_DATETIME

# Store microsecond-precision UTC timestamps in MySQL 8 while staying compatible with SQLite tests.
UTCDateTime = DateTime(timezone=True).with_variant(MYSQL_DATETIME(fsp=6), "mysql")
