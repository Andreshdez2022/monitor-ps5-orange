import os
import sys
import time
import requests
from playwright.sync_api import sync_playwright

URL = "https://www.orange.es/dispositivos/consolas-y-videojuegos/sony/playstation-5-pro-chasis-e-blanco/3711215.html"

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
MODO_PRUEBA = os.environ.get("MODO_PRUEBA", "false").strip().lower() == "true"


def enviar_telegram(mensaje: str, captura_bytes: bytes | None = None) -> None:
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print(
            "ERROR: Faltan los secretos TELEGRAM_TOKEN o TELEGRAM_CHAT_ID en GitHub "
            "(Settings -> Secrets and variables -> Actions)."
        )
        sys.exit(1)

    base_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"

    if captura_bytes:
        try:
            resp = requests.post(
                f"{base_url}/sendPhoto",
                data={
                    "chat_id": TELEGRAM_CHAT_ID,
                    "caption": mensaje[:1024],
                },
                files={"photo": ("orange_ps5_pro.png", captura_bytes, "image/png")},
                timeout=30,
            )
            if resp.ok:
                print("Notificacion enviada por Telegram (con captura de pantalla).")
                return
            print(f"Aviso: sendPhoto devolvio {resp.status_code}: {resp.text}. Probando solo texto...")
        except Exception as e:
            print(f"Aviso al enviar foto a Telegram: {e}. Probando solo texto...")

    resp = requests.post(
        f"{base_url}/sendMessage",
        data={
            "chat_id": TELEGRAM_CHAT_ID,
            "text": mensaje,
            "disable_web_page_preview": False,
        },
        timeout=30,
    )
    if not resp.ok:
        print(f"ERROR enviando mensaje por Telegram ({resp.status_code}): {resp.text}")
        sys.exit(1)
    print("Notificacion enviada por Telegram correctamente.")


def cerrar_cookies(pagina) -> None:
    for texto in ("Aceptar todas", "Aceptar y continuar", "Aceptar"):
        try:
            boton = pagina.get_by_role("button", name=texto).first
            if boton.is_visible(timeout=1500):
                boton.click()
                pagina.wait_for_timeout(1200)
                return
        except Exception:
            pass


def abrir_navegador(p):
    args = [
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-dev-shm-usage",
    ]
    try:
        return p.chromium.launch(headless=True, channel="chrome", args=args)
    except Exception:
        return p.chromium.launch(headless=True, args=args)


def comprobar_orange():
    with sync_playwright() as p:
        navegador = abrir_navegador(p)
        contexto = navegador.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            locale="es-ES",
            timezone_id="Europe/Madrid",
            viewport={"width": 1366, "height": 900},
        )
        contexto.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        )
        pagina = contexto.new_page()

        try:
            pagina.goto(URL, wait_until="domcontentloaded", timeout=45000)
            pagina.wait_for_timeout(6000)
            cerrar_cookies(pagina)
            pagina.wait_for_timeout(1500)

            texto_visible = pagina.inner_text("body").lower()
            captura = pagina.screenshot(full_page=False)

            ficha_cargada = (
                "playstation 5 pro" in texto_visible
                and (
                    "plazos" in texto_visible
                    or "tarifa" in texto_visible
                    or "3711215" in texto_visible
                )
            )
            if not ficha_cargada:
                return "no_cargada", "No se detecto la ficha completa de PS5 Pro", captura

            aviso_agotado = "este producto no está disponible actualmente" in texto_visible
            boton_avisame = any(
                el.is_visible()
                for el in pagina.get_by_text("Avísame", exact=True).all()
            )

            if aviso_agotado or boton_avisame:
                detalles = []
                if aviso_agotado:
                    detalles.append("mensaje 'no esta disponible'")
                if boton_avisame:
                    detalles.append("boton 'Avisame'")
                return "sin_stock", ", ".join(detalles), captura

            return "disponible", "Desaparecieron el aviso de agotado y el boton 'Avisame'", captura

        except Exception as e:
            return "error", str(e), None
        finally:
            navegador.close()


def main() -> None:
    hora = time.strftime("%H:%M:%S UTC")
    print(f"[{hora}] Revisando PS5 Pro Chasis E en Orange Espana (modo_prueba={MODO_PRUEBA})...")

    estado, detalle, captura = comprobar_orange()
    print(f"[{hora}] Resultado: {estado} ({detalle})")

    if MODO_PRUEBA:
        if estado == "sin_stock":
            enviar_telegram(
                "PRUEBA CORRECTA\n\n"
                "Tu monitor en GitHub esta activo 24/7 y lee bien la web de Orange.\n"
                "Estado actual: sigue SIN STOCK.\n"
                "En cuanto haya disponibilidad te avisare aqui al instante.",
                captura,
            )
        elif estado == "disponible":
            enviar_telegram(
                "PRUEBA + POSIBLE STOCK DETECTADO!\n\n"
                f"No aparece el aviso de agotado en la PS5 Pro de Orange.\n"
                f"Entra ahora: {URL}",
                captura,
            )
        else:
            enviar_telegram(
                "PRUEBA DE TELEGRAM OK, PERO AVISO CON ORANGE\n\n"
                "Telegram funciona bien, pero Orange no cargo la ficha completa desde el servidor "
                f"({detalle}). Revisa la captura adjunta para ver que mostro la web.",
                captura,
            )
        return

    if estado == "disponible":
        enviar_telegram(
            "PS5 PRO CHASIS E DISPONIBLE EN ORANGE!\n\n"
            "El aviso de sin stock y el boton 'Avisame' han desaparecido de la ficha.\n\n"
            f"Entra ahora mismo: {URL}",
            captura,
        )
    elif estado == "sin_stock":
        print("Sigue agotada. No se envia notificacion.")
    else:
        print(f"Fallo temporal al leer la web ({detalle}). Se reintentara en la proxima revision.")


if __name__ == "__main__":
    main()
