# ruff: noqa: E501  (help text: long keyword lines are easier to edit)
"""
Help answers for the in-app assistant, in plain words.

Each topic: a short title, the words people use when asking (English and
common Hinglish), the answer, and the page it links to (relative to the
household, "" = Dashboard). `permission` hides a topic from people who
cannot open that page. Keep answers short: 2 to 5 sentences.
"""

TOPICS: list[dict] = [
    {
        "id": "add-expense",
        "title": "Add an expense",
        "keywords": "add expense spend spent kharcha kharch record payment paid buy bought new entry",
        "answer": "Press **Add expense** at the top of any page. Type the amount, pick a "
        'category and the date. "Paid with" (UPI, cash, card) and the notes under '
        '"More details" are optional. Press Save and it shows up on Expenses, the '
        "Dashboard and your budgets straight away.",
        "link": "/expenses",
        "permission": "expense.add",
    },
    {
        "id": "add-income",
        "title": "Add income",
        "keywords": "add income salary salaries earning received money credit aamdani kamai bonus rent received",
        "answer": "Open **Income** and press **Add income**. Enter the amount, pick a "
        "category such as Salary, and the date. Income counts in the month of its date.",
        "link": "/income",
        "permission": "income.add",
    },
    {
        "id": "edit-entry",
        "title": "Edit or remove an entry",
        "keywords": "edit change wrong mistake delete remove void undo correct entry transaction expense income galat",
        "answer": "Open **Transactions** (or Income / Expenses), press the entry and choose "
        "Edit to fix it. To take a wrong entry out, choose **Void**: it stops counting in "
        "totals but stays in the history, so nothing is lost by mistake.",
        "link": "/transactions",
        "permission": "dashboard.view",
    },
    {
        "id": "transactions",
        "title": "See all transactions",
        "keywords": "transactions list history search filter find month all entries statement",
        "answer": "**Transactions** lists every income and expense. Use the filters to pick "
        "a month, a category, a person or a type, or search by note.",
        "link": "/transactions",
        "permission": "dashboard.view",
    },
    {
        "id": "categories",
        "title": "Categories",
        "keywords": "category categories new category subcategory groceries rename add category type",
        "answer": "Open **Categories** to add your own categories and sub-categories or "
        "rename them. Categories already used can be turned off instead of deleted, so "
        "old entries keep their names.",
        "link": "/categories",
        "permission": "household.view",
    },
    {
        "id": "dashboard",
        "title": "Read the Dashboard",
        "keywords": "dashboard overview summary savings net month chart total",
        "answer": "The **Dashboard** shows this month's income, spending and savings, "
        "compared with last month, where the money went by category, your budget and "
        "what is coming up next.",
        "link": "",
        "permission": "household.view",
    },
    {
        "id": "budgets",
        "title": "Set a budget",
        "keywords": "budget limit monthly budget overspend over budget alert spending limit",
        "answer": "Open **Budgets**, pick the month and set an amount for the whole month "
        "and/or for each category. The bars fill up as you spend, and you get an alert at "
        "80% and when you go over.",
        "link": "/budgets",
        "permission": "budget.view",
    },
    {
        "id": "bills",
        "title": "Bills and due dates",
        "keywords": "bill bills electricity wifi internet mobile recharge gas water due date reminder pay bill bijli",
        "answer": "Open **Bills** and add each bill you pay regularly (electricity, Wi-Fi, "
        "mobile) with its due day. Each month the bill appears with its due date and you "
        "get a reminder. Press **Pay** when you pay it: the expense is recorded for you.",
        "link": "/bills",
        "permission": "bill.view",
    },
    {
        "id": "recurring",
        "title": "Repeating payments",
        "keywords": "repeating recurring every month monthly automatic sip maid salary milk subscription rent",
        "answer": "Open **Repeating** to add something that happens every week or month "
        '(maid\'s salary, milk, SIP, rent). It shows up in "Coming up" before it is due; '
        "press **Confirm** to record it or **Skip** for that time. You can pause or stop it any time.",
        "link": "/recurring",
        "permission": "recurring.confirm",
    },
    {
        "id": "loans",
        "title": "Loans and EMI",
        "keywords": "loan emi home loan car loan personal loan interest principal prepay schedule outstanding",
        "answer": "Open **Loans & EMI** and add the loan with its amount, interest rate and "
        "months. The app makes the EMI schedule. Each time you pay, press **Pay EMI**: the "
        "interest counts as an expense and the principal lowers what you owe. You can also "
        "record a part-prepayment or a rate change.",
        "link": "/loans",
        "permission": "loan.view",
    },
    {
        "id": "projects",
        "title": "Home projects",
        "keywords": "project renovation repair construction home project painting kitchen wedding plan cost",
        "answer": "Use **Home projects** for bigger jobs like a renovation. Add a budget, "
        "cost lines and milestones, then record each payment against the project to see "
        "spent vs planned.",
        "link": "/projects",
        "permission": "project.view",
    },
    {
        "id": "support",
        "title": "Family support",
        "keywords": "family support parents send sent money mummy papa maa relatives help received paise bheje bhejna",
        "answer": "**Family support** tracks money you send to family (for example to "
        "parents) and money you receive from them. Money sent counts when it is sent; money "
        "received counts when you confirm it arrived.",
        "link": "/support",
        "permission": "support.view",
    },
    {
        "id": "reports",
        "title": "Reports and downloads",
        "keywords": "report reports download export excel pdf csv print tax yearly monthly statement",
        "answer": "Open **Reports**, pick a report (monthly summary, category spending, cash "
        "flow, loans and more) and the dates. You can download it as Excel, PDF or CSV.",
        "link": "/reports",
        "permission": "report.view",
    },
    {
        "id": "invite",
        "title": "Invite a family member",
        "keywords": "invite add member wife husband son daughter family member join share access email",
        "answer": "Open **Members** and press **Invite member**. Type their email and pick a "
        "role: Admin (everything), Member (add and see entries) or Viewer (only look). They "
        "get an email with a link to join.",
        "link": "/members",
        "permission": "member.view",
    },
    {
        "id": "roles",
        "title": "Roles and permissions",
        "keywords": "role roles permission permissions access allow block viewer admin member restrict hide",
        "answer": "Open **Roles** to see what each role can do, change it, or make your own "
        "role. On **Members** you can also switch single permissions on or off for one person.",
        "link": "/roles",
        "permission": "member.permissions",
    },
    {
        "id": "people",
        "title": "Family people",
        "keywords": "family people person child kids parents without login who paid paid by",
        "answer": "**Family people** are family members who don't log in, such as children "
        "or parents. Add them so you can mark who an expense was for or who paid.",
        "link": "/people",
        "permission": "household.view",
    },
    {
        "id": "activity",
        "title": "Activity log",
        "keywords": "activity log history who changed edited deleted audit track changes did kisne",
        "answer": "**Activity** shows who did what and when: added, edited or voided "
        "entries, changed members, settings and more. Nobody can edit this log.",
        "link": "/activity",
        "permission": "audit.view",
    },
    {
        "id": "notifications",
        "title": "Reminders and notifications",
        "keywords": "notification notifications reminder email alert bell stop emails turn off",
        "answer": "The bell at the top shows your reminders. In **Settings → My "
        "notifications** you choose, for each kind of reminder, whether you get it in the "
        "app, by email, or both.",
        "link": "/settings",
        "permission": "household.view",
    },
    {
        "id": "plans",
        "title": "Plans and upgrading to Premium",
        "keywords": "premium upgrade plan pricing price paid free limit subscription renew payment cost",
        "answer": "Open **Plans & pricing** to compare Free and Premium. A household Admin "
        "presses **Upgrade to Premium**, pays by UPI or bank transfer as shown, and types the "
        "payment reference. Premium starts as soon as the team confirms the payment.",
        "link": "/plans",
        "permission": "household.view",
    },
    {
        "id": "password",
        "title": "Change my password or profile",
        "keywords": "password change password forgot reset profile name phone my account login",
        "answer": "Open **My profile** from the account menu (top right) to change your name "
        "or password (**Change password** needs your current one). If you can't log in at "
        "all, contact the app's support team.",
        "link": "/profile",
        "permission": None,
    },
    {
        "id": "privacy",
        "title": "Download or delete our data",
        "keywords": "privacy data download all data delete account delete household close remove my data",
        "answer": "In **Settings → Your household's data**, an Admin can download all "
        "household data as a ZIP, or ask to delete the household. Deletion waits 30 days so "
        "it can be cancelled. Your own data and account are under **My profile → Your data "
        "and account**.",
        "link": "/settings",
        "permission": "household.view",
    },
    {
        "id": "settings",
        "title": "Household settings",
        "keywords": "settings currency financial year april timezone household name rename",
        "answer": "In **Settings** an Admin can rename the household and set the financial "
        "year start (April by default) and the time zone. Amounts are always in rupees.",
        "link": "/settings",
        "permission": "household.view",
    },
    {
        "id": "security",
        "title": "Is our data safe?",
        "keywords": "safe secure security privacy who can see data other families hacker",
        "answer": "Each family's data is kept apart from every other family's, even at the "
        "database level. Only your household's members see it, and the app's staff can look "
        "inside only if your Admin allows it, read-only and for a limited time.",
        "link": "/settings",
        "permission": None,
    },
]

BY_ID = {t["id"]: t for t in TOPICS}
