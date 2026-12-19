"""Realistic sample data generator for GreenLeaf Grocers."""

from datetime import date, datetime, time, timedelta
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

from werkzeug.security import generate_password_hash

from database.db import PathLike, db_session, init_db


CATEGORIES: Tuple[str, ...] = (
    "Dairy",
    "Produce",
    "Grains",
    "Beverages",
    "Snacks",
    "Bakery",
    "Household",
)

SUPPLIERS_DATA: List[Tuple[str, str, str]] = [
    ("MeadowBrook Dairy Co.", "+1-555-201-4410", "orders@meadowbrookdairy.com"),
    ("SunValley Organic Farms", "+1-555-204-8821", "supply@sunvalleyfarms.com"),
    ("HarvestMill Grains & Pulses", "+1-555-209-3314", "sales@harvestmill.com"),
    ("PureSpring Beverage Group", "+1-555-214-7750", "dispatch@purespringbev.com"),
    ("CrispBite Snack Distributors", "+1-555-219-6042", "trade@crispsnacks.com"),
    ("GoldenCrust Artisan Bakery", "+1-555-225-9180", "bakery@goldencrust.com"),
    ("EcoHome Essentials Ltd.", "+1-555-231-5509", "accounts@ecohomeessentials.com"),
]

# Format: (name, category, unit_price, supplier_index, base_stock, reorder_level, expiry_profile)
# expiry_profile:
#   "soon" -> expires within 1..14 days
#   "short" -> expires within 20..45 days
#   "medium" -> expires within 60..180 days
#   "long" -> expires within 200..420 days
#   "none" -> non-perishable (NULL expiry_date)
PRODUCTS_CATALOG: List[Tuple[str, str, float, int, int, int, str]] = [
    # Dairy (9 items)
    ("Whole Milk 1L", "Dairy", 3.49, 0, 48, 15, "soon"),
    ("Organic Skim Milk 1L", "Dairy", 3.99, 0, 32, 12, "short"),
    ("Greek Yogurt Plain 500g", "Dairy", 4.75, 0, 9, 12, "soon"),  # low stock + expiring soon
    ("Cheddar Cheese Block 250g", "Dairy", 5.25, 0, 28, 10, "medium"),
    ("Salted Butter 200g", "Dairy", 4.10, 0, 35, 10, "medium"),
    ("Free-Range Eggs 12ct", "Dairy", 4.99, 1, 44, 15, "short"),
    ("Fresh Paneer 200g", "Dairy", 4.50, 0, 6, 10, "soon"),  # low stock + expiring soon
    ("Mozzarella Shredded 200g", "Dairy", 4.35, 0, 22, 8, "short"),
    ("Almond Milk Unsweetened 1L", "Dairy", 3.89, 3, 25, 10, "medium"),
    # Produce (10 items)
    ("Organic Bananas 1kg", "Produce", 2.29, 1, 65, 20, "soon"),
    ("Honeycrisp Apples 1kg", "Produce", 4.49, 1, 50, 15, "short"),
    ("Baby Spinach 250g", "Produce", 3.29, 1, 7, 12, "soon"),  # low stock + expiring soon
    ("Roma Tomatoes 500g", "Produce", 2.79, 1, 40, 15, "soon"),
    ("Hass Avocados 4ct", "Produce", 5.49, 1, 30, 12, "soon"),
    ("Red Onions 1kg", "Produce", 2.49, 1, 55, 15, "short"),
    ("Russet Potatoes 2kg", "Produce", 3.99, 1, 60, 18, "short"),
    ("Fresh Carrots 1kg", "Produce", 2.59, 1, 38, 12, "short"),
    ("Blueberries Punnet 170g", "Produce", 3.99, 1, 5, 10, "soon"),  # low stock + expiring soon
    ("Dragon Fruit Single", "Produce", 4.99, 1, 16, 6, "short"),  # slow-moving candidate
    # Grains (8 items)
    ("Basmati Rice 2kg", "Grains", 7.49, 2, 42, 12, "long"),
    ("Rolled Oats 1kg", "Grains", 4.29, 2, 36, 10, "long"),
    ("Whole Wheat Flour 2kg", "Grains", 4.99, 2, 30, 10, "medium"),
    ("Red Lentils 1kg", "Grains", 3.79, 2, 28, 10, "long"),
    ("Quinoa Tricolor 500g", "Grains", 6.29, 2, 8, 10, "long"),  # low stock + slow-moving
    ("Chickpeas Dry 1kg", "Grains", 3.59, 2, 34, 10, "long"),
    ("Penne Pasta 500g", "Grains", 2.49, 2, 52, 15, "long"),
    ("Chia Seeds 300g", "Grains", 5.99, 2, 19, 8, "long"),  # slow-moving candidate
    # Beverages (9 items)
    ("Spring Water 6x500ml", "Beverages", 3.99, 3, 75, 20, "long"),
    ("Cold-Pressed Orange Juice 1L", "Beverages", 5.49, 3, 24, 10, "soon"),
    ("Sparkling Lemon Water 1L", "Beverages", 1.99, 3, 46, 15, "medium"),
    ("Arabica Ground Coffee 250g", "Beverages", 8.49, 3, 29, 10, "long"),
    ("Green Tea Bags 25ct", "Beverages", 3.99, 3, 33, 10, "long"),
    ("Ginger Kombucha 330ml", "Beverages", 3.49, 3, 6, 12, "short"),  # low stock
    ("Oat Latte Cold Brew 250ml", "Beverages", 3.79, 3, 22, 8, "medium"),
    ("Coconut Water 500ml", "Beverages", 2.99, 3, 30, 10, "medium"),
    ("Matcha Ceremonial Tin 50g", "Beverages", 14.99, 3, 14, 5, "long"),  # slow-moving
    # Snacks (8 items)
    ("Sea Salt Kettle Chips 150g", "Snacks", 3.29, 4, 48, 15, "medium"),
    ("Roasted Almonds 200g", "Snacks", 5.79, 4, 27, 10, "medium"),
    ("Dark Chocolate 70% 100g", "Snacks", 3.49, 4, 40, 12, "long"),
    ("Trail Mix Berry Blend 250g", "Snacks", 4.99, 4, 9, 12, "medium"),  # low stock
    ("Hummus & Pretzel Pack", "Snacks", 3.19, 4, 20, 8, "soon"),
    ("Baked Cheese Crackers 180g", "Snacks", 3.39, 4, 35, 10, "medium"),
    ("Dried Mango Slices 150g", "Snacks", 4.69, 4, 18, 8, "medium"),  # slow-moving
    ("Seaweed Crisps Multipack", "Snacks", 4.29, 4, 15, 6, "medium"),  # slow-moving
    # Bakery (8 items)
    ("Sourdough Loaf 600g", "Bakery", 4.99, 5, 22, 10, "soon"),
    ("Whole Grain Sandwich Bread", "Bakery", 3.49, 5, 34, 12, "soon"),
    ("Butter Croissants 4ct", "Bakery", 4.79, 5, 8, 10, "soon"),  # low stock + expiring soon
    ("Blueberry Muffins 4ct", "Bakery", 4.49, 5, 18, 8, "soon"),
    ("Multigrain Bagels 6ct", "Bakery", 4.29, 5, 25, 10, "short"),
    ("Cinnamon Raisin Brioche", "Bakery", 5.19, 5, 14, 6, "short"),  # slow-moving
    ("Garlic Herb Focaccia", "Bakery", 4.89, 5, 12, 8, "soon"),
    ("Gluten-Free Seeded Loaf", "Bakery", 6.49, 5, 11, 5, "short"),  # slow-moving
    # Household (8 items)
    ("Plant-Based Dish Soap 500ml", "Household", 3.99, 6, 38, 10, "none"),
    ("Recycled Paper Towels 4-Roll", "Household", 6.49, 6, 44, 12, "none"),
    ("Laundry Detergent Liquid 1.5L", "Household", 11.99, 6, 20, 8, "none"),
    ("Compostable Trash Bags 20ct", "Household", 5.49, 6, 7, 10, "none"),  # low stock
    ("Bamboo Kitchen Sponges 4ct", "Household", 4.29, 6, 26, 8, "none"),
    ("All-Purpose Citrus Cleaner", "Household", 4.79, 6, 24, 8, "none"),
    ("Beeswax Food Wraps 3-Pack", "Household", 12.99, 6, 15, 5, "none"),  # slow-moving
    ("Unscented Hand Sanitizer 250ml", "Household", 3.99, 6, 30, 10, "long"),
]

