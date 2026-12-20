import socket
import re
from flask import Flask, render_template, request, redirect, url_for, session

# ==============================================================================
# 第一部分：物件導向（OOP）核心類別設計（新增客製化選項）
# ==============================================================================

class MenuItem:
    """代表菜單上的單一餐點（封裝餐點資料與可客製化選項）"""

    def __init__(self, item_id: str, name: str, category: str, price: int, options: list[str] | None = None):
        self.item_id = item_id
        self.name = name
        self.category = category
        self.price = price
        self.options = options or []  # 例如飲料的甜度/冰塊，或主餐的辣度/加料


class OrderItem:
    """代表訂單中的某一項（物件組合：MenuItem + 數量 + 客製化內容 + 自動計算加價）"""

    def __init__(self, menu_item: MenuItem, quantity: int = 1, customization: str = "正常"):
        self.menu_item = menu_item
        self.quantity = quantity
        self.customization = customization.strip() if customization.strip() else "正常"
        self.extra_price = self._calculate_extra_price()

    def _calculate_extra_price(self) -> int:
        """自動解析客製化文字中的 (+數字)，例如：加起司(+10) -> 回傳 10"""
        matches = re.findall(r"\(\+(\d+)\)", self.customization)
        return sum(int(price) for price in matches)

    def get_unit_price(self) -> int:
        """回傳含加價後的實際單價"""
        return self.menu_item.price + self.extra_price

    def get_key(self) -> str:
        """產生唯一識別碼：同品項但不同客製化會分開計算"""
        return f"{self.menu_item.item_id}|{self.customization}"

    def get_subtotal(self) -> int:
        """計算小計：(原價 + 加價) * 數量"""
        return self.get_unit_price() * self.quantity

    def update_quantity(self, new_qty: int):
        if new_qty < 0:
            raise ValueError("數量不能為負數")
        self.quantity = new_qty


class DiscountStrategy:
    """折扣策略父類別（繼承與多型）"""

    def apply(self, subtotal: int) -> int:
        return subtotal

    def get_description(self) -> str:
        return "無折扣"


class MemberDiscount(DiscountStrategy):
    def apply(self, subtotal: int) -> int:
        return round(subtotal * 0.9)

    def get_description(self) -> str:
        return "會員 9 折"


class FullAmountDiscount(DiscountStrategy):
    def apply(self, subtotal: int) -> int:
        return subtotal - 50 if subtotal >= 300 else subtotal

    def get_description(self) -> str:
        return "滿 300 折 50"


class Order:
    """代表整張點餐單"""

    def __init__(self, table_no: str = "1"):
        self.table_no = table_no
        self.items: dict[str, OrderItem] = {}
        self.discount_strategy: DiscountStrategy = DiscountStrategy()

    def add_item(self, menu_item: MenuItem, qty: int = 1, customization: str = "正常"):
        if qty <= 0:
            return
        temp_item = OrderItem(menu_item, qty, customization)
        key = temp_item.get_key()
        if key in self.items:
            self.items[key].quantity += qty
        else:
            self.items[key] = temp_item

    def update_item_quantity(self, key: str, new_qty: int):
        if key not in self.items:
            return
        if new_qty <= 0:
            del self.items[key]
        else:
            self.items[key].update_quantity(new_qty)

    def remove_item(self, key: str):
        if key in self.items:
            del self.items[key]

    def clear(self):
        self.items.clear()

    def set_discount(self, discount_name: str):
        if discount_name == "member":
            self.discount_strategy = MemberDiscount()
        elif discount_name == "full300":
            self.discount_strategy = FullAmountDiscount()
        else:
            self.discount_strategy = DiscountStrategy()

    def get_subtotal(self) -> int:
        return sum(item.get_subtotal() for item in self.items.values())

    def get_total(self) -> int:
        return self.discount_strategy.apply(self.get_subtotal())


# ==============================================================================
# 第二部分：Flask 網頁伺服器設定與資料初始化
# ==============================================================================

app = Flask(__name__)
app.secret_key = "sm203_pos_secret_key"

