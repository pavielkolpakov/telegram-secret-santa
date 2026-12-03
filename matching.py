import random


def assign(participants, exclusions=frozenset(), rng=None):
    """Map each giver to a receiver.

    No one draws themselves, every participant receives exactly once, and no
    pair in `exclusions` (a set of frozenset({a, b})) is matched in either
    direction. Returns None if no valid assignment exists.
    """
    rng = rng or random.Random()
    givers = list(participants)
    if len(givers) < 2:
        return None
    rng.shuffle(givers)
    result, taken = {}, set()

    def backtrack(i):
        if i == len(givers):
            return True
        giver = givers[i]
        candidates = [
            r for r in participants
            if r != giver and r not in taken and frozenset((giver, r)) not in exclusions
        ]
        rng.shuffle(candidates)
        for receiver in candidates:
            result[giver] = receiver
            taken.add(receiver)
            if backtrack(i + 1):
                return True
            del result[giver]
            taken.discard(receiver)
        return False

    return result if backtrack(0) else None
