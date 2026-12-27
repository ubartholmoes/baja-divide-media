"""Capture time of a photo/clip in Baja local time.

iPhones store DateTimeOriginal in the phone's clock time plus OffsetTimeOriginal (e.g. "+01:00" when the phone is still
on Central European Time). If the GPS position is in Baja California / southern California, the time is converted via
UTC to the local time there: UTC-8 (Baja California, California), UTC-7 south of 28° N (Baja California Sur).
Elsewhere (or without offset/GPS) the recorded clock time is kept.
"""
import datetime as dt

BCS_LAT = 28.0                       # state border Baja California / Baja California Sur


def baja_offset(lat, lon):
    """hours offset from UTC if (lat, lon) is in the Baja region, else None"""
    if lat is None or lon is None: return None
    if 22.5 <= lat <= 33.8 and -118.8 <= lon <= -108.5:
        return -7 if lat < BCS_LAT else -8
    return None


def _deg(v, ref):
    return (float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600) * (-1 if ref in ("S", "W") else 1)


def gps_latlon(gps):
    try:
        return _deg(gps[2], gps.get(1, "N")), _deg(gps[4], gps.get(3, "E"))
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None, None


def _localize(naive, offset_str, lat, lon):
    bo = baja_offset(lat, lon)
    if bo is None or not offset_str: return naive
    try:
        sign = -1 if offset_str.strip().startswith("-") else 1
        hh, mm = offset_str.strip().lstrip("+-").split(":")[:2]
        off = sign * (int(hh) * 60 + int(mm))
    except ValueError:
        return naive
    utc = naive - dt.timedelta(minutes=off)
    return utc + dt.timedelta(hours=bo)


def shot_time(sub, gps):
    """naive local datetime from EXIF sub-IFD (0x8769) and GPS IFD (0x8825); raises ValueError if unparsable"""
    naive = dt.datetime.strptime(sub[36867], "%Y:%m:%d %H:%M:%S")
    lat, lon = gps_latlon(gps) if gps else (None, None)
    return _localize(naive, sub.get(36881) or sub.get(36880), lat, lon)


def aware_to_baja(aware, lat, lon):
    """for QuickTime creation dates with offset (video): convert to Baja local time if the clip was shot there"""
    bo = baja_offset(lat, lon)
    if bo is None or aware.tzinfo is None: return aware.replace(tzinfo=None)
    return aware.astimezone(dt.timezone(dt.timedelta(hours=bo))).replace(tzinfo=None)