MENU_ITEMS = [
    # --- 1. 漢堡 ---
    MenuItem("B01", "鮪魚堡", "漢堡", 50, ["正常", "加起司(+10)", "加蛋(+15)", "不加醬"]),
    MenuItem("B02", "豬肉蛋堡", "漢堡", 55, ["正常", "加起司(+10)", "不加醬"]),
    MenuItem("B03", "薯餅蛋堡", "漢堡", 55, ["正常", "加起司(+10)", "不加醬"]),
    MenuItem("B04", "特製燒肉堡", "漢堡", 60, ["正常", "加起司(+10)", "加蛋(+15)"]),
    MenuItem("B05", "原味卡拉雞腿堡", "漢堡", 70, ["正常", "加起司(+10)", "加蛋(+15)"]),
    MenuItem("B06", "辣味卡拉雞腿堡", "漢堡", 70, ["小辣", "中辣", "加起司(+10)", "加蛋(+15)"]),
    MenuItem("B07", "巧克力卡拉雞腿堡", "漢堡", 70, ["不辣", "辣", "加起司(+10)"]),
    MenuItem("B08", "雙層豬肉堡", "漢堡", 70, ["正常", "加起司(+10)", "加蛋(+15)"]),
    MenuItem("B09", "照燒雞腿堡", "漢堡", 70, ["正常", "加起司(+10)", "加蛋(+15)"]),
    MenuItem("B10", "雙層燒肉堡", "漢堡", 75, ["正常", "加起司(+10)", "加蛋(+15)"]),
    MenuItem("B11", "牛肉起司堡", "漢堡", 80, ["正常", "加蛋(+15)", "不加洋蔥"]),
    MenuItem("B12", "椒麻雞腿堡", "漢堡", 80, ["正常", "加起司(+10)", "加蛋(+15)"]),
    MenuItem("B13", "炸豬排堡", "漢堡", 85, ["正常", "加起司(+10)", "加蛋(+15)"]),
    MenuItem("B14", "大份量雞排堡", "漢堡", 90, ["正常", "加起司(+10)", "加蛋(+15)"]),
    MenuItem("B15", "雙層牛肉起司堡", "漢堡", 110, ["正常", "加蛋(+15)", "不加醬"]),

    # --- 2. 脆皮蛋餅 ---
    MenuItem("E01", "雙蛋原味蛋餅", "蛋餅", 45, ["正常", "加起司(+10)", "加辣", "不加醬"]),
    MenuItem("E02", "火腿蛋餅", "蛋餅", 45, ["正常", "加起司(+10)", "加辣"]),
    MenuItem("E03", "蔬菜蛋餅", "蛋餅", 45, ["正常", "加起司(+10)", "不加醬"]),
    MenuItem("E04", "九層塔蛋餅", "蛋餅", 45, ["正常", "加起司(+10)", "加辣"]),
    MenuItem("E05", "巧克力蛋餅", "蛋餅", 45, ["正常"]),
    MenuItem("E06", "起司蛋餅", "蛋餅", 45, ["正常", "加辣", "不加醬"]),
    MenuItem("E07", "熱狗蛋餅", "蛋餅", 50, ["正常", "加起司(+10)", "加番茄醬"]),
    MenuItem("E08", "薯餅蛋餅", "蛋餅", 50, ["正常", "加起司(+10)", "加番茄醬"]),
    MenuItem("E09", "鮪魚蛋餅", "蛋餅", 55, ["正常", "加起司(+10)", "加辣"]),
    MenuItem("E10", "韓式泡菜蛋餅", "蛋餅", 55, ["正常", "加起司(+10)"]),
    MenuItem("E11", "薯泥起司蛋餅", "蛋餅", 55, ["正常", "加辣"]),
    MenuItem("E12", "皮蛋肉鬆蛋餅", "蛋餅", 60, ["正常", "加起司(+10)", "加辣"]),
    MenuItem("E13", "芋泥肉鬆蛋餅", "蛋餅", 60, ["正常", "加起司(+10)"]),
    MenuItem("E14", "特製燒肉蛋餅", "蛋餅", 60, ["正常", "加起司(+10)", "加辣"]),
    MenuItem("E15", "椒麻鮪魚蛋餅", "蛋餅", 65, ["正常", "加起司(+10)"]),
    MenuItem("E16", "照燒雞腿蛋餅", "蛋餅", 65, ["正常", "加起司(+10)"]),
    MenuItem("E17", "椒麻燒肉蛋餅", "蛋餅", 70, ["正常", "加起司(+10)"]),

    # --- 3. 吐司 ---
    MenuItem("T01", "抹醬吐司", "吐司", 25, ["草莓", "花生", "巧克力", "奶酥", "奶油"]),
    MenuItem("T02", "蛋吐司", "吐司", 35, ["正常", "加起司(+10)", "不加醬"]),
    MenuItem("T03", "巧克力蛋吐司", "吐司", 35, ["正常", "加起司(+10)"]),
    MenuItem("T04", "煉乳肉鬆吐司", "吐司", 35, ["正常", "加起司(+10)"]),
    MenuItem("T05", "肉鬆蛋吐司", "吐司", 45, ["正常", "加起司(+10)"]),
    MenuItem("T06", "起司蛋吐司", "吐司", 45, ["正常", "加辣"]),
    MenuItem("T07", "火腿蛋吐司", "吐司", 45, ["正常", "加起司(+10)"]),
    MenuItem("T08", "芋泥花生吐司", "吐司", 45, ["正常"]),
    MenuItem("T09", "豬肉蛋吐司", "吐司", 55, ["正常", "加起司(+10)"]),
    MenuItem("T10", "特製燒肉吐司", "吐司", 55, ["正常", "加起司(+10)"]),
    MenuItem("T11", "洋芋燒肉吐司", "吐司", 65, ["正常", "加起司(+10)"]),
    MenuItem("T12", "原味卡拉雞腿吐司", "吐司", 70, ["正常", "加起司(+10)", "加蛋(+15)"]),
    MenuItem("T13", "辣味卡拉雞腿吐司", "吐司", 70, ["正常", "加起司(+10)", "加蛋(+15)"]),
    MenuItem("T14", "照燒雞腿吐司", "吐司", 70, ["正常", "加起司(+10)", "加蛋(+15)"]),
    MenuItem("T15", "炸豬排吐司", "吐司", 85, ["正常", "加起司(+10)", "加蛋(+15)"]),
    MenuItem("T16", "大份量雞排吐司", "吐司", 90, ["正常", "加起司(+10)", "加蛋(+15)"]),

    # --- 4. 火烤三明治 ---
    MenuItem("S01", "薯餅蛋烤三明治", "三明治", 70, ["正常", "加起司(+10)"]),
    MenuItem("S02", "鮪魚烤三明治", "三明治", 75, ["正常", "加起司(+10)"]),
    MenuItem("S03", "燒肉蛋烤三明治", "三明治", 85, ["正常", "加起司(+10)"]),
    MenuItem("S04", "豬肉烤三明治", "三明治", 85, ["正常", "加起司(+10)"]),
    MenuItem("S05", "厚切牛肉烤三明治", "三明治", 95, ["正常", "加起司(+10)"]),
    MenuItem("S06", "照燒雞腿烤三明治", "三明治", 95, ["正常", "加起司(+10)"]),

    # --- 5. 爆漿起司三明治 ---
    MenuItem("CS01", "爆漿起司薯泥三明治", "爆漿三明治", 75, ["正常"]),
    MenuItem("CS02", "爆漿起司芋泥三明治", "爆漿三明治", 75, ["正常"]),
    MenuItem("CS03", "肉蛋起司瀑布三明治", "爆漿三明治", 85, ["正常"]),

    # --- 6. 厚片吐司 ---
    MenuItem("TH01", "抹醬厚片", "厚片", 45, ["草莓", "花生", "巧克力", "奶酥", "蒜香"]),
    MenuItem("TH02", "雙色抹醬厚片", "厚片", 50, ["草莓+花生", "巧克力+花生", "奶酥+巧克力"]),
    MenuItem("TH03", "巧克力脆片厚片", "厚片", 65, ["正常"]),
    MenuItem("TH04", "焗烤薯泥沙拉厚片", "厚片", 80, ["正常"]),

    # --- 7. 法式吐司 ---
    MenuItem("F01", "煉乳法式吐司", "法式吐司", 45, ["正常"]),
    MenuItem("F02", "肉鬆法式吐司", "法式吐司", 45, ["正常"]),
    MenuItem("F03", "牽絲起司乳酪法式吐司", "法式吐司", 55, ["正常"]),
    MenuItem("F04", "鮪魚法式吐司", "法式吐司", 55, ["正常"]),
    MenuItem("F05", "雙倍起司法式吐司", "法式吐司", 60, ["正常"]),

    # --- 8. 飯類 ---
    MenuItem("R01", "原味鍋燒泡飯 (含蛋)", "飯類", 100, ["正常", "不加沙茶"]),
    MenuItem("R02", "黑胡椒豬柳飯 (含蛋)", "飯類", 110, ["正常", "飯少"]),
    MenuItem("R03", "泰式打拋豬肉飯 (含蛋)", "飯類", 110, ["小辣", "中辣", "飯少"]),
    MenuItem("R04", "韓式泡菜鍋燒泡飯 (含蛋)", "飯類", 125, ["正常", "不加沙茶"]),
    MenuItem("R05", "雞塊咖哩飯 (含蛋)", "飯類", 125, ["正常", "飯少"]),
    MenuItem("R06", "大份量雞排咖哩飯 (含蛋)", "飯類", 135, ["正常", "飯少"]),
    MenuItem("R07", "厚切豬排咖哩飯 (含蛋)", "飯類", 145, ["正常", "飯少"]),

    # --- 9. 麵類（公仔麵 / 炒泡麵） ---
    MenuItem("N01", "古早味肉燥麵 (含蛋)", "麵類", 70, ["正常", "加起司(+10)"]),
    MenuItem("N02", "蔥燒牛肉味麵 (含蛋)", "麵類", 70, ["正常", "加起司(+10)"]),
    MenuItem("N03", "排骨雞湯麵 (含蛋)", "麵類", 70, ["正常", "加起司(+10)"]),
    MenuItem("N04", "酸辣烏龍麵 (含蛋)", "麵類", 80, ["正常", "加起司(+10)"]),
    MenuItem("N05", "古早味炒泡麵 (含蛋)", "麵類", 85, ["正常", "加起司(+10)"]),
    MenuItem("N06", "炸醬炒泡麵 (含蛋)", "麵類", 85, ["正常", "加起司(+10)"]),
    MenuItem("N07", "蔥爆沙茶炒泡麵 (含蛋)", "麵類", 85, ["正常", "加起司(+10)"]),
    MenuItem("N08", "泡菜辛拉麵 (含蛋)", "麵類", 90, ["正常", "加起司(+10)"]),
    MenuItem("N09", "麻辣雙皮蛋炒泡麵", "麵類", 100, ["正常", "加起司(+10)"]),
    MenuItem("N10", "金湯酸辣乾拌麵 (含蛋)", "麵類", 100, ["正常", "加起司(+10)"]),
    MenuItem("N11", "塔香蛤蜊炒意麵 (含蛋)", "麵類", 105, ["正常", "加起司(+10)"]),
    MenuItem("N12", "椒麻肉末松花蛋麵", "麵類", 105, ["正常", "加起司(+10)"]),
    MenuItem("N13", "麻奶辛拉麵 (含蛋)", "麵類", 105, ["正常", "加起司(+10)"]),
    MenuItem("N14", "泰式打拋豬炒泡麵 (含蛋)", "麵類", 125, ["正常", "加起司(+10)"]),
    MenuItem("N15", "四川麻辣鴨血煲", "麵類", 145, ["小辣", "中辣", "加起司(+10)"]),

    # --- 10. 鍋燒麵 ---
    MenuItem("P01", "原味鍋燒麵 (含蛋)", "鍋燒麵", 100, ["冬粉", "雞絲", "意麵", "日式烏龍"]),
    MenuItem("P02", "韓式泡菜鍋燒麵 (含蛋)", "鍋燒麵", 125, ["冬粉", "雞絲", "意麵", "日式烏龍"]),
    MenuItem("P03", "新加坡叻沙意麵 (含蛋)", "鍋燒麵", 125, ["意麵", "冬粉", "日式烏龍"]),
    MenuItem("P04", "麻奶鍋燒麵 (含蛋)", "鍋燒麵", 130, ["冬粉", "雞絲", "意麵", "日式烏龍"]),
    MenuItem("P05", "金湯酸辣鍋燒麵 (含蛋)", "鍋燒麵", 130, ["冬粉", "雞絲", "意麵", "日式烏龍"]),
    MenuItem("P06", "法式牛奶起司鍋燒麵 (含蛋)", "鍋燒麵", 140, ["冬粉", "雞絲", "意麵", "日式烏龍"]),

    # --- 11. 單點小點 ---
    MenuItem("SN01", "煎蛋", "小點", 15, ["全熟", "半熟", "散蛋"]),
    MenuItem("SN02", "小熱狗 (3支)", "小點", 20, ["正常", "加番茄醬"]),
    MenuItem("SN03", "熱狗煎蛋", "小點", 40, ["正常", "加起司(+10)"]),
    MenuItem("SN04", "港式蘿蔔糕", "小點", 40, ["正常", "加辣", "加蛋(+15)"]),
    MenuItem("SN05", "小肉豆", "小點", 40, ["正常", "加胡椒"]),
    MenuItem("SN06", "蔥抓餅", "小點", 45, ["原味", "加九層塔", "加起司(+10)"]),
    MenuItem("SN07", "小肉豆煎蛋", "小點", 50, ["正常", "加起司(+10)"]),
    MenuItem("SN08", "蔥蛋 (2顆)", "小點", 50, ["正常", "加胡椒"]),
    MenuItem("SN09", "椒麻蔥抓餅", "小點", 55, ["正常", "加起司(+10)"]),
    MenuItem("SN10", "蘿蔔糕淋蛋", "小點", 55, ["正常", "加起司(+10)"]),
    MenuItem("SN11", "特製手工燒肉 (2片)", "小點", 55, ["正常", "加起司(+10)"]),

    # --- 12. 炸物 ---
    MenuItem("FR01", "炸煎餃 (5入)", "炸物", 40, ["正常", "加醬油膏", "加辣"]),
    MenuItem("FR02", "炸銀絲卷", "炸物", 40, ["加煉乳", "加胡椒"]),
    MenuItem("FR03", "薯餅 (2片)", "炸物", 40, ["正常", "加番茄醬"]),
    MenuItem("FR04", "雞塊 (5入)", "炸物", 45, ["番茄醬", "糖醋醬", "胡椒粉"]),
    MenuItem("FR05", "美國脆薯", "炸物", 45, ["正常鹽", "去鹽", "加番茄醬"]),
    MenuItem("FR06", "波浪薯條", "炸物", 45, ["正常鹽", "去鹽", "加番茄醬"]),
    MenuItem("FR07", "鹽酥黑輪片", "炸物", 50, ["正常", "加辣", "加九層塔"]),
    MenuItem("FR08", "香酥雞 (鹽酥雞)", "炸物", 55, ["正常", "加辣", "胡椒粉"]),
    MenuItem("FR09", "古早味炸豬排", "炸物", 70, ["正常", "加胡椒", "加辣"]),
    MenuItem("FR10", "大份量炸雞排", "炸物", 80, ["正常", "加辣", "切塊"]),

    # --- 13. 麻吉鬆餅 ---
    MenuItem("W01", "原味麻吉鬆餅", "鬆餅", 60, ["正常"]),
    MenuItem("W02", "草莓麻吉鬆餅", "鬆餅", 70, ["正常"]),
    MenuItem("W03", "花生麻吉鬆餅", "鬆餅", 75, ["正常"]),
    MenuItem("W04", "奶酥麻吉鬆餅", "鬆餅", 75, ["正常"]),

    # --- 14. 飲品 ---
    MenuItem("D01", "古早味紅茶", "飲品", 25, ["冰", "溫", "加奶蓋(+20)"]),
    MenuItem("D02", "無糖冷泡茶", "飲品", 30, ["冰"]),
    MenuItem("D03", "經典奶茶", "飲品", 30, ["冰", "溫", "加奶蓋(+20)"]),
    MenuItem("D04", "紅茶豆漿", "飲品", 30, ["冰", "溫", "加奶蓋(+20)"]),
    MenuItem("D05", "紅茶奶蓋", "飲品", 40, ["冰", "溫"]),
    MenuItem("D06", "咖啡牛奶", "飲品", 30, ["冰", "溫", "加奶蓋(+20)"]),
    MenuItem("D07", "草莓牛奶", "飲品", 30, ["冰", "溫", "加奶蓋(+20)"]),
    MenuItem("D08", "紅茶拿鐵 (鮮奶茶)", "飲品", 50, ["冰", "溫", "加奶蓋(+20)"]),
    MenuItem("D09", "清香烏龍茶", "飲品", 25, ["冰", "溫", "加奶蓋(+20)"]),
    MenuItem("D10", "烏龍奶茶", "飲品", 30, ["冰", "溫", "加奶蓋(+20)"]),
    MenuItem("D11", "烏龍奶蓋", "飲品", 40, ["冰", "溫"]),
    MenuItem("D12", "奶香紅烏龍", "飲品", 45, ["冰", "溫", "加奶蓋(+20)"]),
    MenuItem("D13", "果粒柳橙汁", "飲品", 35, ["冰"]),

    # --- 15. 豆漿穀奶 ---
    MenuItem("SY01", "微糖豆漿", "豆漿", 25, ["冰", "溫"]),
    MenuItem("SY02", "無糖豆漿", "豆漿", 25, ["冰", "溫"]),
    MenuItem("SY03", "豆漿牛奶", "豆漿", 45, ["冰", "溫"]),
]
MENU_DICT = {item.item_id: item for item in MENU_ITEMS}

