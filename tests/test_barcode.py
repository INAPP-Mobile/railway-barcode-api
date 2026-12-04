import pytest

from httpx import AsyncClient, ASGITransport

from app.main import app


@pytest.fixture
def client():
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.mark.asyncio
async def test_root(client):
    resp = await client.get("/")
    assert resp.status_code == 200
    data = resp.json()
    assert data["app"] == "Barcode Generation API"
    assert data["version"] == "1.0.0"


@pytest.mark.asyncio
async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"


@pytest.mark.asyncio
async def test_qr_code_svg(client):
    resp = await client.get("/barcode/qrcode/hello-world")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"
    body = resp.text
    assert "<svg" in body
    assert "xmlns" in body


@pytest.mark.asyncio
async def test_qr_code_png(client):
    resp = await client.get("/barcode/qrcode/hello-world?type=png")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert len(resp.content) > 100


@pytest.mark.asyncio
async def test_code128_svg(client):
    resp = await client.get("/barcode/code128/ABC-12345")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"
    assert "<svg" in resp.text


@pytest.mark.asyncio
async def test_code128_png(client):
    resp = await client.get("/barcode/code128/ABC-12345?type=png")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert len(resp.content) > 100


@pytest.mark.asyncio
async def test_ean13_svg(client):
    resp = await client.get("/barcode/ean13/5901234123457")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"
    assert "<svg" in resp.text


@pytest.mark.asyncio
async def test_code39_svg(client):
    resp = await client.get("/barcode/code39/HELLO-WORLD")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"
    assert "<svg" in resp.text


@pytest.mark.asyncio
async def test_invalid_format_returns_400(client):
    resp = await client.get("/barcode/invalid-format/some-data")
    assert resp.status_code == 400
    data = resp.json()
    assert "detail" in data
    assert "Unsupported" in data["detail"]


@pytest.mark.asyncio
async def test_empty_data_returns_400(client):
    resp = await client.get("/barcode/code128/%20")
    assert resp.status_code == 400
    assert "empty" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_invalid_output_type_returns_400(client):
    resp = await client.get("/barcode/code128/test?type=pdf")
    assert resp.status_code == 400
    assert "Unsupported output type" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_upca_svg(client):
    resp = await client.get("/barcode/upca/123456789012")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"
    assert "<svg" in resp.text


@pytest.mark.asyncio
async def test_isbn13_svg(client):
    resp = await client.get("/barcode/isbn13/9781234567897")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"
    assert "<svg" in resp.text


@pytest.mark.asyncio
async def test_long_data_in_qr(client):
    """QR codes can handle long data (up to ~3KB)."""
    long_data = "a" * 500
    resp = await client.get(f"/barcode/qrcode/{long_data}")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"


# --- POST routes -----------------------------------------------------------
# POST carries `data` in the JSON body instead of the URL, so long payloads
# can't trip HTTP 431 (request header fields too large) at proxies.


@pytest.mark.asyncio
async def test_post_qr_svg(client):
    resp = await client.post("/barcode", json={"format": "qrcode", "data": "hello-world"})
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"
    assert "<svg" in resp.text


@pytest.mark.asyncio
async def test_post_qr_png(client):
    resp = await client.post(
        "/barcode", json={"format": "qrcode", "data": "hello-world", "type": "png"}
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert len(resp.content) > 100


@pytest.mark.asyncio
async def test_post_code128_svg(client):
    resp = await client.post("/barcode", json={"format": "code128", "data": "ABC-12345"})
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"
    assert "<svg" in resp.text


@pytest.mark.asyncio
async def test_post_long_data_qr(client):
    """A ~2KB QR payload rides in the body (would be unwieldy in a URL path)."""
    long_data = "https://example.com/some/very/long/path?ref=" + "x" * 1900
    resp = await client.post("/barcode", json={"format": "qrcode", "data": long_data})
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"
    assert "<svg" in resp.text


@pytest.mark.asyncio
async def test_post_oversize_data_clean_400(client):
    """20KB in the body reaches the handler intact; QR capacity rejects it.

    A QR code physically holds at most ~2.3KB (version 40, error level M),
    so 20KB can never render — the point is the failure is a clean domain
    400 from the QR library, not a transport-level 431.
    """
    resp = await client.post("/barcode", json={"format": "qrcode", "data": "a" * 20000})
    assert resp.status_code == 400
    assert "Failed to generate QR code" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_post_missing_data_400(client):
    resp = await client.post("/barcode", json={"format": "qrcode"})
    assert resp.status_code == 400
    assert "Missing 'data'" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_post_missing_format_400(client):
    resp = await client.post("/barcode", json={"data": "hello"})
    assert resp.status_code == 400
    assert "Missing 'format'" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_post_empty_data_400(client):
    resp = await client.post("/barcode", json={"format": "qrcode", "data": "   "})
    assert resp.status_code == 400
    assert "empty" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_post_invalid_format_400(client):
    resp = await client.post("/barcode", json={"format": "nope", "data": "x"})
    assert resp.status_code == 400
    assert "Unsupported" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_post_invalid_type_400(client):
    resp = await client.post(
        "/barcode", json={"format": "qrcode", "data": "x", "type": "pdf"}
    )
    assert resp.status_code == 400
    assert "Unsupported output type" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_post_query_fallback(client):
    """No body at all: query parameters fill every field."""
    resp = await client.post("/barcode?format=code128&data=ABC-12345")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"


@pytest.mark.asyncio
async def test_post_body_beats_query(client):
    """Body values take precedence over query values."""
    resp = await client.post(
        "/barcode?type=png", json={"format": "qrcode", "data": "hello", "type": "svg"}
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"


@pytest.mark.asyncio
async def test_post_path_route_body_type(client):
    """POST on the path route: type from body."""
    resp = await client.post("/barcode/qrcode/hello-world", json={"type": "png"})
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert len(resp.content) > 100


@pytest.mark.asyncio
async def test_post_path_route_no_body(client):
    """POST on the path route with no body defaults to SVG."""
    resp = await client.post("/barcode/code128/ABC-12345")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"
