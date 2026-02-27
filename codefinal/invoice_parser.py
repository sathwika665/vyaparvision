"""
Invoice Parser using LLM (Google Gemini) for structured field extraction.
Extracts GSTIN, dates, amounts, and line items from raw OCR text.
"""

import json
import re
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from config import GEMINI_API_KEY, GEMINI_MODEL, GSTIN_PATTERN


# ─────────────────────────────────────────────
# Pydantic Models for Structured Invoice Data
# ─────────────────────────────────────────────

class LineItem(BaseModel):
    """A single line item on an invoice."""
    description: str = Field(description="Item description/name")
    hsn_code: str = Field(default="", description="HSN/SAC code")
    quantity: float = Field(default=1.0, description="Quantity")
    unit: str = Field(default="NOS", description="Unit of measurement")
    unit_price: float = Field(default=0.0, description="Price per unit in INR")
    tax_rate: float = Field(default=18.0, description="GST rate percentage")
    taxable_amount: float = Field(default=0.0, description="Taxable value in INR")
    tax_amount: float = Field(default=0.0, description="Tax amount in INR")
    total_amount: float = Field(default=0.0, description="Total including tax in INR")


class InvoiceData(BaseModel):
    """Structured invoice data extracted from OCR text."""
    seller_gstin: str = Field(default="", description="Seller's GSTIN")
    seller_name: str = Field(default="", description="Seller business name")
    buyer_gstin: str = Field(default="", description="Buyer's GSTIN (if B2B)")
    buyer_name: str = Field(default="", description="Buyer name")
    invoice_number: str = Field(default="", description="Invoice number")
    invoice_date: str = Field(default="", description="Invoice date (DD/MM/YYYY)")
    place_of_supply: str = Field(default="", description="Place of supply state code")
    line_items: list[LineItem] = Field(default_factory=list, description="Invoice line items")
    total_taxable_value: float = Field(default=0.0, description="Total taxable value")
    cgst_amount: float = Field(default=0.0, description="Total CGST amount")
    sgst_amount: float = Field(default=0.0, description="Total SGST amount")
    igst_amount: float = Field(default=0.0, description="Total IGST amount")
    total_tax: float = Field(default=0.0, description="Total tax amount")
    grand_total: float = Field(default=0.0, description="Grand total (taxable + tax)")
    is_b2b: bool = Field(default=False, description="Whether this is a B2B invoice")
    raw_text: str = Field(default="", description="Original OCR text")
    extraction_confidence: float = Field(default=0.0, description="Confidence score 0-1")


# ─────────────────────────────────────────────
# LLM Prompt Template
# ─────────────────────────────────────────────

EXTRACTION_PROMPT = """You are an expert at reading Indian GST invoices from Kirana (grocery) stores.
Analyze the following raw text extracted via OCR from an invoice image and extract the structured data.

IMPORTANT RULES:
1. GSTIN format: 15 characters like 29ABCDE1234F1Z5
2. Dates should be in DD/MM/YYYY format
3. HSN codes are typically 4-8 digit numbers
4. All amounts are in Indian Rupees (INR)
5. If a field is not clearly visible, provide your best guess with the available context
6. Tax rates in India are: 0%, 5%, 12%, 18%, 28%

RAW OCR TEXT:
---
{ocr_text}
---

Return ONLY a valid JSON object (no markdown, no explanation) with this exact structure:
{{
    "seller_gstin": "15-char GSTIN or empty string",
    "seller_name": "seller business name",
    "buyer_gstin": "15-char GSTIN or empty string if B2C",
    "buyer_name": "buyer name or empty string",
    "invoice_number": "invoice number string",
    "invoice_date": "DD/MM/YYYY",
    "place_of_supply": "2-digit state code",
    "line_items": [
        {{
            "description": "item name",
            "hsn_code": "4-digit HSN code",
            "quantity": 1.0,
            "unit": "NOS or KG or LTR etc",
            "unit_price": 100.0,
            "tax_rate": 18.0,
            "taxable_amount": 100.0,
            "tax_amount": 18.0,
            "total_amount": 118.0
        }}
    ],
    "total_taxable_value": 0.0,
    "cgst_amount": 0.0,
    "sgst_amount": 0.0,
    "igst_amount": 0.0,
    "total_tax": 0.0,
    "grand_total": 0.0,
    "extraction_confidence": 0.85
}}
"""


# ─────────────────────────────────────────────
# Regex-based Fallback Extraction
# ─────────────────────────────────────────────

def extract_gstin_regex(text: str) -> list[str]:
    """Extract GSTIN numbers from text using regex."""
    pattern = r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}"
    matches = re.findall(pattern, text.upper())
    return list(set(matches))


def extract_dates_regex(text: str) -> list[str]:
    """Extract dates from text in common Indian formats."""
    patterns = [
        r"\d{2}/\d{2}/\d{4}",  # DD/MM/YYYY
        r"\d{2}-\d{2}-\d{4}",  # DD-MM-YYYY
        r"\d{2}\.\d{2}\.\d{4}",  # DD.MM.YYYY
    ]
    dates = []
    for pattern in patterns:
        dates.extend(re.findall(pattern, text))
    return dates


def extract_amounts_regex(text: str) -> list[float]:
    """Extract monetary amounts from text."""
    # Match patterns like ₹1,234.56 or Rs. 1234.56 or 1,234.56
    pattern = r"(?:₹|Rs\.?\s*)?(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)"
    matches = re.findall(pattern, text)
    amounts = []
    for m in matches:
        try:
            amounts.append(float(m.replace(",", "")))
        except ValueError:
            continue
    return amounts


