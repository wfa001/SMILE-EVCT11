"""Conservative detection for the observed G1T and G2T time-period schemas.

G2T keeps its existing behavior. G1T currently exposes exactly two periods,
each with an enable flag and start/end times. It does not report a global
charge strategy or per-period mode/current, so those controls remain hidden.
Never infer fields or create missing settings in the remote configuration.
"""
from __future__ import annotations

import re
from typing import Any

_TIME_PATTERN = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")
_STRATEGIES = frozenset({0, 1, 2})


def g1t_schedule_schema_matches(settings: Any) -> bool:
    """Whether settings match the captured G1T two-period time schema."""
    if not isinstance(settings, dict):
        return False
    periods = settings.get("timePeriods")
    if not isinstance(periods, list) or len(periods) != 2:
        return False

    for period in periods:
        if not isinstance(period, dict):
            return False
        if type(period.get("isEnable")) is not bool:
            return False
        for key in ("startTime", "endTime"):
            value = period.get(key)
            if not isinstance(value, str) or not _TIME_PATTERN.fullmatch(value):
                return False
    return True


def schedule_supported(generation: str | None, settings: Any) -> bool:
    """Whether period controls can be shown from the reported schema."""
    if generation == "g2T":
        return True
    return generation == "g1T" and g1t_schedule_schema_matches(settings)


def strategy_supported(generation: str | None, settings: Any) -> bool:
    """Whether the global schedule strategy exists and has a known value."""
    if generation == "g2T":
        return True
    if generation != "g1T" or not g1t_schedule_schema_matches(settings):
        return False
    strategy = settings.get("chargeStrategy")
    return type(strategy) is int and strategy in _STRATEGIES


def schedule_analysis(generation, settings):
    """Explain received windows using the app's rules; never edit or pad them."""
    result = {'summary': 'Zeitfenster nicht auswertbar', 'received_count': None,
              'expected_count': {'g1T': 2, 'g2T': 3}.get(generation),
              'active_count': None, 'overlaps': [], 'invalid_slots': [],
              'partial_schema': None, 'app_would_reject': None}
    periods = settings.get('timePeriods') if isinstance(settings, dict) else None
    if result['expected_count'] is None or not isinstance(periods, list):
        return result
    result['received_count'] = len(periods)
    result['partial_schema'] = len(periods) != result['expected_count']
    if len(periods) > result['expected_count']:
        return result
    spans = {}
    for index, period in enumerate(periods):
        if not isinstance(period, dict) or type(period.get('isEnable')) is not bool:
            result['invalid_slots'].append(index + 1)
            continue
        if not period['isEnable']:
            continue
        start, end = period.get('startTime'), period.get('endTime')
        if (not isinstance(start, str) or not _TIME_PATTERN.fullmatch(start)
                or not isinstance(end, str) or not (_TIME_PATTERN.fullmatch(end) or end == '24:00')):
            result['invalid_slots'].append(index + 1)
            continue
        begin = int(start[:2]) * 60 + int(start[3:])
        finish = int(end[:2]) * 60 + int(end[3:])
        finish = finish or 1440  # App treats midnight end as end-of-day.
        spans[index + 1] = ([(begin, finish)] if begin < finish
                            else [(begin, 1440), (0, finish)])
    if result['invalid_slots']:
        return result
    result['active_count'] = len(spans)
    for left in spans:
        for right in spans:
            if left < right and any(a < d and c < b for a, b in spans[left] for c, d in spans[right]):
                result['overlaps'].append([left, right])
    timed = (type(settings.get('chargeStrategy')) is int and settings['chargeStrategy'] == 1
             or generation == 'g1T' and 'chargeStrategy' not in settings)
    if timed and result['overlaps']:
        result['app_would_reject'] = True
    elif result['partial_schema']:
        result['app_would_reject'] = None
    else:
        result['app_would_reject'] = bool(timed and generation == 'g2T' and not spans)
    if result['overlaps']:
        result['summary'] = 'Zeitfenster überschneiden sich'
    elif result['partial_schema']:
        result['summary'] = 'Zeitfensterdaten unvollständig'
    elif timed and generation == 'g2T' and not spans:
        result['summary'] = 'Zeitsteuerung ohne freigegebenes Fenster'
    else:
        result['summary'] = 'Keine erkannten Zeitkonflikte'
    return result
