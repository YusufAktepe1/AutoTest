"""Demo uygulamanın test kullanıcıları.

Bunlar yalnızca yerel demo uygulama için uydurulmuş test değerleridir;
gerçek bir hizmette kullanılmaz.
"""

DEMO_USERS: dict[str, str] = {
    "demo@autotest.test": "Demo-Parola-123",
}

DEMO_EMAIL = "demo@autotest.test"
DEMO_PASSWORD = DEMO_USERS[DEMO_EMAIL]
