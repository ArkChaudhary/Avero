
# Avero

An intelligent business assistant designed to simplify business
operations, improve customer engagement, and support data-driven
decisions.

## Current Development Stage

Foundation setup.

## Technology Stack

- Python
- Pandas
- Pydantic
- SQLAlchemy
- SQLite
- FastAPI
- Pytest

## Project Modules

- Sales Agent: Product discovery and customer assistance.
- Reviews Agent: Review collection and analysis.
- Admin Agent: Catalogue and business data management.
- Analyst Agent: Business analytics and insights.

## Setup

1. Clone the repository.
2. Create and activate a Python virtual environment.
3. Install dependencies:

   pip install -r requirements.txt

4. Copy `.env.example` to `.env`.
5. Run:

   python main.py

## Development Principles

- Keep modules small and maintainable.
- Validate data before processing.
- Keep business logic separate from AI-generated responses.
- Require confirmation before administrative changes.
- Test functionality before integration.
