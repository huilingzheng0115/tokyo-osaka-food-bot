import math
import random
from flask import Flask, request, abort
from linebot import LineBotApi, WebhookHandler
from linebot.exceptions import InvalidSignatureError
from linebot.models import (
    MessageEvent, TextMessage, LocationMessage, 
    TextSendMessage, QuickReply, QuickReplyButton, MessageAction, LocationAction
)
# 匯入你定義好的美食資料
from restaurants_data import FOOD_DATA

app = Flask(__name__)

# 填入你的 LINE Channel 憑證
line_bot_api = LineBotApi('YOUR_CHANNEL_ACCESS_TOKEN')
handler = WebhookHandler('YOUR_CHANNEL_SECRET')

# 用來記錄每個使用者的選擇狀態，Key 是使用者的 LINE ID
user_states = {}

# 距離計算函式
def get_distance(lat1, lon1, lat2, lon2):
    if not lat1 or not lon1 or not lat2 or not lon2:
        return None
    radius = 6371  # 地球半徑 (公里)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    return round(radius * c, 2)  # 回傳公里數，保留兩位小數


# -----------------------------------------------------------------
# 步驟 1、2、3（拒絕）、4：處理所有「文字訊息」的接收區塊
# -----------------------------------------------------------------
@handler.add(MessageEvent, message=TextMessage)
def handle_message(event):
    msg_text = event.message.text.strip()
    user_id = event.source.user_id

    # 【步驟 1：使用者選擇位於東京 or 大阪，或者點擊下一頁】
    if msg_text in ["東京", "大阪", "👉 查看更多行政區"]:
        # 如果點擊查看更多，從 state 撈出原本選的城市；如果是新選城市，就初始化
        if msg_text == "👉 查看更多行政區":
            city = user_states.get(user_id, {}).get("city", "東京")
            is_page_2 = True
        else:
            city = msg_text
            user_states[user_id] = {"city": city}  # 初始化記錄城市
            is_page_2 = False
        
        # 動態撈取該城市的所有行政區
        available_districts = list(FOOD_DATA.get(city, {}).keys())
        
        if not available_districts:
            reply_text = f"目前還沒有 {city} 的行政區美食資料喔！"
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text=reply_text))
            return
            
        # LINE QuickReply 最多支援 13 個按鈕，因應 23/24 區，我們進行分頁處理 (每頁呈現 11-12 個 + 分頁鈕)
        if not is_page_2:
            display_districts = available_districts[:11]
            items = [QuickReplyButton(action=MessageAction(label=dist, text=dist)) for dist in display_districts]
            # 如果行政區總數大於 11，加上「查看更多」按鈕
            if len(available_districts) > 11:
                items.append(QuickReplyButton(action=MessageAction(label="👉 查看更多區", text="👉 查看更多行政區")))
            reply_text = f" 🔍 您選擇了 {city}，請選擇行政區（第 1 頁）："
        else:
            display_districts = available_districts[11:]
            items = [QuickReplyButton(action=MessageAction(label=dist, text=dist)) for dist in display_districts]
            # 回到第一頁的按鈕
            items.append(QuickReplyButton(action=MessageAction(label="👈 返回前一頁", text=city)))
            reply_text = f" 🔍 請選擇 {city} 的其他行政區（第 2 頁）："
        
        line_bot_api.reply_message(
            event.reply_token, 
            TextSendMessage(text=reply_text, quick_reply=QuickReply(items=items))
        )
        return

    # 【步驟 2：使用者選擇行政區（從資料庫動態比對是否存在該區）】
    state = user_states.get(user_id)
    if state and "city" in state and msg_text in FOOD_DATA.get(state["city"], {}):
        user_states[user_id]["district"] = msg_text  # 記錄行政區
        
        # 【步驟 3：詢問使用者分享位置意願】
        items = [
            QuickReplyButton(action=LocationAction(label="📍 分享目前位置")),
            QuickReplyButton(action=MessageAction(label="❌ 不分享 (看熱門)", text="NO"))
        ]
        reply_text = f"📌 您選擇了：{state['city']} ➔ {msg_text}\n\n請問您願意分享目前的位置，以便幫您計算與店家的距離嗎？"
        
        line_bot_api.reply_message(
            event.reply_token, 
            TextSendMessage(text=reply_text, quick_reply=QuickReply(items=items))
        )
        return

    # 【步驟 3 延伸：使用者選擇了 NO（不分享位置）】
    if msg_text in ["看熱門店家(不分享位置)", "NO", "❌ 不分享 (看熱門)"]:
        if state and "district" in state:
            user_states[user_id]["share_location"] = False
            user_states[user_id]["location"] = None
            
            # 直接引導至【步驟 4：選擇美食類型】
            send_food_options(event, state["city"], state["district"])
        else:
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text="請先從選擇『東京』或『大阪』開始喔！"))
        return

    # 【步驟 4：使用者點擊美食類型 或是隨機盲盒】
    if msg_text in ["拉麵", "咖哩", "壽司", "燒肉", "壽喜燒", "隨機盲盒", "🎁 再抽一次盲盒"]:
        if not state or "city" not in state or "district" not in state:
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text="對話逾時或狀態遺失，請重新選擇『東京』或『大阪』。"))
            return
            
        city = state["city"]
        district = state["district"]
        target_text = "隨機盲盒" if msg_text == "🎁 再抽一次盲盒" else msg_text
        shop_list = []
        
        # 盲盒功能：不限美食種類，隨機提供店家
        if target_text == "隨機盲盒":
            all_types = FOOD_DATA.get(city, {}).get(district, {})
            for food_type in all_types:
                shop_list.extend(all_types[food_type])
            
            if shop_list:
                chosen_shops = [random.choice(shop_list)]  # 隨機抽出一間
            else:
                chosen_shops = []
        else:
            # 一般指定種類：撈出該區該種類的所有店家
            chosen_shops = FOOD_DATA.get(city, {}).get(district, {}).get(target_text, [])

        # --- 輸出呈現 ---
        if not chosen_shops:
            reply_text = f"😭 抱歉，目前在 {city}{district} 沒有找到相關的 {target_text} 店家資料。"
        else:
            reply_text = f"✨ 為您推薦 {city}{district} 的 {target_text} 名店:\n\n"
            for shop in chosen_shops:
                reply_text += f" 店名：{shop['name']}\n"
                reply_text += f" 評分：★ {shop['rating']}\n"
                reply_text += f" 簡介：{shop['desc']}\n"
                
                # 判斷使用者先前是否有提供位置，有的話才計算距離
                if state.get("share_location") and state.get("location"):
                    dist = get_distance(
                        state["location"]["lat"], state["location"]["lng"], 
                        shop.get("lat"), shop.get("lng")
                    )
                    if dist is not None:
                        reply_text += f" 距離：約 {dist} km\n"
                
                # 【優化】動態生成真實的 Google Maps 搜尋導航連結，避免顯示「無連結」
                maps_url = f"https://www.google.com/maps/search/?api=1&query={shop['lat']},{shop['lng']}"
                reply_text += f" 🗺️ 導航：{maps_url}\n"
                reply_text += "------------------------\n"
                
            # 如果是隨機盲盒，底下加上不滿意可以刷新的快捷按鈕
            if target_text == "隨機盲盒":
                items = [QuickReplyButton(action=MessageAction(label="🎁 再抽一次盲盒", text="隨機盲盒"))]
                line_bot_api.reply_message(
                    event.reply_token,
                    TextSendMessage(text=reply_text, quick_reply=QuickReply(items=items))
                )
                return
                
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text=reply_text))
        return


