"""
Demo Script — Interactive demonstration of the GST Filing Agent pipeline.
Shows step-by-step processing of sample invoices.
"""

import os
import sys

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich.syntax import Syntax
    from rich import box
    HAS_RICH = True
except ImportError:
    HAS_RICH = False

from generate_samples import generate_sample_invoices
from ocr_engine import extract_text
from invoice_parser import parse_invoice
from validator import validate_invoice, normalize_date
from tax_engine import compute_tax
from gstr1_generator import generate_gstr1, generate_gstr1_json


if HAS_RICH:
    console = Console()
else:
    class FallbackConsole:
        def print(self, *args, **kwargs):
            import re
            text = " ".join(str(a) for a in args)
            text = re.sub(r'\[.*?\]', '', text)
            print(text)
        def rule(self, text="", style=""):
            print(f"\n{'═' * 60}")
            if text:
                print(f"  {text}")
                print(f"{'═' * 60}")
    console = FallbackConsole()


def print_step(step_num: int, title: str):
    """Print a step header."""
    if HAS_RICH:
        console.print(f"\n[bold cyan]Step {step_num}:[/bold cyan] [bold]{title}[/bold]")
        console.print("─" * 50)
    else:
        console.print(f"\nStep {step_num}: {title}")
        console.print("─" * 50)


def demo_single_invoice(image_path: str, invoice_num: int):
    """Run the full pipeline on a single invoice with detailed output."""
    filename = os.path.basename(image_path)

    if HAS_RICH:
        console.print(Panel.fit(
            f"[bold yellow]📄 Invoice {invoice_num}: {filename}[/bold yellow]",
            border_style="yellow",
        ))
    else:
        console.print(f"\n{'=' * 50}")
        console.print(f"📄 Invoice {invoice_num}: {filename}")
        console.print(f"{'=' * 50}")

    # Step 1: OCR
    print_step(1, "OCR Text Extraction")
    try:
        ocr_text = extract_text(image_path)
        if ocr_text:
            preview = ocr_text[:500] + ("..." if len(ocr_text) > 500 else "")
            if HAS_RICH:
                console.print(Panel(preview, title="Extracted Text", border_style="dim"))
            else:
                console.print(f"Extracted Text:\n{preview}")
            console.print(f"[green]✓ Extracted {len(ocr_text)} characters[/green]")
        else:
            console.print("[yellow]⚠ No text extracted (image may not have clear text)[/yellow]")
            console.print("[dim]Continuing with LLM vision if available...[/dim]")
    except Exception as e:
        console.print(f"[yellow]⚠ OCR: {e}[/yellow]")
        ocr_text = ""

    # Step 2: LLM Parsing
    print_step(2, "LLM-based Field Extraction")
    invoice = parse_invoice(ocr_text)

    if HAS_RICH:
        info_table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
        info_table.add_column("Field", style="cyan")
        info_table.add_column("Value", style="white")
        info_table.add_row("Seller GSTIN", invoice.seller_gstin or "—")
        info_table.add_row("Seller Name", invoice.seller_name or "—")
        info_table.add_row("Buyer GSTIN", invoice.buyer_gstin or "— (B2C)")
        info_table.add_row("Buyer Name", invoice.buyer_name or "—")
        info_table.add_row("Invoice No", invoice.invoice_number or "—")
        info_table.add_row("Invoice Date", invoice.invoice_date or "—")
        info_table.add_row("Place of Supply", invoice.place_of_supply or "—")
        info_table.add_row("Type", "B2B" if invoice.is_b2b else "B2C")
        info_table.add_row("Line Items", str(len(invoice.line_items)))
        info_table.add_row("Grand Total", f"₹{invoice.grand_total:,.2f}")
        info_table.add_row("Confidence", f"{invoice.extraction_confidence:.0%}")
        console.print(info_table)
    else:
        console.print(f"  Seller GSTIN: {invoice.seller_gstin}")
        console.print(f"  Invoice No: {invoice.invoice_number}")
        console.print(f"  Date: {invoice.invoice_date}")
        console.print(f"  Type: {'B2B' if invoice.is_b2b else 'B2C'}")
        console.print(f"  Items: {len(invoice.line_items)}")
        console.print(f"  Grand Total: ₹{invoice.grand_total:,.2f}")

    if invoice.line_items and HAS_RICH:
        items_table = Table(title="Line Items", box=box.SIMPLE_HEAVY)
        items_table.add_column("#", width=3)
        items_table.add_column("Description")
        items_table.add_column("HSN")
        items_table.add_column("Qty", justify="right")
        items_table.add_column("Rate ₹", justify="right")
        items_table.add_column("Taxable ₹", justify="right")
        items_table.add_column("GST %", justify="right")
        items_table.add_column("Tax ₹", justify="right")
        for i, item in enumerate(invoice.line_items, 1):
            items_table.add_row(
                str(i), item.description, item.hsn_code,
                str(item.quantity), f"{item.unit_price:,.2f}",
                f"{item.taxable_amount:,.2f}", f"{item.tax_rate}%",
                f"{item.tax_amount:,.2f}",
            )
        console.print(items_table)

    # Step 3: Validation
    print_step(3, "Data Validation")
    invoice.invoice_date = normalize_date(invoice.invoice_date)
    validation = validate_invoice(invoice)

    if validation["is_valid"]:
        console.print("[green]✓ Invoice data is valid[/green]")
    else:
        console.print("[red]✗ Validation errors found:[/red]")
        for err in validation["errors"]:
            console.print(f"  [red]• {err}[/red]")

    if validation["warnings"]:
        for warn in validation["warnings"]:
            console.print(f"  [yellow]⚠ {warn}[/yellow]")

    # Step 4: Tax Computation
    print_step(4, "GST Tax Computation")
    breakdown = compute_tax(invoice)

    console.print(f"  Supply Type: [bold]{breakdown.supply_type}[/bold]")
    console.print(f"  Seller State: {breakdown.seller_state}")
    console.print(f"  Buyer State: {breakdown.buyer_state}")

    if HAS_RICH:
        tax_table = Table(box=box.SIMPLE, show_header=False)
        tax_table.add_column("", style="white")
        tax_table.add_column("", justify="right", style="bold")
        tax_table.add_row("Total Taxable", f"₹ {breakdown.total_taxable_value:,.2f}")
        if breakdown.total_cgst > 0:
            tax_table.add_row("CGST", f"₹ {breakdown.total_cgst:,.2f}")
            tax_table.add_row("SGST", f"₹ {breakdown.total_sgst:,.2f}")
        if breakdown.total_igst > 0:
            tax_table.add_row("IGST", f"₹ {breakdown.total_igst:,.2f}")
        tax_table.add_row("Total Tax", f"₹ {breakdown.total_tax:,.2f}")
        tax_table.add_row("[bold]Grand Total[/bold]", f"[bold green]₹ {breakdown.grand_total:,.2f}[/bold green]")
        console.print(tax_table)
    else:
        console.print(f"  Taxable: ₹{breakdown.total_taxable_value:,.2f}")
        console.print(f"  Tax: ₹{breakdown.total_tax:,.2f}")
        console.print(f"  Grand Total: ₹{breakdown.grand_total:,.2f}")

    return invoice, breakdown, validation


