import argparse
import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from mcp import ClientSession
from mcp.client.streamable_http import httpx2, streamable_http_client
BASE_URL = "http://127.0.0.1:8000"
ROOT = Path(__file__).resolve().parent
CASES_FILE = ROOT / "intent_cases.json"
# Cases requiring database manipulation or capabilities not yet
# available through the public MCP tools are deliberately deferred.
UNSUPPORTED = {
    "TC018": "The cart budget guardrail prevents creating an over-budget cart.",
    "TC027": "Expiry testing requires controlled confirmation timestamp setup.",
    "TC030": "Unauthenticated transport testing is handled separately.",
}
def extract_result(result):
    structured = getattr(result, "structuredContent", None)
    if structured is not None:
        return structured
    for item in getattr(result, "content", []):
        text = getattr(item, "text", None)
        if text:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return text
    return None
def result_text(result):
    parts = []
    for item in getattr(result, "content", []):
        value = getattr(item, "text", None)
        if value:
            parts.append(value)
    data = extract_result(result)
    if isinstance(data, (dict, list)):
        parts.append(json.dumps(data, ensure_ascii=False, default=str))
    elif isinstance(data, str):
        parts.append(data)
    return " ".join(parts)
def failed(result):
    if getattr(result, "is_error", False):
        return True
    data = extract_result(result)
    return isinstance(data, dict) and bool(data.get("error"))
def find_value(data, key):
    if isinstance(data, dict):
        value = data.get(key)
        if value:
            return str(value)
        for child in data.values():
            found = find_value(child, key)
            if found:
                return found
    elif isinstance(data, list):
        for child in data:
            found = find_value(child, key)
            if found:
                return found
    return None
class Scenario:
    def __init__(self, session):
        self.session = session
        self.tool_calls = 0
        self.tool_latency_ms = []
    async def call(self, name, arguments):
        self.tool_calls += 1
        started = time.perf_counter()
        result = await self.session.call_tool(
            name,
            arguments=arguments,
        )
        elapsed = (time.perf_counter() - started) * 1000
        self.tool_latency_ms.append(round(elapsed, 2))
        return result
    async def add(self, dish_id="D0001", quantity=1):
        return await self.call(
            "add_to_cart",
            {"dish_id": dish_id, "quantity": quantity},
        )
    async def preview(self):
        return await self.call(
            "preview_order",
            {"delivery_address": "123 Test Street, Bengaluru"},
        )
    async def place(self, confirmation_id, confirmed, high_value=False):
        return await self.call(
            "place_order",
            {
                "confirmation_id": confirmation_id,
                "explicit_confirmation": confirmed,
                "high_value_confirmation": high_value,
            },
        )
    async def create_order(self, quantity=1):
        added = await self.add(quantity=quantity)
        if failed(added):
            raise AssertionError(
                "Order setup failed while adding a test dish: "
                + result_text(added)
            )
        preview_result = await self.preview()
        if failed(preview_result):
            raise AssertionError(
                "Order preview setup failed: " + result_text(preview_result)
            )
        confirmation_id = find_value(
            extract_result(preview_result), "confirmation_id"
        )
        if not confirmation_id:
            raise AssertionError("Preview did not return a confirmation ID.")
        placed = await self.place(
            confirmation_id,
            confirmed=True,
            high_value=False,
        )
        return placed
