"""Policy agent: loads the verified rule set and attaches it to the intake result.
The rule set is small enough to pass whole, so no vector retrieval is needed."""
from models import IntakeResult, RuleContext
from tools.blocked_credits import load_rules


def run_policy(intake: IntakeResult) -> RuleContext:
    return RuleContext(intake=intake, rules=load_rules())
