from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api.formatters import TextFormatter
import re
from collections import Counter

app = Flask(__name__)
CORS(app) # 允許跨域請求，這行非常重要，不然 Apps Script 會被擋住！

# 1. 獲取台股字典
def get_latest_taiwan_stocks():
    url = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
    try:
        response = requests.get(url)
        stock_dict = {item.get('Code'): item.get('Name') for item in response.json() if item.get('Code') and item.get('Name')}
        return stock_dict
    except:
        return {}

# 2. 從網址萃取 YouTube Video ID
def get_video_id(url):
    match = re.search(r"(?:v=|\/)([0-9A-Za-z_-]{11}).*", url)
    return match.group(1) if match else None

# 3. API 接收端點 (當 Apps Script 發送資料來這裡時觸發)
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
    
    # 逐一分析每個網址
    for url in urls:
        video_id = get_video_id(url)
        if not video_id:
            continue
            
        try:
            transcript = YouTubeTranscriptApi.get_transcript(video_id, languages=['zh-TW', 'zh-Hant', 'zh'])
            text = TextFormatter().format_transcript(transcript).replace('\n', ' ')
            
            # 錯字校正
            alias_dict = {"台基電": "台積電", "台機電": "台積電", "尾創": "緯創", "偉創": "緯創"}
            for wrong, correct in alias_dict.items():
                text = text.replace(wrong, correct)
                
            # 找出這個節目提到的股票 (用 set 確保同一個節目重複提只算 1 次重疊)
            program_stocks = set()
            for code, name in stock_dict.items():
                if len(name) >= 2 and name in text:
                    program_stocks.add(name)
                    
            all_mentioned_stocks.extend(list(program_stocks))
            
        except Exception as e:
            print(f"影片 {video_id} 處理失敗: {e}")
            continue

    # 計算交叉比對 (重疊次數)
    stock_counts = Counter(all_mentioned_stocks)
    
    # 整理成 Apps Script 網頁需要的格式
    result = []
    rank = 1
    # 只取有重疊 (出現超過1次) 或前幾名的股票
    for name, count in stock_counts.most_common(10): 
        result.append({
            "rank": rank,
            "name": name,
            "count": count,
            "notes": f"{count} 個節目提及" + (" (強烈共識🔥)" if count >= 3 else "")
        })
        rank += 1

    return jsonify(result)

# 本地端測試用
if __name__ == '__main__':
    app.run(debug=True, port=5000)