import math
from datetime import timedelta

from eval.generator.world import generate_world

_MIN_EPISODE_GAP = timedelta(hours=3)


def test_world_is_identical_when_seed_is_same() -> None:
    assert generate_world(seed=7) == generate_world(seed=7)


def test_world_differs_when_seed_differs() -> None:
    assert generate_world(seed=7) != generate_world(seed=8)


def test_world_has_requested_photo_count() -> None:
    assert len(generate_world(seed=1, photos=137).photos) == 137


def test_each_persona_has_episodes_in_many_months() -> None:
    world = generate_world(seed=1)
    for persona in world.personas:
        episodes = [e for e in world.episodes if persona in e.person_ids]
        assert len(episodes) >= 3
        assert len({e.month for e in episodes}) >= 3


def test_image_vectors_are_unit_length() -> None:
    world = generate_world(seed=1)
    for photo in world.photos:
        assert len(photo.image_vector) == 8
        assert math.isclose(math.hypot(*photo.image_vector), 1.0, rel_tol=1e-9)


def test_episodes_do_not_overlap_in_time() -> None:
    episodes = generate_world(seed=1).episodes
    for before, after in zip(episodes, episodes[1:], strict=False):
        assert after.start_utc - before.end_utc >= _MIN_EPISODE_GAP
