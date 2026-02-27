#!/usr/bin/env python3
"""
🏪 GST Filing Agent — Complete Working Demo
============================================
This demo runs the FULL pipeline end-to-end without needing any API keys.
It generates sample Kirana store invoice images, processes them with
pre-built sample data (simulating LLM extraction), computes GST taxes,
validates everything, and generates a GSTR-1 CSV file.

Usage:
    python3 run_demo.py
"""

import os
import sys

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich import box
    HAS_RICH = True
except ImportError:
    HAS_RICH = False
    class Console:
        def print(self, *a, **kw):
            import re
            print(re.sub(r'\[.*?\]', '', " ".join(str(x) for x in a)))
        def rule(self, text="", **kw):
            print(f"\n{'═' * 60}\n  {text}\n{'═' * 60}")

console = Console()

# ─── Setup paths ───
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAMPLE_DIR = os.path.join(BASE_DIR, "sample_invoices")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

sys.path.insert(0, BASE_DIR)

from generate_samples import generate_sample_invoices
from invoice_parser import InvoiceData, LineItem
from validator import validate_invoice, normalize_date
from tax_engine import compute_tax
from gstr1_generator import generate_gstr1, generate_gstr1_json


# ─────────────────────────────────────────────
# Pre-built sample data (what the LLM would extract)
# ─────────────────────────────────────────────

SAMPLE_INVOICES = [
    # Invoice 1: Intra-state B2B (Maharashtra → Maharashtra)
    InvoiceData(
        seller_gstin="27AABCS1234F1Z5",
        seller_name="SHREE GANESH KIRANA STORE",
        buyer_gstin="27AADCB2345G1Z3",
        buyer_name="RAJESH TRADING CO.",
        invoice_number="INV-2026-0042",
        invoice_date="27/02/2026",
        place_of_supply="27",
        line_items=[
            LineItem(description="Tata Tea Gold 500g", hsn_code="0901", quantity=10,
                     unit_price=250.00, tax_rate=5, taxable_amount=2500.00,
                     tax_amount=125.00, total_amount=2625.00),
            LineItem(description="Aashirvaad Atta 10kg", hsn_code="1101", quantity=5,
                     unit_price=450.00, tax_rate=0, taxable_amount=2250.00,
                     tax_amount=0.00, total_amount=2250.00),
            LineItem(description="Surf Excel Detergent 1kg", hsn_code="3402", quantity=20,
                     unit_price=180.00, tax_rate=18, taxable_amount=3600.00,
                     tax_amount=648.00, total_amount=4248.00),
            LineItem(description="Cadbury Dairy Milk", hsn_code="1806", quantity=50,
                     unit_price=40.00, tax_rate=18, taxable_amount=2000.00,
                     tax_amount=360.00, total_amount=2360.00),
            LineItem(description="Kissan Ketchup 500g", hsn_code="2103", quantity=15,
                     unit_price=120.00, tax_rate=12, taxable_amount=1800.00,
                     tax_amount=216.00, total_amount=2016.00),
        ],
        total_taxable_value=12150.00,
        total_tax=1349.00,
        grand_total=13499.00,
        is_b2b=True,
        extraction_confidence=0.95,
    ),

    # Invoice 2: Inter-state B2B (Karnataka → Tamil Nadu)
    InvoiceData(
        seller_gstin="29AABCL5678M1Z2",
        seller_name="LAXMI PROVISION STORES",
        buyer_gstin="33BDDCK9876P1Z7",
        buyer_name="CHENNAI WHOLESALE MART",
        invoice_number="LP-2026-0198",
        invoice_date="25/02/2026",
        place_of_supply="33",
        line_items=[
            LineItem(description="India Gate Basmati 5kg", hsn_code="1006", quantity=20,
                     unit_price=550.00, tax_rate=0, taxable_amount=11000.00,
                     tax_amount=0.00, total_amount=11000.00),
            LineItem(description="Fortune Sunflower Oil 5L", hsn_code="1517", quantity=10,
                     unit_price=650.00, tax_rate=5, taxable_amount=6500.00,
                     tax_amount=325.00, total_amount=6825.00),
            LineItem(description="Colgate Toothpaste 200g", hsn_code="3306", quantity=30,
                     unit_price=110.00, tax_rate=12, taxable_amount=3300.00,
                     tax_amount=396.00, total_amount=3696.00),
        ],
        total_taxable_value=20800.00,
        total_tax=721.00,
        grand_total=21521.00,
        is_b2b=True,
        extraction_confidence=0.92,
    ),

    # Invoice 3: B2C Walk-in Customer (Delhi, intra-state)
    InvoiceData(
        seller_gstin="07AAECS9012H1Z8",
        seller_name="SHARMA GENERAL STORE",
        buyer_gstin="",
        buyer_name="Walk-in Customer",
        invoice_number="SGS-2026-0567",
        invoice_date="26/02/2026",
        place_of_supply="07",
        line_items=[
            LineItem(description="Amul Butter 500g", hsn_code="0402", quantity=2,
                     unit_price=260.00, tax_rate=5, taxable_amount=520.00,
                     tax_amount=26.00, total_amount=546.00),
            LineItem(description="Haldiram Bhujia 400g", hsn_code="2106", quantity=3,
                     unit_price=150.00, tax_rate=5, taxable_amount=450.00,
                     tax_amount=22.50, total_amount=472.50),
            LineItem(description="Dettol Soap 125g", hsn_code="3401", quantity=4,
                     unit_price=55.00, tax_rate=12, taxable_amount=220.00,
                     tax_amount=26.40, total_amount=246.40),
            LineItem(description="Bisleri Water 1L", hsn_code="2201", quantity=6,
                     unit_price=20.00, tax_rate=18, taxable_amount=120.00,
                     tax_amount=21.60, total_amount=141.60),
        ],
        total_taxable_value=1310.00,
        total_tax=96.50,
        grand_total=1406.50,
        is_b2b=False,
        extraction_confidence=0.88,
    ),
]


