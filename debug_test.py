import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        page = await browser.new_page()
        await page.goto('http://localhost:8080')
        
        await page.click('text=数字孪生')
        await page.wait_for_timeout(3000)
        
        result = await page.evaluate('''
            (function() {
                const slider = document.getElementById('twin-aerogel');
                const val = document.getElementById('twin-aerogel-val');
                
                if (!slider) return 'Slider not found';
                if (!val) return 'Value display not found';
                
                console.log('Slider found:', slider);
                console.log('Initial value:', val.textContent);
                
                slider.value = '65';
                slider.dispatchEvent(new Event('input', { bubbles: true }));
                slider.dispatchEvent(new Event('change', { bubbles: true }));
                
                return val.textContent;
            })()
        ''')
        
        print(f'Result after setting value: {result}')
        
        await page.wait_for_timeout(2000)
        await browser.close()

asyncio.run(main())
