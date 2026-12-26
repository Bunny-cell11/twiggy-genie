Twiggy Genie 🌿
An AI-powered food ordering assistant built with FastAPI, Google Gemini, PostgreSQL and Model Context Protocol (MCP).

Twiggy Genie helps users discover restaurants, find dishes that match dietary preferences, manage a cart, preview an order, confirm placement, track an order and request cancellation.
- Live application: https://twiggy-genie-gamma-roan.vercel.app
- GitHub repository: https://github.com/Bunny-cell11/twiggy-genie
Features
- Dietary profiles: vegetarian, Jain, eggetarian and non-vegetarian.
- Allergen-aware restaurant and menu discovery.
- City and budget-aware food ordering.
- Cart management and order preview.
- Explicit confirmation before placing or cancelling an order.
- Additional high-value confirmation for orders above ₹2,000.
- Order tracking and cancellation.
- Gemini-powered conversational Genie.
- Bearer-token-authenticated Streamable HTTP MCP server.
Tech stack
Layer	Technologies
Frontend	HTML, CSS, JavaScript
API	Python, FastAPI, Pydantic
AI assistant	Google Gemini via Google Gen AI SDK
Database	PostgreSQL (Neon), SQLAlchemy
Tool integration	Model Context Protocol (MCP), Streamable HTTP
Authentication	Signed JWT evaluation tokens
Deployment	Vercel
Architecture
The browser communicates with the FastAPI application. REST endpoints handle evaluation profiles, restaurant and menu discovery, cart operations, orders and Genie chat. The agent layer uses Gemini and the authenticated MCP tools to interact with application services. SQLAlchemy persists restaurant, dish, cart, order-confirmation and order data in PostgreSQL.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the component diagram, data model and design trade-offs.
Run locally
Requirements
- Python 3.13
- pip
- PostgreSQL (or SQLite for basic local development)
- A Google Gemini API key for conversational AI features
1. Clone the repository and install dependencies
git clone https://github.com/Bunny-cell11/twiggy-genie.git
cd twiggy-genie
python -m venv .venv
Windows PowerShell:
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
2. Configure environment variables
Create backend/.env for local development. Use .env.example as the template and never commit real credentials.
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST/DATABASE?sslmode=require
SECRET_KEY=replace-with-a-long-random-secret
GEMINI_API_KEY=your-google-ai-studio-key
GEMINI_MODEL=gemini-3.5-flash-lite
If DATABASE_URL is omitted during local development, the application falls back to SQLite. The deployed application requires DATABASE_URL and SECRET_KEY.
3. Prepare the database
Create the application tables and load the restaurant and dish dataset into the configured database before testing restaurant and ordering features.

The dataset import utility is backend/scripts/import_dataset.py. It expects these files relative to the repository root:
dataset/extracted/twiggy_genie_v1/restaurants.json
dataset/extracted/twiggy_genie_v1/dishes.json
The dataset files must be available locally; do not assume they are included in a fresh clone unless they are present in the repository.
4. Start the application
From the repository root:
cd backend
python -m uvicorn app.main:app --reload
Open:
- Web application: http://127.0.0.1:8000
- Health check: http://127.0.0.1:8000/api/health
- API documentation: http://127.0.0.1:8000/docs
- MCP endpoint: http://127.0.0.1:8000/mcp/
Evaluation token API
Create a short-lived evaluation token using:

POST /api/eval/token

Request:
{
  "diet": "veg",
  "allergens": ["peanut"],
  "city": "Bengaluru",
  "budget": 500
}
Response:
{
  "token": "<signed-jwt>"
}
Supported diet values are veg, jain, eggetarian and nonveg. The token includes the session identifier and food constraints and expires after 60 minutes.

Example PowerShell request:
$body = @{
  diet = "veg"
  allergens = @("peanut")
  city = "Bengaluru"
  budget = 500
} | ConvertTo-Json

$tokenResponse = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/eval/token" `
  -ContentType "application/json" `
  -Body $body

$tokenResponse.token
MCP tools
The MCP server exposes these eight tools:
1. search_restaurants
2. get_menu
3. add_to_cart
4. view_cart
5. preview_order
6. place_order
7. track_order
8. cancel_order
MCP requests use bearer-token authentication. The evaluation token is verified, and its dietary, allergen, city and budget claims become the authenticated profile used by tool calls.
Safety and order confirmation
- Dietary preferences, allergens and budget are validated by the application services.
- Previewing an order does not place it.
- Placing an order requires a valid, unexpired confirmation ID and explicit user confirmation.
- Orders above ₹2,000 require an additional high-value confirmation.
- Cancellation requires explicit confirmation and is restricted to eligible orders belonging to the authenticated session.
Feature status and verification
Feature	Status
Web application	Deployed
Evaluation-token endpoint	Implemented
Restaurant and menu discovery	Implemented
Dietary and allergen guardrails	Implemented
Cart and order preview	Implemented
Explicit order placement	Manually exercised
Order tracking	Manually exercised
Order cancellation	Manually exercised; verified status changed to cancelled
Eight MCP tools	Implemented; verify against the deployed MCP endpoint during evaluation
Automated test suite	Not yet documented as complete
A live browser walkthrough confirmed that an order could be placed, tracked and cancelled. The cancellation flow returned the updated cancelled order status.
Test access
There is no fixed username/password demo account. The evaluation-token endpoint creates a temporary session from the supplied dietary profile. Follow the API example above to create a token.
AI usage log
AI assistance was used for debugging, code review, implementation guidance and documentation. The author reviewed and tested the resulting code and is responsible for understanding and explaining the application flow, API routes, database services, guardrails, order-confirmation lifecycle and MCP tool implementations. Any generated or AI-assisted code should be reviewed and validated before production use.
Repository structure
.
├── backend/
│   ├── app/
│   │   ├── agent/       # Gemini agent
│   │   ├── api/         # FastAPI routes
│   │   ├── core/        # Configuration, database and security
│   │   ├── mcp/         # MCP server and token verification
│   │   ├── models/      # SQLAlchemy models
│   │   ├── schemas/     # Pydantic schemas
│   │   └── services/    # Business logic and guardrails
│   └── scripts/         # Dataset import utility
├── evaluations/         # Evaluation cases and related assets
├── frontend/            # Web interface
├── index.py             # Vercel application entry point
├── pyproject.toml
└── requirements.txt
Author
Built independently for the AccioJob AI Open Round.
