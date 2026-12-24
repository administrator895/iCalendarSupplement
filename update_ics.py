from collections.abc import Iterable
from datetime import date, datetime, timedelta
import hashlib
from pathlib import Path
import re

import requests
from icalendar import Calendar, Event, Timezone, TimezoneStandard, prop
from lunarcalendar import Converter, Lunar


BASE_DIR = Path(__file__).resolve().parent

APPLE_CN_ICS_PATH = BASE_DIR / "source_ics/apple_cn.ics"
APPLE_US_ICS_PATH = BASE_DIR / "source_ics/apple_us.ics"
CUSTOM_ICS_PATH = BASE_DIR / "custom_ics/apple_supplement.ics"
CUSTOM_ICS_PATH_WITH_ORIGINAL = BASE_DIR / "custom_ics/apple_supplement_with_original.ics"

APPLE_CALENDAR_CN_URL = "https://calendars.icloud.com/holidays/cn_zh.ics"
APPLE_CALENDAR_US_URL = "https://calendars.icloud.com/holidays/us_en-us.ics"

LUNAR_HOLIDAYS = (
    ("龙抬头", 2, 2),
    ("迎财神", 1, 5),
    ("腊八节", 12, 8),
    ("北方小年", 12, 23),
    ("南方小年", 12, 24),
    ("中元节", 7, 15),
)

US_HOLIDAY_TRANSLATIONS = {
    "Valentine’s Day": "情人节",
    "Father’s Day": "父亲节",
    "Mother’s Day": "母亲节",
    "Christmas Eve": "平安夜",
    "Christmas Day": "圣诞节",
    "Halloween": "万圣节",
}

ICAL_PARAMETER_PATTERN = re.compile(
    r"(DTSTAMP;VALUE|SUMMARY;LANGUAGE|DTSTART;VALUE|DTEND;VALUE|RRULE:FREQ):"
)


def download_calendar(url: str, path: Path) -> None:
    response = requests.get(url, timeout=30)
    response.raise_for_status()

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)

    print(f"网页已成功下载并保存为 {path}")


def date_property(value: date):
    result = prop.vDDDTypes(value)
    result.params["VALUE"] = "DATE"
    return result


def summary_property(value: str):
    result = prop.vText(value)
    result.params["LANGUAGE"] = "zh_CN"
    return result


def add_common_event_properties(event: Event, generated_on: date) -> None:
    event.add("DTSTAMP", date_property(generated_on))
    event.add("CLASS", "PUBLIC")
    event.add("TRANSP", "TRANSPARENT")
    event.add("CATEGORIES", "节慶")


def add_uid(event: Event) -> None:
    event.add("UID", f"{hashlib.md5(str(event).encode()).hexdigest()}@jayden")


def create_holiday_event(name: str, start_date: date, generated_on: date) -> Event:
    event = Event()
    event.add("SUMMARY", summary_property(name))
    event.add("DTSTART", date_property(start_date))
    add_common_event_properties(event, generated_on)
    add_uid(event)
    return event


def add_event_to_calendars(event: Event, calendars: Iterable[Calendar]) -> None:
    for calendar in calendars:
        calendar.add_component(event)


def add_shanghai_timezone(calendar: Calendar) -> None:
    calendar.add("X-WR-TIMEZONE", "Asia/Shanghai")

    timezone = Timezone()
    timezone.add("TZID", "Asia/Shanghai")
    timezone.add("X-LIC-LOCATION", "Asia/Shanghai")

    standard = TimezoneStandard()
    standard.add("DTSTART", datetime(1970, 1, 1))
    standard.add("TZOFFSETFROM", timedelta(hours=8))
    standard.add("TZOFFSETTO", timedelta(hours=8))
    standard.add("TZNAME", "CST")
    timezone.add_component(standard)

    calendar.subcomponents.insert(0, timezone)


def create_custom_calendar() -> Calendar:
    calendar = Calendar()
    calendar.add("VERSION", "2.0")
    calendar.add("PRODID", "icalendar-ruby")
    calendar.add("CALSCALE", "GREGORIAN")
    calendar.add("X-WR-CALNAME", "中国大陆节假日补充")
    add_shanghai_timezone(calendar)
    calendar.add("X-APPLE-LANGUAGE", "zh")
    calendar.add("X-APPLE-REGION", "CN")
    return calendar


def add_teachers_day(calendars: Iterable[Calendar], generated_on: date) -> None:
    event = create_holiday_event(
        "教师节",
        date(generated_on.year - 5, 9, 10),
        generated_on,
    )
    event.add("RRULE", prop.vRecur({"FREQ": "YEARLY", "COUNT": 10}))
    add_event_to_calendars(event, calendars)


def add_lunar_holidays(calendars: Iterable[Calendar], generated_on: date) -> None:
    for year in range(generated_on.year - 5, generated_on.year + 5):
        for name, month, day in LUNAR_HOLIDAYS:
            lunar = Lunar(year, month, day, isleap=False)
            solar = Converter.Lunar2Solar(lunar)
            event = create_holiday_event(name, solar.to_date(), generated_on)
            add_event_to_calendars(event, calendars)


def add_us_holidays(
    calendars: Iterable[Calendar],
    generated_on: date,
) -> None:
    apple_us_calendar = Calendar.from_ical(APPLE_US_ICS_PATH.read_bytes())

    for event in apple_us_calendar.walk("VEVENT"):
        translated_summary = US_HOLIDAY_TRANSLATIONS.get(str(event.get("SUMMARY")))
        if translated_summary is None:
            continue

        event["SUMMARY"] = summary_property(translated_summary)
        event["DTSTAMP"] = date_property(generated_on)
        event["CATEGORIES"] = "节慶"

        event.pop("UID", None)
        event.pop("X-APPLE-UNIVERSAL-ID", None)

        add_uid(event)
        add_event_to_calendars(event, calendars)


def normalize_ical(ical_string: str) -> str:
    return ICAL_PARAMETER_PATTERN.sub(r"\1=", ical_string)


def write_calendar(calendar: Calendar, path: Path) -> None:
    ical_string = normalize_ical(calendar.to_ical().decode("utf-8"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(ical_string.encode("utf-8"))

    print(f"创建新的的 .ics 文件已保存为 {path}")


def main() -> None:
    generated_on = date.today()
    download_calendar(APPLE_CALENDAR_CN_URL, APPLE_CN_ICS_PATH)
    download_calendar(APPLE_CALENDAR_US_URL, APPLE_US_ICS_PATH)

    custom_calendar = create_custom_calendar()
    custom_calendar_with_original = Calendar.from_ical(APPLE_CN_ICS_PATH.read_bytes())
    add_shanghai_timezone(custom_calendar_with_original)

    calendars = (custom_calendar, custom_calendar_with_original)
    add_teachers_day(calendars, generated_on)
    add_lunar_holidays(calendars, generated_on)
    add_us_holidays(calendars, generated_on)

    write_calendar(custom_calendar, CUSTOM_ICS_PATH)
    write_calendar(custom_calendar_with_original, CUSTOM_ICS_PATH_WITH_ORIGINAL)


if __name__ == "__main__":
    main()
