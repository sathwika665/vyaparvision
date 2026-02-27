"""
Validator for invoice data.
Validates GSTIN format, dates, amounts, and cross-checks totals.
"""

import re
from datetime import datetime
from typing import Optional

from config import GSTIN_PATTERN, STATE_CODES


def validate_gstin(gstin: str) -> tuple[bool, str]:
    """
    Validate a 15-character GSTIN number.

    Checks:
    1. Length is 15 characters
    2. Matches the GSTIN regex pattern
    3. First 2 digits are a valid state code
    4. Checksum (last digit) is valid

    Args:
        gstin: The GSTIN string to validate.

    Returns:
        Tuple of (is_valid, error_message).
    """
    if not gstin:
        return False, "GSTIN is empty"

    gstin = gstin.upper().strip()

    if len(gstin) != 15:
        return False, f"GSTIN must be 15 characters, got {len(gstin)}"

    if not GSTIN_PATTERN.match(gstin):
        return False, f"GSTIN '{gstin}' does not match expected format"

    # Validate state code
    state_code = gstin[:2]
    if state_code not in STATE_CODES:
        return False, f"Invalid state code '{state_code}' in GSTIN"

    # Validate checksum (last character)
    if not _validate_gstin_checksum(gstin):
        return False, f"GSTIN checksum validation failed for '{gstin}'"

    return True, ""


