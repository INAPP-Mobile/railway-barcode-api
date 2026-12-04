"""Pydantic schemas for the Barcode API."""

from pydantic import BaseModel
from typing import Optional


class BarcodeRequest(BaseModel):
    """Request body for POST /barcode.

    All fields are optional so query parameters can fill any gaps
    (body values take precedence over query values). ``format`` and
    ``data`` are required after merging — the endpoint returns 400
    when either is missing.
    """
    format: Optional[str] = None  # symbology, e.g. "qrcode", "code128"
    data: Optional[str] = None    # data to encode (may be long — body-carried)
    type: Optional[str] = None    # output format: "svg" (default) or "png"


class BarcodeResponse(BaseModel):
    """Response model for barcode endpoints (when returning JSON instead of raw bytes)."""
    format: str
    data: str
    content_type: str
    barcode: str  # base64-encoded image data


class ErrorResponse(BaseModel):
    """Error response model."""
    detail: str


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    version: str
