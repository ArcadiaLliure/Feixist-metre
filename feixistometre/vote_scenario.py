"""Conditional vote scenarios from municipal margins, not group voting estimates."""
import math

GAPS = (-20, -10, 0, 10, 20)


def vote_scenario(valid_votes, selected_votes, population_pct):
    """Treat the resident share as a proxy for the share of valid ballots."""
    if not all(map(math.isfinite, (valid_votes, selected_votes, population_pct))):
        return None
    if not (valid_votes > 0 and 0 <= selected_votes <= valid_votes and 0 < population_pct <= 100):
        return None
    p, y = population_pct / 100, selected_votes / valid_votes
    lo = max(0., (y - (1 - p)) / p)
    hi = min(1., y / p)
    # y = p * group + (1 - p) * other; gap = group - other.
    estimates = [min(hi, max(lo, y + (1 - p) * gap / 100)) * 100 for gap in GAPS]
    return {"share": population_pct, "weight": p * valid_votes, "observed": 100 * y,
            "lower": 100 * lo, "upper": 100 * hi, "estimates": estimates}


def attach_vote_scenarios(payload, chapter, election, group_shares):
    """Attach compact scenarios to the existing polygons without duplicating geometry."""
    margins = election.set_index("ine")[["valid", "group_votes"]].to_dict("index")
    spec = payload["chapters"][chapter]
    spec["voteScenario"] = {"gaps": list(GAPS), "groups": list(group_shares.columns)}
    shares = group_shares.to_dict("index")
    for feature in payload["geo"]["features"]:
        props = feature["properties"]
        row = margins.get(props["ine"])
        if row is None:
            continue
        cases = {}
        for variant, share in shares.get(props["ine"], {}).items():
            result = vote_scenario(row["valid"], row["group_votes"], share)
            if result is not None:
                cases[variant] = result
        if cases:
            props["states"][chapter]["voteScenarios"] = cases
