"""
Tests for the tax_engine module.
Tests intra/inter-state determination, CGST/SGST/IGST computation, HSN rate lookups.
"""

import pytest

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tax_engine import (
    determine_supply_type,
    get_tax_rate,
    compute_tax,
    compute_hsn_summary,
    TaxBreakdown,
)
from invoice_parser import InvoiceData, LineItem


# ─────────────────────────────────────────────
# Supply Type Tests
# ─────────────────────────────────────────────

class TestSupplyType:
    """Tests for intra-state vs inter-state determination."""

    def test_same_state_is_intra(self):
        result = determine_supply_type("27AABCS1234F1Z5", "27AADCB2345G1Z3")
        assert result == "intra-state"

    def test_different_state_is_inter(self):
        result = determine_supply_type("29AABCL5678M1Z2", "33BDDCK9876P1Z7")
        assert result == "inter-state"

    def test_no_buyer_gstin_is_intra(self):
        """B2C transactions (no buyer GSTIN) should default to intra-state."""
        result = determine_supply_type("07AAECS9012H1Z8", "")
        assert result == "intra-state"

    def test_karnataka_to_tamil_nadu(self):
        result = determine_supply_type("29XXXXX0000X1Z0", "33XXXXX0000X1Z0")
        assert result == "inter-state"

    def test_delhi_to_delhi(self):
        result = determine_supply_type("07XXXXX0000X1Z0", "07XXXXX0000X1Z0")
        assert result == "intra-state"


# ─────────────────────────────────────────────
# HSN Rate Lookup Tests
# ─────────────────────────────────────────────

class TestHSNRateLookup:
    """Tests for HSN code → GST rate mapping."""

    def test_zero_rated_items(self):
        assert get_tax_rate("1006") == 0.0   # Rice
        assert get_tax_rate("0401") == 0.0   # Milk
        assert get_tax_rate("1001") == 0.0   # Wheat
        assert get_tax_rate("2501") == 0.0   # Salt

    def test_five_percent_items(self):
        assert get_tax_rate("0901") == 5.0   # Tea
        assert get_tax_rate("1701") == 5.0   # Sugar
        assert get_tax_rate("1517") == 5.0   # Edible oil

    def test_twelve_percent_items(self):
        assert get_tax_rate("2103") == 12.0  # Ketchup
        assert get_tax_rate("3306") == 12.0  # Toothpaste

    def test_eighteen_percent_items(self):
        assert get_tax_rate("1806") == 18.0  # Chocolate
        assert get_tax_rate("3402") == 18.0  # Detergent

    def test_twentyeight_percent_items(self):
        assert get_tax_rate("2402") == 28.0  # Tobacco

    def test_unknown_hsn_uses_default(self):
        from config import DEFAULT_GST_RATE
        assert get_tax_rate("9999") == DEFAULT_GST_RATE

    def test_unknown_hsn_with_fallback(self):
        assert get_tax_rate("9999", fallback_rate=12.0) == 12.0

    def test_empty_hsn_with_fallback(self):
        assert get_tax_rate("", fallback_rate=5.0) == 5.0

    def test_prefix_match(self):
        """HSN codes longer than 4 digits should match on 4-digit prefix."""
        assert get_tax_rate("09011000") == 5.0  # Tea (prefix 0901)


# ─────────────────────────────────────────────
# Tax Computation Tests
# ─────────────────────────────────────────────