def run_demo():
    """Run the full interactive demo."""
    if HAS_RICH:
        console.print(Panel.fit(
            "[bold cyan]🏪 GST Filing Agent — Interactive Demo[/bold cyan]\n\n"
            "[white]This demo walks through the complete invoice processing pipeline:[/white]\n"
            "[dim]1. Generate sample Kirana store invoice images[/dim]\n"
            "[dim]2. Extract text via OCR[/dim]\n"
            "[dim]3. Parse structured fields using LLM[/dim]\n"
            "[dim]4. Validate GSTIN, dates, and amounts[/dim]\n"
            "[dim]5. Compute GST taxes (CGST/SGST/IGST)[/dim]\n"
            "[dim]6. Generate GSTR-1 draft CSV[/dim]",
            border_style="cyan",
            padding=(1, 2),
        ))
    else:
        console.print("\n🏪 GST Filing Agent — Interactive Demo")
        console.print("Complete invoice processing pipeline demo\n")

    # Step 0: Generate sample invoices
    console.rule("Phase 1: Sample Invoice Generation")
    console.print("\n[cyan]Generating 3 sample Kirana store invoices...[/cyan]")

    sample_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_invoices")
    paths = generate_sample_invoices(sample_dir)

    for p in paths:
        console.print(f"  [green]✓[/green] Generated: {os.path.basename(p)}")

    console.print(f"\n[dim]Invoice images saved to: {sample_dir}/[/dim]")

    # Process each invoice
    console.rule("Phase 2: Invoice Processing Pipeline")

    processed = []
    for i, path in enumerate(paths, 1):
        result = demo_single_invoice(path, i)
        if result:
            inv, breakdown, validation = result
            processed.append((inv, breakdown))

    # Generate GSTR-1
    console.rule("Phase 3: GSTR-1 Generation")
    console.print("\n[cyan]Aggregating all invoices into GSTR-1 draft...[/cyan]")

    output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    csv_path = generate_gstr1(
        invoices=processed,
        output_path=output_dir,
        filing_period="02-2026",
    )

    console.print(f"\n[bold green]✓ GSTR-1 CSV generated:[/bold green] {csv_path}")

    # Show GSTR-1 preview
    gstr1_data = generate_gstr1_json(processed, filing_period="02-2026")

    if HAS_RICH:
        summary = gstr1_data["summary"]
        console.print()
        summary_table = Table(title="📊 GSTR-1 Summary", box=box.ROUNDED)
        summary_table.add_column("Metric", style="cyan")
        summary_table.add_column("Value", justify="right", style="bold white")
        summary_table.add_row("Total Invoices", str(summary["total_invoices"]))
        summary_table.add_row("B2B Entries", str(summary["b2b_count"]))
        summary_table.add_row("B2CS Entries", str(summary["b2cs_count"]))
        summary_table.add_row("Total Taxable Value", f"₹ {summary['total_taxable_value']:,.2f}")
        summary_table.add_row("Total Tax", f"₹ {summary['total_tax']:,.2f}")
        summary_table.add_row("Total Value", f"₹ {summary['total_value']:,.2f}")
        console.print(summary_table)

    # Show CSV preview
    console.print(f"\n[cyan]CSV Preview (first 20 lines):[/cyan]")
    try:
        with open(csv_path, "r") as f:
            lines = f.readlines()[:20]
            for line in lines:
                console.print(f"  [dim]{line.rstrip()}[/dim]")
            if len(lines) == 20:
                console.print(f"  [dim]... (truncated)[/dim]")
    except Exception:
        pass

    # Final message
    if HAS_RICH:
        console.print(Panel.fit(
            "[bold green]✅ Demo Complete![/bold green]\n\n"
            f"[white]GSTR-1 draft CSV: [cyan]{csv_path}[/cyan][/white]\n"
            "[dim]You can now run the agent on real invoices with:[/dim]\n"
            "[yellow]  python agent.py --input <invoices_folder> --output output/[/yellow]",
            border_style="green",
            padding=(1, 2),
        ))
    else:
        console.print(f"\n✅ Demo Complete!")
        console.print(f"GSTR-1 CSV: {csv_path}")
        console.print(f"Run on real invoices: python agent.py --input <folder> --output output/")


if __name__ == "__main__":
    run_demo()
