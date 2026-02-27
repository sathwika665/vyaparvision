"""
Sample Invoice Image Generator.
Creates synthetic Kirana store invoice images using Pillow for demo/testing.
"""

from PIL import Image, ImageDraw, ImageFont
import os


def _get_font(size: int):
    """Get a font, falling back to default if custom fonts unavailable."""
    try:
        return ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", size)
    except (OSError, IOError):
        try:
            return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)
        except (OSError, IOError):
            return ImageFont.load_default()


def _get_bold_font(size: int):
    """Get a bold font variant."""
    try:
        return ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", size)
    except (OSError, IOError):
        return _get_font(size)


def _draw_line(draw, y, x_start, x_end, color="#333333"):
    """Draw a horizontal line."""
    draw.line([(x_start, y), (x_end, y)], fill=color, width=1)


def generate_invoice_image(
    invoice_data: dict,
    output_path: str,
    width: int = 800,
) -> str:
    """
    Generate a synthetic invoice image.

    Args:
        invoice_data: Dict with invoice details.
        output_path: Path to save the image.
        width: Image width in pixels.

    Returns:
        Path to generated image.
    """
    height = 1100
    img = Image.new("RGB", (width, height), "#FFFFFF")
    draw = ImageDraw.Draw(img)

    font_title = _get_bold_font(22)
    font_header = _get_bold_font(16)
    font_normal = _get_font(13)
    font_small = _get_font(11)

    margin = 40
    y = 30

    # ── Header ──
    draw.rectangle([(margin - 10, y - 10), (width - margin + 10, y + 70)], fill="#F0F4F8")
    draw.text((margin, y), invoice_data.get("seller_name", "SHOP NAME"), fill="#1A237E", font=font_title)
    y += 30
    draw.text((margin, y), invoice_data.get("seller_address", "Shop Address"), fill="#333", font=font_small)
    y += 18
    draw.text((margin, y), f"GSTIN: {invoice_data.get('seller_gstin', '')}", fill="#333", font=font_normal)
    y += 18
    draw.text((margin, y), f"Phone: {invoice_data.get('phone', '9876543210')}", fill="#333", font=font_small)
    y += 35

    # ── Tax Invoice Title ──
    title = "TAX INVOICE"
    title_w = draw.textlength(title, font=font_header)
    draw.text(((width - title_w) / 2, y), title, fill="#1A237E", font=font_header)
    y += 30
    _draw_line(draw, y, margin, width - margin)
    y += 15

    # ── Invoice Details ──
    draw.text((margin, y), f"Invoice No: {invoice_data.get('invoice_number', 'INV-001')}", fill="#333", font=font_normal)
    draw.text((width // 2, y), f"Date: {invoice_data.get('invoice_date', '27/02/2026')}", fill="#333", font=font_normal)
    y += 22

    # Buyer info
    if invoice_data.get("buyer_gstin"):
        draw.text((margin, y), f"Buyer GSTIN: {invoice_data.get('buyer_gstin', '')}", fill="#333", font=font_normal)
        y += 20
        draw.text((margin, y), f"Buyer: {invoice_data.get('buyer_name', '')}", fill="#333", font=font_normal)
        y += 20
    else:
        draw.text((margin, y), "Buyer: Walk-in Customer", fill="#333", font=font_normal)
        y += 20

    place = invoice_data.get("place_of_supply", "")
    if place:
        draw.text((margin, y), f"Place of Supply: {place}", fill="#333", font=font_normal)
        y += 20

    y += 10
    _draw_line(draw, y, margin, width - margin)
    y += 10

    # ── Item Table Header ──
    col_x = [margin, margin + 30, margin + 210, margin + 280, margin + 330, margin + 410, margin + 490, margin + 570, margin + 650]
    headers = ["#", "Description", "HSN", "Qty", "Rate (₹)", "Taxable (₹)", "GST %", "Tax (₹)", "Total (₹)"]

    draw.rectangle([(margin - 5, y - 3), (width - margin + 5, y + 20)], fill="#E8EAF6")
    for i, hdr in enumerate(headers):
        draw.text((col_x[i], y), hdr, fill="#1A237E", font=font_small)
    y += 25
    _draw_line(draw, y, margin, width - margin)
    y += 8

    # ── Item Rows ──
    for idx, item in enumerate(invoice_data.get("line_items", []), 1):
        values = [
            str(idx),
            item.get("description", "Item")[:20],
            item.get("hsn_code", ""),
            str(item.get("quantity", 1)),
            f"{item.get('unit_price', 0):.2f}",
            f"{item.get('taxable_amount', 0):.2f}",
            f"{item.get('tax_rate', 18)}%",
            f"{item.get('tax_amount', 0):.2f}",
            f"{item.get('total_amount', 0):.2f}",
        ]
        for i, val in enumerate(values):
            draw.text((col_x[i], y), val, fill="#333", font=font_small)
        y += 20

    y += 5
    _draw_line(draw, y, margin, width - margin)
    y += 15

    # ── Totals ──
    right_x = width - margin - 200
    val_x = width - margin - 80

    draw.text((right_x, y), "Total Taxable Value:", fill="#333", font=font_normal)
    draw.text((val_x, y), f"₹{invoice_data.get('total_taxable_value', 0):.2f}", fill="#333", font=font_normal)
    y += 22

    if invoice_data.get("cgst_amount", 0) > 0:
        draw.text((right_x, y), "CGST:", fill="#333", font=font_normal)
        draw.text((val_x, y), f"₹{invoice_data.get('cgst_amount', 0):.2f}", fill="#333", font=font_normal)
        y += 22
        draw.text((right_x, y), "SGST:", fill="#333", font=font_normal)
        draw.text((val_x, y), f"₹{invoice_data.get('sgst_amount', 0):.2f}", fill="#333", font=font_normal)
        y += 22
    elif invoice_data.get("igst_amount", 0) > 0:
        draw.text((right_x, y), "IGST:", fill="#333", font=font_normal)
        draw.text((val_x, y), f"₹{invoice_data.get('igst_amount', 0):.2f}", fill="#333", font=font_normal)
        y += 22

    draw.text((right_x, y), "Total Tax:", fill="#333", font=font_normal)
    draw.text((val_x, y), f"₹{invoice_data.get('total_tax', 0):.2f}", fill="#333", font=font_normal)
    y += 22

    _draw_line(draw, y, right_x, width - margin)
    y += 8

    draw.rectangle([(right_x - 5, y - 3), (width - margin + 5, y + 22)], fill="#E8EAF6")
    draw.text((right_x, y), "GRAND TOTAL:", fill="#1A237E", font=font_header)
    draw.text((val_x, y), f"₹{invoice_data.get('grand_total', 0):.2f}", fill="#1A237E", font=font_header)
    y += 40

    # ── Footer ──
    _draw_line(draw, y, margin, width - margin)
    y += 10
    draw.text((margin, y), "Thank you for your business!", fill="#666", font=font_small)
    y += 18
    draw.text((margin, y), "This is a computer-generated invoice.", fill="#999", font=font_small)

    # Crop to actual content height
    img = img.crop((0, 0, width, min(y + 40, height)))
    img.save(output_path)
    return output_path


def generate_sample_invoices(output_dir: str) -> list[str]:
    """
    Generate 3 sample Kirana store invoice images for demo purposes.

    Returns:
        List of paths to generated images.
    """
    os.makedirs(output_dir, exist_ok=True)
    paths = []

    # ── Invoice 1: Intra-state B2B (Maharashtra → Maharashtra) ──
    invoice1 = {
        "seller_name": "SHREE GANESH KIRANA STORE",
        "seller_address": "123, MG Road, Pune, Maharashtra - 411001",
        "seller_gstin": "27AABCS1234F1Z5",
        "phone": "9876543210",
        "invoice_number": "INV-2026-0042",
        "invoice_date": "27/02/2026",
        "buyer_gstin": "27AADCB2345G1Z3",
        "buyer_name": "RAJESH TRADING CO.",
        "place_of_supply": "27-Maharashtra",
        "line_items": [
            {"description": "Tata Tea Gold 500g", "hsn_code": "0901", "quantity": 10,
             "unit_price": 250.00, "tax_rate": 5, "taxable_amount": 2500.00,
             "tax_amount": 125.00, "total_amount": 2625.00},
            {"description": "Aashirvaad Atta 10kg", "hsn_code": "1101", "quantity": 5,
             "unit_price": 450.00, "tax_rate": 0, "taxable_amount": 2250.00,
             "tax_amount": 0.00, "total_amount": 2250.00},
            {"description": "Surf Excel Detergent 1kg", "hsn_code": "3402", "quantity": 20,
             "unit_price": 180.00, "tax_rate": 18, "taxable_amount": 3600.00,
             "tax_amount": 648.00, "total_amount": 4248.00},
            {"description": "Cadbury Dairy Milk", "hsn_code": "1806", "quantity": 50,
             "unit_price": 40.00, "tax_rate": 18, "taxable_amount": 2000.00,
             "tax_amount": 360.00, "total_amount": 2360.00},
            {"description": "Kissan Ketchup 500g", "hsn_code": "2103", "quantity": 15,
             "unit_price": 120.00, "tax_rate": 12, "taxable_amount": 1800.00,
             "tax_amount": 216.00, "total_amount": 2016.00},
        ],
        "total_taxable_value": 12150.00,
        "cgst_amount": 674.50,
        "sgst_amount": 674.50,
        "igst_amount": 0.00,
        "total_tax": 1349.00,
        "grand_total": 13499.00,
    }
    p1 = generate_invoice_image(invoice1, os.path.join(output_dir, "invoice_1.png"))
    paths.append(p1)

    # ── Invoice 2: Inter-state B2B (Karnataka → Tamil Nadu) ──
    invoice2 = {
        "seller_name": "LAXMI PROVISION STORES",
        "seller_address": "45, Commercial Street, Bengaluru, Karnataka - 560001",
        "seller_gstin": "29AABCL5678M1Z2",
        "phone": "9123456780",
        "invoice_number": "LP-2026-0198",
        "invoice_date": "25/02/2026",
        "buyer_gstin": "33BDDCK9876P1Z7",
        "buyer_name": "CHENNAI WHOLESALE MART",
        "place_of_supply": "33-Tamil Nadu",
        "line_items": [
            {"description": "India Gate Basmati 5kg", "hsn_code": "1006", "quantity": 20,
             "unit_price": 550.00, "tax_rate": 0, "taxable_amount": 11000.00,
             "tax_amount": 0.00, "total_amount": 11000.00},
            {"description": "Fortune Sunflower Oil 5L", "hsn_code": "1517", "quantity": 10,
             "unit_price": 650.00, "tax_rate": 5, "taxable_amount": 6500.00,
             "tax_amount": 325.00, "total_amount": 6825.00},
            {"description": "Colgate Toothpaste 200g", "hsn_code": "3306", "quantity": 30,
             "unit_price": 110.00, "tax_rate": 12, "taxable_amount": 3300.00,
             "tax_amount": 396.00, "total_amount": 3696.00},
        ],
        "total_taxable_value": 20800.00,
        "cgst_amount": 0.00,
        "sgst_amount": 0.00,
        "igst_amount": 721.00,
        "total_tax": 721.00,
        "grand_total": 21521.00,
    }
    p2 = generate_invoice_image(invoice2, os.path.join(output_dir, "invoice_2.png"))
    paths.append(p2)

    # ── Invoice 3: B2C (Walk-in customer, intra-state Delhi) ──
    invoice3 = {
        "seller_name": "SHARMA GENERAL STORE",
        "seller_address": "78, Chandni Chowk, New Delhi - 110006",
        "seller_gstin": "07AAECS9012H1Z8",
        "phone": "9988776655",
        "invoice_number": "SGS-2026-0567",
        "invoice_date": "26/02/2026",
        "buyer_gstin": "",
        "buyer_name": "",
        "place_of_supply": "07-Delhi",
        "line_items": [
            {"description": "Amul Butter 500g", "hsn_code": "0402", "quantity": 2,
             "unit_price": 260.00, "tax_rate": 5, "taxable_amount": 520.00,
             "tax_amount": 26.00, "total_amount": 546.00},
            {"description": "Haldiram Bhujia 400g", "hsn_code": "2106", "quantity": 3,
             "unit_price": 150.00, "tax_rate": 5, "taxable_amount": 450.00,
             "tax_amount": 22.50, "total_amount": 472.50},
            {"description": "Dettol Soap 125g", "hsn_code": "3401", "quantity": 4,
             "unit_price": 55.00, "tax_rate": 12, "taxable_amount": 220.00,
             "tax_amount": 26.40, "total_amount": 246.40},
            {"description": "Bisleri Water 1L", "hsn_code": "2201", "quantity": 6,
             "unit_price": 20.00, "tax_rate": 18, "taxable_amount": 120.00,
             "tax_amount": 21.60, "total_amount": 141.60},
        ],
        "total_taxable_value": 1310.00,
        "cgst_amount": 48.25,
        "sgst_amount": 48.25,
        "igst_amount": 0.00,
        "total_tax": 96.50,
        "grand_total": 1406.50,
    }
    p3 = generate_invoice_image(invoice3, os.path.join(output_dir, "invoice_3.png"))
    paths.append(p3)

    return paths


if __name__ == "__main__":
    paths = generate_sample_invoices("sample_invoices")
    for p in paths:
        print(f"Generated: {p}")