# Products by name intentionally kept slow-moving in the last 30 days
ZERO_RECENT_SALES_PRODUCTS = {
    "Matcha Ceremonial Tin 50g",
    "Beeswax Food Wraps 3-Pack",
    "Gluten-Free Seeded Loaf",
    "Chia Seeds 300g",
    "Seaweed Crisps Multipack",
}

LOW_RECENT_SALES_PRODUCTS = {
    "Dragon Fruit Single",
    "Quinoa Tricolor 500g",
    "Dried Mango Slices 150g",
    "Cinnamon Raisin Brioche",
}


def _compute_expiry_date(
    profile: str, ref_date: date, rng: random.Random
) -> Optional[str]:
    """Generate an ISO expiry date string based on a product's shelf-life profile."""
    if profile == "none":
        return None
    ranges = {
        "soon": (1, 14),
        "short": (20, 45),
        "medium": (60, 180),
        "long": (200, 420),
    }
    low, high = ranges[profile]
    return (ref_date + timedelta(days=rng.randint(low, high))).isoformat()


def _random_sale_timestamp(
    ref_date: date, days_back_min: int, days_back_max: int, rng: random.Random
) -> Tuple[str, str]:
    """Pick a realistic store operating date and time."""
    offset_days = rng.randint(days_back_min, days_back_max)
    sale_dt = ref_date - timedelta(days=offset_days)
    hour = rng.randint(8, 21)
    minute = rng.randint(0, 59)
    second = rng.randint(0, 59)
    return sale_dt.isoformat(), time(hour, minute, second).isoformat()


