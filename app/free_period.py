"""Who uses the app free, and until when (Anand, Jan 2 2027).

* Teachers who join before 1 March 2027 are free until the end of 31 March 2027.
* Teachers who join from 1 March 2027 are free for one month from the day they
  join: joining on 15 March means free until the end of 15 April.

Everybody gets one free period, counted from the day they join. Choosing or
changing a plan never starts another one. Dates are Indian dates; stored times
are UTC without a timezone, like every other time in the database.
"""
import calendar
import datetime

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
TRIALS_START = datetime.date(2027, 3, 1)
LAUNCH_FREE_LAST_DAY = datetime.date(2027, 3, 31)


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC).replace(tzinfo=None)


def _ist_date(when: datetime.datetime) -> datetime.date:
    if when.tzinfo is None:
        when = when.replace(tzinfo=datetime.UTC)
    return when.astimezone(IST).date()


def _end_of_day(day: datetime.date) -> datetime.datetime:
    last_second = datetime.datetime.combine(day, datetime.time(23, 59, 59), IST)
    return last_second.astimezone(datetime.UTC).replace(tzinfo=None)


LAUNCH_FREE_UNTIL = _end_of_day(LAUNCH_FREE_LAST_DAY)


def free_until(joined: datetime.datetime | None = None) -> datetime.datetime:
    """The last free second (UTC) for a teacher who joined at ``joined`` (UTC)."""
    day = _ist_date(joined or _now())
    if day < TRIALS_START:
        return LAUNCH_FREE_UNTIL
    year, month = (day.year + 1, 1) if day.month == 12 else (day.year, day.month + 1)
    return _end_of_day(datetime.date(year, month, min(day.day, calendar.monthrange(year, month)[1])))


def free_offer() -> dict:
    """What the public pages promise somebody who joins today."""
    if _ist_date(_now()) < TRIALS_START:
        return {
            'badge': 'Free until 31 March 2027',
            'short': 'free until 31 March 2027',
            'question': 'How long is it free?',
            'answer': (
                'Every plan is free until 31 March 2027 if you join before 1 March 2027. If you join on or after '
                '1 March, you get one month free from the day you join. No card is needed, and you can send up to '
                '100 WhatsApp messages a month while it is free. After that you pay to go on, or stay on the free '
                'Starter plan.'
            ),
        }
    return {
        'badge': 'First month free',
        'short': 'free for one month from the day you join',
        'question': 'How does the free month work?',
        'answer': (
            'Every plan is free for one month from the day you join, with up to 100 WhatsApp messages. No card is '
            'needed. After that you pay to go on, or stay on the free Starter plan.'
        ),
    }
