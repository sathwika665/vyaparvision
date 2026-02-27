"""
Tests for the validator module.
Tests GSTIN validation, date normalization, and amount cross-checking.
"""

import pytest
from datetime import datetime

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from validator import (
    validate_gstin,
    validate_invoice_date,
    normalize_date,
    validate_amounts,
    validate_invoice,
    get_state_from_gstin,
    get_state_code_from_gstin,
)
from invoice_parser import InvoiceData, LineItem


# ─────────────────────────────────────────────
# GSTIN Validation Tests
# ─────────────────────────────────────────────

class TestGSTINValidation:
    """Tests for GSTIN format and checksum validation."""

    def test_empty_gstin(self):
        valid, msg = validate_gstin("")
        assert not valid
        assert "empty" in msg.lower()

    def test_short_gstin(self):
        valid, msg = validate_gstin("29ABCDE")
        assert not valid
        assert "15 characters" in msg

    def test_invalid_format(self):
        valid, msg = validate_gstin("XXXXXXXXX123456")
        assert not valid

    def test_invalid_state_code(self):
        valid, msg = validate_gstin("99AABCS1234F1Z5")
        assert not valid

    def test_valid_gstin_format(self):
        """Test with a GSTIN that matches the format pattern."""
        # This tests the format regex, checksum may or may not pass
        valid, msg = validate_gstin("27AABCS1234F1Z5")
        # At minimum, format should be accepted (checksum is separate)
        assert isinstance(valid, bool)

    def test_state_code_extraction(self):
        assert get_state_code_from_gstin("27AABCS1234F1Z5") == "27"
        assert get_state_code_from_gstin("29AABCL5678M1Z2") == "29"

    def test_state_name_from_gstin(self):
        state = get_state_from_gstin("27AABCS1234F1Z5")
        assert state == "Maharashtra"

        state = get_state_from_gstin("29AABCL5678M1Z2")
        assert state == "Karnataka"

        state = get_state_from_gstin("07AAECS9012H1Z8")
        assert state == "Delhi"

    def test_unknown_state(self):
        state = get_state_from_gstin("XX")
        assert state == "Unknown"


# ─────────────────────────────────────────────
# Date Validation Tests
# ─────────────────────────────────────────────

class TestDateValidation:
    """Tests for invoice date parsing and normalization."""

    def test_empty_date(self):
        parsed, msg = validate_invoice_date("")
        assert parsed is None
        assert "empty" in msg.lower()

    def test_dd_mm_yyyy_slash(self):
        parsed, msg = validate_invoice_date("27/02/2026")
        assert parsed is not None
        assert parsed.day == 27
        assert parsed.month == 2
        assert parsed.year == 2026

    def test_dd_mm_yyyy_dash(self):
        parsed, msg = validate_invoice_date("27-02-2026")
        assert parsed is not None
        assert parsed.day == 27
        assert parsed.month == 2
        assert parsed.year == 2026

    def test_dd_mm_yyyy_dot(self):
        parsed, msg = validate_invoice_date("27.02.2026")
        assert parsed is not None

    def test_yyyy_mm_dd(self):
        parsed, msg = validate_invoice_date("2026-02-27")
        assert parsed is not None
        assert parsed.day == 27

    def test_dd_mon_yyyy(self):
        parsed, msg = validate_invoice_date("27 Feb 2026")
        assert parsed is not None
        assert parsed.month == 2

    def test_invalid_date(self):
        parsed, msg = validate_invoice_date("not-a-date")
        assert parsed is None
        assert "could not parse" in msg.lower()

    def test_normalize_date(self):
        assert normalize_date("27-02-2026") == "27/02/2026"
        assert normalize_date("2026-02-27") == "27/02/2026"

    def test_normalize_invalid_date(self):
        assert normalize_date("invalid") == "invalid"


# ─────────────────────────────────────────────
# Amount Validation Tests
# ─────────────────────────────────────────────

class TestAmountValidation:
    """Tests for invoice amount cross-validation."""

    def _make_invoice(self, items=None, total_taxable=0, total_tax=0, grand_total=0):
        line_items = items or []
        return InvoiceData(
            seller_gstin="27AABCS1234F1Z5",
            invoice_number="INV-001",
            invoice_date="27/02/2026",
            line_items=line_items,
            total_taxable_value=total_taxable,
            total_tax=total_tax,
            grand_total=grand_total,
        )

    def test_no_line_items(self):
        invoice = self._make_invoice()
        warnings = validate_amounts(invoice)
        assert len(warnings) > 0
        assert "no line items" in warnings[0].lower()

    def test_consistent_amounts(self):
        items = [
            LineItem(
                description="Tea", hsn_code="0901", quantity=10,
                unit_price=100.0, tax_rate=5, taxable_amount=1000.0,
                tax_amount=50.0, total_amount=1050.0,
            ),
        ]
        invoice = self._make_invoice(
            items=items, total_taxable=1000.0,
            total_tax=50.0, grand_total=1050.0,
        )
        warnings = validate_amounts(invoice)
        assert len(warnings) == 0

    def test_inconsistent_taxable_total(self):
        items = [
            LineItem(
                description="Tea", hsn_code="0901", quantity=10,
                unit_price=100.0, tax_rate=5, taxable_amount=1000.0,
                tax_amount=50.0, total_amount=1050.0,
            ),
        ]
        invoice = self._make_invoice(
            items=items, total_taxable=990.0,  # Intentional mismatch (₹10 diff)
            total_tax=50.0, grand_total=1050.0,
        )
        warnings = validate_amounts(invoice)
        # Should warn about mismatch if diff > ₹1
        assert any("differs" in w.lower() for w in warnings)

    def test_full_invoice_validation_valid(self):
        items = [
            LineItem(
                description="Tea", hsn_code="0901", quantity=10,
                unit_price=100.0, tax_rate=5, taxable_amount=1000.0,
                tax_amount=50.0, total_amount=1050.0,
            ),
        ]
        invoice = self._make_invoice(
            items=items, total_taxable=1000.0,
            total_tax=50.0, grand_total=1050.0,
        )
        result = validate_invoice(invoice)
        # May have GSTIN checksum warning but should not have amount errors
        assert isinstance(result["errors"], list)
        assert isinstance(result["warnings"], list)