def seed_database(
    db_path: Optional[PathLike] = None,
    reference_date: Optional[date] = None,
    num_sales: int = 560,
    seed: int = 42,
    reset: bool = False,
) -> Dict[str, Any]:
    """Populate the database with realistic sample data.

    Returns a summary dictionary with record counts and whether seeding ran.
    """
    if num_sales < 500:
        raise ValueError("num_sales must be at least 500 to satisfy seed requirements.")

    resolved_path = init_db(db_path=db_path, reset=reset)
    ref_date = reference_date or date.today()
    rng = random.Random(seed)

    with db_session(resolved_path) as conn:
        existing_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if existing_users > 0 and not reset:
            return {
                "seeded": False,
                "db_path": resolved_path,
                "users": existing_users,
                "suppliers": conn.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0],
                "products": conn.execute("SELECT COUNT(*) FROM products").fetchone()[0],
                "sales": conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0],
                "sale_items": conn.execute("SELECT COUNT(*) FROM sale_items").fetchone()[0],
            }

        # 1. Default users
        users_to_insert = [
            ("admin", generate_password_hash("admin123"), "admin"),
            ("cashier", generate_password_hash("cashier123"), "cashier"),
        ]
        conn.executemany(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            users_to_insert,
        )
        user_rows = conn.execute("SELECT user_id, role FROM users").fetchall()
        admin_ids = [r["user_id"] for r in user_rows if r["role"] == "admin"]
        cashier_ids = [r["user_id"] for r in user_rows if r["role"] == "cashier"]

        # 2. Suppliers
        conn.executemany(
            "INSERT INTO suppliers (name, phone, email) VALUES (?, ?, ?)",
            SUPPLIERS_DATA,
        )
        supplier_ids = [
            r["supplier_id"]
            for r in conn.execute("SELECT supplier_id FROM suppliers ORDER BY supplier_id")
        ]

        # 3. Products
        product_rows: List[Tuple[Any, ...]] = []
        for (
            name,
            category,
            unit_price,
            supplier_idx,
            stock_qty,
            reorder_level,
            expiry_profile,
        ) in PRODUCTS_CATALOG:
            expiry_str = _compute_expiry_date(expiry_profile, ref_date, rng)
            product_rows.append(
                (
                    name,
                    category,
                    round(unit_price, 2),
                    stock_qty,
                    reorder_level,
                    expiry_str,
                    supplier_ids[supplier_idx],
                )
            )

        conn.executemany(
            """
            INSERT INTO products (
                name, category, unit_price, stock_qty, reorder_level, expiry_date, supplier_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            product_rows,
        )

        products = conn.execute(
            "SELECT product_id, name, category, unit_price FROM products"
        ).fetchall()

        fast_products = [
            p
            for p in products
            if p["name"] not in ZERO_RECENT_SALES_PRODUCTS
            and p["name"] not in LOW_RECENT_SALES_PRODUCTS
        ]
        low_recent_products = [
            p for p in products if p["name"] in LOW_RECENT_SALES_PRODUCTS
        ]
        zero_recent_products = [
            p for p in products if p["name"] in ZERO_RECENT_SALES_PRODUCTS
        ]

        # Assign weighted popularity for fast products so analytics charts show clear rankings
        fast_weights = [
            3.0 if p["category"] in ("Dairy", "Produce", "Bakery") else 1.5
            for p in fast_products
        ]

        # 4. Sales & Sale Items across the past ~150 days
        # Keep ~35% of sales in the last 30 days, ~65% in 31..150 days ago
        recent_sales_target = int(num_sales * 0.35)
        older_sales_target = num_sales - recent_sales_target

        sales_schedule: List[Tuple[str, str, int, List[Tuple[int, int, float]]]] = []

        # Track how many recent sales low_recent_products appear in (cap at 1-2 units total)
        low_recent_budget = {p["product_id"]: rng.randint(1, 2) for p in low_recent_products}

        # Older sales (31 to 150 days ago): can include all products except 2 zero-ever items
        never_sold_names = {"Matcha Ceremonial Tin 50g", "Beeswax Food Wraps 3-Pack"}
        older_eligible = [p for p in products if p["name"] not in never_sold_names]
        older_weights = [
            0.6
            if p["name"] in ZERO_RECENT_SALES_PRODUCTS or p["name"] in LOW_RECENT_SALES_PRODUCTS
            else (2.8 if p["category"] in ("Dairy", "Produce", "Bakery") else 1.4)
            for p in older_eligible
        ]

        for _ in range(older_sales_target):
            sale_date, sale_time = _random_sale_timestamp(ref_date, 31, 150, rng)
            uid = rng.choice(cashier_ids) if rng.random() < 0.85 else rng.choice(admin_ids)
            item_count = rng.randint(1, 5)
            chosen_products = _weighted_sample_without_replacement(
                older_eligible, older_weights, item_count, rng
            )
            items = [
                (p["product_id"], rng.randint(1, 4), float(p["unit_price"]))
                for p in chosen_products
            ]
            sales_schedule.append((sale_date, sale_time, uid, items))

        # Recent sales (0 to 30 days ago): exclude zero_recent_products completely
        for idx in range(recent_sales_target):
            sale_date, sale_time = _random_sale_timestamp(ref_date, 0, 30, rng)
            uid = rng.choice(cashier_ids) if rng.random() < 0.88 else rng.choice(admin_ids)
            item_count = rng.randint(1, 5)
            chosen_products = _weighted_sample_without_replacement(
                fast_products, fast_weights, item_count, rng
            )
            items = [
                (p["product_id"], rng.randint(1, 4), float(p["unit_price"]))
                for p in chosen_products
            ]

            # Occasionally inject 1 unit of a low-recent-sales product until budget exhausted
            if idx % 20 == 0 and low_recent_products:
                for lp in low_recent_products:
                    if low_recent_budget[lp["product_id"]] > 0:
                        items.append((lp["product_id"], 1, float(lp["unit_price"])))
                        low_recent_budget[lp["product_id"]] -= 1
                        break

            sales_schedule.append((sale_date, sale_time, uid, items))

        # Sort chronologically for clean, realistic sale_id ordering
        sales_schedule.sort(key=lambda entry: (entry[0], entry[1]))

        total_sale_items = 0
        for sale_date, sale_time, uid, items in sales_schedule:
            total_amount = round(sum(qty * price for _, qty, price in items), 2)
            cursor = conn.execute(
                """
                INSERT INTO sales (sale_date, sale_time, user_id, total_amount)
                VALUES (?, ?, ?, ?)
                """,
                (sale_date, sale_time, uid, total_amount),
            )
            sale_id = cursor.lastrowid
            conn.executemany(
                """
                INSERT INTO sale_items (sale_id, product_id, quantity, price)
                VALUES (?, ?, ?, ?)
                """,
                [(sale_id, pid, qty, price) for pid, qty, price in items],
            )
            total_sale_items += len(items)

    return {
        "seeded": True,
        "db_path": resolved_path,
        "users": len(users_to_insert),
        "suppliers": len(SUPPLIERS_DATA),
        "products": len(PRODUCTS_CATALOG),
        "sales": len(sales_schedule),
        "sale_items": total_sale_items,
    }


def _weighted_sample_without_replacement(
    population: Sequence[Any],
    weights: Sequence[float],
    k: int,
    rng: random.Random,
) -> List[Any]:
    """Select `k` unique elements from `population` using `weights`."""
    if k >= len(population):
        return list(population)
    pool = list(population)
    pool_weights = list(weights)
    selected: List[Any] = []
    for _ in range(k):
        choice = rng.choices(pool, weights=pool_weights, k=1)[0]
        idx = pool.index(choice)
        selected.append(pool.pop(idx))
        pool_weights.pop(idx)
    return selected


if __name__ == "__main__":
    summary = seed_database(reset=True)
    print(
        f"[{datetime.now().strftime('%H:%M:%S')}] Seeded GreenLeaf database at "
        f"{summary['db_path']}: "
        f"{summary['users']} users, {summary['suppliers']} suppliers, "
        f"{summary['products']} products, {summary['sales']} sales, "
        f"{summary['sale_items']} sale_items."
    )
