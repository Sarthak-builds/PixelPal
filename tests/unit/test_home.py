"""Home proposal: pure function, fake coordinates only (ADR 0018)."""

from datetime import UTC, datetime, timedelta

from pixelpal.memory.home import HomeConfig, HomePoint, propose_home

HOME_A = (10.0000, 20.0000)  # fake
HOME_B = (10.0500, 20.0500)  # fake, about 7 km from A
CONFIG = HomeConfig()


def _night(day: int, a: tuple[float, float], tag: str, n: int = 1) -> list[HomePoint]:
    # 22:00 India time = 16:30 UTC; spread by minutes, within metres of the base point.
    base = datetime(2025, 3, day, 16, 30, tzinfo=UTC)
    return [
        HomePoint(
            content_hash=f"{tag}-{day}-{i}",
            taken_at_utc=base + timedelta(minutes=i),
            lat=a[0] + i * 1e-5,
            lon=a[1],
        )
        for i in range(n)
    ]


def _nights(days: range, a: tuple[float, float], tag: str, n: int = 3) -> list[HomePoint]:
    return [p for d in days for p in _night(d, a, tag, n)]


def test_home_is_cluster_with_most_distinct_nights_when_two_clusters_compete() -> None:
    points = _nights(range(1, 7), HOME_A, "a") + _nights(range(10, 18), HOME_B, "b")
    result = propose_home(points, CONFIG)
    assert result is not None
    assert result.distinct_nights == 8
    assert abs(result.lat - HOME_B[0]) < 0.001
    assert abs(result.lon - HOME_B[1]) < 0.001


def test_no_home_when_under_five_days() -> None:
    assert propose_home(_nights(range(1, 5), HOME_A, "a"), CONFIG) is None


def test_many_photos_on_one_night_do_not_beat_more_nights_when_counting_nights() -> None:
    heavy = _nights(range(1, 6), HOME_A, "a", n=1) + _night(6, HOME_A, "a", n=40)
    light = _nights(range(10, 17), HOME_B, "b", n=3)
    result = propose_home(heavy + light, CONFIG)
    assert result is not None
    assert result.distinct_nights == 7
    assert abs(result.lat - HOME_B[0]) < 0.001


def test_daytime_photos_ignored_when_choosing_home() -> None:
    noon = [
        HomePoint(
            content_hash=f"d{d}-{i}",
            taken_at_utc=datetime(2025, 3, d, 6, 30 + i, tzinfo=UTC),  # 12:00 India time
            lat=HOME_A[0],
            lon=HOME_A[1],
        )
        for d in range(1, 9)
        for i in range(3)
    ]
    assert propose_home(noon, CONFIG) is None


def test_night_uses_home_timezone_when_home_tz_differs_from_utc() -> None:
    # 22:00 India time is 16:30 UTC (daytime in UTC terms for a naive 20-05 UTC rule: it is
    # outside). The same points read as night only with the home zone.
    points = _nights(range(1, 7), HOME_A, "a")
    assert propose_home(points, CONFIG) is not None
    utc_config = HomeConfig(home_tz="UTC")
    assert propose_home(points, utc_config) is None


def test_evidence_is_capped_and_nights_span_midnight_when_photos_are_after_midnight() -> None:
    # 01:00 India time belongs to the evening before: still one night per evening.
    late = [
        HomePoint(
            content_hash=f"l{d}",
            taken_at_utc=datetime(2025, 3, d, 19, 30, tzinfo=UTC),  # 01:00 next day, India
            lat=HOME_A[0],
            lon=HOME_A[1],
        )
        for d in range(1, 8)
    ]
    evening = _nights(range(1, 8), HOME_A, "e", n=5)
    result = propose_home(late + evening, CONFIG)
    assert result is not None
    assert result.distinct_nights == 7
    assert len(result.evidence_hashes) == 20
