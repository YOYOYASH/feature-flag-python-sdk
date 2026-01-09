from typing import Any


def rules_pass(flag_rules:dict, user:dict) -> bool:
    """
    Returns True if all rules pass for the given user.
    Rules are AND-ed together.
    Missing or invalid user attributes cause failure.
    """

    for rule_key, rule_value in flag_rules.items():
        if rule_key not in user:
            return False

        if isinstance(rule_value, list):
            if user[rule_key] not in rule_value:
                return False

        elif isinstance(rule_value, int):
            if user[rule_key] < rule_value:
                return False

    return True


def assign_variant(bucket:int, rollout_percent:int, variant_weights:dict)-> Any:
    rollout_limit = rollout_percent * 100  # e.g. 50% → 5000

    if bucket >= rollout_limit:
        return ""  # not eligible

    if not variant_weights:
        return "on"  # boolean flag

    # Normalize bucket into rollout space
    normalized = bucket * 100 / rollout_limit
    # normalized is now in [0, 100)

    cumulative = 0
    for variant, weight in variant_weights.items():
        cumulative += weight
        if normalized < cumulative:
            return variant

    return ""  # defensive