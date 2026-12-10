"""Sayfa ve temel kullanıcı akışı testleri."""
import pytest
from playwright.sync_api import Page, expect


@pytest.mark.parametrize(
    ("path", "title"), [("/", "Giriş · AutoTest Örnek Test Sitesi"), ("/contact", "İletişim · AutoTest Örnek Test Sitesi")]
)
def test_sayfa_basliklari(page: Page, path, title):
    page.goto(path)
    expect(page).to_have_title(title)


def test_girissiz_menuden_panel_girise_yonlendirir(page: Page):
    page.goto("/contact")
    page.get_by_role("link", name="Panel").click()
    # Giriş yapılmadığı için panel giriş sayfasına yönlendirir
    expect(page.get_by_role("heading", name="Giriş yap")).to_be_visible()


def test_sayfalarda_konsol_hatasi_yok(page: Page):
    errors: list[str] = []
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    for path in ("/", "/contact"):
        page.goto(path)
    assert errors == []
