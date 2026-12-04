"""
FastAPI app for barcode generation.

Exposes:
  GET  /health                    — Health check
  GET  /                          — API info
  GET  /barcode/{format}/{data}   — Generate barcode/QR code (data in URL)
  POST /barcode                   — Generate barcode/QR code (JSON body)
  POST /barcode/{format}/{data}   — Same as GET, with optional JSON body

POST exists for long payloads: `data` can be a multi-KB text (e.g. a QR
code encoding a long URL or text block). Carrying it in the URL path or
query string risks HTTP 431 (request header fields too large) once
proxies re-encode it; the JSON body has no such limit.
"""

from typing import Optional

from fastapi import Body, FastAPI, Query, HTTPException
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware

import barcode

from app.barcode_gen import (
    validate_format,
    generate_barcode_svg,
    generate_barcode_png,
    generate_qr_svg,
    generate_qr_png,
)
from app.schemas import BarcodeRequest

app = FastAPI(
    title="Barcode Generation API",
    version="1.0.0",
    description="Generate barcodes and QR codes in SVG or PNG format. "
    "Supports Code128, Code39, EAN-13, EAN-8, UPC-A, UPC-E, ISBN, ISSN, QR, and more.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {
        "app": "Barcode Generation API",
        "version": "1.0.0",
        "docs": "/docs",
        "endpoints": {
            "GET /barcode/{format}/{data}": "Generate barcode (format=qrcode, code128, ean13, etc.)",
            "POST /barcode": "Generate barcode from JSON body {format, data, type} — use for long data",
            "POST /barcode/{format}/{data}": "Generate barcode; optional JSON body {type}",
        },
    }


@app.get("/health")
def health():
    return {"status": "healthy", "version": "1.0.0"}


def _render_barcode(barcode_format: str, data: str, format_type: str) -> Response:
    """Shared core for the GET and POST barcode routes.

    Args:
        barcode_format: Barcode symbology (code128, ean13, qrcode, code39, upca, etc.).
        data: Data to encode in the barcode.
        format_type: Output format — 'svg' (default) or 'png'.

    Returns:
        SVG or PNG image of the barcode.

    Raises:
        400: If the format is invalid or data can't be encoded.
    """
    if not data.strip():
        raise HTTPException(status_code=400, detail="Data cannot be empty")

    if format_type not in ("svg", "png"):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported output type '{format_type}'. Use 'svg' or 'png'.",
        )

    # Handle QR code separately
    fmt_lower = barcode_format.lower()
    if fmt_lower == "qrcode" or fmt_lower == "qr":
        try:
            if format_type == "svg":
                svg_content = generate_qr_svg(data)
                return Response(content=svg_content, media_type="image/svg+xml")
            else:
                png_bytes = generate_qr_png(data)
                return Response(content=png_bytes, media_type="image/png")
        except Exception as e:
            raise HTTPException(
                status_code=400,
                detail=f"Failed to generate QR code: {str(e)}",
            )

    # Normalize barcode format
    normalized = validate_format(barcode_format)
    if normalized is None:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported barcode format '{barcode_format}'. "
            f"Supported: code128, code39, ean13, ean8, upca, upce, "
            f"isbn10, isbn13, issn, itf, gs1-128, databar, and qrcode",
        )

    # Generate the barcode
    try:
        if format_type == "svg":
            svg_content = generate_barcode_svg(normalized, data)
            return Response(content=svg_content, media_type="image/svg+xml")
        else:
            png_bytes = generate_barcode_png(normalized, data)
            return Response(content=png_bytes, media_type="image/png")
    except barcode.errors.IllegalCharacterError:
        raise HTTPException(
            status_code=400,
            detail=f"Data contains characters not supported by '{barcode_format}' format",
        )
    except barcode.errors.NumberOfDigitsError:
        raise HTTPException(
            status_code=400,
            detail=f"Data length is incorrect for '{barcode_format}' format. "
            f"EAN-13 requires 12 digits, EAN-8 requires 7 digits, UPC-A requires 11 digits.",
        )
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to generate barcode: {str(e)}",
        )


@app.get("/barcode/{barcode_format:str}/{data:str}")
def generate_barcode(
    barcode_format: str,
    data: str,
    format_type: str = Query(
        "svg", alias="type", description="Output format: 'svg' or 'png'"
    ),
):
    """Generate a barcode or QR code (GET — data carried in the URL path).

    Kept for backward compatibility and short payloads. For long `data`
    values use POST /barcode so the payload travels in the request body
    instead of the URL (avoids HTTP 431 header-size failures).
    """
    return _render_barcode(barcode_format, data, format_type)


@app.post("/barcode/{barcode_format:str}/{data:str}")
def generate_barcode_post_path(
    barcode_format: str,
    data: str,
    payload: Optional[BarcodeRequest] = Body(None),
    format_type: str = Query(
        "svg", alias="type", description="Output format: 'svg' or 'png'"
    ),
):
    """Generate a barcode or QR code (POST on the path route).

    Format and data come from the path; the output `type` may come from
    the JSON body or the query string (body wins).
    """
    merged_type = (payload.type if payload else None) or format_type
    return _render_barcode(barcode_format, data, merged_type)


@app.post("/barcode")
def generate_barcode_post(
    payload: Optional[BarcodeRequest] = Body(None),
    format_q: Optional[str] = Query(
        None, alias="format", description="Barcode symbology (fallback if not in body)"
    ),
    data_q: Optional[str] = Query(
        None, alias="data", description="Data to encode (fallback if not in body)"
    ),
    type_q: Optional[str] = Query(
        None, alias="type", description="Output format: 'svg' or 'png' (fallback if not in body)"
    ),
):
    """Generate a barcode or QR code (POST — parameters in the JSON body).

    Body: {"format": "qrcode", "data": "...", "type": "svg"|"png"}.
    Query parameters fill any field missing from the body; body values
    take precedence. This is the route to use for long `data` payloads.
    """
    barcode_format = (payload.format if payload else None) or format_q
    data = (payload.data if payload else None) or data_q
    format_type = (payload.type if payload else None) or type_q or "svg"

    if not barcode_format:
        raise HTTPException(
            status_code=400,
            detail="Missing 'format': send it in the JSON body or as a query parameter",
        )
    if data is None:
        raise HTTPException(
            status_code=400,
            detail="Missing 'data': send it in the JSON body or as a query parameter",
        )

    return _render_barcode(barcode_format, data, format_type)
