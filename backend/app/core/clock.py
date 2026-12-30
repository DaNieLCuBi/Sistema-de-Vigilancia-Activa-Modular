from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    LIMA = ZoneInfo('America/Lima')
except ZoneInfoNotFoundError:
    LIMA = timezone(timedelta(hours=-5), 'America/Lima')


def local(value=None):
    stamp = datetime.fromisoformat(value) if value else datetime.now(LIMA)
    return (stamp.astimezone(LIMA) if stamp.tzinfo else stamp.replace(tzinfo=LIMA)).isoformat(timespec='seconds')