def extract_invoice_number_regex(text: str) -> str:
    """Try to extract invoice number from common patterns."""
    patterns = [
        r"(?:Invoice\s*(?:No|Number|#|Num)\.?\s*:?\s*)([A-Z0-9/\-]+)",
        r"(?:Bill\s*(?:No|Number|#)\.?\s*:?\s*)([A-Z0-9/\-]+)",
        r"(?:Inv\s*(?:No)\.?\s*:?\s*)([A-Z0-9/\-]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return ""


# ─────────────────────────────────────────────
# LLM-based Parser
# ─────────────────────────────────────────────

def parse_with_llm(ocr_text: str) -> Optional[dict]:
    """
    Send OCR text to Gemini LLM for structured extraction.

    Returns:
        Parsed JSON dict or None if parsing fails.
    """
    if not GEMINI_API_KEY:
        return None

    try:
        import google.generativeai as genai

        genai.configure(api_key=GEMINI_API_KEY)
        model = genai.GenerativeModel(GEMINI_MODEL)

        prompt = EXTRACTION_PROMPT.format(ocr_text=ocr_text)
        response = model.generate_content(prompt)

        # Extract JSON from response
        response_text = response.text.strip()

        # Remove markdown code fences if present
        if response_text.startswith("```"):
            lines = response_text.split("\n")
            response_text = "\n".join(lines[1:-1])

        return json.loads(response_text)

    except ImportError:
        print("Warning: google-generativeai not installed. Using fallback extraction.")
        return None
    except json.JSONDecodeError as e:
        print(f"Warning: LLM returned invalid JSON: {e}")
        return None
    except Exception as e:
        print(f"Warning: LLM extraction failed: {e}")
        return None


# ─────────────────────────────────────────────
# Fallback Parser (regex-based)
# ─────────────────────────────────────────────

def parse_with_regex(ocr_text: str) -> dict:
    """
    Fallback extraction using regex when LLM is unavailable.
    Extracts basic fields from OCR text.
    """
    gstins = extract_gstin_regex(ocr_text)
    dates = extract_dates_regex(ocr_text)
    amounts = extract_amounts_regex(ocr_text)
    invoice_number = extract_invoice_number_regex(ocr_text)

    seller_gstin = gstins[0] if len(gstins) > 0 else ""
    buyer_gstin = gstins[1] if len(gstins) > 1 else ""

    invoice_date = dates[0] if dates else datetime.now().strftime("%d/%m/%Y")

    # Try to determine place of supply from GSTIN state code
    place_of_supply = ""
    if seller_gstin:
        place_of_supply = seller_gstin[:2]

    # Estimate grand total as the largest amount
    grand_total = max(amounts) if amounts else 0.0

    return {
        "seller_gstin": seller_gstin,
        "seller_name": "",
        "buyer_gstin": buyer_gstin,
        "buyer_name": "",
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "place_of_supply": place_of_supply,
        "line_items": [],
        "total_taxable_value": 0.0,
        "cgst_amount": 0.0,
        "sgst_amount": 0.0,
        "igst_amount": 0.0,
        "total_tax": 0.0,
        "grand_total": grand_total,
        "extraction_confidence": 0.3,
    }


# ─────────────────────────────────────────────
# Main Parser Entry Point
# ─────────────────────────────────────────────

def parse_invoice(ocr_text: str) -> InvoiceData:
    """
    Parse raw OCR text into structured InvoiceData.
    Tries LLM first, falls back to regex-based extraction.

    Args:
        ocr_text: Raw text extracted from invoice image via OCR.

    Returns:
        InvoiceData with extracted fields.
    """
    # Try LLM-based extraction first
    parsed_data = parse_with_llm(ocr_text)

    # Fallback to regex if LLM fails
    if parsed_data is None:
        parsed_data = parse_with_regex(ocr_text)

    # Build line items
    line_items = []
    for item_data in parsed_data.get("line_items", []):
        try:
            line_items.append(LineItem(**item_data))
        except Exception:
            continue

    # Determine if B2B
    buyer_gstin = parsed_data.get("buyer_gstin", "")
    is_b2b = bool(buyer_gstin and GSTIN_PATTERN.match(buyer_gstin))

    invoice = InvoiceData(
        seller_gstin=parsed_data.get("seller_gstin", ""),
        seller_name=parsed_data.get("seller_name", ""),
        buyer_gstin=buyer_gstin,
        buyer_name=parsed_data.get("buyer_name", ""),
        invoice_number=parsed_data.get("invoice_number", ""),
        invoice_date=parsed_data.get("invoice_date", ""),
        place_of_supply=parsed_data.get("place_of_supply", ""),
        line_items=line_items,
        total_taxable_value=float(parsed_data.get("total_taxable_value", 0)),
        cgst_amount=float(parsed_data.get("cgst_amount", 0)),
        sgst_amount=float(parsed_data.get("sgst_amount", 0)),
        igst_amount=float(parsed_data.get("igst_amount", 0)),
        total_tax=float(parsed_data.get("total_tax", 0)),
        grand_total=float(parsed_data.get("grand_total", 0)),
        is_b2b=is_b2b,
        raw_text=ocr_text,
        extraction_confidence=float(parsed_data.get("extraction_confidence", 0)),
    )

    return invoice
