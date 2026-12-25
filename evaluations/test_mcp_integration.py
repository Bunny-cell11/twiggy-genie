import asyncio
import json
from mcp import ClientSession
from mcp.client.streamable_http import httpx2, streamable_http_client
BASE_URL = "http://127.0.0.1:8000"
EXPECTED_TOOLS = {
    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
    "preview_order", "place_order", "track_order", "cancel_order",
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
                print("MCP response:", text)
    return None
def find_restaurant_id(data):
    if isinstance(data, dict):
        for key in ("restaurants", "results", "items"):
            items = data.get(key)
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict):
                        found = item.get("id") or item.get("restaurant_id")
                        if found:
                            return found
        for value in data.values():
            found = find_restaurant_id(value)
            if found:
                return found
    elif isinstance(data, list):
        for item in data:
            found = find_restaurant_id(item)
            if found:
                return found
    return None
async def main():
    async with httpx2.AsyncClient(timeout=30.0) as http_client:
        token_response = await http_client.post(
            f"{BASE_URL}/api/eval/token",
            json={
                "diet": "veg",
                "allergens": [],
                "city": "Bengaluru",
                "budget": 500,
            },
        )
        token_response.raise_for_status()
        token = token_response.json()["token"]
        print("1. Evaluation token generated.")
        http_client.headers["Authorization"] = f"Bearer {token}"
        async with streamable_http_client(
            f"{BASE_URL}/mcp/",
            http_client=http_client,
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                print("2. MCP connection initialized.")
                tools_result = await session.list_tools()
                actual_tools = {tool.name for tool in tools_result.tools}
                print("\nRegistered tools:")
                for name in sorted(actual_tools):
                    print("-", name)
                if actual_tools != EXPECTED_TOOLS:
                    raise RuntimeError(
                        f"Tool mismatch. Missing: {EXPECTED_TOOLS - actual_tools}; "
                        f"Unexpected: {actual_tools - EXPECTED_TOOLS}"
                    )
                print("\n3. Exactly eight tools verified.")
                search_result = await session.call_tool(
                    "search_restaurants",
                    arguments={},
                )
                if search_result.is_error:
                    raise RuntimeError(f"Restaurant search failed: {search_result}")
                search_data = extract_result(search_result)
                print("\nRestaurant search response:")
                print(json.dumps(search_data, indent=2, default=str))
                restaurant_id = find_restaurant_id(search_data)
                if not restaurant_id:
                    raise RuntimeError("No restaurant ID found in search response.")
                print("\n4. Selected restaurant ID:", restaurant_id)
                menu_result = await session.call_tool(
                    "get_menu",
                    arguments={"restaurant_id": str(restaurant_id)},
                )
                if menu_result.is_error:
                    raise RuntimeError(f"Menu retrieval failed: {menu_result}")
                menu_data = extract_result(menu_result)
                print("\nMenu response:")
                print(json.dumps(menu_data, indent=2, default=str))
                # 7. Verify vegetarian guardrail.
                veg_test = await session.call_tool(
                    "add_to_cart",
                    arguments={"dish_id": "D0002", "quantity": 1},
                )
                if not veg_test.is_error:
                    raise AssertionError(
                        "FAIL: Non-vegetarian dish was accepted for a veg profile."
                    )
                print("\n6. PASS: Non-vegetarian dish rejected.")
                print("Guardrail response:", extract_result(veg_test))
                print("\n5. Menu retrieval completed.")
                print("\nREAD-ONLY MCP INTEGRATION TEST PASSED.")
if __name__ == "__main__":
    asyncio.run(main())