class TestTaxComputation:
    """Tests for GST tax computation."""

    def _make_invoice(self, seller_gstin, buyer_gstin, items):
        return InvoiceData(
            seller_gstin=seller_gstin,
            buyer_gstin=buyer_gstin,
            invoice_number="TEST-001",
            invoice_date="27/02/2026",
            line_items=items,
            is_b2b=bool(buyer_gstin),
        )

    def test_intra_state_cgst_sgst_split(self):
        """Intra-state: tax should be split equally into CGST and SGST."""
        items = [
            LineItem(
                description="Detergent", hsn_code="3402",
                quantity=1, unit_price=1000.0, tax_rate=18,
                taxable_amount=1000.0, tax_amount=180.0,
            ),
        ]
        invoice = self._make_invoice("27AABCS1234F1Z5", "27AADCB2345G1Z3", items)
        breakdown = compute_tax(invoice)

        assert breakdown.supply_type == "intra-state"
        assert breakdown.total_taxable_value == 1000.0
        assert breakdown.total_cgst == 90.0   # 9% of 1000
        assert breakdown.total_sgst == 90.0   # 9% of 1000
        assert breakdown.total_igst == 0.0
        assert breakdown.total_tax == 180.0
        assert breakdown.grand_total == 1180.0

    def test_inter_state_igst(self):
        """Inter-state: full tax should go to IGST."""
        items = [
            LineItem(
                description="Detergent", hsn_code="3402",
                quantity=1, unit_price=1000.0, tax_rate=18,
                taxable_amount=1000.0, tax_amount=180.0,
            ),
        ]
        invoice = self._make_invoice("29AABCL5678M1Z2", "33BDDCK9876P1Z7", items)
        breakdown = compute_tax(invoice)

        assert breakdown.supply_type == "inter-state"
        assert breakdown.total_cgst == 0.0
        assert breakdown.total_sgst == 0.0
        assert breakdown.total_igst == 180.0
        assert breakdown.total_tax == 180.0

    def test_zero_rated_item(self):
        """Zero-rated items should have no tax."""
        items = [
            LineItem(
                description="Rice", hsn_code="1006",
                quantity=5, unit_price=100.0, tax_rate=0,
                taxable_amount=500.0, tax_amount=0.0,
            ),
        ]
        invoice = self._make_invoice("27AABCS1234F1Z5", "27AADCB2345G1Z3", items)
        breakdown = compute_tax(invoice)

        assert breakdown.total_tax == 0.0
        assert breakdown.grand_total == 500.0

    def test_multiple_items_mixed_rates(self):
        """Multiple items with different tax rates."""
        items = [
            LineItem(
                description="Rice", hsn_code="1006",
                quantity=1, unit_price=100.0, tax_rate=0,
                taxable_amount=100.0, tax_amount=0.0,
            ),
            LineItem(
                description="Tea", hsn_code="0901",
                quantity=1, unit_price=200.0, tax_rate=5,
                taxable_amount=200.0, tax_amount=10.0,
            ),
            LineItem(
                description="Chocolate", hsn_code="1806",
                quantity=1, unit_price=300.0, tax_rate=18,
                taxable_amount=300.0, tax_amount=54.0,
            ),
        ]
        invoice = self._make_invoice("27AABCS1234F1Z5", "27AADCB2345G1Z3", items)
        breakdown = compute_tax(invoice)

        assert breakdown.total_taxable_value == 600.0
        assert breakdown.total_tax == 64.0  # 0 + 10 + 54
        assert breakdown.total_cgst == 32.0  # Half of tax (intra-state)
        assert breakdown.total_sgst == 32.0

    def test_b2c_defaults_to_intra_state(self):
        """B2C (no buyer GSTIN) should be treated as intra-state."""
        items = [
            LineItem(
                description="Soap", hsn_code="3401",
                quantity=1, unit_price=50.0, tax_rate=12,
                taxable_amount=50.0, tax_amount=6.0,
            ),
        ]
        invoice = self._make_invoice("07AAECS9012H1Z8", "", items)
        breakdown = compute_tax(invoice)

        assert breakdown.supply_type == "intra-state"
        assert breakdown.total_cgst == 3.0
        assert breakdown.total_sgst == 3.0


# ─────────────────────────────────────────────
# HSN Summary Tests
# ─────────────────────────────────────────────

class TestHSNSummary:
    """Tests for HSN-wise summary computation."""

    def test_single_invoice_hsn_summary(self):
        items = [
            LineItem(
                description="Tea", hsn_code="0901",
                quantity=2, unit_price=100.0, tax_rate=5,
                taxable_amount=200.0,
            ),
            LineItem(
                description="Coffee", hsn_code="0902",
                quantity=1, unit_price=150.0, tax_rate=5,
                taxable_amount=150.0,
            ),
        ]
        invoice = InvoiceData(
            seller_gstin="27AABCS1234F1Z5",
            buyer_gstin="27AADCB2345G1Z3",
            line_items=items,
        )
        breakdown = compute_tax(invoice)
        summary = compute_hsn_summary([(invoice, breakdown)])

        assert len(summary) == 2
        hsn_codes = [s["hsn"] for s in summary]
        assert "0901" in hsn_codes
        assert "0902" in hsn_codes
