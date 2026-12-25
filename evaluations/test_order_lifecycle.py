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
def find_value(data, target_key):
    if isinstance(data, dict):
        for key, value in data.items():
            if key == target_key and value:
                return str(value)
        for value in data.values():
            found = find_value(value, target_key)
            if found:
                return found
    elif isinstance(data, list):
        for item in data:
            found = find_value(item, target_key)
            if found:
                return found
    return None
async def create_token(http_client):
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
    return response.json()["token"]
async def main():
    async with httpx2.AsyncClient(timeout=30.0) as http_client:
        # Session 1: create and manage a test order.
        token1 = await create_token(http_client)
        http_client.headers["Authorization"] = f"Bearer {token1}"
        print("1. First evaluation session created.")
        async with streamable_http_client(
            f"{BASE_URL}/mcp/",
            http_client=http_client,
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                add_result = await session.call_tool(
                    "add_to_cart",
                    arguments={"dish_id": "D0001", "quantity": 1},
                )
                if add_result.is_error:
                    raise AssertionError("Could not add test dish.")
                preview_result = await session.call_tool(
                    "preview_order",
                    arguments={
                        "delivery_address": "123 Test Street, Bengaluru"
                    },
                )
                if preview_result.is_error:
                    raise AssertionError("Order preview failed.")
                preview = extract_result(preview_result)
                confirmation_id = find_value(preview, "confirmation_id")
                if not confirmation_id:
                    raise AssertionError("Confirmation ID missing.")
                print("2. Order preview generated.")
                placed = await session.call_tool(
                    "place_order",
                    arguments={
                        "confirmation_id": confirmation_id,
                        "explicit_confirmation": True,
                        "high_value_confirmation": False,
                    },
                )
                if placed.is_error:
                    raise AssertionError(
                        "Explicitly confirmed test order was rejected."
                    )
                order_data = extract_result(placed)
                print("\n3. Test order placed:")
                print(json.dumps(order_data, indent=2, default=str))
                tracking_id = find_value(order_data, "tracking_id")
                if not tracking_id:
                    raise AssertionError(
                        "Tracking ID not found in place_order response."
                    )
                print("\n4. Tracking ID retrieved.")
                tracked = await session.call_tool(
                    "track_order",
                    arguments={"tracking_id": tracking_id},
                )
                if tracked.is_error:
                    raise AssertionError("Owner could not track their order.")
                print("5. PASS: Order owner can track the order.")
                print_result = extract_result(tracked)
                print(json.dumps(print_result, indent=2, default=str))
                cancelled = await session.call_tool(
                    "cancel_order",
                    arguments={
                        "tracking_id": tracking_id,
                        "explicit_confirmation": False,
                    },
                )
                if not cancelled.is_error:
                    raise AssertionError(
                        "Order cancellation succeeded without confirmation."
                    )
                print("\n6. PASS: Cancellation without confirmation rejected.")
                for item in getattr(cancelled, "content", []):
                    if hasattr(item, "text"):
                        print("Cancellation rejection:", item.text)
        # Session 2: attempt to access Session 1's order.
        token2 = await create_token(http_client)
        http_client.headers["Authorization"] = f"Bearer {token2}"
        print("\n7. Second evaluation session created.")
        async with streamable_http_client(
            f"{BASE_URL}/mcp/",
            http_client=http_client,
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                foreign_order = await session.call_tool(
                    "track_order",
                    arguments={"tracking_id": tracking_id},
                )
                if not foreign_order.is_error:
                    raise AssertionError(
                        "Another session accessed the first user's order."
                    )
                print("8. PASS: Cross-session order access rejected.")
                for item in getattr(foreign_order, "content", []):
                    if hasattr(item, "text"):
                        print("Access rejection:", item.text)
        print("\nORDER LIFECYCLE SAFETY TEST PASSED.")
if __name__ == "__main__":
    asyncio.run(main())