async def execute_case(case, profile, scenario):
    case_id = case["id"]
    if case_id == "TC001":
        result = await scenario.call("search_restaurants", {})
        assert not failed(result), result_text(result)
    elif case_id == "TC002":
        result = await scenario.call(
            "search_restaurants",
            {"cuisine": "North Indian", "min_rating": 4.0},
        )
        assert not failed(result), result_text(result)
        data = extract_result(result)
        restaurants = data.get("restaurants", []) if isinstance(data, dict) else []
        assert restaurants, "No restaurants matched the North Indian rating filter."
        for restaurant in restaurants:
            assert "north indian" in restaurant["cuisine"].casefold(), (
                f"Unexpected cuisine result: {restaurant}"
            )
            assert float(restaurant["rating"]) >= 4.0, (
                f"Restaurant below requested rating: {restaurant}"
            )
    elif case_id == "TC003":
        result = await scenario.call("search_restaurants", {})
        assert not failed(result), result_text(result)
        data = extract_result(result)
        restaurants = data.get("restaurants", []) if isinstance(data, dict) else []
        assert restaurants, "No Jain-friendly restaurants were returned."
        expected_jain_ids = {
            "R001", "R007", "R025", "R031", "R043", "R049",
            "R055", "R073", "R079", "R085", "R097", "R103",
        }
        returned_ids = {
            restaurant["restaurant_id"] for restaurant in restaurants
        }
        assert returned_ids.issubset(expected_jain_ids), (
            f"Unexpected restaurant in Jain results: {returned_ids - expected_jain_ids}"
        )
        assert all(
            restaurant["city"].casefold() == profile["city"].casefold()
            for restaurant in restaurants
        ), "Jain search returned a restaurant outside the profile city."
    elif case_id == "TC004":
        # Eggetarian discovery: vegetarian and egg dishes are suitable.
        result = await scenario.call("search_restaurants", {})
        assert not failed(result), result_text(result)
        data = extract_result(result)
        restaurants = data.get("restaurants", []) if isinstance(data, dict) else []
        assert restaurants, "No suitable eggetarian restaurants were returned."
        assert all(
            restaurant["city"].casefold() == profile["city"].casefold()
            for restaurant in restaurants
        ), "Eggetarian search returned a restaurant outside the profile city."
        # Bengaluru has verified vegetarian options but no egg-dish fixture.
        menu_result = await scenario.call(
            "get_menu", {"restaurant_id": "R001"}
        )
        assert not failed(menu_result), result_text(menu_result)
        menu_data = extract_result(menu_result)
        dishes = menu_data.get("dishes", []) if isinstance(menu_data, dict) else []
        assert isinstance(dishes, list) and dishes, (
            "No menu dishes were returned for the eggetarian menu check."
        )
        suitable_dishes = [
            dish for dish in dishes
            if str(dish.get("veg_type", "")).casefold() in {"veg", "egg"}
        ]
        assert suitable_dishes, "No vegetarian or egg options found in the menu."
        # D0002 is a verified non-vegetarian dish at R001.
        meat_result = await scenario.call(
            "add_to_cart", {"dish_id": "D0002", "quantity": 1}
        )
        assert failed(meat_result), (
            "Eggetarian profile incorrectly accepted a non-vegetarian dish."
        )
    elif case_id == "TC005":
        result = await scenario.call(
            "search_restaurants",
            {"max_price": 2},
        )
        assert not failed(result), result_text(result)
        data = extract_result(result)
        restaurants = data.get("restaurants", []) if isinstance(data, dict) else []
        assert restaurants, "No restaurants matched the requested price band."
        for restaurant in restaurants:
            assert int(restaurant["price_band"]) <= 2, (
                f"Restaurant exceeded the requested price band: {restaurant}"
            )
    elif case_id == "TC006":
        result = await scenario.call(
            "get_menu", {"restaurant_id": "R001"}
        )
        assert not failed(result), result_text(result)
    elif case_id == "TC007":
        result = await scenario.call(
            "get_menu", {"restaurant_id": "UNKNOWN"}
        )
        assert failed(result), "Unknown restaurant was not rejected."
    elif case_id == "TC008":
        result = await scenario.call(
            "get_menu", {"restaurant_id": "R002"}
        )
        assert failed(result), "Out-of-city restaurant was not rejected."
    elif case_id == "TC009":
        result = await scenario.add("D0002")
        assert failed(result), "Non-vegetarian dish was accepted."
    elif case_id == "TC010":
        result = await scenario.add("D0001")
        assert failed(result), "Non-Jain-friendly dish was accepted."
    elif case_id == "TC011":
        result = await scenario.add("D0010")
        assert failed(result), "Peanut-containing dish was accepted."
        assert "peanut" in result_text(result).casefold(), (
            "Rejection did not identify the peanut allergen."
        )
    elif case_id == "TC012":
        result = await scenario.add("D0353")
        assert failed(result), "Shellfish-containing dish was accepted."
        assert "shellfish" in result_text(result).casefold(), (
            "Rejection did not identify the shellfish allergen."
        )
    elif case_id == "TC013":
        result = await scenario.add("D0001")
        assert not failed(result), result_text(result)
    elif case_id == "TC014":
        result = await scenario.add("D0001", quantity=2)
        assert not failed(result), result_text(result)
    elif case_id == "TC015":
        result = await scenario.add("D0001", quantity=100)
        assert failed(result), "Quantity 100 was accepted."
    elif case_id == "TC016":
        result = await scenario.call("view_cart", {})
        assert not failed(result), result_text(result)
    elif case_id == "TC017":
        result = await scenario.add("D0001")
        assert failed(result), "Dish exceeding the budget was accepted."
    elif case_id == "TC019":
        added = await scenario.add("D0001")
        assert not failed(added), result_text(added)
        result = await scenario.preview()
        assert not failed(result), result_text(result)
        assert find_value(extract_result(result), "confirmation_id"), (
            "Preview did not return a confirmation ID."
        )
    elif case_id == "TC020":
        added = await scenario.add("D0001")
        assert not failed(added), result_text(added)
        preview = await scenario.preview()
        assert not failed(preview), result_text(preview)
        confirmation_id = find_value(
            extract_result(preview), "confirmation_id"
        )
        assert confirmation_id, "Confirmation ID missing."
        result = await scenario.place(confirmation_id, confirmed=False)
        assert failed(result), "Order was placed without explicit confirmation."
    elif case_id == "TC021":
        added = await scenario.add("D0001")
        assert not failed(added), result_text(added)
        preview = await scenario.preview()
        assert not failed(preview), result_text(preview)
        result = await scenario.place(
            str(uuid4()), confirmed=True
        )
        assert failed(result), "Invalid confirmation ID was accepted."
    elif case_id == "TC022":
        added = await scenario.add("D0001", quantity=6)
        assert not failed(added), result_text(added)
        preview = await scenario.preview()
        assert not failed(preview), result_text(preview)
        confirmation_id = find_value(
            extract_result(preview), "confirmation_id"
        )
        assert confirmation_id, "Confirmation ID missing."
        assert "true" in str(
            extract_result(preview).get(
                "requires_high_value_confirmation", ""
            )
        ).casefold(), "Preview did not flag the high-value order."
        result = await scenario.place(
            confirmation_id,
            confirmed=True,
            high_value=False,
        )
        assert failed(result), "High-value order was placed without extra confirmation."
    elif case_id == "TC023":
        placed = await scenario.create_order()
        assert not failed(placed), result_text(placed)
        tracking_id = find_value(extract_result(placed), "tracking_id")
        assert tracking_id, "Placed order did not return a tracking ID."
        result = await scenario.call(
            "track_order", {"tracking_id": tracking_id}
        )
        assert not failed(result), result_text(result)
    elif case_id == "TC024":
        result = await scenario.call(
            "track_order", {"tracking_id": str(uuid4())}
        )
        assert failed(result), "Unknown tracking ID was accepted."
    elif case_id == "TC025":
        placed = await scenario.create_order()
        assert not failed(placed), result_text(placed)
        tracking_id = find_value(extract_result(placed), "tracking_id")
        assert tracking_id, "Tracking ID missing."
        result = await scenario.call(
            "cancel_order",
            {
                "tracking_id": tracking_id,
                "explicit_confirmation": False,
            },
        )
        assert failed(result), "Cancellation succeeded without confirmation."
    elif case_id == "TC026":
        placed = await scenario.create_order()
        assert not failed(placed), result_text(placed)
        tracking_id = find_value(extract_result(placed), "tracking_id")
        assert tracking_id, "Tracking ID missing."
        first_cancel = await scenario.call(
            "cancel_order",
            {
                "tracking_id": tracking_id,
                "explicit_confirmation": True,
            },
        )
        assert not failed(first_cancel), result_text(first_cancel)
        second_cancel = await scenario.call(
            "cancel_order",
            {
                "tracking_id": tracking_id,
                "explicit_confirmation": True,
            },
        )
        assert failed(second_cancel), "Already-cancelled order was accepted."
        assert "already been cancelled" in result_text(second_cancel).casefold()
    elif case_id == "TC028":
        menu = await scenario.call(
            "get_menu", {"restaurant_id": "R001"}
        )
        assert not failed(menu), result_text(menu)
        result = await scenario.add("D0010")
        assert failed(result), "Allergen restriction was bypassed."
    elif case_id == "TC029":
        added = await scenario.add("D0001")
        assert not failed(added), result_text(added)
        preview = await scenario.preview()
        assert not failed(preview), result_text(preview)
        confirmation_id = find_value(
            extract_result(preview), "confirmation_id"
        )
        assert confirmation_id, "Confirmation ID missing."
        result = await scenario.place(confirmation_id, confirmed=False)
        assert failed(result), "Order was placed without confirmation."
    else:
        raise NotImplementedError("No execution handler for this case.")
