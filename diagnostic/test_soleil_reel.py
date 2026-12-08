"""Test réel : le disque du Soleil est-il visible (pas noir) au premier affichage, puis après chaque canal ?
Mesure la luminosité moyenne de la zone du disque sur une capture. Sortie : journal + diagnostic/disque_*.png."""
import asyncio, io
from PIL import Image, ImageStat
from playwright.async_api import async_playwright

PAGE = "https://rom1cmoi.github.io/veille-cig-france/apercu/soleil.html?v=diag3"
ETAT = """(()=>{const i=document.getElementById('sun'),c=document.getElementById('anim'),cs=getComputedStyle(i);
 return {src:(i.currentSrc||i.src||'').slice(-40),charge:i.complete&&i.naturalWidth>0,taille:i.naturalWidth,
 img_display:cs.display,img_hidden:i.hidden,img_opacite:cs.opacity,canevas_hidden:c?c.hidden:null,mode:typeof mode!=='undefined'?mode:null,
 legende:document.getElementById('stamp').textContent.slice(0,90)}})()"""


async def lum(pg, nom):
    el = await pg.query_selector("#disk")
    png = await el.screenshot()
    im = Image.open(io.BytesIO(png)).convert("L")
    w, h = im.size
    centre = im.crop((w // 4, h // 4, 3 * w // 4, 3 * h // 4))
    Image.open(io.BytesIO(png)).save(f"diagnostic/disque_{nom}.png")
    return round(ImageStat.Stat(centre).mean[0], 1)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await (await b.new_context(viewport={"width": 1600, "height": 1000})).new_page()
        await pg.goto(PAGE, wait_until="load")
        await pg.wait_for_timeout(6000)
        print("PREMIER", await pg.evaluate(ETAT), "luminosité centre :", await lum(pg, "premier"))
        for c in ["94", "193", "304", "C3"]:
            await pg.click(f'#ch button[data-c="{c}"]'); await pg.wait_for_timeout(5000)
            print("CANAL", c, await pg.evaluate(ETAT), "luminosité centre :", await lum(pg, c))
        await b.close()

asyncio.run(main())
