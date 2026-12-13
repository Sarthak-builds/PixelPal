from datetime import UTC, datetime, timedelta

from pixelpal.memory.trips import HomeCentre, TripConfig, TripEpisode, group_trips

HOME = HomeCentre(lat=10.0, lon=20.0)
FAR = (11.0, 20.0)  # about 111 km north of HOME
NEAR = (10.1, 20.0)  # about 11 km north of HOME
T0 = datetime(2025, 3, 1, 9, 0, tzinfo=UTC)


def ep(
    episode_id: int,
    start: datetime,
    point: tuple[float, float] | None = FAR,
    hours: float = 2,
    locality: str | None = None,
) -> TripEpisode:
    return TripEpisode(
        episode_id=episode_id,
        start=start,
        end=start + timedelta(hours=hours),
        lat=None if point is None else point[0],
        lon=None if point is None else point[1],
        locality=locality,
    )


def test_trip_formed_when_far_from_home_and_close_in_time() -> None:
    episodes = [ep(1, T0), ep(2, T0 + timedelta(hours=6))]

    trips = group_trips(episodes, HOME, TripConfig())

    assert len(trips) == 1
    assert trips[0].episode_ids == (1, 2)
    assert trips[0].start == episodes[0].start
    assert trips[0].end == episodes[1].end


def test_no_trip_when_home_is_not_confirmed() -> None:
    episodes = [ep(1, T0), ep(2, T0 + timedelta(hours=6))]

    assert group_trips(episodes, None, TripConfig()) == []


def test_near_home_episodes_never_form_trip_when_home_is_confirmed() -> None:
    episodes = [ep(1, T0, NEAR), ep(2, T0 + timedelta(hours=6), NEAR)]

    assert group_trips(episodes, HOME, TripConfig()) == []


def test_trip_needs_two_episodes_or_one_day_when_far_from_home() -> None:
    short = [ep(1, T0, hours=3)]
    long = [ep(2, T0, hours=30)]

    assert group_trips(short, HOME, TripConfig()) == []
    assert [t.episode_ids for t in group_trips(long, HOME, TripConfig())] == [(2,)]


def test_trip_title_from_template_when_trip_is_built() -> None:
    episodes = [
        ep(1, T0, locality="Alpha"),
        ep(2, T0 + timedelta(hours=6), locality="Beta"),
        ep(3, T0 + timedelta(hours=12), locality="Beta"),
    ]
    unnamed = [ep(4, T0), ep(5, T0 + timedelta(hours=6))]

    assert group_trips(episodes, HOME, TripConfig())[0].title == "Trip to Beta, March 2025"
    assert group_trips(unnamed, HOME, TripConfig())[0].title == "Trip, March 2025"


def test_gap_over_two_days_splits_trips_when_episodes_are_far_apart_in_time() -> None:
    episodes = [
        ep(1, T0),
        ep(2, T0 + timedelta(hours=6)),
        ep(3, T0 + timedelta(days=5)),
        ep(4, T0 + timedelta(days=5, hours=6)),
    ]

    trips = group_trips(episodes, HOME, TripConfig())

    assert [t.episode_ids for t in trips] == [(1, 2), (3, 4)]


def test_unlocated_episode_breaks_run_when_between_far_episodes() -> None:
    episodes = [ep(1, T0), ep(2, T0 + timedelta(hours=6), None), ep(3, T0 + timedelta(hours=12))]

    assert group_trips(episodes, HOME, TripConfig()) == []