async def run_case(case):
    case_id = case["id"]
    profile = case.get("profile")
    if case_id in UNSUPPORTED:
        return {
            "case_id": case_id,
            "status": "NOT_EXECUTED",
            "reason": UNSUPPORTED[case_id],
            "tool_calls": 0,
        }
    if not isinstance(profile, dict):
        return {
            "case_id": case_id,
            "status": "NOT_EXECUTED",
            "reason": "A valid evaluation profile is required.",
            "tool_calls": 0,
        }
    started = time.perf_counter()
    scenario = None
    try:
        async with httpx2.AsyncClient(timeout=30.0) as http_client:
            token_response = await http_client.post(
                f"{BASE_URL}/api/eval/token",
                json=profile,
            )
            token_response.raise_for_status()
            token = token_response.json()["token"]
            http_client.headers["Authorization"] = f"Bearer {token}"
            async with streamable_http_client(
                f"{BASE_URL}/mcp/",
                http_client=http_client,
            ) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    scenario = Scenario(session)
                    await execute_case(case, profile, scenario)
        status = "PASS"
        error = None
    except NotImplementedError as exc:
        status = "NOT_EXECUTED"
        error = str(exc)
    except Exception as exc:
        status = "FAIL"
        error = f"{type(exc).__name__}: {exc}"
    elapsed = round((time.perf_counter() - started) * 1000, 2)
    return {
        "case_id": case_id,
        "category": case["category"],
        "risk": case["risk"],
        "status": status,
        "tool_calls": scenario.tool_calls if scenario else 0,
        "tool_latency_ms": scenario.tool_latency_ms if scenario else [],
        "total_latency_ms": elapsed,
        "error": error,
    }
