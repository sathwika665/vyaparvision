"""
Configuration and constants for the GST Filing Agent.
Contains GST rates, HSN mappings, GSTR-1 schema, and validation patterns.
"""

import os
import re

# ─────────────────────────────────────────────
# Gemini API Configuration
# ─────────────────────────────────────────────
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = "gemini-2.0-flash"

# ─────────────────────────────────────────────
# GSTIN Validation
# ─────────────────────────────────────────────
# Format: 2-digit state code + 10-char PAN + 1-digit entity + Z + 1 checksum
GSTIN_PATTERN = re.compile(
    r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$"
)

# State code mapping (first 2 digits of GSTIN)
STATE_CODES = {
    "01": "Jammu & Kashmir", "02": "Himachal Pradesh", "03": "Punjab",
    "04": "Chandigarh", "05": "Uttarakhand", "06": "Haryana",
    "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh",
    "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh",
    "13": "Nagaland", "14": "Manipur", "15": "Mizoram",
    "16": "Tripura", "17": "Meghalaya", "18": "Assam",
    "19": "West Bengal", "20": "Jharkhand", "21": "Odisha",
    "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat",
    "26": "Dadra & Nagar Haveli and Daman & Diu",
    "27": "Maharashtra", "28": "Andhra Pradesh (Old)",
    "29": "Karnataka", "30": "Goa", "31": "Lakshadweep",
    "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman & Nicobar Islands", "36": "Telangana",
    "37": "Andhra Pradesh",
}

# ─────────────────────────────────────────────
# GST Tax Rate Slabs (in percentage)
# ─────────────────────────────────────────────
GST_RATE_SLABS = [0, 5, 12, 18, 28]

# Default GST rate when HSN code is not found
DEFAULT_GST_RATE = 18.0

# ─────────────────────────────────────────────
# HSN Code → GST Rate Mapping
# Common items found in Kirana (grocery) stores
# ─────────────────────────────────────────────
HSN_TAX_RATES = {
    # Essential food items — 0% GST
    "0401": 0.0,   # Milk
    "0713": 0.0,   # Pulses / Dal
    "1001": 0.0,   # Wheat
    "1006": 0.0,   # Rice
    "1101": 0.0,   # Wheat flour (atta)
    "0702": 0.0,   # Tomatoes
    "0703": 0.0,   # Onions
    "0701": 0.0,   # Potatoes
    "0805": 0.0,   # Fresh fruits
    "2501": 0.0,   # Salt

    # 5% GST items
    "0402": 5.0,   # Milk powder
    "0901": 5.0,   # Tea
    "0902": 5.0,   # Coffee
    "1701": 5.0,   # Sugar
    "1905": 5.0,   # Bread / Biscuits (not luxury)
    "1902": 5.0,   # Pasta / Noodles
    "1517": 5.0,   # Edible oil / Vanaspati
    "2106": 5.0,   # Namkeen / Bhujia

    # 12% GST items
    "1704": 12.0,  # Sweets / Mithai
    "2009": 12.0,  # Fruit juices
    "1604": 12.0,  # Processed fish
    "2103": 12.0,  # Sauces / Ketchup
    "2104": 12.0,  # Soups
    "3401": 12.0,  # Soap (basic)
    "4818": 12.0,  # Tissue paper / Napkins
    "3306": 12.0,  # Toothpaste

    # 18% GST items
    "1806": 18.0,  # Chocolate
    "2101": 18.0,  # Instant coffee
    "2201": 18.0,  # Mineral water
    "2202": 18.0,  # Aerated drinks (some at 28%)
    "3305": 18.0,  # Shampoo
    "3402": 18.0,  # Detergent
    "3307": 18.0,  # Deodorant
    "8414": 18.0,  # Batteries
    "8539": 18.0,  # LED bulbs

    # 28% GST items
    "2402": 28.0,  # Cigarettes / Tobacco
    "8415": 28.0,  # Air conditioners
    "8528": 28.0,  # Television
}

# HSN code to item category description
HSN_DESCRIPTIONS = {
    "0401": "Milk", "0402": "Milk Powder", "0701": "Potatoes",
    "0702": "Tomatoes", "0703": "Onions", "0713": "Pulses/Dal",
    "0805": "Fresh Fruits", "0901": "Tea", "0902": "Coffee",
    "1001": "Wheat", "1006": "Rice", "1101": "Wheat Flour/Atta",
    "1517": "Edible Oil", "1701": "Sugar", "1704": "Sweets/Mithai",
    "1806": "Chocolate", "1902": "Pasta/Noodles", "1905": "Bread/Biscuits",
    "2009": "Fruit Juice", "2101": "Instant Coffee",
    "2103": "Sauces/Ketchup", "2106": "Namkeen/Bhujia",
    "2201": "Mineral Water", "2202": "Aerated Drinks",
    "2402": "Cigarettes/Tobacco", "2501": "Salt",
    "3305": "Shampoo", "3306": "Toothpaste", "3307": "Deodorant",
    "3401": "Soap", "3402": "Detergent", "4818": "Tissue Paper",
}

# ─────────────────────────────────────────────
# GSTR-1 CSV Column Schema
# ─────────────────────────────────────────────

# B2B (Business-to-Business) section columns
GSTR1_B2B_COLUMNS = [
    "GSTIN/UIN of Recipient",
    "Receiver Name",
    "Invoice Number",
    "Invoice date",
    "Invoice Value",
    "Place Of Supply",
    "Reverse Charge",
    "Applicable % of Tax Rate",
    "Invoice Type",
    "E-Commerce GSTIN",
    "Rate",
    "Taxable Value",
    "Cess Amount",
]

# B2CS (Business-to-Consumer Small) section columns
GSTR1_B2CS_COLUMNS = [
    "Type",
    "Place Of Supply",
    "Applicable % of Tax Rate",
    "Rate",
    "Taxable Value",
    "Cess Amount",
    "E-Commerce GSTIN",
]

# HSN Summary section columns
GSTR1_HSN_COLUMNS = [
    "HSN",
    "Description",
    "UQC",
    "Total Quantity",
    "Total Value",
    "Taxable Value",
    "Integrated Tax Amount",
    "Central Tax Amount",
    "State/UT Tax Amount",
    "Cess Amount",
]

# ─────────────────────────────────────────────
# Thresholds & Constants
# ─────────────────────────────────────────────

# Invoices above this value go to B2B section (in INR)
B2B_THRESHOLD = 250000  # ₹2.5 Lakh

# Supported image formats
SUPPORTED_IMAGE_FORMATS = {".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp", ".webp"}
