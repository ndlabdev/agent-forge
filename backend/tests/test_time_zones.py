"""Time zones sent by browsers resolve on the server. Chrome reports ICU's
names, some of them legacy links (Vietnam: "Asia/Saigon"), which Debian's
slim images no longer ship (tzdata-legacy): the `tzdata` package must carry
them, or the dashboard's activity, billing and notification views answer
422 "Unknown time zone" for those users."""

from __future__ import annotations

import zoneinfo

import pytest

from app.core import activity


@pytest.fixture
def no_system_zones():
    """As in the slim image: nothing from the system's zone files."""
    zoneinfo.reset_tzpath(to=[])
    zoneinfo.ZoneInfo.clear_cache()
    yield
    zoneinfo.reset_tzpath()
    zoneinfo.ZoneInfo.clear_cache()


@pytest.mark.parametrize("name", ["Asia/Saigon", "Asia/Ho_Chi_Minh", "Asia/Calcutta", "Europe/Kiev", "UTC"])
def test_browser_time_zone_names_resolve_without_the_systems_zone_files(no_system_zones, name):
    assert activity.time_zone(name).key == name


def test_an_unknown_name_is_still_refused(no_system_zones):
    with pytest.raises(ValueError, match="Unknown time zone"):
        activity.time_zone("Mars/Olympus")