def _validate_gstin_checksum(gstin: str) -> bool:
    """
    Validate the GSTIN checksum digit (last character).
    Uses the Luhn-like algorithm specified for GSTIN.
    """
    char_map = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

    try:
        total = 0
        for i in range(14):
            char_val = char_map.index(gstin[i])
            if i % 2 != 0:
                char_val *= 2
            # Add quotient and remainder when divided by 36
            total += (char_val // 36) + (char_val % 36)

        remainder = total % 36
        check_char = char_map[(36 - remainder) % 36]
        return check_char == gstin[14]
    except (ValueError, IndexError):
        return False


def get_state_from_gstin(gstin: str) -> str:
    """Get state name from GSTIN state code."""
    if len(gstin) >= 2:
        return STATE_CODES.get(gstin[:2], "Unknown")
    return "Unknown"


def get_state_code_from_gstin(gstin: str) -> str:
    """Get 2-digit state code from GSTIN."""
    if len(gstin) >= 2:
        return gstin[:2]
    return ""


def validate_invoice_date(date_str: str) -> tuple[Optional[datetime], str]:
    """
    Parse and validate an invoice date string.
    Supports common Indian date formats.

    Args:
        date_str: Date string in various formats.

    Returns:
        Tuple of (parsed_datetime or None, error_message).
    """
    if not date_str:
        return None, "Invoice date is empty"

    date_str = date_str.strip()

    # Try multiple date formats common in Indian invoices
    formats = [
        "%d/%m/%Y",    # 27/02/2026
        "%d-%m-%Y",    # 27-02-2026
        "%d.%m.%Y",    # 27.02.2026
        "%d/%m/%y",    # 27/02/26
        "%d-%m-%y",    # 27-02-26
        "%Y-%m-%d",    # 2026-02-27
        "%d %b %Y",    # 27 Feb 2026
        "%d %B %Y",    # 27 February 2026
        "%d-%b-%Y",    # 27-Feb-2026
    ]

    for fmt in formats:
        try:
            parsed = datetime.strptime(date_str, fmt)
            # Sanity check: year should be reasonable
            if parsed.year < 2017 or parsed.year > 2030:
                continue
            return parsed, ""
        except ValueError:
            continue

    return None, f"Could not parse date: '{date_str}'"


def normalize_date(date_str: str) -> str:
    """
    Normalize a date string to DD/MM/YYYY format.

    Args:
        date_str: Input date string.

    Returns:
        Normalized date string in DD/MM/YYYY format, or original if parsing fails.
    """
    parsed, _ = validate_invoice_date(date_str)
    if parsed:
        return parsed.strftime("%d/%m/%Y")
    return date_str


def validate_amounts(invoice) -> list[str]:
    """
    Cross-validate invoice amounts for consistency.

    Checks:
    1. Line item amounts add up to totals
    2. Tax amounts are consistent with tax rates
    3. Grand total = taxable value + tax

    Args:
        invoice: InvoiceData object with amounts.

    Returns:
        List of validation warning messages (empty if all OK).
    """
    warnings = []

    # Check if line items exist
    if not invoice.line_items:
        warnings.append("No line items found in invoice")
        return warnings

    # Sum line items
    total_taxable_from_items = sum(item.taxable_amount for item in invoice.line_items)
    total_tax_from_items = sum(item.tax_amount for item in invoice.line_items)

    # Check taxable value consistency
    if invoice.total_taxable_value > 0:
        diff = abs(total_taxable_from_items - invoice.total_taxable_value)
        if diff > 1.0:  # Allow ₹1 rounding tolerance
            warnings.append(
                f"Line items taxable total (₹{total_taxable_from_items:.2f}) "
                f"differs from invoice total (₹{invoice.total_taxable_value:.2f})"
            )

    # Check tax consistency
    if invoice.total_tax > 0:
        diff = abs(total_tax_from_items - invoice.total_tax)
        if diff > 1.0:
            warnings.append(
                f"Line items tax total (₹{total_tax_from_items:.2f}) "
                f"differs from invoice tax (₹{invoice.total_tax:.2f})"
            )

    # Check grand total
    if invoice.grand_total > 0:
        expected_grand_total = invoice.total_taxable_value + invoice.total_tax
        diff = abs(expected_grand_total - invoice.grand_total)
        if diff > 1.0:
            warnings.append(
                f"Taxable + Tax (₹{expected_grand_total:.2f}) "
                f"differs from grand total (₹{invoice.grand_total:.2f})"
            )

    # Check individual line items
    for i, item in enumerate(invoice.line_items):
        # Verify taxable amount = qty × unit price
        if item.unit_price > 0 and item.quantity > 0:
            expected = item.quantity * item.unit_price
            if abs(expected - item.taxable_amount) > 1.0:
                warnings.append(
                    f"Line item {i+1} ({item.description}): "
                    f"qty × price = ₹{expected:.2f}, taxable = ₹{item.taxable_amount:.2f}"
                )

        # Verify tax amount
        if item.taxable_amount > 0 and item.tax_rate > 0:
            expected_tax = item.taxable_amount * item.tax_rate / 100
            if abs(expected_tax - item.tax_amount) > 1.0:
                warnings.append(
                    f"Line item {i+1} ({item.description}): "
                    f"expected tax ₹{expected_tax:.2f}, got ₹{item.tax_amount:.2f}"
                )

    return warnings


def validate_invoice(invoice) -> dict:
    """
    Run all validations on an invoice and return a summary.

    Args:
        invoice: InvoiceData object.

    Returns:
        Dict with 'is_valid', 'errors', 'warnings'.
    """
    errors = []
    warnings = []

    # Validate seller GSTIN
    if invoice.seller_gstin:
        valid, msg = validate_gstin(invoice.seller_gstin)
        if not valid:
            errors.append(f"Seller GSTIN: {msg}")
    else:
        errors.append("Seller GSTIN is missing")

    # Validate buyer GSTIN (only if B2B)
    if invoice.buyer_gstin:
        valid, msg = validate_gstin(invoice.buyer_gstin)
        if not valid:
            errors.append(f"Buyer GSTIN: {msg}")

    # Validate invoice date
    if invoice.invoice_date:
        parsed, msg = validate_invoice_date(invoice.invoice_date)
        if not parsed:
            errors.append(f"Invoice date: {msg}")
    else:
        warnings.append("Invoice date is missing")

    # Validate invoice number
    if not invoice.invoice_number:
        warnings.append("Invoice number is missing")

    # Validate amounts
    amount_warnings = validate_amounts(invoice)
    warnings.extend(amount_warnings)

    # Validate grand total
    if invoice.grand_total <= 0:
        warnings.append("Grand total is zero or negative")

    return {
        "is_valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }
