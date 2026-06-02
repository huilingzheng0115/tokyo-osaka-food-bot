# 檔案名稱：app.py
import random
from flask import Flask, request, jsonify

# 從你剛剛建立的檔案中，把 RESTAURANT_DB 抓進來
from restaurants_data import RESTAURANT_DB

app = Flask(__name__)
# ==============================================================================
# 功能一 & 二：根據「地區」與「食物類型」列出店家資訊
# ==============================================================================
def get_by_category(area, food_type):
    # 檢查地區在不在（防呆）
    if area not in RESTAURANT_DB:
        return {"status": "error", "message": "目前只支援東京或大阪喔！"}
        
    # 檢查該地區有沒有這個食物類型，或者裡面是不是空的
    if food_type not in RESTAURANT_DB[area] or not RESTAURANT_DB[area][food_type]:
        return {"status": "empty", "message": f"目前在 {area} 還沒有 {food_type} 的推薦店家。"}
        
    # 成功找到，回傳餐廳清單
    return {"status": "success", "data": RESTAURANT_DB[area][food_type]}

# 建立給隊友串接的網址路徑
@app.route("/get_restaurant", methods=["POST"])
def api_get_restaurant():
    data = request.get_json() or {}
    area = data.get("area")       # 隊友會傳過來「東京」或「大阪」
    food_type = data.get("type")   # 隊友會傳過來「拉麵」、「燒肉」等
    
    # 執行篩選並把結果回傳
    result = get_by_category(area, food_type)
    return jsonify(result)
# ==============================================================================
# 功能三：隨機盲盒（從所有餐廳中隨機抽一家）
# ==============================================================================
def get_random_box(area=None):
    all_restaurants = []
    
    # 如果使用者有指定地區（例如只想抽大阪的盲盒）
    if area in RESTAURANT_DB:
        for food_type in RESTAURANT_DB[area]:
            all_restaurants.extend(RESTAURANT_DB[area][food_type])
    else:
        # 使用者沒指定，就東京、大阪全部混在一起抽
        for a in RESTAURANT_DB:
            for food_type in RESTAURANT_DB[a]:
                all_restaurants.extend(RESTAURANT_DB[a][food_type])
                
    # 如果資料庫目前全是空的（防呆）
    if not all_restaurants:
        return {"status": "error", "message": "盲盒池目前是空的，請先加入餐廳資料！"}
        
    # 隨機抽一家餐廳
    lucky_restaurant = random.choice(all_restaurants)
    return {"status": "success", "data": lucky_restaurant}

# 建立給隊友串接的盲盒網址路徑
@app.route("/get_blind_box", methods=["POST"])
def api_get_blind_box():
    data = request.get_json() or {}
    area = data.get("area")  # 可選，隊友傳 None 就是全日本大盲盒
    
    result = get_random_box(area)
    return jsonify(result)


# 測試用路由：確保程式能正常讀到隔壁的資料
@app.route("/")
def home():
    return "美食機器人後台運行中！"

if __name__ == "__main__":
    # 本地測試時啟動在 port 5000
    app.run(host="0.0.0.0", port=5005, debug=True)