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
        print("1. ₹500 budget evaluation token generated.")
        async with streamable_http_client(
            f"{BASE_URL}/mcp/",
            http_client=http_client,
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                print("2. MCP connection initialized.")
                first = await session.call_tool(
                    "add_to_cart",
                    arguments={"dish_id": "D0001", "quantity": 1},
                )
                if first.is_error:
                    raise AssertionError("First ₹343 item should be accepted.")
                print("3. PASS: First ₹343 item accepted.")
                second = await session.call_tool(
                    "add_to_cart",
                    arguments={"dish_id": "D0003", "quantity": 1},
                )
                if not second.is_error:
                    raise AssertionError("Over-budget item was accepted.")
                print("4. PASS: Second ₹343 item rejected.")
                cart_result = await session.call_tool("view_cart")
                if cart_result.is_error:
                    raise AssertionError("Could not retrieve cart.")
                cart = extract_result(cart_result)
                if not isinstance(cart, dict):
                    raise AssertionError("Cart response is not a valid object.")
                items = cart.get("items", [])
                if len(items) != 1:
                    raise AssertionError(
                        f"Expected 1 cart item, found {len(items)}."
                    )
                if items[0].get("dish_id") != "D0001":
                    raise AssertionError("Unexpected dish found in cart.")
                if cart.get("total_amount") != 343:
                    raise AssertionError(
                        f"Expected cart total 343, got {cart.get('total_amount')}."
                    )
                print("5. PASS: Cart still contains only D0001.")
                print("6. PASS: Cart total remains ₹343.")
                print("\nBUDGET GUARDRAIL TEST PASSED.")
if __name__ == "__main__":
    asyncio.run(main())
