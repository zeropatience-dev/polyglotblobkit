"""Chromium smoke test using the browser requirements lock and Playwright Chromium."""
import json
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
catalog=json.loads((root/'blob_filename_fix/messages.json').read_text(encoding='utf-8'))
server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(root/'web')))
thread=Thread(target=server.serve_forever,daemon=True);thread.start()
origin=f'http://127.0.0.1:{server.server_port}'
try:
    with sync_playwright() as p:
        path=os.environ.get('PBK_CHROMIUM_EXECUTABLE')
        browser=p.chromium.launch(**({'executable_path':path} if path else {}))
        page=browser.new_page()
        errors=[];requests=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('request',lambda req:requests.append((req.method,req.url)))
        page.goto(origin+'/')
        page.locator('h1').filter(has_text='Upload-Größenprüfung').wait_for()
        assert 'v0.4.0' not in page.locator('header').inner_text()
        for selector in ('#locale','#limit','#enabled','#strict-filenames','#choose-files'):
            page.keyboard.press('Tab')
            assert page.locator(selector).evaluate('el => document.activeElement === el'), selector
        assert page.locator('#choose-files').evaluate("el => getComputedStyle(el).outlineStyle") == 'solid'
        with page.expect_file_chooser() as picker:
            page.keyboard.press('Enter')
        picker.value.set_files([
            {'name':'合同_é.pdf','mimeType':'application/pdf','buffer':b'x'*5_000_000},
            {'name':'ملف_😀.pdf','mimeType':'application/pdf','buffer':b'x'*5_000_001}])
        assert page.locator('#results .ok').count()==1
        assert page.locator('#results .bad').count()==1
        assert 'ملف_😀.pdf' in page.locator('#results .bad').inner_text()
        page.locator('#locale').select_option('ar')
        assert page.locator('html').get_attribute('dir')=='rtl'
        assert 'ميغابايت' in page.locator('#results .bad').inner_text()
        page.locator('#enabled').uncheck()
        assert page.locator('#results .bad').count()==0
        assert page.locator('#results li').count()==2
        page.locator('#enabled').check()
        page.locator('#locale').select_option('en')
        assert page.locator('html').get_attribute('dir')=='ltr'
        # Actual DOM drag/drop handler via browser DataTransfer, not an OS-level drag.
        page.locator('#drop').evaluate("""el => {const dt=new DataTransfer();dt.items.add(new File([new Uint8Array(5000001)],'drop_合同.pdf'));el.dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:dt}));}""")
        assert 'drop_合同.pdf' in page.locator('#results .bad').inner_text()
        assert '5 MB' in page.locator('#results .bad').inner_text()
        page.locator('#limit').fill('6')
        assert page.locator('#results .ok').count()==1
        page.locator('#limit').fill('0')
        assert 'positive' in page.locator('#results .bad').inner_text()
        assert page.locator('#limit').get_attribute('aria-invalid') == 'true'
        assert page.locator('#limit').get_attribute('aria-describedby') == 'limit-error'
        page.locator('#limit').fill('6')
        assert page.locator('#limit').get_attribute('aria-invalid') is None

        for locale, messages in catalog.items():
            page.locator('#locale').select_option(locale)
            assert page.locator('html').get_attribute('lang') == locale
            assert page.locator('html').get_attribute('dir') == ('rtl' if locale == 'ar' else 'ltr')
            for label in page.locator('[data-msg]').all():
                assert label.inner_text() == messages[label.get_attribute('data-msg')]

        page.locator('#locale').select_option('en')
        page.locator('#enabled').uncheck()
        page.locator('#strict-filenames').check()
        names=['fixture_👩\u200d💻_e\u0301.pdf','fixture\u202e.pdf']
        page.locator('#files').set_input_files([
            {'name':name,'mimeType':'application/pdf','buffer':b'x'} for name in names])
        assert page.locator('#files').evaluate('el => Array.from(el.files, file => file.name)') == names
        assert page.locator('#results bdi').all_text_contents() == [names[0],r'fixture\u{202E}.pdf']
        assert catalog['en']['UNSAFE_UNICODE_FILENAME'] in page.locator('#results .bad').inner_text()

        mobile=browser.new_page(viewport={'width':320,'height':700},is_mobile=True,has_touch=True)
        mobile.on('pageerror',lambda e:errors.append(str(e)))
        mobile.on('request',lambda req:requests.append((req.method,req.url)))
        mobile.goto(origin+'/')
        for locale in ('de','ar'):
            mobile.locator('#locale').select_option(locale)
            mobile.locator('#strict-filenames').check()
            mobile.locator('#files').set_input_files([
                {'name':'例'*40+'_ملف.pdf','mimeType':'application/pdf','buffer':b'x'}])
            assert mobile.locator('#results li').count() == 1
            assert mobile.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
            assert mobile.locator('#choose-files').is_visible()
        assert not errors, errors
        assert all(method=='GET' and url.startswith(origin+'/') for method,url in requests),requests
        browser.close()
        print('Browser smoke passed: desktop and mobile, keyboard picker, eight catalogs, RTL, limits, strict Unicode, DOM drop, no uploads.')
finally:
    server.shutdown();server.server_close();thread.join()
