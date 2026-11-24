"""Which contracting authorities count as the health sector.

Used to select health-sector records from multi-sector sources (e.g. KPP appeals).
The rule is a transparent keyword match on the institution name. Every matched
institution is listed in the data-quality report so false positives can be reviewed.
"""

import re

from hena_pipeline.clean import normalize_name

_HEALTH = re.compile(
    r"\b("
    r"spital\w*|shendet\w*|qsu\w*|qkst|isksh|fsdksh|kujdesit shendetesor|"
    r"sanitar\w*|farmac\w*|klinik\w*|maternitet\w*|onkolog\w*|psikiatr\w*|"
    r"ambulanc\w*|urgjenc\w*|qendra e shendetit|kardiolog\w*|pediatr\w*|"
    r"gjinekolog\w*|obstetrik\w*|obestrik\w*|traum\w*|"
    r"universiteti i mjek\w*|instituti i shendetit publik|"
    r"qendra kombetare e transfuzionit|transfuzion\w*|"
    r"operatori i sherbimeve te kujdesit shendetesor|oshksh"
    r")\b"
)


def is_health_buyer(name: str | None) -> bool:
    norm = normalize_name(name)
    return bool(norm and _HEALTH.search(norm))
