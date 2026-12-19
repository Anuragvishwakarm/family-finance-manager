"""
The list of permission "switches" and the three default roles (design part 3).

A permission is a small named switch such as "expense.add". A role is a saved
bundle of switches. Every new household gets the three roles below; the
Household Admin can later change them or override single switches per member.
"""

PERMISSIONS: list[tuple[str, str, str]] = [
    # (code, module, description)
    ("household.view", "household", "See household name and settings"),
    ("household.manage", "household", "Change settings, financial year, privacy; delete"),
    ("member.view", "member", "See the member list"),
    ("member.invite", "member", "Invite new members"),
    ("member.remove", "member", "Remove members"),
    ("member.permissions", "member", "Change member roles and permissions"),
    ("people.manage", "member", "Manage family people without logins"),
    ("dashboard.view", "dashboard", "See the dashboard"),
    ("income.view", "income", "See income"),
    ("income.add", "income", "Add income"),
    ("income.edit_own", "income", "Edit and void own income entries"),
    ("income.edit_any", "income", "Edit and void anyone's income entries"),
    ("expense.view", "expense", "See expenses"),
    ("expense.add", "expense", "Add expenses"),
    ("expense.edit_own", "expense", "Edit and void own expenses"),
    ("expense.edit_any", "expense", "Edit and void anyone's expenses"),
    ("expense.view_personal_others", "expense", "See other members' personal expenses"),
    ("category.manage", "catalog", "Manage categories"),
    ("payment_method.manage", "catalog", "Manage payment methods"),
    ("bill.view", "bill", "See bills"),
    ("bill.pay", "bill", "Mark bills as paid"),
    ("bill.manage", "bill", "Create, edit and cancel bills"),
    ("loan.view", "loan", "See loans and EMIs"),
    ("loan.pay", "loan", "Record EMI payments"),
    ("loan.manage", "loan", "Create, prepay, change rate, close loans"),
    ("account.view", "account", "See money accounts and balances"),
    ("account.manage", "account", "Add and change accounts, record transfers"),
    ("budget.view", "budget", "See budgets"),
    ("budget.manage", "budget", "Create and change budgets"),
    ("project.view", "project", "See home projects"),
    ("project.manage", "project", "Create projects and record payments"),
    ("support.view", "support", "See family support transfers"),
    ("support.add", "support", "Record a family support transfer"),
    ("support.confirm", "support", "Confirm receipt of a transfer"),
    ("support.manage", "support", "Manage contributors, edit any, cancel"),
    ("recurring.manage", "recurring", "Create and change recurring rules"),
    ("recurring.confirm", "recurring", "Confirm upcoming recurring items"),
    ("report.view", "report", "See reports"),
    ("report.export", "report", "Export reports"),
    ("audit.view", "audit", "See the household activity log"),
    ("subscription.view", "subscription", "See the plan"),
    ("subscription.manage", "subscription", "Change the plan"),
    ("support_access.grant", "platform", "Grant time-limited support access"),
]

ALL_CODES = [code for code, _, _ in PERMISSIONS]

ADMIN = "admin"
MEMBER = "member"
VIEWER = "viewer"

ROLE_TEMPLATES: dict[str, dict] = {
    ADMIN: {"name": "Household Admin", "permissions": ALL_CODES},
    MEMBER: {
        "name": "Family Member",
        "permissions": [
            "household.view",
            "member.view",
            "dashboard.view",
            "income.view",
            "income.add",
            "income.edit_own",
            "expense.view",
            "expense.add",
            "expense.edit_own",
            "bill.view",
            "bill.pay",
            "loan.view",
            "account.view",
            "budget.view",
            "project.view",
            "support.view",
            "support.add",
            "support.confirm",
            "recurring.confirm",
            "report.view",
            "report.export",
        ],
    },
    VIEWER: {
        "name": "Viewer",
        "permissions": [
            "household.view",
            "member.view",
            "dashboard.view",
            "income.view",
            "expense.view",
            "bill.view",
            "loan.view",
            "account.view",
            "budget.view",
            "project.view",
            "support.view",
            "report.view",
        ],
    },
}


def sync_permissions(sender=None, using="default", apps=None, **kwargs):
    """
    Make the permissions table match PERMISSIONS. Runs after every migrate,
    so adding a new switch here is all a developer needs to do.
    """
    from .models import Permission

    for code, module, description in PERMISSIONS:
        Permission.objects.using(using).update_or_create(
            code=code, defaults={"module": module, "description": description}
        )
