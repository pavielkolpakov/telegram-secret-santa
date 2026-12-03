import random

from matching import assign


def check_valid(people, result, exclusions=frozenset()):
    assert set(result) == set(people)
    assert sorted(result.values()) == sorted(people)
    for giver, receiver in result.items():
        assert giver != receiver
        assert frozenset((giver, receiver)) not in exclusions


def test_basic_assignment_is_valid():
    people = list(range(10))
    for seed in range(50):
        check_valid(people, assign(people, rng=random.Random(seed)))


def test_exclusions_respected():
    people = [1, 2, 3, 4, 5, 6]
    excl = {frozenset((1, 2)), frozenset((3, 4)), frozenset((5, 6))}
    for seed in range(50):
        check_valid(people, assign(people, excl, random.Random(seed)), excl)


def test_impossible_returns_none():
    # 3 people where 1 is excluded from both others: 1 can't give to anyone.
    excl = {frozenset((1, 2)), frozenset((1, 3))}
    assert assign([1, 2, 3], excl) is None
    assert assign([1]) is None


def test_results_are_random():
    people = list(range(8))
    results = {tuple(sorted(assign(people, rng=random.Random(s)).items())) for s in range(20)}
    assert len(results) > 1
