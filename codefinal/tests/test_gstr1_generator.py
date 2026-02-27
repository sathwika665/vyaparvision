"""
Tests for the GSTR-1 generator module.
Tests B2B, B2CS, and HSN section generation and CSV output.
"""

import csv
import os
import tempfile
import pytest

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gstr1_generator import (
    generate_b2b_rows,
    generate_b2cs_rows,
    generate_hsn_rows,
    generate_gstr1,
    generate_gstr1_json,
)
from invoice_parser import InvoiceData, LineItem
from tax_engine import compute_tax


def _make_b2b_invoice():
    """Create a sample B2B invoice (intra-state Maharashtra)."""
    items = [
        LineItem(
            description="Detergent", hsn_code="3402",
            quantity=10, unit_price=180.0, tax_rate=18,
            taxable_amount=1800.0, tax_amount=324.0, total_amount=2124.0,
        ),
        LineItem(
            description="Tea", hsn_code="0901",
            quantity=5, unit_price=250.0, tax_rate=5,
            taxable_amount=1250.0, tax_amount=62.50, total_amount=1312.50,
        ),
    ]
    invoice = InvoiceData(
        seller_gstin="27AABCS1234F1Z5",
        seller_name="Test Seller",
        buyer_gstin="27AADCB2345G1Z3",
        buyer_name="Test Buyer",
        invoice_number="INV-001",
        invoice_date="27/02/2026",
        place_of_supply="27",
        line_items=items,
        total_taxable_value=3050.0,
        total_tax=386.50,
        grand_total=3436.50,
        is_b2b=True,
    )
    return invoice


def _make_b2c_invoice():
    """Create a sample B2C invoice (walk-in customer, Delhi)."""
    items = [
        LineItem(
            description="Butter", hsn_code="0402",
            quantity=2, unit_price=260.0, tax_rate=5,
            taxable_amount=520.0, tax_amount=26.0, total_amount=546.0,
        ),
        LineItem(
            description="Soap", hsn_code="3401",
            quantity=3, unit_price=55.0, tax_rate=12,
            taxable_amount=165.0, tax_amount=19.80, total_amount=184.80,
        ),
    ]
    invoice = InvoiceData(
        seller_gstin="07AAECS9012H1Z8",
        seller_name="Sharma General Store",
        buyer_gstin="",
        buyer_name="",
        invoice_number="SGS-001",
        invoice_date="26/02/2026",
        place_of_supply="07",
        line_items=items,
        total_taxable_value=685.0,
        total_tax=45.80,
        grand_total=730.80,
        is_b2b=False,
    )
    return invoice


# ─────────────────────────────────────────────
# B2B Section Tests
# ─────────────────────────────────────────────

class TestB2BGeneration:
    """Tests for B2B section row generation."""

    def test_b2b_rows_generated(self):
        invoice = _make_b2b_invoice()
        breakdown = compute_tax(invoice)
        rows = generate_b2b_rows([(invoice, breakdown)])

        assert len(rows) > 0
        # Should have rows grouped by tax rate (5% and 18%)
        rates = {row["Rate"] for row in rows}
        assert 5.0 in rates
        assert 18.0 in rates

    def test_b2b_contains_buyer_gstin(self):
        invoice = _make_b2b_invoice()
        breakdown = compute_tax(invoice)
        rows = generate_b2b_rows([(invoice, breakdown)])

        for row in rows:
            assert row["GSTIN/UIN of Recipient"] == "27AADCB2345G1Z3"

    def test_b2c_not_in_b2b(self):
        """B2C invoices should not appear in B2B section."""
        invoice = _make_b2c_invoice()
        breakdown = compute_tax(invoice)
        rows = generate_b2b_rows([(invoice, breakdown)])

        assert len(rows) == 0

    def test_b2b_invoice_number(self):
        invoice = _make_b2b_invoice()
        breakdown = compute_tax(invoice)
        rows = generate_b2b_rows([(invoice, breakdown)])

        for row in rows:
            assert row["Invoice Number"] == "INV-001"


