"""
GST Tax Computation Engine.
Computes CGST, SGST, IGST based on supply type and HSN codes.
"""

from dataclasses import dataclass, field

from config import HSN_TAX_RATES, DEFAULT_GST_RATE, STATE_CODES


@dataclass
class TaxLineItem:
    """Tax breakdown for a single line item."""
    description: str
    hsn_code: str
    taxable_amount: float
    tax_rate: float
    cgst_rate: float = 0.0
    cgst_amount: float = 0.0
    sgst_rate: float = 0.0
    sgst_amount: float = 0.0
    igst_rate: float = 0.0
    igst_amount: float = 0.0
    total_tax: float = 0.0
    total_amount: float = 0.0


@dataclass
class TaxBreakdown:
    """Complete tax breakdown for an invoice."""
    supply_type: str = ""  # "intra-state" or "inter-state"
    seller_state: str = ""
    buyer_state: str = ""
    line_items: list = field(default_factory=list)
    total_taxable_value: float = 0.0
    total_cgst: float = 0.0
    total_sgst: float = 0.0
    total_igst: float = 0.0
    total_tax: float = 0.0
    grand_total: float = 0.0


def determine_supply_type(seller_gstin: str, buyer_gstin: str) -> str:
    """
    Determine if the supply is intra-state or inter-state.

    Rules:
    - Same state code (first 2 digits) → intra-state (CGST + SGST)
    - Different state code → inter-state (IGST)
    - If buyer GSTIN is empty (B2C), use seller's state → intra-state

    Args:
        seller_gstin: Seller's 15-digit GSTIN.
        buyer_gstin: Buyer's 15-digit GSTIN (empty for B2C).

    Returns:
        "intra-state" or "inter-state"
    """
    seller_state = seller_gstin[:2] if len(seller_gstin) >= 2 else ""
    buyer_state = buyer_gstin[:2] if len(buyer_gstin) >= 2 else ""

    # If buyer GSTIN is not available (B2C), assume intra-state
    if not buyer_state:
        return "intra-state"

    if seller_state == buyer_state:
        return "intra-state"
    else:
        return "inter-state"


def get_tax_rate(hsn_code: str, fallback_rate: float = 0.0) -> float:
    """
    Look up GST tax rate for a given HSN code.

    Tries exact match first, then 4-digit prefix.

    Args:
        hsn_code: HSN/SAC code string.
        fallback_rate: Rate to use if HSN not found and > 0.

    Returns:
        GST rate as a percentage (e.g., 18.0 for 18%).
    """
    if not hsn_code:
        return fallback_rate if fallback_rate > 0 else DEFAULT_GST_RATE

    hsn_code = hsn_code.strip()

    # Try exact match
    if hsn_code in HSN_TAX_RATES:
        return HSN_TAX_RATES[hsn_code]

    # Try 4-digit prefix
    prefix = hsn_code[:4]
    if prefix in HSN_TAX_RATES:
        return HSN_TAX_RATES[prefix]

    # Return fallback or default
    return fallback_rate if fallback_rate > 0 else DEFAULT_GST_RATE


