import socket
import qrcode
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
    """代表訂單中的某一項（物件組合：MenuItem + 數量 + 客製化內容）"""

    def __init__(self, menu_item: MenuItem, quantity: int = 1, customization: str = "正常"):
        self.menu_item = menu_item
        self.quantity = quantity
        self.customization = customization.strip() if customization.strip() else "正常"

    def get_key(self) -> str:
        """產生唯一識別碼：同品項但不同客製化會分開計算"""
        return f"{self.menu_item.item_id}|{self.customization}"

    def get_subtotal(self) -> int:
        return self.menu_item.price * self.quantity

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
    MenuItem("M01", "牛肉漢堡", "主餐", 140, ["正常", "不加洋蔥", "不加醬", "加辣"]),
    MenuItem("M02", "松露野菇義大利麵", "主餐", 220, ["正常", "不要香菜", "麵加大", "微辣"]),
    MenuItem("M03", "炸雞塊 (6塊)", "點心", 75, ["番茄醬", "糖醋醬", "胡椒粉", "不要醬"]),
    MenuItem("M04", "黃金脆薯", "點心", 60, ["正常鹽", "去鹽", "加梅粉"]),
    MenuItem("M05", "冰美式咖啡", "飲料", 55, ["無糖/少冰", "無糖/正常冰", "微糖/少冰", "去冰"]),
    MenuItem("M06", "珍珠鮮奶茶", "飲料", 65, ["半糖/少冰", "微糖/去冰", "無糖/微冰", "全糖/正常冰"]),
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
    qty = int(request.form.get("qty", 1))
    option = request.form.get("option", "正常")
    note = request.form.get("note", "").strip()

    # 組合選項與備註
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