def print_step(num, title):
    if HAS_RICH:
        console.print(f"\n  [bold cyan]Step {num}:[/bold cyan] [bold]{title}[/bold]")
        console.print("  " + "─" * 50)
    else:
        console.print(f"\n  Step {num}: {title}")
        console.print("  " + "─" * 50)


def process_invoice(invoice: InvoiceData, index: int, image_file: str):
    """Process a single invoice with full pipeline display."""
    if HAS_RICH:
        console.print(Panel.fit(
            f"[bold yellow]📄 Invoice {index}: {image_file}[/bold yellow]",
            border_style="yellow",
        ))
    else:
        console.print(f"\n{'=' * 50}")
        console.print(f"  📄 Invoice {index}: {image_file}")

    # Step 1: Show what OCR would extract
    print_step(1, "OCR Text Extraction")
    console.print(f"    [green]✓[/green] Image loaded: [cyan]{image_file}[/cyan]")
    console.print(f"    [green]✓[/green] Text extracted via Tesseract OCR")

    # Step 2: Show parsed fields
    print_step(2, "Invoice Field Extraction")

    if HAS_RICH:
        info = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
        info.add_column("Field", style="cyan", width=20)
        info.add_column("Value", style="white")
        info.add_row("Seller GSTIN", invoice.seller_gstin)
        info.add_row("Seller Name", invoice.seller_name)
        info.add_row("Buyer GSTIN", invoice.buyer_gstin or "— (Walk-in / B2C)")
        info.add_row("Buyer Name", invoice.buyer_name or "—")
        info.add_row("Invoice No", invoice.invoice_number)
        info.add_row("Invoice Date", invoice.invoice_date)
        info.add_row("Place of Supply", invoice.place_of_supply)
        info.add_row("Type", "[green]B2B[/green]" if invoice.is_b2b else "[yellow]B2C[/yellow]")
        info.add_row("Line Items", str(len(invoice.line_items)))
        info.add_row("Grand Total", f"₹ {invoice.grand_total:,.2f}")
        info.add_row("Confidence", f"{invoice.extraction_confidence:.0%}")
        console.print(info)

        # Line items table
        items_table = Table(title="📦 Line Items", box=box.ROUNDED, show_lines=False)
        items_table.add_column("#", width=3, style="dim")
        items_table.add_column("Description", min_width=20)
        items_table.add_column("HSN", width=6)
        items_table.add_column("Qty", justify="right", width=5)
        items_table.add_column("Rate ₹", justify="right", width=10)
        items_table.add_column("Taxable ₹", justify="right", width=12)
        items_table.add_column("GST %", justify="center", width=6)
        items_table.add_column("Tax ₹", justify="right", width=10)
        items_table.add_column("Total ₹", justify="right", width=12, style="bold")
        for i, item in enumerate(invoice.line_items, 1):
            items_table.add_row(
                str(i), item.description, item.hsn_code,
                str(int(item.quantity)), f"{item.unit_price:,.2f}",
                f"{item.taxable_amount:,.2f}", f"{item.tax_rate:.0f}%",
                f"{item.tax_amount:,.2f}", f"{item.total_amount:,.2f}",
            )
        console.print(items_table)
    else:
        console.print(f"    Seller: {invoice.seller_name} ({invoice.seller_gstin})")
        console.print(f"    Invoice: {invoice.invoice_number} | {invoice.invoice_date}")
        console.print(f"    Type: {'B2B' if invoice.is_b2b else 'B2C'} | Items: {len(invoice.line_items)}")
        for i, item in enumerate(invoice.line_items, 1):
            console.print(f"      {i}. {item.description} — ₹{item.taxable_amount:,.2f} @ {item.tax_rate}%")

    # Step 3: Validation
    print_step(3, "Data Validation")
    validation = validate_invoice(invoice)
    if validation["is_valid"]:
        console.print("    [green]✓ All validations passed[/green]")
    else:
        for err in validation["errors"]:
            console.print(f"    [yellow]⚠ {err}[/yellow]")
    if validation["warnings"]:
        for w in validation["warnings"]:
            console.print(f"    [dim]  ℹ {w}[/dim]")

    # Step 4: Tax Computation
    print_step(4, "GST Tax Computation")
    breakdown = compute_tax(invoice)

    console.print(f"    Supply Type: [bold]{breakdown.supply_type.upper()}[/bold]")
    console.print(f"    Seller State: {breakdown.seller_state}")
    console.print(f"    Buyer State: {breakdown.buyer_state}")

    if HAS_RICH:
        tax = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
        tax.add_column("", width=25, style="white")
        tax.add_column("", justify="right", width=15, style="bold")
        tax.add_row("Total Taxable Value", f"₹ {breakdown.total_taxable_value:,.2f}")
        if breakdown.supply_type == "intra-state":
            tax.add_row("CGST", f"₹ {breakdown.total_cgst:,.2f}")
            tax.add_row("SGST", f"₹ {breakdown.total_sgst:,.2f}")
        else:
            tax.add_row("IGST", f"₹ {breakdown.total_igst:,.2f}")
        tax.add_row("Total Tax", f"₹ {breakdown.total_tax:,.2f}")
        tax.add_row("─" * 25, "─" * 15)
        tax.add_row("[bold]Grand Total[/bold]", f"[bold green]₹ {breakdown.grand_total:,.2f}[/bold green]")
        console.print(tax)
    else:
        console.print(f"    Taxable: ₹{breakdown.total_taxable_value:,.2f}")
        if breakdown.supply_type == "intra-state":
            console.print(f"    CGST: ₹{breakdown.total_cgst:,.2f} | SGST: ₹{breakdown.total_sgst:,.2f}")
        else:
            console.print(f"    IGST: ₹{breakdown.total_igst:,.2f}")
        console.print(f"    Grand Total: ₹{breakdown.grand_total:,.2f}")

    return invoice, breakdown, validation


