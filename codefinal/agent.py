"""
GST Filing Agent — Main CLI Orchestrator.
Processes invoice images through the full pipeline:
Photo → OCR → LLM Parse → Validate → Tax Compute → GSTR-1 CSV
"""

import os
import sys
import argparse
from pathlib import Path
from datetime import datetime

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.progress import Progress, SpinnerColumn, TextColumn
    from rich import box
    HAS_RICH = True
except ImportError:
    HAS_RICH = False

from config import SUPPORTED_IMAGE_FORMATS
from ocr_engine import extract_text
from invoice_parser import parse_invoice, InvoiceData
from validator import validate_invoice, normalize_date
from tax_engine import compute_tax, TaxBreakdown
from gstr1_generator import generate_gstr1


if HAS_RICH:
    console = Console()
else:
    class FallbackConsole:
        def print(self, *args, **kwargs):
            text = " ".join(str(a) for a in args)
            # Strip rich markup
            import re
            text = re.sub(r'\[.*?\]', '', text)
            print(text)
        def rule(self, text=""):
            print(f"\n{'─' * 60}")
            if text:
                print(f"  {text}")
                print(f"{'─' * 60}")
    console = FallbackConsole()


def find_invoice_images(input_path: str) -> list[str]:
    """Find all invoice images from a file or directory path."""
    path = Path(input_path)

    if path.is_file():
        if path.suffix.lower() in SUPPORTED_IMAGE_FORMATS:
            return [str(path)]
        else:
            console.print(f"[red]Unsupported file format: {path.suffix}[/red]")
            return []

    if path.is_dir():
        images = []
        for f in sorted(path.iterdir()):
            if f.suffix.lower() in SUPPORTED_IMAGE_FORMATS:
                images.append(str(f))
        return images

    console.print(f"[red]Path not found: {input_path}[/red]")
    return []


def process_single_invoice(
    image_path: str,
    verbose: bool = False,
) -> tuple[InvoiceData, TaxBreakdown, dict] | None:
    """
    Process a single invoice image through the full pipeline.

    Returns:
        Tuple of (InvoiceData, TaxBreakdown, validation_result) or None on failure.
    """
    filename = os.path.basename(image_path)

    try:
        # Step 1: OCR
        if verbose:
            console.print(f"  [cyan]OCR[/cyan] Extracting text from {filename}...")
        ocr_text = extract_text(image_path)

        if not ocr_text.strip():
            console.print(f"  [yellow]⚠ No text extracted from {filename}[/yellow]")
            return None

        if verbose:
            console.print(f"  [dim]Extracted {len(ocr_text)} characters[/dim]")

        # Step 2: Parse
        if verbose:
            console.print(f"  [cyan]PARSE[/cyan] Extracting invoice fields...")
        invoice = parse_invoice(ocr_text)

        # Step 3: Normalize date
        invoice.invoice_date = normalize_date(invoice.invoice_date)

        # Step 4: Validate
        if verbose:
            console.print(f"  [cyan]VALIDATE[/cyan] Checking data integrity...")
        validation = validate_invoice(invoice)

        if validation["errors"]:
            for err in validation["errors"]:
                console.print(f"  [red]✗ {err}[/red]")

        if validation["warnings"] and verbose:
            for warn in validation["warnings"]:
                console.print(f"  [yellow]⚠ {warn}[/yellow]")

        # Step 5: Compute Tax
        if verbose:
            console.print(f"  [cyan]TAX[/cyan] Computing GST breakdown...")
        breakdown = compute_tax(invoice)

        return invoice, breakdown, validation

    except Exception as e:
        console.print(f"  [red]✗ Error processing {filename}: {e}[/red]")
        return None


def display_summary_table(results: list[tuple]):
    """Display a summary table of all processed invoices."""
    if not HAS_RICH:
        console.print("\n── Processing Summary ──")
        for inv, breakdown, val, fname in results:
            status = "✓" if val["is_valid"] else "✗"
            print(f"  {status} {fname}: {inv.invoice_number} | ₹{breakdown.grand_total:.2f} | {breakdown.supply_type}")
        return

    table = Table(
        title="📋 Invoice Processing Summary",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold cyan",
    )
    table.add_column("#", style="dim", width=4)
    table.add_column("File", style="white")
    table.add_column("Invoice No", style="green")
    table.add_column("Date", style="white")
    table.add_column("Seller GSTIN", style="yellow")
    table.add_column("Type", style="magenta")
    table.add_column("Supply", style="blue")
    table.add_column("Taxable ₹", justify="right", style="white")
    table.add_column("Tax ₹", justify="right", style="cyan")
    table.add_column("Total ₹", justify="right", style="bold green")
    table.add_column("Status", justify="center")

    for i, (inv, breakdown, val, fname) in enumerate(results, 1):
        inv_type = "B2B" if inv.is_b2b else "B2C"
        supply = "Intra" if breakdown.supply_type == "intra-state" else "Inter"
        status = "[green]✓[/green]" if val["is_valid"] else "[red]✗[/red]"

        table.add_row(
            str(i),
            fname,
            inv.invoice_number or "N/A",
            inv.invoice_date or "N/A",
            inv.seller_gstin[:10] + "..." if len(inv.seller_gstin) > 10 else inv.seller_gstin,
            inv_type,
            supply,
            f"{breakdown.total_taxable_value:,.2f}",
            f"{breakdown.total_tax:,.2f}",
            f"{breakdown.grand_total:,.2f}",
            status,
        )

    console.print()
    console.print(table)


