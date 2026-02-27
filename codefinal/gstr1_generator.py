"""
GSTR-1 Generator.
Populates GSTR-1 template sections (B2B, B2CS, HSN Summary) and exports as CSV.
"""

import csv
import os
from datetime import datetime
from pathlib import Path

from config import (
    GSTR1_B2B_COLUMNS,
    GSTR1_B2CS_COLUMNS,
    GSTR1_HSN_COLUMNS,
    B2B_THRESHOLD,
    STATE_CODES,
)
from tax_engine import TaxBreakdown, compute_hsn_summary
from validator import get_state_code_from_gstin


def _get_place_of_supply_str(state_code: str) -> str:
    """Format place of supply as 'Code-StateName'."""
    state_name = STATE_CODES.get(state_code, "Other Territory")
    return f"{state_code}-{state_name}"


def generate_b2b_rows(invoices: list) -> list[dict]:
    """
    Generate B2B (Business-to-Business) section rows.
    Only includes invoices with buyer GSTIN and value > ₹2.5L threshold.

    Args:
        invoices: List of (InvoiceData, TaxBreakdown) tuples.

    Returns:
        List of row dicts with B2B column keys.
    """
    rows = []

    for invoice, breakdown in invoices:
        # B2B requires buyer GSTIN
        if not invoice.buyer_gstin or not invoice.is_b2b:
            continue

        # Determine place of supply
        pos_code = invoice.place_of_supply or get_state_code_from_gstin(invoice.seller_gstin)

        # Group line items by tax rate
        rate_groups: dict[float, dict] = {}
        for item in breakdown.line_items:
            rate = item.tax_rate
            if rate not in rate_groups:
                rate_groups[rate] = {
                    "taxable_value": 0.0,
                    "tax_amount": 0.0,
                }
            rate_groups[rate]["taxable_value"] += item.taxable_amount
            rate_groups[rate]["tax_amount"] += item.total_tax

        # Create a row per tax rate
        for rate, totals in sorted(rate_groups.items()):
            row = {
                "GSTIN/UIN of Recipient": invoice.buyer_gstin,
                "Receiver Name": invoice.buyer_name,
                "Invoice Number": invoice.invoice_number,
                "Invoice date": invoice.invoice_date,
                "Invoice Value": round(breakdown.grand_total, 2),
                "Place Of Supply": _get_place_of_supply_str(pos_code),
                "Reverse Charge": "N",
                "Applicable % of Tax Rate": "",
                "Invoice Type": "Regular",
                "E-Commerce GSTIN": "",
                "Rate": rate,
                "Taxable Value": round(totals["taxable_value"], 2),
                "Cess Amount": 0,
            }
            rows.append(row)

    return rows


def generate_b2cs_rows(invoices: list) -> list[dict]:
    """
    Generate B2CS (Business-to-Consumer Small) section rows.
    Includes invoices without buyer GSTIN (B2C) with value ≤ ₹2.5L.

    Args:
        invoices: List of (InvoiceData, TaxBreakdown) tuples.

    Returns:
        List of row dicts with B2CS column keys.
    """
    # Aggregate by (Place of Supply, Rate)
    aggregation: dict[tuple, dict] = {}

    for invoice, breakdown in invoices:
        # B2CS = no buyer GSTIN (B2C) or invoice value ≤ threshold
        if invoice.is_b2b:
            continue

        pos_code = invoice.place_of_supply or get_state_code_from_gstin(invoice.seller_gstin)

        for item in breakdown.line_items:
            key = (pos_code, item.tax_rate)
            if key not in aggregation:
                aggregation[key] = {
                    "taxable_value": 0.0,
                    "cess": 0.0,
                    "supply_type": breakdown.supply_type,
                }
            aggregation[key]["taxable_value"] += item.taxable_amount

    rows = []
    for (pos_code, rate), totals in sorted(aggregation.items()):
        supply_type = "OE"  # Outward taxable (exempt for 0%)
        if rate == 0:
            supply_type = "OE"  # Outward exempt

        row = {
            "Type": supply_type,
            "Place Of Supply": _get_place_of_supply_str(pos_code),
            "Applicable % of Tax Rate": "",
            "Rate": rate,
            "Taxable Value": round(totals["taxable_value"], 2),
            "Cess Amount": 0,
            "E-Commerce GSTIN": "",
        }
        rows.append(row)

    return rows


def generate_hsn_rows(invoices: list) -> list[dict]:
    """
    Generate HSN Summary section rows.

    Args:
        invoices: List of (InvoiceData, TaxBreakdown) tuples.

    Returns:
        List of row dicts with HSN column keys.
    """
    hsn_summary = compute_hsn_summary(invoices)

    rows = []
    for item in hsn_summary:
        row = {
            "HSN": item["hsn"],
            "Description": item["description"],
            "UQC": item.get("uqc", "NOS"),
            "Total Quantity": item["total_quantity"],
            "Total Value": round(item["total_value"], 2),
            "Taxable Value": round(item["taxable_value"], 2),
            "Integrated Tax Amount": round(item["igst_amount"], 2),
            "Central Tax Amount": round(item["cgst_amount"], 2),
            "State/UT Tax Amount": round(item["sgst_amount"], 2),
            "Cess Amount": 0,
        }
        rows.append(row)

    return rows


