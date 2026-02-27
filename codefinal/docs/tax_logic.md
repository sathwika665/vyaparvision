# GST Tax Logic Documentation

## Overview

The GST Filing Agent implements the **Indian Goods and Services Tax (GST)** computation logic used for generating GSTR-1 returns. This document explains the tax rules, structures, and implementation decisions.

---

## GST Structure in India

India follows a **dual GST** model where tax is levied by both the Central and State governments:

| Tax Type | Full Name | When Applied |
|----------|-----------|--------------|
| **CGST** | Central GST | Intra-state supply (same state) |
| **SGST** | State GST | Intra-state supply (same state) |
| **IGST** | Integrated GST | Inter-state supply (different states) |
| **UTGST** | Union Territory GST | Supplies within Union Territories |

### Key Rule
- **Intra-state**: CGST + SGST, each at **half** the total GST rate
- **Inter-state**: IGST at the **full** GST rate
- Example: 18% GST → Intra-state: 9% CGST + 9% SGST, Inter-state: 18% IGST

---

## GST Rate Slabs

| Rate | Item Categories |
|------|----------------|
| **0%** | Essential food: milk, rice, wheat, dal, salt, fresh fruits & vegetables |
| **5%** | Tea, coffee, sugar, edible oil, bread, noodles |
| **12%** | Processed food, fruit juice, ketchup, toothpaste, basic soap |
| **18%** | Chocolate, mineral water, shampoo, detergent |
| **28%** | Luxury/sin goods: tobacco, aerated drinks, AC, TV |

---

## Supply Type Determination

The supply type is determined by comparing the **state codes** (first 2 digits) of the seller's and buyer's GSTIN:

```
Seller GSTIN: 27AABCS1234F1Z5  → State Code: 27 (Maharashtra)
Buyer GSTIN:  27AADCB2345G1Z3  → State Code: 27 (Maharashtra)
Result: Same state → INTRA-STATE → CGST + SGST
```

```
Seller GSTIN: 29AABCL5678M1Z2  → State Code: 29 (Karnataka)
Buyer GSTIN:  33BDDCK9876P1Z7  → State Code: 33 (Tamil Nadu)
Result: Different states → INTER-STATE → IGST
```

For **B2C** transactions (no buyer GSTIN), the supply is assumed to be **intra-state**.

---

## GSTIN Format

GSTIN is a 15-character alphanumeric identifier:

```
27 AABCS 1234 F 1 Z 5
│  │     │    │ │ │ │
│  │     │    │ │ │ └── Checksum digit
│  │     │    │ │ └──── Default 'Z'
│  │     │    │ └────── Entity number (1-9, A-Z)
│  │     │    └──────── PAN 10th character  
│  │     └───────────── PAN digits (4 digits)
│  └─────────────────── PAN letters (5 chars)
└────────────────────── State code (01-37)
```

Validation includes:
1. Length check (15 characters)
2. Regex pattern match
3. Valid state code (01-37)
4. Checksum verification (mod-36 algorithm)

---

## HSN Code System

**Harmonized System of Nomenclature (HSN)** codes classify goods for taxation:

- **2-digit**: Chapter level (commodity group)
- **4-digit**: Heading level (specific group)
- **6-digit**: Sub-heading (detailed classification)
- **8-digit**: Tariff item (most specific)

The agent uses **4-digit** codes for Kirana store items, matching the typical classification used by small businesses.

---

## GSTR-1 Sections

### B2B (Business-to-Business)
- Includes invoices where buyer has a valid GSTIN
- Each invoice listed separately with tax rate breakdowns
- Required fields: Buyer GSTIN, Invoice No, Date, Value, Tax Rate, Taxable Value

### B2CS (Business-to-Consumer Small)
- Aggregate supply data (not individual invoices)
- For B2C invoices with value ≤ ₹2.5 Lakh
- Grouped by: Place of Supply + Tax Rate

### HSN Summary
- HSN-wise summary of all outward supplies
- Mandatory for businesses with turnover > ₹1.5 Cr (6-digit HSN)
- Shows: Total quantity, value, taxable amount, and tax split

---

## Tax Computation Steps

1. **Identify supply type** from seller/buyer GSTIN state codes
2. **Look up GST rate** from HSN code mapping
3. **Compute taxable amount** = quantity × unit price
4. **Apply tax split**:
   - Intra-state: CGST = taxable × rate/2, SGST = taxable × rate/2
   - Inter-state: IGST = taxable × rate
5. **Round** all amounts to 2 decimal places
6. **Aggregate** across line items for invoice totals

---

## Kirana Store Specific Considerations

1. **Mixed rate invoices** are common (0% food + 18% FMCG)
2. **Most transactions are B2C** (walk-in customers)
3. **Intra-state** supply is the default for local stores
4. **Quarterly filing** is available for businesses with turnover < ₹5 Cr
5. Common items span all rate slabs from 0% to 28%

---

## Implementation Files

| File | Purpose |
|------|---------|
| `config.py` | HSN→rate mapping, state codes, GSTR-1 column schema |
| `tax_engine.py` | Supply type determination, tax computation, HSN summary |
| `gstr1_generator.py` | B2B/B2CS/HSN section generation, CSV export |
| `validator.py` | GSTIN checksum, date parsing, amount cross-validation |
