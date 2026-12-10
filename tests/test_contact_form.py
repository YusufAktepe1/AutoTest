"""İletişim formu senaryoları."""
import pytest
from playwright.sync_api import Page, expect

VALID = {"Ad Soyad": "Ayşe Yılmaz", "E-posta": "ayse@ornek.test", "Mesaj": "Merhaba, bu bir deneme mesajıdır."}


def fill_and_submit(page: Page, values: dict[str, str]) -> None:
    page.goto("/contact")
    for label, value in values.items():
        page.get_by_label(label).fill(value)
    page.get_by_role("button", name="Gönder").click()


def test_gecerli_form_gonderilir(page: Page):
    fill_and_submit(page, VALID)
    expect(page.get_by_test_id("contact-success")).to_have_text("Mesajın alındı, Ayşe Yılmaz.")


@pytest.mark.parametrize(
    ("field", "value", "error_id", "message"),
    [
        ("Ad Soyad", "", "error-name", "Ad Soyad zorunludur."),
        ("E-posta", "gecersiz-adres", "error-email", "Geçerli bir e-posta adresi girin."),
        ("Mesaj", "kısa", "error-message", "Mesaj en az 10 karakter olmalıdır."),
    ],
    ids=["ad-bos", "e-posta-gecersiz", "mesaj-kisa"],
)
def test_gecersiz_alan_hata_gosterir(page: Page, field, value, error_id, message):
    fill_and_submit(page, {**VALID, field: value})
    expect(page.get_by_test_id(error_id)).to_have_text(message)
    expect(page.get_by_test_id("contact-success")).to_have_count(0)


def test_hata_sonrasi_girilen_degerler_korunur(page: Page):
    fill_and_submit(page, {**VALID, "Mesaj": "kısa"})
    expect(page.get_by_label("Ad Soyad")).to_have_value(VALID["Ad Soyad"])
    expect(page.get_by_label("E-posta")).to_have_value(VALID["E-posta"])


def test_bos_form_tum_hatalari_gosterir(page: Page):
    page.goto("/contact")
    page.get_by_role("button", name="Gönder").click()
    for error_id in ("error-name", "error-email", "error-message"):
        expect(page.get_by_test_id(error_id)).to_be_visible()