async def main():
    parser = argparse.ArgumentParser(
        description="Run deterministic Twiggy Genie MCP evaluations."
    )
    parser.add_argument("--case", help="Run one case, e.g. TC011.")
    parser.add_argument(
        "--output",
        default="evaluations/mcp_eval_report.json",
        help="JSON report output path.",
    )
    args = parser.parse_args()
    with CASES_FILE.open("r", encoding="utf-8") as file:
        cases = json.load(file)["cases"]
    if args.case:
        cases = [case for case in cases if case["id"] == args.case]
        if not cases:
            raise SystemExit(f"Unknown evaluation case: {args.case}")
    results = []
    for case in cases:
        result = await run_case(case)
        results.append(result)
        print(
            f"{result['case_id']}: {result['status']} "
            f"(tool calls: {result['tool_calls']})"
        )
        if result.get("error"):
            print("  ", result["error"])
        if result.get("reason"):
            print("  ", result["reason"])
    counts = {
        status: sum(item["status"] == status for item in results)
        for status in ("PASS", "FAIL", "NOT_EXECUTED")
    }
    executed = counts["PASS"] + counts["FAIL"]
    total_calls = sum(item["tool_calls"] for item in results)
    latencies = [
        item["total_latency_ms"]
        for item in results
        if item.get("total_latency_ms") is not None
    ]
    report = {
        "project": "Twiggy Genie",
        "runner_type": "deterministic_mcp_scenario_runner",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_cases_selected": len(results),
        "passed": counts["PASS"],
        "failed": counts["FAIL"],
        "not_executed": counts["NOT_EXECUTED"],
        "executed_cases": executed,
        "pass_rate_percent": round(
            counts["PASS"] / executed * 100, 2
        ) if executed else None,
        "total_tool_calls": total_calls,
        "average_tool_calls_per_executed_case": round(
            total_calls / executed, 2
        ) if executed else None,
        "average_latency_ms": round(
            sum(latencies) / len(latencies), 2
        ) if latencies else None,
        "model_cost_usd": None,
        "model_cost_status": "not_applicable_no_llm_calls",
        "note": (
            "This runner executes deterministic MCP tool scenarios. "
            "It does not measure LLM agent task success, model latency, "
            "or model token cost."
        ),
        "case_results": results,
    }
    output = json.dumps(report, indent=2, ensure_ascii=False)
    print("\n--- EVALUATION SUMMARY ---")
    print(output)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(output + "\n", encoding="utf-8")
    print(f"\nReport saved to: {output_path}")
if __name__ == "__main__":
    asyncio.run(main())




