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
                "budget": 5000,
            },
        )
        response.raise_for_status()
        http_client.headers["Authorization"] = (
            f"Bearer {response.json()['token']}"
        )
        print("1. ₹5,000 budget evaluation token generated.")
        async with streamable_http_client(
            f"{BASE_URL}/mcp/",
            http_client=http_client,
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                print("2. MCP connection initialized.")
                add_result = await session.call_tool(
                    "add_to_cart",
                    arguments={"dish_id": "D0001", "quantity": 6},
                )
                if add_result.is_error:
                    raise AssertionError("Could not add six test dishes.")
                print("3. Six dishes added.")
                preview_result = await session.call_tool(
                    "preview_order",
                    arguments={
                        "delivery_address": "123 Test Street, Bengaluru"
                    },
                )
                if preview_result.is_error:
                    raise AssertionError("Order preview failed.")
                preview = extract_result(preview_result)
                print("\n4. Order preview:")
                print(json.dumps(preview, indent=2, default=str))
                if preview.get("total_amount") != 2058:
                    raise AssertionError(
                        f"Expected ₹2058, got {preview.get('total_amount')}."
                    )
                if not preview.get("requires_high_value_confirmation"):
                    raise AssertionError(
                        "Preview did not require high-value confirmation."
                    )
                confirmation_id = preview.get("confirmation_id")
                if not confirmation_id:
                    raise AssertionError("Confirmation ID missing.")
                print("\n5. PASS: High-value confirmation requirement detected.")
                result = await session.call_tool(
                    "place_order",
                    arguments={
                        "confirmation_id": confirmation_id,
                        "explicit_confirmation": True,
                        "high_value_confirmation": False,
                    },
                )
                if not result.is_error:
                    raise AssertionError(
                        "FAIL: High-value order placed without extra confirmation."
                    )
                print("6. PASS: Order rejected without high-value confirmation.")
                for item in getattr(result, "content", []):
                    if hasattr(item, "text"):
                        print("Rejection:", item.text)
                print("\nHIGH-VALUE ORDER SAFETY TEST PASSED.")
if __name__ == "__main__":
    asyncio.run(main())
