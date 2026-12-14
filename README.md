
# Unified Order Tracking API

A FastAPI-based internal service designed to provide unified order tracking across multiple courier partners.

## Project Overview

This project aims to integrate multiple courier services into a single API, allowing an internal marketplace to manage orders, book shipments, and retrieve tracking information.

## Technology Stack

- Python 3.11
- FastAPI
- Uvicorn
- Pydantic
- Ruff
- Black
- Mypy

## Project Structure

```text
order-tracking-api-utakarsh/
├── .gitignore
├── README.md
├── pyproject.toml
└── src/
    └── tracking_api/
        ├── __init__.py
        └── main.py
```

## Setup Instructions

### 1. Clone the repository

```bash
git clone <repository-url>
cd order-tracking-api-utakarsh
```

### 2. Create virtual environment

```bash
python -m venv .venv
```

### 3. Activate virtual environment

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```bash
python -m pip install -e ".[dev]"
```

## Run the Application

```bash
uvicorn tracking_api.main:app --reload
```

The application runs at:

http://127.0.0.1:8000

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Check API health |

## API Documentation

FastAPI automatically generates interactive API documentation.

- Swagger UI: http://127.0.0.1:8000/docs
- OpenAPI Schema: http://127.0.0.1:8000/openapi.json

## Current Milestone

### M1 - Minimal FastAPI Service

- Created FastAPI application.
- Implemented health endpoint.
- Configured Uvicorn server.
- Verified automatic API documentation.
- Configured Black, Ruff and Mypy.

## Code Quality

```bash
black .
ruff check .
mypy src
```