# -----------------------------------------------------------------
# 【步驟 3 延伸：使用者選擇 YES 傳送地理位置訊息】
# -----------------------------------------------------------------
@handler.add(MessageEvent, message=LocationMessage)
def handle_location_message(event):
    user_id = event.source.user_id
    state = user_states.get(user_id)
    
    if not state or "city" not in state or "district" not in state:
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text="請先從選擇『東京』或『大阪』開始喔！"))
        return
        
    # 提取經緯度並記錄
    user_states[user_id]["location"] = {
        "lat": event.message.latitude, 
        "lng": event.message.longitude
    }
    user_states[user_id]["share_location"] = True
    
    # 成功取得位置後，引導至【步驟 4：選擇美食類型】
    send_food_options(event, state["city"], state["district"])


# -----------------------------------------------------------------
# 公用函式：發送「美食種類與盲盒」按鈕選單
# -----------------------------------------------------------------
def send_food_options(event, city, district):
    food_types = ["拉麵", "咖哩", "壽司", "燒肉", "壽喜燒", "隨機盲盒"]
    items = [QuickReplyButton(action=MessageAction(label=ftype, text=ftype)) for ftype in food_types]
    
    reply_text = f"🍽️ 沒問題！接下來請選擇您在 {city}{district} 想吃的美食類型，或點選隨機盲盒試試手氣："
    line_bot_api.reply_message(
        event.reply_token, 
        TextSendMessage(text=reply_text, quick_reply=QuickReply(items=items))
    )


# -----------------------------------------------------------------
# Render 部署必要的 Webhook 路由設定
# -----------------------------------------------------------------
@app.route("/callback", methods=['POST'])
def callback():
    signature = request.headers['X-Line-Signature']
    body = request.get_data(as_text=True)
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)
    return 'OK'

import os  # 記得在 app.py 最上方加上 import os

if __name__ == "__main__":
    # 優先讀取環境變數中的 PORT，若沒有（如本地測試）則預設使用 8080
    port = int(os.environ.get("PORT", 8080))
    # 部署到生產環境時，host 必須設定為 '0.0.0.0'
    app.run(host='0.0.0.0', port=port)