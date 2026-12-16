"""Real browser regression for the native host preview; never contacts an NMC."""
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ROUTES = ["properties","measurements","outlets","events","system-log","control","schedule","shutdown","email","network","system","applications","access","snmp","time","firmware"]

def main():
    port = 18760
    process = subprocess.Popen([str(ROOT/"build/openh910p-sim"),"--port",str(port)],cwd=ROOT,stdout=subprocess.DEVNULL)
    try:
        url=f"http://127.0.0.1:{port}/"
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError("Host simulator exited")
            try:
                with urllib.request.urlopen(url+"api/v1/health",timeout=1) as r:
                    if r.status==200:break
            except OSError:time.sleep(.05)
        else:raise RuntimeError("Host simulator not ready")
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or shutil.which("chromium"),args=["--no-sandbox"])
            errors=[]
            for width,height in [(1672,941),(1280,800),(390,844),(360,800)]:
                page=browser.new_page(viewport={"width":width,"height":height})
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(url)
                page.locator("#view h1").wait_for()
                assert page.locator(".dell-logo").evaluate("(img)=>img.complete&&img.naturalWidth>0")
                assert page.locator(".rack-illustration").evaluate("(img)=>img.complete&&img.naturalWidth>0")
                assert page.locator("#navigation a").count()==len(ROUTES)
                for route in ROUTES:
                    if route!="properties":
                        if width<=850:page.locator("#menu").click()
                        page.locator(f'#navigation a[data-page="{route}"]').click()
                        page.locator(f'#navigation a[data-page="{route}"][aria-current="page"]').wait_for(state="attached")
                        page.wait_for_function("()=>!document.querySelector('#refresh').disabled && !!document.querySelector('#view h1')")
                    assert page.locator("#view h1").count()==1,(width,route)
                    assert page.locator("#view h1").inner_text()!="Management service unavailable"
                    assert page.locator("#view .notice").filter(has_text="Unable to load this management page").count()==0,(width,route)
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2"),(width,route,page.evaluate("document.documentElement.scrollWidth"))
                    if width==1672 and route in ["properties","network","email","firmware"]:
                        page.screenshot(path=str(ROOT/"build"/f"console-{route}.png"),full_page=True)
                page.close()
            assert not errors,errors
            browser.close()
        print("PASS: 16 native console routes at 4 desktop/mobile viewport sizes, preserved images, no JS errors or document overflow")
    finally:
        process.terminate()
        process.wait(timeout=5)

if __name__=="__main__":
    main()