# 暫存在記憶體的訂單（以桌號區分，例如 "1" 號桌）
ORDERS: dict[str, Order] = {}


def get_table_order(table_no: str) -> Order:
    if table_no not in ORDERS:
        ORDERS[table_no] = Order(table_no)
    return ORDERS[table_no]


@app.route("/")
def index():
    """顧客掃 QR Code 後看到的點餐主頁面（可透過 ?table=1 指定桌號）"""
    table_no = request.args.get("table", "1")
    order = get_table_order(table_no)
    return render_template("index.html", menu=MENU_ITEMS, order=order, table_no=table_no)


@app.route("/add", methods=["POST"])
def add_item():
    table_no = request.form.get("table_no", "1")
    item_id = request.form.get("item_id")
    try:
        qty = int(request.form.get("qty", 1))
        if qty <= 0:
            return redirect(url_for("index", table=table_no))
    except ValueError:
        return redirect(url_for("index", table=table_no))

    option = request.form.get("option", "正常")
    note = request.form.get("note", "").strip()
    customization = f"{option} ({note})" if note else option

    if item_id in MENU_DICT:
        order = get_table_order(table_no)
        order.add_item(MENU_DICT[item_id], qty, customization)

    return redirect(url_for("index", table=table_no))


@app.route("/update", methods=["POST"])
def update_qty():
    table_no = request.form.get("table_no", "1")
    key = request.form.get("key")
    delta = int(request.form.get("delta", 0))
    order = get_table_order(table_no)
    if key in order.items:
        new_qty = order.items[key].quantity + delta
        order.update_item_quantity(key, new_qty)
    return redirect(url_for("index", table=table_no))


@app.route("/discount", methods=["POST"])
def apply_discount():
    table_no = request.form.get("table_no", "1")
    discount_type = request.form.get("discount_type", "none")
    order = get_table_order(table_no)
    order.set_discount(discount_type)
    return redirect(url_for("index", table=table_no))


@app.route("/checkout", methods=["POST"])
def checkout():
    table_no = request.form.get("table_no", "1")
    order = get_table_order(table_no)
    if not order.items:
        return redirect(url_for("index", table=table_no))

    # 產生結帳明細後清空該桌購物車
    summary = {
        "table_no": table_no,
        "items": list(order.items.values()),
        "subtotal": order.get_subtotal(),
        "discount_desc": order.discount_strategy.get_description(),
        "total": order.get_total(),
    }
    order.clear()
    order.set_discount("none")
    return render_template("receipt.html", summary=summary)


def get_local_ip() -> str:
    """自動取得電腦在區域網路的 IP（讓手機掃碼能連進來）"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


import os

if __name__ == "__main__":
    # 雲端平台會自動指定 PORT，本機測試則預設 5000
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
