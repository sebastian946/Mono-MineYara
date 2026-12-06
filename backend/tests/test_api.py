"""The HTTP layer. Extend this file as the routes get connected to the database."""


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_docs_are_served(client):
    assert client.get("/openapi.json").status_code == 200


def test_register_rejects_an_invalid_email(client):
    body = {"full_name": "Ana", "email": "no-es-un-email", "password": "secreta123", "location": "x"}
    assert client.post("/api/register", json=body).status_code == 422


def test_register_rejects_a_short_password(client):
    body = {"full_name": "Ana", "email": "ana@example.com", "password": "123", "location": "x"}
    assert client.post("/api/register", json=body).status_code == 422