def compute_tax(invoice) -> TaxBreakdown:
    """
    Compute full tax breakdown for an invoice.

    For intra-state: Tax is split equally into CGST and SGST.
    For inter-state: Full tax goes to IGST.

    Args:
        invoice: InvoiceData object with line items.

    Returns:
        TaxBreakdown with computed tax amounts for each item.
    """
    supply_type = determine_supply_type(
        invoice.seller_gstin, invoice.buyer_gstin
    )

    seller_state = STATE_CODES.get(
        invoice.seller_gstin[:2] if len(invoice.seller_gstin) >= 2 else "", "Unknown"
    )
    buyer_state = STATE_CODES.get(
        invoice.buyer_gstin[:2] if len(invoice.buyer_gstin) >= 2 else "",
        seller_state  # Default to seller state for B2C
    )

    breakdown = TaxBreakdown(
        supply_type=supply_type,
        seller_state=seller_state,
        buyer_state=buyer_state,
    )

    for item in invoice.line_items:
        # Determine tax rate: use item's rate if set, otherwise look up HSN
        tax_rate = item.tax_rate
        if tax_rate <= 0:
            tax_rate = get_tax_rate(item.hsn_code)

        taxable_amount = item.taxable_amount
        if taxable_amount <= 0:
            taxable_amount = item.quantity * item.unit_price

        tax_item = TaxLineItem(
            description=item.description,
            hsn_code=item.hsn_code,
            taxable_amount=round(taxable_amount, 2),
            tax_rate=tax_rate,
        )

        if supply_type == "intra-state":
            # Split tax equally into CGST and SGST
            half_rate = tax_rate / 2
            tax_item.cgst_rate = half_rate
            tax_item.cgst_amount = round(taxable_amount * half_rate / 100, 2)
            tax_item.sgst_rate = half_rate
            tax_item.sgst_amount = round(taxable_amount * half_rate / 100, 2)
            tax_item.total_tax = tax_item.cgst_amount + tax_item.sgst_amount
        else:
            # Full tax goes to IGST
            tax_item.igst_rate = tax_rate
            tax_item.igst_amount = round(taxable_amount * tax_rate / 100, 2)
            tax_item.total_tax = tax_item.igst_amount

        tax_item.total_amount = round(taxable_amount + tax_item.total_tax, 2)
        breakdown.line_items.append(tax_item)

    # Compute totals
    breakdown.total_taxable_value = round(
        sum(item.taxable_amount for item in breakdown.line_items), 2
    )
    breakdown.total_cgst = round(
        sum(item.cgst_amount for item in breakdown.line_items), 2
    )
    breakdown.total_sgst = round(
        sum(item.sgst_amount for item in breakdown.line_items), 2
    )
    breakdown.total_igst = round(
        sum(item.igst_amount for item in breakdown.line_items), 2
    )
    breakdown.total_tax = round(
        breakdown.total_cgst + breakdown.total_sgst + breakdown.total_igst, 2
    )
    breakdown.grand_total = round(
        breakdown.total_taxable_value + breakdown.total_tax, 2
    )

    return breakdown


def compute_hsn_summary(invoices: list) -> list[dict]:
    """
    Compute HSN-wise summary across multiple invoices.
    Used for the HSN Summary section of GSTR-1.

    Args:
        invoices: List of (InvoiceData, TaxBreakdown) tuples.

    Returns:
        List of HSN summary dicts.
    """
    hsn_map: dict[str, dict] = {}

    for invoice, breakdown in invoices:
        for item in breakdown.line_items:
            hsn = item.hsn_code or "9999"  # Default HSN for unclassified

            if hsn not in hsn_map:
                hsn_map[hsn] = {
                    "hsn": hsn,
                    "description": item.description,
                    "uqc": "NOS",
                    "total_quantity": 0.0,
                    "total_value": 0.0,
                    "taxable_value": 0.0,
                    "igst_amount": 0.0,
                    "cgst_amount": 0.0,
                    "sgst_amount": 0.0,
                    "cess_amount": 0.0,
                }

            hsn_map[hsn]["total_quantity"] += 1
            hsn_map[hsn]["total_value"] += item.total_amount
            hsn_map[hsn]["taxable_value"] += item.taxable_amount
            hsn_map[hsn]["igst_amount"] += item.igst_amount
            hsn_map[hsn]["cgst_amount"] += item.cgst_amount
            hsn_map[hsn]["sgst_amount"] += item.sgst_amount

    # Round all values
    for hsn_data in hsn_map.values():
        for key in ["total_value", "taxable_value", "igst_amount", "cgst_amount", "sgst_amount"]:
            hsn_data[key] = round(hsn_data[key], 2)

    return sorted(hsn_map.values(), key=lambda x: x["hsn"])
