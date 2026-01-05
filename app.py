import asyncio
import aiohttp
import datetime
from flask import Flask, render_template_string, request, jsonify
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import nest_asyncio

# 允許在 Flask 中運行非同步事件迴圈
nest_asyncio.apply()

app = Flask(__name__)

# --- 爬蟲邏輯部分 ---
BASE_URL = "https://news.mitake.com.tw/html/1/{date}/"
HEADERS = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 14_6 like Mac OS X) AppleWebKit/605.1.15"}

async def fetch_date_data(session, date_str, target_stock):
    url = BASE_URL.format(date=date_str)
    found_items = []
    try:
        async with session.get(url, headers=HEADERS, timeout=5) as resp:
            if resp.status != 200: return []
            soup = BeautifulSoup(await resp.text(), "html.parser")
            links = [urljoin(url, a['href']) for a in soup.find_all("a", href=True) if ".html" in a['href'] and "index" not in a['href']]
            
            for full_url in links:
                async with session.get(full_url, headers=HEADERS, timeout=5) as sub_resp:
                    content = await sub_resp.text(errors='ignore')
                    if target_stock in content:
                        sub_soup = BeautifulSoup(content, "html.parser")
                        title = sub_soup.find("h1").text.strip() if sub_soup.find("h1") else "無標題"
                        time_str = sub_soup.find("span", id="newsTime").text.strip() if sub_soup.find("span", id="newsTime") else date_str
                        found_items.append({"title": title, "time": time_str, "url": full_url})
            return found_items
    except: return []

# --- 網頁介面部分 (HTML/JS) ---
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="zh-TW">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>股票新聞追蹤器</title>
    <script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="bg-gray-100 min-h-screen pb-10">
    <div class="max-w-md mx-auto bg-white shadow-lg min-h-screen">
        <div class="bg-blue-600 p-6 text-white text-center">
            <h1 class="text-2xl font-bold">Mitake 股票搜尋器</h1>
            <p class="text-sm opacity-80">手機版盤後資料查詢</p>
        </div>

        <div class="p-4 space-y-4">
            <div>
                <label class="block text-sm font-medium text-gray-700">選擇日期</label>
                <input type="date" id="date" class="mt-1 block w-full rounded-md border-gray-300 shadow-sm border p-2">
            </div>
            <div>
                <label class="block text-sm font-medium text-gray-700">回推天數 (1-10)</label>
                <input type="number" id="days" value="3" max="10" min="1" class="mt-1 block w-full rounded-md border-gray-300 shadow-sm border p-2">
            </div>
            <div>
                <label class="block text-sm font-medium text-gray-700">股票名稱</label>
                <input type="text" id="stock" placeholder="例如: 台積電" class="mt-1 block w-full rounded-md border-gray-300 shadow-sm border p-2">
            </div>
            <button onclick="startSearch()" id="btn" class="w-full bg-blue-600 text-white font-bold py-3 rounded-lg hover:bg-blue-700 transition">
                開始搜尋
            </button>
        </div>

        <div id="loading" class="hidden text-center py-10">
            <div class="animate-spin rounded-full h-10 w-10 border-b-2 border-blue-600 mx-auto"></div>
            <p class="mt-2 text-gray-500">爬取中，請稍候...</p>
        </div>
        
        <div id="results" class="p-4 space-y-3"></div>
    </div>

    <script>
        async function startSearch() {
            const date = document.getElementById('date').value.replace(/-/g, '');
            const days = document.getElementById('days').value;
            const stock = document.getElementById('stock').value;
            if(!date || !stock) return alert('請填寫完整資訊');

            const btn = document.getElementById('btn');
            const loader = document.getElementById('loading');
            const resDiv = document.getElementById('results');

            btn.disabled = true;
            loader.classList.remove('hidden');
            resDiv.innerHTML = '';

            try {
                const response = await fetch('/api/search', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({date, days, stock})
                });
                const data = await response.json();
                
                if(data.length === 0) {
                    resDiv.innerHTML = '<p class="text-center text-gray-400 py-10">找不到相關資料</p>';
                } else {
                    data.forEach(item => {
                        resDiv.innerHTML += `
                            <div class="border-l-4 border-blue-500 bg-blue-50 p-4 rounded shadow-sm">
                                <div class="text-xs text-gray-500 font-mono">${item.time}</div>
                                <div class="font-bold text-gray-800 my-1">${item.title}</div>
                                <a href="${item.url}" target="_blank" class="text-blue-600 text-sm underline">查看原文連結</a>
                            </div>
                        `;
                    });
                }
            } catch (e) {
                alert('搜尋失敗，請檢查網路');
            } finally {
                btn.disabled = false;
                loader.classList.add('hidden');
            }
        }
    </script>
</body>
</html>
"""

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route('/api/search', methods=['POST'])
def api_search():
    params = request.json
    date_str = params['date']
    days = int(params['days'])
    stock = params['stock']
    
    # 建立事件迴圈執行非同步爬蟲
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    async def run_crawler():
        async with aiohttp.ClientSession() as session:
            tasks = []
            base_date = datetime.datetime.strptime(date_str, "%Y%m%d")
            for i in range(days):
                current = (base_date - datetime.timedelta(days=i)).strftime("%Y%m%d")
                tasks.append(fetch_date_data(session, current, stock))
            results = await asyncio.gather(*tasks)
            return [item for sublist in results for item in sublist]

    all_data = loop.run_until_complete(run_crawler())
    return jsonify(all_data)

if __name__ == '__main__':
    # host='0.0.0.0' 允許局域網訪問 (手機連家裡 Wi-Fi 即可測試)
    app.run(host='0.0.0.0', port=5000)