def run_agent(
    input_path: str,
    output_dir: str,
    filing_period: str = "",
    verbose: bool = False,
) -> str | None:
    """
    Run the GST filing agent on invoice images.

    Args:
        input_path: Path to invoice image or directory.
        output_dir: Directory to save GSTR-1 CSV.
        filing_period: Filing period in MM-YYYY format.
        verbose: Enable verbose output.

    Returns:
        Path to generated GSTR-1 CSV or None.
    """
    # Banner
    if HAS_RICH:
        console.print(Panel.fit(
            "[bold cyan]🏪 GST Filing Agent[/bold cyan]\n"
            "[dim]Automated GSTR-1 preparation for Kirana stores[/dim]",
            border_style="cyan",
        ))
    else:
        console.print("\n🏪 GST Filing Agent")
        console.print("Automated GSTR-1 preparation for Kirana stores\n")

    # Find images
    images = find_invoice_images(input_path)
    if not images:
        console.print("[red]No invoice images found.[/red]")
        return None

    console.print(f"\n[green]Found {len(images)} invoice image(s)[/green]")

    # Process each invoice
    results = []
    processed_invoices = []

    if HAS_RICH:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            task = progress.add_task("Processing invoices...", total=len(images))
            for image_path in images:
                fname = os.path.basename(image_path)
                progress.update(task, description=f"Processing {fname}...")
                result = process_single_invoice(image_path, verbose=verbose)
                if result:
                    inv, breakdown, validation = result
                    results.append((inv, breakdown, validation, fname))
                    processed_invoices.append((inv, breakdown))
                progress.advance(task)
    else:
        for image_path in images:
            fname = os.path.basename(image_path)
            console.print(f"\nProcessing {fname}...")
            result = process_single_invoice(image_path, verbose=verbose)
            if result:
                inv, breakdown, validation = result
                results.append((inv, breakdown, validation, fname))
                processed_invoices.append((inv, breakdown))

    if not processed_invoices:
        console.print("[red]No invoices were successfully processed.[/red]")
        return None

    # Display results
    display_summary_table(results)

    # Generate GSTR-1
    console.print(f"\n[cyan]Generating GSTR-1 CSV...[/cyan]")
    csv_path = generate_gstr1(
        invoices=processed_invoices,
        output_path=output_dir,
        filing_period=filing_period,
    )

    console.print(f"\n[bold green]✓ GSTR-1 draft saved to:[/bold green] {csv_path}")

    # Print tax summary
    total_taxable = sum(b.total_taxable_value for _, b in processed_invoices)
    total_cgst = sum(b.total_cgst for _, b in processed_invoices)
    total_sgst = sum(b.total_sgst for _, b in processed_invoices)
    total_igst = sum(b.total_igst for _, b in processed_invoices)
    total_tax = sum(b.total_tax for _, b in processed_invoices)
    grand_total = sum(b.grand_total for _, b in processed_invoices)

    if HAS_RICH:
        summary_table = Table(title="💰 Tax Summary", box=box.SIMPLE, show_header=False)
        summary_table.add_column("Label", style="white")
        summary_table.add_column("Amount", justify="right", style="bold")
        summary_table.add_row("Total Taxable Value", f"₹ {total_taxable:,.2f}")
        summary_table.add_row("Total CGST", f"₹ {total_cgst:,.2f}")
        summary_table.add_row("Total SGST", f"₹ {total_sgst:,.2f}")
        summary_table.add_row("Total IGST", f"₹ {total_igst:,.2f}")
        summary_table.add_row("Total Tax", f"₹ {total_tax:,.2f}")
        summary_table.add_row("─" * 30, "─" * 15)
        summary_table.add_row("[bold]Grand Total[/bold]", f"[bold green]₹ {grand_total:,.2f}[/bold green]")
        console.print()
        console.print(summary_table)
    else:
        console.print(f"\n── Tax Summary ──")
        console.print(f"  Total Taxable: ₹{total_taxable:,.2f}")
        console.print(f"  CGST: ₹{total_cgst:,.2f}  |  SGST: ₹{total_sgst:,.2f}  |  IGST: ₹{total_igst:,.2f}")
        console.print(f"  Total Tax: ₹{total_tax:,.2f}")
        console.print(f"  Grand Total: ₹{grand_total:,.2f}")

    return csv_path


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="🏪 GST Filing Agent — Automated GSTR-1 preparation for Kirana stores",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python agent.py --input sample_invoices/ --output output/
  python agent.py --input invoice.png --output output/ --month 02-2026
  python agent.py --input sample_invoices/ --output output/ --verbose
        """,
    )
    parser.add_argument(
        "--input", "-i",
        required=True,
        help="Path to invoice image or directory of images",
    )
    parser.add_argument(
        "--output", "-o",
        default="output",
        help="Output directory for GSTR-1 CSV (default: output/)",
    )
    parser.add_argument(
        "--month", "-m",
        default="",
        help="Filing period in MM-YYYY format (default: current month)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose output",
    )

    args = parser.parse_args()
    run_agent(args.input, args.output, args.month, args.verbose)


if __name__ == "__main__":
    main()
