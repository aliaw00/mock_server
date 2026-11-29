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
git clone https://github.com/aliaw00/mock_server.git
cd mock-server
pip install -r requirements.txt

```

### 2. Run the Server

Launch the application locally using Uvicorn:

```bash
uvicorn main:app --reload
```
or run with python:
```bash
python3 main.py
### silent mode:
python3 main.py --silent
```

Navigate to `http://localhost:8000` in your web browser to access the management dashboard.

**More**
```bash
uvicorn main:app --host 0.0.0.0 --port 8080 --reload

# python
python3 main.py --host 0.0.0.0 --port 8080
```

### 3. Deploying & Testing Mock APIs

Upload a `.json` configuration file via the dashboard UI or using `curl`:

```bash
curl -X POST -F "config_file=@sample.json" http://localhost:8000/upload-config
```

Here is a valid config example (`sample.json`) showcasing REST, path variables, and GraphQL mocks:

```json
{
  "routes": [
    {
      "path": "/api/users",
      "method": "GET",
      "status_code": 200,
      "response": [
        {"id": 1, "name": "Alice"},
        {"id": 2, "name": "Bob"}
      ]
    },
    {
      "path": "/api/users/{id}",
      "method": "GET",
      "status_code": 200,
      "response": {
        "message": "Matched dynamic user endpoint!"
      }
    },
    {
      "path": "/graphql",
      "method": "POST",
      "graphql_query": "query GetProduct { product { id name price } }",
      "status_code": 200,
      "response": {
        "data": {
          "product": {
            "id": "prod_100",
            "name": "Mock Product"
          }
        }
      }
    }
  ]
}
```

Once uploaded, you can query your endpoints using the following sample commands:

#### Test standard REST GET:
```bash
curl -i -X GET http://localhost:8000/api/users
```

#### Test Dynamic URL Path Parameters:
```bash
curl -i -X GET http://localhost:8000/api/users/99
```

#### Test GraphQL query matching:
```bash
curl -i -X POST -H "Content-Type: application/json" \
  -d '{"query": "query GetProduct { product { id name price } }"}' \
  http://localhost:8000/graphql
```

### 4. Running the Tests

To run the built-in unit tests and verify the application's matching and persistence logic:

```bash
python3 test_main.py
```

---

## 💻 Development Instructions (Dev Guide)

### Core Architecture Design

* **Persistence Layer (`database.py`):** The system integrates a local SQLite database (`mock_server.db`) to persist configurations. The server automatically restores the last active mock definitions upon boot.
* **The Lookup Engine (`engine.py`):** Configs are indexed into static and compiled regex dictionaries depending on whether curly braces `{}` are present in paths. It performs optimized lookup routes, falling back to regex matching.
* **Catch-All Handler (`main.py`):** Instead of mutating FastAPI's internal router programmatically at runtime, the application uses an asynchronous catch-all wild card path pattern (`/{full_path:path}`). This strategy guarantees stability and isolates configuration data bugs from the web application lifecycle.


---

## 📝 License

Distributed under the MIT License. See `LICENSE` for more details.

## 🧩 Config Template Library

The dashboard includes a local library of **120 ready-to-use mock API configurations** covering common backend and frontend development scenarios such as e-commerce, blogs, social networks, authentication, payments, SaaS, booking, support, media, and delivery.

Templates live in the `configs/` directory and are indexed by `configs/index.json`. The dashboard exposes them in the **Templates** tab with search, category filtering, and one-click **Add & Deploy** actions.

The complete template library is also available as `configs.zip`, and from the dashboard through **Download configs.zip**. Everything remains local and offline-friendly.
