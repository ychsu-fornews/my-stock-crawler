import asyncio
import aiohttp
import datetime
import os
from flask import Flask, render_template_string, request, jsonify
from bs4 import BeautifulSoup
from urllib.parse import urljoin

app = Flask(__name__)

# 手機版網頁介面
HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>股票新聞搜尋</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body { font-family: sans-serif; margin: 20px; background-color: #f0f2f5; }
        .container { max-width: 600px; margin: auto; background: white; padding: 20px; border-radius: 10px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
        h2 { color: #1a73e8; text-align: center; }
        input, button { width: 100%; padding: 12px; margin: 8px 0; border: 1px solid #ddd; border-radius: 5px; box-sizing: border-box; }
        button { background-color: #1a73e8; color: white; border: none; font-weight: bold; cursor: pointer; }
        .news-item { padding: 10px; border-bottom: 1px solid #eee; margin-top: 10px; }
        .news-item a { text-decoration: none; color: #1a73e8; font-weight: bold; }
    </style>
</head>
<body>
    <div class="container">
        <h2>股票新聞搜尋</h2>
        <input type="text" id="stock" placeholder="輸入股名 (例: 台積電)">
        <input type="text" id="date" placeholder="日期 (YYYYMMDD)" value="{{ today }}">
        <input type="number" id="days" value="1">
        <button onclick="search()">開始搜尋</button>
        <div id="results"></div>
    </div>
    <script>
        async function search() {
            const resDiv = document.getElementById('results');
            resDiv.innerHTML = "搜尋中...";
            try {
                const resp = await fetch('/api/search', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        stock: document.getElementById('stock').value,
                        date: document.getElementById('date').value,
                        days: document.getElementById('days').value
                    })
                });
                const data = await resp.json();
                resDiv.innerHTML = data.length ? data.map(item => `
                    <div class="news-item">
                        <a href="${item.url}" target="_blank">${item.title}</a><br>
                        <small>${item.time}</small>
                    </div>
                `).join('') : "查無結果";
            } catch(e) { resDiv.innerHTML = "搜尋出錯，請檢查連線"; }
        }
    </script>
</body>
</html>
"""

BASE_URL = "https://news.mitake.com.tw/html/1/{date}/"
HEADERS = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, Gecko) Version/17.0 Mobile/15E148 Safari/604.1"}

async def fetch_data(session, date_str, target):
    url = BASE_URL.format(date=date_str)
    try:
        async with session.get(url, headers=HEADERS, timeout=10) as resp:
            if resp.status != 200: return []
            soup = BeautifulSoup(await resp.text(), "html.parser")
            links = [urljoin(url, a['href']) for a in soup.find_all("a", href=True) if ".html" in a['href']]
            results = []
            for l in links:
                async with session.get(l, headers=HEADERS, timeout=10) as r:
                    txt = await r.text(errors='ignore')
                    if target in txt:
                        s = BeautifulSoup(txt, "html.parser")
                        results.append({"title": s.find("h1").text.strip() if s.find("h1") else "新聞", "url": l, "time": date_str})
            return results
    except: return []

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE, today=datetime.datetime.now().strftime("%Y%m%d"))

@app.route('/api/search', methods=['POST'])
async def api_search():
    data = request.json
    async with aiohttp.ClientSession() as session:
        tasks = []
        base = datetime.datetime.strptime(data['date'], "%Y%m%d")
        for i in range(int(data['days'])):
            d = (base - datetime.timedelta(days=i)).strftime("%Y%m%d")
            tasks.append(fetch_data(session, d, data['stock']))
        res = await asyncio.gather(*tasks)
        return jsonify([item for sub in res for item in sub])

if __name__ == '__main__':
    # 這裡很關鍵：讀取 Render 分配的 Port
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)