"""Authored animation seconds and elapsed real seconds. Keep input and FPS unscaled."""
PLAYBACK_RATE = 0.60

# Authored span and extra wall seconds. Ease both ends so the figure
# keeps travelling as we give the drawings more time on screen.
_ACCENTS = (
    (.050, .323, .09),  # catch the hat
    (.480, .860, .31),  # plant and pivot
    (.820, 1.205, .11), # return strides
    (1.270, 1.820, .17), # stumble and regain balance
)


def scene_time(elapsed):
    return elapsed * PLAYBACK_RATE


def real_time(beat):
    return beat / PLAYBACK_RATE


def delivery_seconds(beat):
    """Wall time of a delivery drawing or sound cue."""
    seconds = real_time(beat)
    for start, end, extra in _ACCENTS:
        u = min(1., max(0., (beat-start)/(end-start)))
        seconds += extra*u*u*(3-2*u)
    return seconds


def delivery_time(elapsed):
    """Invert the strictly increasing cue clock independently of paint FPS."""
    if elapsed <= 0:
        return 0.
    lo, hi = 0., scene_time(elapsed)
    for _ in range(36):
        mid = (lo+hi)*.5
        if delivery_seconds(mid) < elapsed:
            lo = mid
        else:
            hi = mid
    return hi
