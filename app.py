from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api.formatters import TextFormatter
import re
from collections import Counter

app = Flask(__name__)
CORS(app) 

# 1. 獲取台股字典 (升級版：包含上市與上櫃)
def get_latest_taiwan_stocks():
    stock_dict = {}
    
    # --- 抓取上市股票 (TWSE) ---
    twse_url = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
    try:
        res_twse = requests.get(twse_url)
        for item in res_twse.json():
            code = item.get('Code')
            name = item.get('Name')
            if code and name:
                stock_dict[code] = name
    except Exception as e:
        print(f"上市股票獲取失敗: {e}")

    # --- 抓取上櫃股票 (TPEx) ---
    tpex_url = "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes"
    try:
        res_tpex = requests.get(tpex_url)
        for item in res_tpex.json():
            # 上櫃 API 的欄位名稱跟上市不一樣
            code = item.get('SecuritiesCompanyCode') 
            name = item.get('CompanyName')
            if code and name:
                stock_dict[code] = name
    except Exception as e:
        print(f"上櫃股票獲取失敗: {e}")

    return stock_dict

# 2. 從網址萃取 YouTube Video ID
def get_video_id(url):
    match = re.search(r"(?:v=|\/)([0-9A-Za-z_-]{11}).*", url)
    return match.group(1) if match else None

# 3. API 接收端點
@app.route('/analyze', methods=['POST'])
def analyze_videos():
    data = request.json
    urls = data.get('urls', [])
    
    if not urls:
        return jsonify({"error": "沒有收到網址"}), 400

    stock_dict = get_latest_taiwan_stocks()
    if not stock_dict:
         return jsonify({"error": "無法取得台股字典"}), 500

    all_mentioned_stocks = []
    
    for url in urls:
        video_id = get_video_id(url)
        if not video_id:
            continue
            
        try:
            transcript = YouTubeTranscriptApi.get_transcript(video_id, languages=['zh-TW', 'zh-Hant', 'zh'])
            text = TextFormatter().format_transcript(transcript).replace('\n', ' ')
            
            alias_dict = {"台基電": "台積電", "台機電": "台積電", "尾創": "緯創", "偉創": "緯創", "廣大": "廣達"}
            for wrong, correct in alias_dict.items():
                text = text.replace(wrong, correct)
                
            program_stocks = set()
            for code, name in stock_dict.items():
                if len(name) >= 2 and name in text:
                    program_stocks.add(name)
                    
            all_mentioned_stocks.extend(list(program_stocks))
            
        except Exception as e:
            print(f"影片 {video_id} 處理失敗: {e}")
            continue

    stock_counts = Counter(all_mentioned_stocks)
    
    result = []
    rank = 1
    for name, count in stock_counts.most_common(15): # 改成抓前 15 名，因為加入上櫃後股票變多了
        result.append({
            "rank": rank,
            "name": name,
            "count": count,
            "notes": f"{count} 個節目提及" + (" (強烈共識🔥)" if count >= 3 else "")
        })
        rank += 1

    return jsonify(result)

if __name__ == '__main__':
    app.run(debug=True, port=5000)
