"""Optional in-memory interface for a future verified group event provider.

Do not populate these fields from display names, OCR, notification IDs or prose.
The ordinary Windows sender candidate path never constructs a GroupEvent.
"""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class GroupRule:
    source: tuple[str, str]  # account-scoped provider, conversation
    person: str
    topic: str
    reply_to: str | None = None

    @property
    def target(self):
        return self.source, self.person

    def __post_init__(self):
        if (not isinstance(self.source, tuple) or len(self.source) != 2 or
                not all(isinstance(v, str) and v.strip() for v in (*self.source, self.person, self.topic))):
            raise ValueError("Incomplete group binding")


@dataclass(frozen=True)
class Binding:
    name: str
    rule: GroupRule
    since: float


@dataclass(frozen=True)
class GroupEvent:
    source: tuple[str, str] | None
    person: str | None
    topic: str | None
    kind: str | None
    uid: str | None
    at: float | None
    incoming: bool | None = None
    reply_to: str | None = None

    @property
    def key(self):
        return self.source, self.uid


def evaluate(binding, event, accepted):
    rule = binding.rule

    def check(value, expected):
        if not value:
            return "unknown"
        return "pass" if value == expected else "fail"

    src = event.source
    valid_source = isinstance(src, tuple) and len(src) == 2 and all(src)
    checks = dict(source=check(src if valid_source else None, rule.source),
                  identity=check(event.person, rule.person),
                  topic=check(event.topic, rule.topic),
                  reschedule=check(event.kind, "rescheduled"),
                  reply_link=check(event.reply_to, rule.reply_to) if rule.reply_to else "na")
    required = [checks[k] for k in ("source", "identity", "topic", "reschedule")]
    valid_time = type(event.at) in (int, float) and isfinite(event.at)
    duplicate = hit = False
    if event.incoming is False or "fail" in required or (valid_time and event.at < binding.since):
        reason = "none"
    elif (event.incoming is not True or not valid_time or not isinstance(event.uid, str)
          or not event.uid.strip() or "unknown" in required):
        reason = "uncertain"
    else:
        duplicate = event.key in accepted
        hit = not duplicate
        reason = "confirmed_reply" if checks["reply_link"] == "pass" else "event_update"
    return dict(checks=checks, hit=hit, evidence_type=reason, is_duplicate=duplicate,
                display_scope="anonymous" if hit else "none")
