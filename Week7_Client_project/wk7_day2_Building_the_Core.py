"""Building the Core
Build the single feature that delivers the most value.
"""

def generate_report(sales_data: list) -> str:
    """Turn raw sales rows into a formatted report string."""
    total = sum(row["amount"] for row in sales_data)
    top_3 = sorted(sales_data, key=lambda x: x["amount"], reverse=True)[:3]

    lines = [f"WEEKLY REPORT - Total: KES {total:,}", "\n"]
    lines.append("TOP 3 ACCOUNTS:\n")
    for i, row in enumerate(top_3, 1):
        lines.append(f"  {i}. {row['client']} - KES {row['amount']:,}\n")
    return "".join(lines)

# Test it with sample data before anything else
sample = [
    {"client": "Kamau Stores", "amount": 32000},
    {"client": "Otieno Wholesale", "amount": 38000},
    {"client": "Hassan Traders", "amount": 21000},
    {"client": "Karaniya Tradings", "amount": 36000},
    {"client": "Kasturi Mat", "amount": 56000},
    {"client": "Lions Bargains", "amount": 38000},
    {"client": "Salpro Kenya", "amount": 50000},
    {"client": "Calix ltd", "amount": 40000}
]
print(generate_report(sample))




