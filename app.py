import asyncio
import aiohttp
import datetime
from flask import Flask, render_template_string, request, jsonify
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import nest_asyncio

nest_asyncio.apply()

app = Flask(__name__)

BASE_URL = "https://news.mitake.com.tw/html/1/{date}/"
# 強化偽裝 Header，讓伺服器以為是真正的 iPhone 在訪問
HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7"
}

async def fetch_date_data(session, date_str, target_stock):
    url = BASE_URL.format(date=date_str)
    found_items = []
    try:
        # 增加逾時時間到 20 秒
        async with session.get(url, headers=HEADERS, timeout=20) as resp:
            if resp.status != 200:
                print(f"[{date_str}] 狀態碼錯誤: {resp.status}")
                return []
            
            html = await resp.text()
            soup = BeautifulSoup(html, "html.parser")
            links = [urljoin(url, a['href']) for a in soup.find_all("a", href=True) 
                     if ".html" in a['href'] and "index" not in a['href']]
            
            for full_url in links:
                try:
                    async with session.get(full_url, headers=HEADERS, timeout=15) as sub_resp:
                        if sub_resp.status == 200:
                            content = await sub_resp.text(errors='ignore')
                            if target_stock in content:
                                sub_soup = BeautifulSoup(content, "html.parser")
                                title = sub_soup.find("h1").text.strip() if sub_soup.find("h1") else "無標題"
                                time_tag = sub_soup.find("span", id="newsTime")
                                time_str = time_tag.text.strip() if time_tag else date_str
                                found_items.append({"title": title, "time": time_str, "url": full_url})
                except:
                    continue
                await asyncio.sleep(0.3) # 稍微停頓避免被鎖
            return found_items
    except Exception as e:
        print(f"[{date_str}] 連線錯誤: {str(e)}")
        return []

# --- HTML 介面不變 (略) ---
# ... (請保留原本的 HTML_TEMPLATE) ...

@app.route('/api/search', methods=['POST'])
async def api_search():
    try:
        params = request.json
        date_str = params['date']
        days = int(params['days'])
        stock = params['stock']
        
        async with aiohttp.ClientSession() as session:
            tasks = []
            base_date = datetime.datetime.strptime(date_str, "%Y%m%d")
            for i in range(days):
                current = (base_date - datetime.timedelta(days=i)).strftime("%Y%m%d")
                tasks.append(fetch_date_data(session, current, stock))
            
            results = await asyncio.gather(*tasks)
            all_data = [item for sublist in results for item in sublist]
            return jsonify(all_data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)