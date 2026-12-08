"""Test réel de la page Soleil de l'aperçu, depuis GitHub (accès aux vrais serveurs d'images).
Ouvre la page, passe chaque canal en direct, note la légende et les requêtes d'images en échec, puis teste
l'animation LASCO C3. Sortie : journal du workflow et diagnostic/soleil_reel.png."""
import asyncio
from playwright.async_api import async_playwright

URL = "https://rom1cmoi.github.io/veille-cig-france/apercu/soleil.html?v=diag"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await (await b.new_context(viewport={"width": 1280, "height": 900})).new_page()
        echecs, erreurs = [], []
        pg.on("requestfailed", lambda r: echecs.append(f"{r.url[:140]} -> {r.failure}"))
        pg.on("response", lambda r: echecs.append(f"HTTP {r.status} {r.url[:140]}") if r.status >= 400 else None)
        pg.on("pageerror", lambda e: erreurs.append(str(e)))
        pg.on("console", lambda m: erreurs.append(m.text) if m.type == "error" else None)
        await pg.goto(URL, wait_until="networkidle")
        await pg.wait_for_timeout(4000)
        print("VERSION lecteur nouveau :", await pg.evaluate("typeof listeLasco!=='undefined'"))
        for c in ["193", "94", "171", "304", "HMI", "C2", "C3"]:
            await pg.click(f'#ch button[data-c="{c}"]')
            await pg.wait_for_timeout(5000)
            ok = await pg.evaluate("(()=>{const i=document.getElementById('sun');return i.complete&&i.naturalWidth>0})()")
            print(f"DIRECT {c}: image chargée={ok} | src={(await pg.get_attribute('#sun', 'src'))[:110]} | légende={await pg.text_content('#stamp')}")
        await pg.click('#mode button[data-m="h72"]')
        await pg.wait_for_timeout(25000)
        print("ANIMATION C3 :", await pg.text_content("#stamp"))
        await pg.click('#mode button[data-m="live"]')
        await pg.wait_for_timeout(5000)
        print("RETOUR DIRECT :", await pg.text_content("#stamp"))
        await pg.screenshot(path="diagnostic/soleil_reel.png")
        print("ÉCHECS :", echecs[:25])
        print("ERREURS :", erreurs[:10])
        await b.close()

asyncio.run(main())
