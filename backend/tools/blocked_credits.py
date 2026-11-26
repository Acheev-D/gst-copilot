"""Evaluate the small verified CBIC rule set (Section 17(5) style blocked credits)."""
from pathlib import Path
from typing import Optional

import yaml

import config
from models import Flag, InvoiceRecord
from tools.flags import make_flag, ref_of, tax_total


def load_rules(path: Optional[Path] = None) -> list[dict]:
    with open(path or config.RULES_PATH, encoding="utf-8") as f:
        return (yaml.safe_load(f) or {}).get("rules", [])


def is_verified(rule: dict) -> bool:
    by = str(rule.get("verified_by") or "PENDING").strip().upper()
    return by not in ("", "PENDING", "NONE")


def check_blocked_credits(inv: InvoiceRecord, rules: list[dict]) -> list[Flag]:
    text = (inv.description or "").lower()
    if not text:
        return []
    flags: list[Flag] = []
    for rule in rules:
        hits = [k for k in rule.get("keywords", []) if k.lower() in text]
        if not hits:
            continue
        verified = is_verified(rule)
        flags.append(make_flag(ref_of(inv), rule["id"], "block" if verified else "warn", tax_total(inv), {
            "title": rule.get("title"), "citation": rule.get("citation"),
            "matched_keywords": hits, "description": inv.description,
            "rule_verified": verified, "verified_on": rule.get("verified_on"),
        }))
    return flags
