"""Verifier agent: runs every deterministic check, gates intake quality, and rejects LLM
claims that are not tied to a flag the engine produced."""
import config
from models import Flag, IntakeResult, RuleContext, VerifiedFindings
from tools.arithmetic import check_invoice_math, check_rate_slab, hsn_rate_consistency
from tools.blocked_credits import check_blocked_credits
from tools.flags import make_flag, ref_of, tax_total
from tools.gstin import validate_gstin
from tools.reconcile import reconcile
from tools.supply import check_place_of_supply


def intake_problems(intake: IntakeResult) -> list[str]:
    """Reasons the intake output cannot be trusted; non-empty triggers a loop-back."""
    problems = []
    if not intake.register:
        problems.append("no invoices parsed from the purchase register")
    if not intake.gstr2b:
        problems.append("no invoices parsed from GSTR-2B")
    if not intake.period:
        problems.append("return period could not be determined")
    return problems


def run_checks(ctx: RuleContext, rounds: int = 1) -> VerifiedFindings:
    intake, tol = ctx.intake, config.TOLERANCE
    flags: list[Flag] = []

    buyer_problems = validate_gstin(intake.buyer_gstin)
    if buyer_problems:
        flags.append(make_flag("BUYER", "BUYER_GSTIN_INVALID", "warn", 0.0, {"problems": buyer_problems}))

    slabs = config.statutory_slabs()
    for inv in intake.register:
        problems = validate_gstin(inv.supplier_gstin)
        if problems:
            flags.append(make_flag(ref_of(inv), "GSTIN_INVALID", "block", tax_total(inv),
                                   {"supplier_gstin": inv.supplier_gstin, "problems": problems}))
        flags += check_invoice_math(inv, tol)
        flags += check_rate_slab(inv, slabs)
        flags += check_place_of_supply(inv, intake.buyer_gstin, tol)
        flags += check_blocked_credits(inv, ctx.rules)
    flags += hsn_rate_consistency(intake.register)

    recon_flags, counts = reconcile(intake.register, intake.gstr2b, intake.period, tol)
    flags += recon_flags

    unique: dict[str, Flag] = {}
    for f in flags:
        unique.setdefault(f.flag_id, f)
    return VerifiedFindings(flags=list(unique.values()), rounds=rounds, **counts)


def vet_explanations(findings: VerifiedFindings, raw: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """Keep only explanations tied to an engine-produced flag. Everything else is rejected."""
    valid = {f.flag_id for f in findings.flags}
    kept = {k: v for k, v in raw.items() if k in valid and isinstance(v, str) and v.strip()}
    rejected = [f"explanation for unknown flag '{k}' dropped" for k in raw if k not in valid]
    return kept, rejected
