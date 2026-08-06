"""Three-valued logic.

UNKNOWN is not a failure. It means the profile does not yet carry the
field the rule needs, which is what drives the clarification loop.
"""

from enum import Enum


class Ternary(Enum):
    TRUE = "true"
    FALSE = "false"
    UNKNOWN = "unknown"
