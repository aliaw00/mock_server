
# Minimalist API Mocking Server 🚀

A lightweight, zero-database, high-performance web application designed to help frontend developers and engineers instantly deploy mock REST API endpoints using a single JSON configuration file. 

Built with **Python 3** and **FastAPI**, this tool features a clean separation of concerns, dynamic catch-all routing, and strict Pydantic validation to bridge the gap between frontend interface building and backend readiness.

---

## ✨ Features

* **Instant Hot-Reload:** Upload a JSON config file via the minimal dashboard and see endpoints go live immediately without server restarts.
* **Full HTTP Verb Support:** Easily mock `GET`, `POST`, `PUT`, `DELETE`, `PATCH`, and `OPTIONS` requests.
* **Simulated Network Latency:** Configure custom delays (`delay: 0.5`) to test frontend loading spinners and async race conditions.
* **Custom HTTP Status Codes:** Mock edge-cases, validation states, or server errors (e.g., `201 Created`, `401 Unauthorized`, `500 Server Error`).
* **Clean & Scalable Architecture:** Structured using separated Data Models, Core Routing Engines, and HTTP layers.

---

## 🛠️ Project Structure

```text
mock_server/
├── main.py               # API & Catch-all routing layer
├── models.py             # Data schema & Pydantic validation
├── engine.py             # Business logic & in-memory configuration state
├── templates/
│   └── index.html        # Clean, responsive Tailwind CSS dashboard
├── sample.json           # Example mock configuration structure
└── requirements.txt      # Production dependencies

```

---

## 🚀 Getting Started (User Guide)

### 1. Installation

Clone the repository and install the dependencies:

```bash
git clone [https://github.com/yourusername/mock-server.git](https://github.com/yourusername/mock-server.git)
cd mock-server
pip install -r requirements.txt

```

### 2. Run the Server

Launch the application locally using Uvicorn:

```bash
uvicorn main:app --reload

```

Navigate to `http://localhost:8000` in your web browser to access the management dashboard.

### 3. Deploying Mock APIs

Upload a `.json` configuration file via the UI. Here is a valid structural example (`sample.json`):

```json
{
  "routes": [
    {
      "path": "/api/v1/users",
      "method": "GET",
      "status_code": 200,
      "delay": 0.5,
      "response": [
        {"id": 1, "name": "Alice"},
        {"id": 2, "name": "Bob"}
      ]
    },
    {
      "path": "/api/v1/users",
      "method": "POST",
      "status_code": 201,
      "response": { "success": true, "message": "User saved." }
    }
  ]
}

```

Once uploaded, your frontend can immediately hit `http://localhost:8000/api/v1/users`.

---

## 💻 Development Instructions (Dev Guide)

### Core Architecture Design

* **The Engine Pattern (`engine.py`):** The system utilizes an in-memory hash-mapped routing index `{(path, method): RouteDefinition}` providing lookups to match requested pathways instantly.
* **Catch-All Handler:** Instead of mutating FastAPI's internal router programmatically at runtime, `main.py` uses an asynchronous catch-all wild card path pattern (`/{full_path:path}`). This strategy guarantees stability and isolates configuration data bugs from the web application lifecycle.

### Extending the Project

To add future features (e.g., regex pattern matching for dynamic path variables like `/users/:id` or persisting uploaded configurations via SQLite):

1. **Update Schema:** Add new fields to the `RouteDefinition` class inside `models.py`.
2. **Extend Lookup Strategy:** Modify `MockEngine._build_route_map` and `get_route_match` inside `engine.py` to support query string evaluations or dynamic path parsing.
3. **No Routing Changes Needed:** The underlying FastAPI router (`main.py`) acts purely as a proxy handler and remains completely decoupled from configuration changes.

---

## 📝 License

Distributed under the MIT License. See `LICENSE` for more details.

