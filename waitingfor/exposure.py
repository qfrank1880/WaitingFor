"""C2 delivery timing. Pose changes, motion and notification dispatch have separate clocks."""
from bisect import bisect_right
from dataclasses import replace

from .edge_motion import DASH, STOP, Frame, sprint, waiting
from .shuttle import registration
from .tempo import delivery_seconds, scene_time

# (C2 frame, authored pose time, hat centre measured inward in character heights).
# The bell, hat catch, plant, near-fall and raised letter have longer exposures.
# Repeated pose times slide the same drawing during a fast stride.
_KEYS = (
    (0, 0.054, 0.2144), (3, 0.081, 0.3185), (5, 0.11, 0.4225),
    (8, 0.128, 0.4565), (14, 0.178, 0.4841), (18, 0.221, 0.5011),
    (23, 0.269, 0.5032), (27, 0.309, 0.5732), (30, 0.331, 0.6178),
    (32, 0.367, 0.6895), (34, 0.393, 0.8005), (36, 0.416, 0.9412),
    (38, 0.444, 1.0910), (40, 0.475, 1.2387), (42, 0.505, 1.3656),
    (44, 0.557, 1.4597), (47, 0.583, 1.5287), (51, 0.619, 1.5584),
    (54, 0.659, 1.5541), (57, 0.704, 1.5204), (60, 0.755, 1.4558),
    (64, 0.781, 1.3820), (68, 0.822, 1.2989), (70, 0.822, 1.2395),
    (71, 0.881, 1.1886), (73, 0.881, 1.1274), (74, 0.9455, 1.0739),
    (76, 0.9455, 1.0134), (77, 1.02, 0.9589), (79, 1.02, 0.8958),
    (80, 1.086, 0.8376), (82, 1.086, 0.7794), (83, 1.145, 0.7335),
    (86, 1.242, 0.6747), (89, 1.266, 0.6764), (93, 1.333, 0.6430),
    (96, 1.397, 0.6017), (99, 1.461, 0.5648), (104, 1.514, 0.5889),
    (107, 1.563, 0.6267), (110, 1.637, 0.6376), (113, 1.701, 0.5789),
    (116, 1.774, 0.5064), (120, 1.831, STOP), (123, 1.931, STOP),
    (126, 1.978, STOP), (129, 2.055, STOP), (132, 2.131, STOP),
    (141, 2.224, STOP), (144, 2.32, STOP), (147, 2.419, STOP),
)
DURATION = delivery_seconds(DASH)
_STARTS = tuple(k * DURATION / 150 for k, _, _ in _KEYS)
_MAX_DISTANCE = max(x for _, _, x in _KEYS)


def next_change(seconds):
    """Next absolute offset from the alert, skipping missed draws after UI stalls."""
    index = bisect_right(_STARTS, max(0., seconds))
    return _STARTS[index] if index < len(_STARTS) else DURATION


def delivery(seconds, seed, reach, start_clock):
    """Sample the approved five-second cut within the existing sound cue."""
    if seconds >= DURATION:
        clock = start_clock + scene_time(seconds)
        return Frame(waiting(clock), STOP), clock
    index = bisect_right(_STARTS, max(0., seconds)) - 1
    _, beat, centre = _KEYS[index]
    pose_index = index
    while pose_index and _KEYS[pose_index-1][1] == beat:
        pose_index -= 1
    clock = start_clock + scene_time(_STARTS[pose_index])
    frame = sprint(beat, seed, reach, clock)
    # Short screens compress only the part of the path beyond the standing mark.
    if centre > STOP and reach < _MAX_DISTANCE:
        centre = STOP + (centre-STOP) * (reach-STOP) / (_MAX_DISTANCE-STOP)
    offset = registration(frame.runner)[3] / 850 if frame.runner else 0.
    return replace(frame, distance=centre+offset), clock
