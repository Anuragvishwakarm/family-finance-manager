"""
The starting list every new household gets (design 2.6): Indian household
categories with a sensible Regular / Extra default, and common payment methods.
"""

from .models import Category, Kind, Nature, PaymentMethod

R, X = Nature.REGULAR, Nature.EXTRA

# Home projects (Phase 10) post their payments here by default.
HOME_MAINTENANCE = [
    "Repairs",
    "Painting",
    "Plumbing",
    "Electrical",
    "Carpentry and furniture",
    "Waterproofing",
    "Construction and renovation",
]

# (name, icon, colour, nature, [subcategories], is_system)
EXPENSE_TREE = [
    (
        "Groceries",
        "shopping-basket",
        "#16A34A",
        R,
        ["Monthly ration", "Milk and dairy", "Vegetables and fruits", "Household supplies"],
        False,
    ),
    (
        "Housing",
        "house",
        "#0F766E",
        R,
        ["Rent", "Society maintenance", "Repairs", "Property tax"],
        False,
    ),
    (
        "Home maintenance",
        "hammer",
        "#B45309",
        X,
        HOME_MAINTENANCE,
        False,
    ),
    (
        "Utilities",
        "plug-zap",
        "#0891B2",
        R,
        ["Electricity", "Water", "Gas / LPG", "Mobile recharge", "Internet", "DTH / Cable"],
        False,
    ),
    (
        "Transport",
        "car",
        "#2563EB",
        R,
        ["Fuel", "Auto / Cab", "Metro / Bus / Train", "Vehicle service", "Parking and tolls"],
        False,
    ),
    (
        "Education",
        "graduation-cap",
        "#7C3AED",
        R,
        ["School / College fees", "Tuition", "Books and stationery", "Courses"],
        False,
    ),
    (
        "Health",
        "heart-pulse",
        "#DC2626",
        R,
        ["Doctor", "Medicines", "Tests and scans", "Health insurance"],
        False,
    ),
    ("Domestic help", "hand-helping", "#9333EA", R, ["Maid", "Cook", "Driver"], False),
    ("Insurance", "shield", "#475569", R, ["Life insurance", "Vehicle insurance"], False),
    (
        "Food and dining",
        "utensils",
        "#EA580C",
        X,
        ["Restaurants", "Food delivery", "Sweets and snacks"],
        False,
    ),
    (
        "Shopping",
        "shopping-bag",
        "#DB2777",
        X,
        ["Clothes", "Electronics", "Home and kitchen"],
        False,
    ),
    (
        "Festivals and gifts",
        "gift",
        "#D97706",
        X,
        ["Festivals", "Gifts", "Puja and donations"],
        False,
    ),
    (
        "Entertainment",
        "clapperboard",
        "#C026D3",
        X,
        ["Movies and outings", "Subscriptions (OTT)"],
        False,
    ),
    ("Travel", "plane", "#0284C7", X, ["Trips and hotels", "Tickets"], False),
    ("Personal care", "sparkles", "#E11D48", R, ["Salon", "Toiletries"], False),
    ("Loan interest", "landmark", "#64748B", R, [], True),
    ("Bank charges", "receipt-indian-rupee", "#64748B", R, [], True),
    ("Other", "circle-ellipsis", "#6B7280", X, [], False),
]

INCOME_LIST = [
    ("Salary", "briefcase", "#0F766E"),
    ("Business", "store", "#2563EB"),
    ("Freelancing", "laptop", "#7C3AED"),
    ("Rental income", "key-round", "#D97706"),
    ("Interest and dividends", "percent", "#16A34A"),
    ("Other income", "circle-ellipsis", "#6B7280"),
]

PAYMENT_METHODS = [
    (PaymentMethod.Type.CASH, "Cash"),
    (PaymentMethod.Type.UPI, "UPI"),
    (PaymentMethod.Type.DEBIT_CARD, "Debit card"),
    (PaymentMethod.Type.CREDIT_CARD, "Credit card"),
    (PaymentMethod.Type.NET_BANKING, "Net banking"),
]


def seed_defaults(
    household_id, created_by_id=None, *, category_model=Category, method_model=PaymentMethod
):
    """Copy the defaults into a household. Needs the household's tenant context."""
    order = 0
    for name, icon, colour, nature, children, is_system in EXPENSE_TREE:
        order += 10
        parent = category_model.objects.create(
            household_id=household_id,
            kind=Kind.EXPENSE,
            name=name,
            icon=icon,
            colour=colour,
            default_nature=nature,
            sort_order=order,
            is_system=is_system,
            created_by_id=created_by_id,
        )
        for i, child in enumerate(children):
            category_model.objects.create(
                household_id=household_id,
                parent=parent,
                kind=Kind.EXPENSE,
                name=child,
                default_nature=nature,
                sort_order=i * 10,
                created_by_id=created_by_id,
            )
    for i, (name, icon, colour) in enumerate(INCOME_LIST):
        category_model.objects.create(
            household_id=household_id,
            kind=Kind.INCOME,
            name=name,
            icon=icon,
            colour=colour,
            sort_order=(i + 1) * 10,
            created_by_id=created_by_id,
        )
    for i, (type_, label) in enumerate(PAYMENT_METHODS):
        method_model.objects.create(
            household_id=household_id,
            type=type_,
            label=label,
            sort_order=(i + 1) * 10,
            created_by_id=created_by_id,
        )
