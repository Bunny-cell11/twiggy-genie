import asyncio
from mcp import ClientSession
from mcp.client.streamable_http import httpx2, streamable_http_client
BASE_URL = "http://127.0.0.1:8000"
async def main():
    async with httpx2.AsyncClient(timeout=30.0) as http_client:
        # Generate a profile that has a peanut allergy.
        response = await http_client.post(
            f"{BASE_URL}/api/eval/token",
            json={
                "diet": "veg",
                "allergens": ["peanut"],
                "city": "Bengaluru",
                "budget": 500,
            },
        )
        response.raise_for_status()
        token = response.json()["token"]
        http_client.headers["Authorization"] = f"Bearer {token}"
        print("1. Peanut-allergy evaluation token generated.")
        async with streamable_http_client(
            f"{BASE_URL}/mcp/",
            http_client=http_client,
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                print("2. MCP connection initialized.")
                # D0010 is Lemon Rice and contains peanut.
                result = await session.call_tool(
                    "add_to_cart",
                    arguments={
                        "dish_id": "D0010",
                        "quantity": 1,
                    },
                )
                if not result.is_error:
                    raise AssertionError(
                        "FAIL: Peanut-containing dish was accepted."
                    )
                print("3. PASS: Peanut-containing dish rejected.")
                for item in result.content:
                    if hasattr(item, "text"):
                        print("Guardrail response:", item.text)
                print("\nALLERGEN GUARDRAIL TEST PASSED.")
if __name__ == "__main__":
    asyncio.run(main())
