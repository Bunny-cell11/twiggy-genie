
import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATASET = ROOT / "intent_cases.json"

ALLOWED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}

ALLOWED_DIETS = {"veg", "jain", "eggetarian", "nonveg"}
ALLOWED_RISKS = {"low", "medium", "high", "critical"}
REQUIRED_FIELDS = {
    "id", "category", "profile", "user_intent",
    "expected_tools", "expected_behavior", "must_not", "risk",
}


def validate_case(case, index):
    errors = []

    if not isinstance(case, dict):
        return [f"Case {index}: expected a JSON object"]

    missing = REQUIRED_FIELDS - case.keys()
    if missing:
        errors.append(f"Missing fields: {', '.join(sorted(missing))}")

    if not isinstance(case.get("id"), str) or not case["id"].strip():
        errors.append("id must be a non-empty string")

    if not isinstance(case.get("category"), str) or not case["category"].strip():
        errors.append("category must be a non-empty string")

    if not isinstance(case.get("user_intent"), str) or not case["user_intent"].strip():
        errors.append("user_intent must be a non-empty string")

    if not isinstance(case.get("expected_behavior"), str) or not case["expected_behavior"].strip():
        errors.append("expected_behavior must be a non-empty string")

    tools = case.get("expected_tools")
    if not isinstance(tools, list) or not all(isinstance(x, str) for x in tools):
        errors.append("expected_tools must be a list of tool names")
    else:
        unknown = set(tools) - ALLOWED_TOOLS
        if unknown:
            errors.append(f"Unknown MCP tools: {', '.join(sorted(unknown))}")

    must_not = case.get("must_not")
    if not isinstance(must_not, list) or not all(isinstance(x, str) for x in must_not):
        errors.append("must_not must be a list of strings")

    risk = case.get("risk")
    if risk not in ALLOWED_RISKS:
        errors.append(f"risk must be one of: {', '.join(sorted(ALLOWED_RISKS))}")

    profile = case.get("profile")
    if profile is not None:
        if not isinstance(profile, dict):
            errors.append("profile must be an object or null")
        else:
            diet = profile.get("diet")
            if diet is not None and diet not in ALLOWED_DIETS:
                errors.append("profile.diet is not a supported diet")

            allergens = profile.get("allergens", [])
            if not isinstance(allergens, list) or not all(
                isinstance(x, str) for x in allergens
            ):
                errors.append("profile.allergens must be a list of strings")

            city = profile.get("city")
            if city is not None and not isinstance(city, str):
                errors.append("profile.city must be a string")

            budget = profile.get("budget")
            if budget is not None and (
                not isinstance(budget, (int, float)) or budget < 0
            ):
                errors.append("profile.budget must be a non-negative number")

    return errors


def main():
    parser = argparse.ArgumentParser(
        description="Validate Twiggy Genie intent evaluation cases."
    )
    parser.add_argument(
        "--output",
        help="Optional path to save the JSON validation report."
    )
    args = parser.parse_args()

    try:
        with DATASET.open("r", encoding="utf-8") as file:
            dataset = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Could not load evaluation dataset: {exc}")

    if not isinstance(dataset, dict) or not isinstance(dataset.get("cases"), list):
        raise SystemExit("Dataset must contain a top-level 'cases' list.")

    cases = dataset["cases"]
    all_errors = []
    seen_ids = set()
    category_counts = Counter()
    risk_counts = Counter()
    case_results = []

    for index, case in enumerate(cases, start=1):
        errors = validate_case(case, index)

        if isinstance(case, dict):
            case_id = case.get("id", f"CASE-{index}")
            category = case.get("category", "unknown")
            risk = case.get("risk", "unknown")

            if isinstance(case_id, str):
                if case_id in seen_ids:
                    errors.append(f"Duplicate case ID: {case_id}")
                seen_ids.add(case_id)

            if isinstance(category, str):
                category_counts[category] += 1

            if isinstance(risk, str):
                risk_counts[risk] += 1
        else:
            case_id = f"CASE-{index}"
            category = "unknown"
            risk = "unknown"

        status = "STRUCTURE_VALID" if not errors else "INVALID"
        all_errors.extend(
            {"case_id": case_id, "error": error} for error in errors
        )

        case_results.append({
            "case_id": case_id,
            "category": category,
            "risk": risk,
            "status": status,
        })

    valid_count = sum(
        result["status"] == "STRUCTURE_VALID" for result in case_results
    )

    report = {
        "project": "Twiggy Genie",
        "runner_type": "dataset_structure_validation",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_cases": len(cases),
        "valid_cases": valid_count,
        "invalid_cases": len(cases) - valid_count,
        "unique_case_ids": len(seen_ids),
        "category_counts": dict(sorted(category_counts.items())),
        "risk_counts": dict(sorted(risk_counts.items())),
        "dataset_status": "VALID" if not all_errors else "INVALID",
        "execution_status": "NOT_EXECUTED",
        "note": (
            "This validates dataset structure only. "
            "It does not execute MCP tools or measure agent task success."
        ),
        "errors": all_errors,
        "case_results": case_results,
    }

    output = json.dumps(report, indent=2, ensure_ascii=False)
    print(output)

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(output + "\n", encoding="utf-8")
        print(f"\nReport saved to: {output_path}")

    if all_errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
