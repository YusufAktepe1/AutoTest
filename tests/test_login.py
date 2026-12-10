"""Giriş senaryoları."""
import re

import pytest
from playwright.sync_api import Page, expect

from demo_app.seed import DEMO_EMAIL, DEMO_PASSWORD


def login(page: Page, email: str, password: str) -> None:
    page.goto("/")
    page.get_by_label("E-posta").fill(email)
    page.get_by_label("Parola").fill(password)
    page.get_by_role("button", name="Giriş").click()


def test_basarili_giris_panele_yonlendirir(page: Page):
    login(page, DEMO_EMAIL, DEMO_PASSWORD)
    expect(page).to_have_url(re.compile(r"/dashboard$"))
    expect(page.get_by_test_id("welcome")).to_contain_text(DEMO_EMAIL)


def test_e_posta_buyuk_harf_duyarsizdir(page: Page):
    login(page, DEMO_EMAIL.upper(), DEMO_PASSWORD)
    expect(page.get_by_test_id("welcome")).to_be_visible()


@pytest.mark.parametrize(
    ("email", "password", "message"),
    [
        (DEMO_EMAIL, "yanlis-parola", "E-posta veya parola hatalı."),
        ("yok@autotest.test", DEMO_PASSWORD, "E-posta veya parola hatalı."),
        ("", "", "E-posta ve parola zorunludur."),
    ],
    ids=["yanlis-parola", "bilinmeyen-kullanici", "bos-alanlar"],
)
def test_hatali_giris_hata_mesaji_gosterir(page: Page, email, password, message):
    login(page, email, password)
    expect(page.get_by_test_id("login-error")).to_have_text(message)
    expect(page.get_by_test_id("welcome")).to_have_count(0)


def test_hatali_giriste_e_posta_korunur(page: Page):
    login(page, DEMO_EMAIL, "yanlis-parola")
    expect(page.get_by_label("E-posta")).to_have_value(DEMO_EMAIL)
    expect(page.get_by_label("Parola")).to_have_value("")


def test_cikis_giris_sayfasina_dondurur(page: Page):
    login(page, DEMO_EMAIL, DEMO_PASSWORD)
    page.get_by_test_id("logout").click()
    expect(page.get_by_role("heading", name="Giriş yap")).to_be_visible()
    page.goto("/dashboard")
    expect(page.get_by_role("heading", name="Giriş yap")).to_be_visible()


def test_panel_giris_olmadan_acilamaz(page: Page):
    page.goto("/dashboard")
    expect(page.get_by_role("heading", name="Giriş yap")).to_be_visible()