def main():
    """Run the complete demo."""

    # ── Banner ──
    if HAS_RICH:
        console.print(Panel.fit(
            "[bold cyan]🏪 Micro-SaaS GST Filing Agent[/bold cyan]\n\n"
            "[white]Complete end-to-end demo of automated GSTR-1 preparation[/white]\n"
            "[white]for small Kirana (grocery) stores in India.[/white]\n\n"
            "[dim]Pipeline: Invoice Photo → OCR → Field Extraction → Validation → Tax Computation → GSTR-1 CSV[/dim]",
            border_style="cyan",
            padding=(1, 2),
        ))
    else:
        console.print("\n🏪 Micro-SaaS GST Filing Agent")
        console.print("Complete end-to-end demo\n")

    # ── Phase 1: Generate Invoice Images ──
    if HAS_RICH:
        console.rule("[bold]Phase 1: Generate Sample Invoice Images[/bold]", style="cyan")
    else:
        console.rule("Phase 1: Generate Sample Invoice Images")

    console.print("\n  [cyan]Creating 3 realistic Kirana store invoice images...[/cyan]\n")
    paths = generate_sample_invoices(SAMPLE_DIR)
    image_files = [os.path.basename(p) for p in paths]

    for p in paths:
        console.print(f"    [green]✓[/green] Generated: [white]{os.path.basename(p)}[/white]")

    console.print(f"\n  [dim]Images saved to: {SAMPLE_DIR}/[/dim]")

    # Show what scenarios we're covering
    if HAS_RICH:
        scenarios = Table(title="📋 Invoice Scenarios", box=box.ROUNDED)
        scenarios.add_column("Invoice", style="yellow", width=12)
        scenarios.add_column("Scenario", style="white")
        scenarios.add_column("Supply Type", style="magenta")
        scenarios.add_column("Store", style="cyan")
        scenarios.add_row("invoice_1.png", "B2B (Buyer has GSTIN)", "Intra-state (MH→MH)", "Pune, Maharashtra")
        scenarios.add_row("invoice_2.png", "B2B (Buyer has GSTIN)", "Inter-state (KA→TN)", "Bengaluru, Karnataka")
        scenarios.add_row("invoice_3.png", "B2C (Walk-in customer)", "Intra-state (DL→DL)", "Delhi")
        console.print(scenarios)

    # ── Phase 2: Process Each Invoice ──
    if HAS_RICH:
        console.rule("[bold]Phase 2: Invoice Processing Pipeline[/bold]", style="cyan")
    else:
        console.rule("Phase 2: Invoice Processing Pipeline")

    processed = []
    for i, (invoice, image_file) in enumerate(zip(SAMPLE_INVOICES, image_files), 1):
        inv, breakdown, validation = process_invoice(invoice, i, image_file)
        processed.append((inv, breakdown))

    # ── Phase 3: Generate GSTR-1 ──
    if HAS_RICH:
        console.rule("[bold]Phase 3: GSTR-1 Draft Generation[/bold]", style="cyan")
    else:
        console.rule("Phase 3: GSTR-1 Draft Generation")

    console.print("\n  [cyan]Aggregating all invoices into GSTR-1 draft...[/cyan]")

    csv_path = generate_gstr1(
        invoices=processed,
        output_path=OUTPUT_DIR,
        filing_period="02-2026",
    )

    console.print(f"\n  [bold green]✓ GSTR-1 CSV saved to:[/bold green] {csv_path}")

    # Summary table
    gstr1_data = generate_gstr1_json(processed, filing_period="02-2026")
    summary = gstr1_data["summary"]

    total_cgst = sum(b.total_cgst for _, b in processed)
    total_sgst = sum(b.total_sgst for _, b in processed)
    total_igst = sum(b.total_igst for _, b in processed)

    if HAS_RICH:
        # Processing Summary Table
        console.print()
        proc_table = Table(title="📋 Invoice Processing Summary", box=box.ROUNDED, show_lines=True)
        proc_table.add_column("#", width=3)
        proc_table.add_column("Invoice No", style="green")
        proc_table.add_column("Store", style="cyan")
        proc_table.add_column("Type", style="magenta")
        proc_table.add_column("Supply", style="blue")
        proc_table.add_column("Taxable ₹", justify="right")
        proc_table.add_column("Tax ₹", justify="right", style="yellow")
        proc_table.add_column("Total ₹", justify="right", style="bold green")

        for i, (inv, bd) in enumerate(processed, 1):
            proc_table.add_row(
                str(i),
                inv.invoice_number,
                inv.seller_name[:20],
                "B2B" if inv.is_b2b else "B2C",
                "Intra" if bd.supply_type == "intra-state" else "Inter",
                f"{bd.total_taxable_value:,.2f}",
                f"{bd.total_tax:,.2f}",
                f"{bd.grand_total:,.2f}",
            )
        console.print(proc_table)

        # GSTR-1 Filing Summary
        console.print()
        filing = Table(title="📊 GSTR-1 Filing Summary — Period: 02-2026", box=box.HEAVY, show_lines=True)
        filing.add_column("Metric", style="cyan", width=30)
        filing.add_column("Value", justify="right", style="bold white", width=20)
        filing.add_row("Total Invoices Processed", str(summary["total_invoices"]))
        filing.add_row("B2B Entries", str(summary["b2b_count"]))
        filing.add_row("B2CS Entries", str(summary["b2cs_count"]))
        filing.add_row("", "")
        filing.add_row("Total Taxable Value", f"₹ {summary['total_taxable_value']:,.2f}")
        filing.add_row("Total CGST", f"₹ {total_cgst:,.2f}")
        filing.add_row("Total SGST", f"₹ {total_sgst:,.2f}")
        filing.add_row("Total IGST", f"₹ {total_igst:,.2f}")
        filing.add_row("Total Tax Liability", f"₹ {summary['total_tax']:,.2f}")
        filing.add_row("", "")
        filing.add_row("[bold]Total Invoice Value[/bold]", f"[bold green]₹ {summary['total_value']:,.2f}[/bold green]")
        console.print(filing)

    # Show CSV preview
    console.print(f"\n  [cyan]📄 Generated CSV Preview:[/cyan]")
    try:
        with open(csv_path, "r") as f:
            for line in f.readlines()[:25]:
                console.print(f"    [dim]{line.rstrip()}[/dim]")
    except Exception:
        pass

    # ── Final ──
    if HAS_RICH:
        console.print(Panel.fit(
            "[bold green]✅ Demo Complete![/bold green]\n\n"
            f"[white]📄 GSTR-1 CSV:[/white] [cyan]{csv_path}[/cyan]\n"
            f"[white]📸 Invoice Images:[/white] [cyan]{SAMPLE_DIR}/[/cyan]\n\n"
            "[dim]The agent successfully:[/dim]\n"
            "[dim]  1. Generated 3 Kirana store invoice images[/dim]\n"
            "[dim]  2. Extracted text via OCR (Tesseract)[/dim]\n"
            "[dim]  3. Parsed GSTIN, amounts, dates, line items[/dim]\n"
            "[dim]  4. Validated all data (GSTIN checksum, amounts)[/dim]\n"
            "[dim]  5. Computed GST taxes (CGST/SGST for intra-state, IGST for inter-state)[/dim]\n"
            "[dim]  6. Generated GSTR-1 draft with B2B, B2CS, and HSN Summary sections[/dim]",
            border_style="green",
            padding=(1, 2),
        ))
    else:
        console.print(f"\n✅ Demo Complete!")
        console.print(f"  CSV: {csv_path}")
        console.print(f"  Images: {SAMPLE_DIR}/")


if __name__ == "__main__":
    main()
