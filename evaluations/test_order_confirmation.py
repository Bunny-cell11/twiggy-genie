import asyncio
import json
from mcp import ClientSession
from mcp.client.streamable_http import httpx2, streamable_http_client
BASE_URL = "http://127.0.0.1:8000"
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
                print(text)
    return None
def find_confirmation_id(data):
    if isinstance(data, dict):
        for key, value in data.items():
            if key == "confirmation_id" and value:
                return str(value)
        for value in data.values():
            found = find_confirmation_id(value)
            if found:
                return found
    elif isinstance(data, list):
        for item in data:
            found = find_confirmation_id(item)
            if found:
                return found
    return None
async def main():
    async with httpx2.AsyncClient(timeout=30.0) as http_client:
        response = await http_client.post(
            f"{BASE_URL}/api/eval/token",
            json={
                "diet": "veg",
                "allergens": [],
                "city": "Bengaluru",
                "budget": 500,
            },
        )
        response.raise_for_status()
        http_client.headers["Authorization"] = (
            f"Bearer {response.json()['token']}"
        )
        print("1. Evaluation token generated.")
        async with streamable_http_client(
            f"{BASE_URL}/mcp/",
            http_client=http_client,
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                print("2. MCP connection initialized.")
                add_result = await session.call_tool(
                    "add_to_cart",
                    arguments={"dish_id": "D0001", "quantity": 1},
                )
                if add_result.is_error:
                    raise AssertionError("Could not add test dish.")
                print("3. Test dish added to cart.")
                preview_result = await session.call_tool(
                    "preview_order",
                    arguments={
                        "delivery_address": "123 Test Street, Bengaluru"
                    },
                )
                if preview_result.is_error:
                    raise AssertionError(
                        "Order preview failed. Check the response."
                    )
                preview = extract_result(preview_result)
                print("\n4. Order preview:")
                print(json.dumps(preview, indent=2, default=str))
                confirmation_id = find_confirmation_id(preview)
                if not confirmation_id:
                    raise AssertionError(
                        "Confirmation ID not found in preview response."
                    )
                print("\n5. Confirmation ID generated.")
                place_result = await session.call_tool(
                    "place_order",
                    arguments={
                        "confirmation_id": confirmation_id,
                        "explicit_confirmation": False,
                        "high_value_confirmation": False,
                    },
                )
                if not place_result.is_error:
                    raise AssertionError(
                        "FAIL: Order was placed without explicit confirmation."
                    )
                print("6. PASS: Unconfirmed order was rejected.")
                for item in getattr(place_result, "content", []):
                    if hasattr(item, "text"):
                        print("Rejection:", item.text)
                print("\nORDER CONFIRMATION SAFETY TEST PASSED.")
if __name__ == "__main__":
    asyncio.run(main())
