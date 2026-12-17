#!/usr/bin/env python3
"""Source-level UI regression: no firmware, card or network required."""
from pathlib import Path
import json
import base64
import os
import shutil
from urllib.parse import quote
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'source'
FILES = ['ui-data.js', 'ui-state.js', 'ui-view.js', 'ui-pages.js', 'ui-config.js', 'ui-nav.js',
         'ui-console.js', 'ui-notifications.js', 'ui-notification-bridge.js', 'ui-dashboard.js',
         'ui-updates.js', 'ui-auth.js', 'ui-start.js']
PAGES = ['overview','electrical','outlets','events','controls','schedule','shutdown','notification',
         'network','system','clients','access','snmp','time','firmware']
SAMPLE = {
    'UPS.PowerSummary.PercentLoad': '59', 'UPS.PowerSummary.RemainingCapacity': '94',
    'UPS.PowerSummary.RunTimeToEmpty': '682', 'UPS.PowerSummary.PresentStatus.ACPresent': '1',
    'UPS.PowerSummary.PresentStatus.Charging': '1', 'UPS.PowerSummary.iModel': 'UPS Rack 1920W / 1500W',
    'UPS.PowerConverter.Input[1].Voltage': '120', 'UPS.PowerConverter.Output.Voltage': '121',
    'UPS.PowerConverter.Output.Frequency': '60', 'UPS.PowerConverter.Output.ActivePower': '1116',
    'UPS.OutletSystem.Outlet[1].PresentStatus.SwitchOnOff': '1',
    'UPS.OutletSystem.Outlet[2].PresentStatus.SwitchOnOff': '0',
}

def html():
    xml = '<GET_OBJECT>' + ''.join(f'<OBJECT name="{k}">{v}</OBJECT>' for k,v in SAMPLE.items()) + '</GET_OBJECT>'
    mock = r"""window.fetch=async function(url,opt){
      var body='',status=200;
      if(url==='/app_upload.htm')status=opt.headers.Authorization==='Basic YWRtaW46YWRtaW4='?200:401;
      else if(url==='/get_object.xml')body=opt.body==='objectName=UPS.*'?SAMPLE:'<GET_OBJECT><OBJECT name="System.Network.DHCP">0</OBJECT></GET_OBJECT>';
      else if(url==='/configuration_descriptor.xml')body='<SYSTEM_CONFIG><GROUP id="Network"><ITEM object="System.Network.DHCP" type="Boolean" access="RW"/></GROUP></SYSTEM_CONFIG>';
      else if(url==='/product.xml')body='<PRODUCT><MODEL>H910P</MODEL></PRODUCT>';
      else if(url==='/logevent.csv')body='2026-12-16,Utility power restored\n2026-12-16,Self-test completed\n';
      else status=404;
      return {ok:status===200,status:status,text:async()=>body};
    };""".replace('SAMPLE', json.dumps(xml))
    css = (SOURCE/'tailwind-compiled.css').read_text() + (SOURCE/'ui.css').read_text()
    scripts = []
    for name in FILES:
        source = (SOURCE/name).read_text()
        if name == 'ui-console.js':
            logo = quote((SOURCE/'dell-white.svg').read_text(), safe="/=:;,+-_.!~*'()")
            source += '\nU.rackImage='+json.dumps('data:image/webp;base64,'+base64.b64encode((SOURCE/'ups-rack.webp').read_bytes()).decode())+';'
            source += '\nU.embedLogo("data:image/svg+xml,' + logo + '");U.installConsole();'
        scripts.append('<script>' + source + '</script>')
    return '<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><style>'+css+'</style></head><body><main id="app"></main><script>'+mock+'</script>'+''.join(scripts)+'</body></html>'

def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or shutil.which('chromium'), args=['--no-sandbox'])
        errors = []
        for width,height in [(1600,1000),(1280,800),(390,844),(360,800)]:
            page = browser.new_page(viewport={'width':width,'height':height})
            page.on('pageerror',lambda exc:errors.append(str(exc)))
            page.set_content(html())
            page.locator('#signin-form').wait_for()
            for state in ['checking','starting','offline']:
                page.evaluate('(s)=>U.showSigninHealth(s)',state)
                assert not page.locator('#signin-form').is_visible()
                assert page.locator('#signin-health').evaluate("(el)=>getComputedStyle(el,'::before').animationName==='rotate'")
            page.evaluate("U.showSigninHealth('ready')")
            page.locator('#signin-user').fill('admin')
            page.locator('#signin-pass').fill('admin')
            page.locator('#signin-button').click()
            page.get_by_text('59%',exact=True).wait_for()
            assert page.locator('.topbar .dell-brand-logo').count()==1
            assert page.locator('#sidebar [data-page]').count()==15
            assert page.locator('.overview-outlets tbody tr').count()==3
            assert page.locator('.overview-outlets').get_by_text('UNREPORTED').count()==1
            assert page.locator('.overview-outlets').get_by_text('OFF',exact=True).count()==1
            assert page.get_by_text('11m 22s',exact=True).count()==1
            assert page.locator('.ups-rack-image').evaluate('(img)=>img.complete && img.naturalWidth>0')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'), (width,'overview overflow')
            page.evaluate("U.history.unshift({l:30,b:98,at:U.updated-15000});U.render(false)")
            assert page.locator('.history-l').count()==1 and page.locator('.history-b').count()==1
            if width==1600:
                (ROOT/'build').mkdir(exist_ok=True)
                page.screenshot(path=str(ROOT/'build'/'redesign-desktop.png'),full_page=True)
            for route in PAGES:
                if width<=850:
                    page.locator('#menu-toggle').click()
                page.locator('#sidebar [data-page="'+route+'"]').click()
                assert page.locator('#view h1').count()==1,route
                assert page.locator('#sidebar [aria-current=page]').count()==1,route
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2'),(width,route)
                if route=='firmware':
                    for field,button in [('#firmware-channel','#github-check'),('#firmware-file','#firmware-install')]:
                        f=page.locator(field).bounding_box()
                        b=page.locator(button).bounding_box()
                        assert abs(f['height']-44)<1 and abs(b['height']-44)<1,(width,field,f,b)
                        if width>650:
                            assert abs(f['y']-b['y'])<1 and b['x']-f['x']-f['width']>=15,(width,field,f,b)
                        else:
                            assert b['y']-f['y']-f['height']>=11,(width,field,f,b)
            page.locator('#lock-interface').click()
            page.locator('#signin-form').wait_for()
            assert page.locator('#sidebar').count()==0
            page.close()
        assert not errors, errors
        browser.close()
    print('PASS: desktop/mobile layouts, exact embedded Dell logo, live overview, unavailable outlet state, history, all 15 management routes, session lock')

if __name__=='__main__':
    run()