def _write_section_csv(writer, section_name: str, columns: list, rows: list[dict]):
    """Write a section header and its data rows to the CSV."""
    # Section separator
    writer.writerow([])
    writer.writerow([f"Summary For {section_name}"])
    writer.writerow([])

    # Column headers
    writer.writerow(columns)

    # Data rows
    for row in rows:
        writer.writerow([row.get(col, "") for col in columns])


def generate_gstr1(
    invoices: list,
    output_path: str,
    filing_period: str = "",
    seller_gstin: str = "",
) -> str:
    """
    Generate a complete GSTR-1 draft CSV file.

    Sections included:
    - B2B (Business-to-Business)
    - B2CS (Business-to-Consumer Small)
    - HSN Summary

    Args:
        invoices: List of (InvoiceData, TaxBreakdown) tuples.
        output_path: Directory to save the CSV file.
        filing_period: Filing period in MM-YYYY format.
        seller_gstin: Seller's GSTIN for the filing.

    Returns:
        Absolute path to the generated CSV file.
    """
    os.makedirs(output_path, exist_ok=True)

    # Default filing period to current month
    if not filing_period:
        filing_period = datetime.now().strftime("%m-%Y")

    # Try to get seller GSTIN from first invoice
    if not seller_gstin and invoices:
        seller_gstin = invoices[0][0].seller_gstin

    # Generate filename
    filename = f"GSTR1_{seller_gstin}_{filing_period}.csv"
    filepath = os.path.join(output_path, filename)

    # Generate section rows
    b2b_rows = generate_b2b_rows(invoices)
    b2cs_rows = generate_b2cs_rows(invoices)
    hsn_rows = generate_hsn_rows(invoices)

    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)

        # File header
        writer.writerow(["GSTR-1 Draft Report"])
        writer.writerow([f"GSTIN: {seller_gstin}"])
        writer.writerow([f"Filing Period: {filing_period}"])
        writer.writerow([f"Generated on: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}"])
        writer.writerow([f"Total Invoices Processed: {len(invoices)}"])

        # B2B Section
        if b2b_rows:
            _write_section_csv(writer, "B2B Invoices", GSTR1_B2B_COLUMNS, b2b_rows)

        # B2CS Section
        if b2cs_rows:
            _write_section_csv(writer, "B2CS (Small Invoices)", GSTR1_B2CS_COLUMNS, b2cs_rows)

        # HSN Summary Section
        if hsn_rows:
            _write_section_csv(writer, "HSN-wise Summary", GSTR1_HSN_COLUMNS, hsn_rows)

        # Summary Footer
        writer.writerow([])
        writer.writerow(["--- End of GSTR-1 Draft ---"])

        total_taxable = sum(inv[1].total_taxable_value for inv in invoices)
        total_tax = sum(inv[1].total_tax for inv in invoices)
        total_value = sum(inv[1].grand_total for inv in invoices)
        total_cgst = sum(inv[1].total_cgst for inv in invoices)
        total_sgst = sum(inv[1].total_sgst for inv in invoices)
        total_igst = sum(inv[1].total_igst for inv in invoices)

        writer.writerow([])
        writer.writerow(["Overall Summary"])
        writer.writerow(["Total Taxable Value", f"{total_taxable:.2f}"])
        writer.writerow(["Total CGST", f"{total_cgst:.2f}"])
        writer.writerow(["Total SGST", f"{total_sgst:.2f}"])
        writer.writerow(["Total IGST", f"{total_igst:.2f}"])
        writer.writerow(["Total Tax", f"{total_tax:.2f}"])
        writer.writerow(["Total Invoice Value", f"{total_value:.2f}"])

    return os.path.abspath(filepath)


def generate_gstr1_json(
    invoices: list,
    filing_period: str = "",
    seller_gstin: str = "",
) -> dict:
    """
    Generate GSTR-1 data as a structured dictionary (for preview/display).

    Returns:
        Dict with b2b_rows, b2cs_rows, hsn_rows, and summary.
    """
    if not seller_gstin and invoices:
        seller_gstin = invoices[0][0].seller_gstin
    if not filing_period:
        filing_period = datetime.now().strftime("%m-%Y")

    b2b_rows = generate_b2b_rows(invoices)
    b2cs_rows = generate_b2cs_rows(invoices)
    hsn_rows = generate_hsn_rows(invoices)

    total_taxable = sum(inv[1].total_taxable_value for inv in invoices)
    total_tax = sum(inv[1].total_tax for inv in invoices)

    return {
        "seller_gstin": seller_gstin,
        "filing_period": filing_period,
        "b2b": b2b_rows,
        "b2cs": b2cs_rows,
        "hsn_summary": hsn_rows,
        "summary": {
            "total_invoices": len(invoices),
            "b2b_count": len(b2b_rows),
            "b2cs_count": len(b2cs_rows),
            "total_taxable_value": round(total_taxable, 2),
            "total_tax": round(total_tax, 2),
            "total_value": round(total_taxable + total_tax, 2),
        },
    }