# ─────────────────────────────────────────────
# B2CS Section Tests
# ─────────────────────────────────────────────

class TestB2CSGeneration:
    """Tests for B2CS section row generation."""

    def test_b2cs_rows_generated(self):
        invoice = _make_b2c_invoice()
        breakdown = compute_tax(invoice)
        rows = generate_b2cs_rows([(invoice, breakdown)])

        assert len(rows) > 0

    def test_b2cs_has_place_of_supply(self):
        invoice = _make_b2c_invoice()
        breakdown = compute_tax(invoice)
        rows = generate_b2cs_rows([(invoice, breakdown)])

        for row in rows:
            assert "07" in row["Place Of Supply"]

    def test_b2b_not_in_b2cs(self):
        """B2B invoices should not appear in B2CS section."""
        invoice = _make_b2b_invoice()
        breakdown = compute_tax(invoice)
        rows = generate_b2cs_rows([(invoice, breakdown)])

        assert len(rows) == 0


# ─────────────────────────────────────────────
# HSN Summary Tests
# ─────────────────────────────────────────────

class TestHSNGeneration:
    """Tests for HSN Summary section."""

    def test_hsn_rows_generated(self):
        invoice = _make_b2b_invoice()
        breakdown = compute_tax(invoice)
        rows = generate_hsn_rows([(invoice, breakdown)])

        assert len(rows) > 0
        hsn_codes = [row["HSN"] for row in rows]
        assert "3402" in hsn_codes  # Detergent
        assert "0901" in hsn_codes  # Tea

    def test_hsn_has_taxable_value(self):
        invoice = _make_b2b_invoice()
        breakdown = compute_tax(invoice)
        rows = generate_hsn_rows([(invoice, breakdown)])

        for row in rows:
            assert row["Taxable Value"] > 0


# ─────────────────────────────────────────────
# CSV Generation Tests
# ─────────────────────────────────────────────

class TestCSVGeneration:
    """Tests for end-to-end GSTR-1 CSV file generation."""

    def test_csv_file_created(self):
        invoice = _make_b2b_invoice()
        breakdown = compute_tax(invoice)

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = generate_gstr1(
                invoices=[(invoice, breakdown)],
                output_path=tmpdir,
                filing_period="02-2026",
                seller_gstin="27AABCS1234F1Z5",
            )

            assert os.path.exists(csv_path)
            assert csv_path.endswith(".csv")

    def test_csv_has_header(self):
        invoice = _make_b2b_invoice()
        breakdown = compute_tax(invoice)

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = generate_gstr1(
                invoices=[(invoice, breakdown)],
                output_path=tmpdir,
                filing_period="02-2026",
            )

            with open(csv_path, "r") as f:
                content = f.read()
                assert "GSTR-1 Draft Report" in content
                assert "27AABCS1234F1Z5" in content

    def test_csv_has_b2b_section(self):
        invoice = _make_b2b_invoice()
        breakdown = compute_tax(invoice)

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = generate_gstr1(
                invoices=[(invoice, breakdown)],
                output_path=tmpdir,
            )

            with open(csv_path, "r") as f:
                content = f.read()
                assert "B2B" in content

    def test_csv_mixed_invoices(self):
        """Test CSV with both B2B and B2C invoices."""
        b2b = _make_b2b_invoice()
        b2c = _make_b2c_invoice()
        bd_b2b = compute_tax(b2b)
        bd_b2c = compute_tax(b2c)

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = generate_gstr1(
                invoices=[(b2b, bd_b2b), (b2c, bd_b2c)],
                output_path=tmpdir,
                filing_period="02-2026",
            )

            with open(csv_path, "r") as f:
                content = f.read()
                assert "B2B" in content
                assert "B2CS" in content
                assert "HSN" in content

    def test_json_output(self):
        b2b = _make_b2b_invoice()
        bd = compute_tax(b2b)
        result = generate_gstr1_json([(b2b, bd)], filing_period="02-2026")

        assert "summary" in result
        assert result["summary"]["total_invoices"] == 1
        assert result["summary"]["total_taxable_value"] > 0
