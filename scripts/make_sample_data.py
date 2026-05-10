#!/usr/bin/env python3
"""
生成样例数据：73 个仓储位置、库存、投资项目、历史价格。
真实数据替换：把 data/ 下同名 CSV 替换即可，列名保持一致。
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(20260509)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)

# 主要粮食产区/仓储节点（省、市、经度、纬度、品类倾向）
ANCHORS = [
    ("黑龙江", "哈尔滨", 126.642, 45.756, "粳稻/大豆/玉米"),
    ("黑龙江", "佳木斯", 130.319, 46.799, "粳稻/玉米"),
    ("黑龙江", "齐齐哈尔", 123.918, 47.354, "玉米/大豆"),
    ("吉林", "长春", 125.323, 43.817, "玉米/粳稻"),
    ("吉林", "松原", 124.823, 45.118, "玉米"),
    ("辽宁", "沈阳", 123.429, 41.796, "玉米/粳稻"),
    ("辽宁", "锦州", 121.135, 41.119, "玉米"),
    ("内蒙古", "通辽", 122.243, 43.652, "玉米"),
    ("内蒙古", "呼伦贝尔", 119.758, 49.215, "小麦/油菜籽"),
    ("河北", "石家庄", 114.502, 38.045, "小麦/玉米"),
    ("河北", "邯郸", 114.539, 36.626, "小麦/玉米"),
    ("河南", "郑州", 113.625, 34.746, "小麦/玉米"),
    ("河南", "周口", 114.650, 33.620, "小麦"),
    ("河南", "南阳", 112.528, 32.999, "小麦/油料"),
    ("山东", "济南", 117.000, 36.675, "小麦/玉米"),
    ("山东", "德州", 116.307, 37.453, "小麦/玉米"),
    ("山东", "菏泽", 115.480, 35.234, "小麦/油料"),
    ("山东", "潍坊", 119.107, 36.707, "小麦/玉米"),
    ("江苏", "南京", 118.767, 32.041, "粳稻/小麦"),
    ("江苏", "徐州", 117.184, 34.262, "小麦/粳稻"),
    ("江苏", "苏州", 120.585, 31.299, "粳稻/油料"),
    ("江苏", "盐城", 120.140, 33.378, "粳稻/小麦"),
    ("安徽", "合肥", 117.227, 31.821, "粳稻/小麦"),
    ("安徽", "阜阳", 115.819, 32.897, "小麦"),
    ("湖北", "武汉", 114.305, 30.593, "中籼稻/小麦"),
    ("湖北", "荆州", 112.241, 30.336, "中籼稻/油菜籽"),
    ("湖南", "长沙", 112.938, 28.228, "早籼稻/中籼稻"),
    ("湖南", "岳阳", 113.129, 29.357, "早籼稻"),
    ("湖南", "常德", 111.691, 29.040, "早籼稻/中籼稻"),
    ("江西", "南昌", 115.892, 28.676, "早籼稻"),
    ("江西", "九江", 115.992, 29.712, "早籼稻/油料"),
    ("四川", "成都", 104.066, 30.572, "粳稻/油菜籽"),
    ("四川", "南充", 106.110, 30.838, "中籼稻/油菜籽"),
    ("重庆", "重庆", 106.551, 29.563, "中籼稻/油菜籽"),
    ("陕西", "西安", 108.940, 34.341, "小麦"),
    ("陕西", "渭南", 109.502, 34.499, "小麦/玉米"),
    ("甘肃", "兰州", 103.823, 36.058, "小麦"),
    ("宁夏", "银川", 106.231, 38.486, "粳稻/小麦"),
    ("新疆", "乌鲁木齐", 87.617, 43.825, "小麦/玉米"),
    ("新疆", "阿克苏", 80.265, 41.168, "小麦"),
    ("浙江", "杭州", 120.155, 30.275, "粳稻"),
    ("广东", "广州", 113.265, 23.129, "晚籼稻"),
    ("广西", "南宁", 108.366, 22.817, "晚籼稻"),
    ("云南", "昆明", 102.833, 24.880, "粳稻/油料"),
    ("贵州", "贵阳", 106.713, 26.578, "中籼稻/油菜籽"),
    ("山西", "太原", 112.549, 37.857, "小麦/玉米"),
    ("天津", "天津", 117.200, 39.084, "小麦/玉米"),
    ("北京", "北京", 116.405, 39.904, "调入/储备"),
    ("上海", "上海", 121.473, 31.230, "调入/储备"),
    ("福建", "福州", 119.296, 26.099, "调入/晚籼稻"),
]

GRAIN_TYPES = ["粳稻", "中籼稻", "早籼稻", "晚籼稻", "小麦", "玉米", "大豆", "油菜籽"]


def jitter(lng, lat):
    return round(lng + random.uniform(-0.6, 0.6), 4), round(lat + random.uniform(-0.5, 0.5), 4)


def make_warehouses():
    rows = []
    # 73 个网点：先放 ANCHORS 全部 50 个，再围绕主产区扩 23 个支线库
    used = list(ANCHORS)
    extras_pool = [a for a in ANCHORS if a[0] in {"黑龙江", "吉林", "河南", "山东", "湖南", "江苏", "安徽"}]
    while len(used) < 73:
        a = random.choice(extras_pool)
        used.append(a)
    for i, (province, city, lng, lat, focus) in enumerate(used, start=1):
        wid = f"WH{i:03d}"
        plng, plat = jitter(lng, lat) if i > 50 else (lng, lat)
        capacity = random.choice([5, 8, 12, 15, 20, 25, 30, 40, 60]) * 1000  # 吨
        utilization = round(random.uniform(0.55, 0.95), 2)
        inventory = int(capacity * utilization)
        # 主品类按 focus 拆
        focus_list = focus.split("/")
        main = focus_list[0]
        # 库龄分布：新粮 / 一年陈 / 两年以上
        age_new = round(random.uniform(0.4, 0.75), 2)
        age_one = round(random.uniform(0.1, 0.4), 2)
        age_two = round(max(0.0, 1 - age_new - age_one), 2)
        status = random.choices(
            ["正常", "满仓预警", "出库中", "检修"],
            weights=[70, 12, 13, 5],
        )[0]
        rows.append(
            {
                "warehouse_id": wid,
                "name": f"{city}{['中心库', '直属库', '分库', '储备库'][i % 4]}",
                "province": province,
                "city": city,
                "lng": plng,
                "lat": plat,
                "main_grain": main,
                "secondary_grain": focus_list[1] if len(focus_list) > 1 else "",
                "capacity_ton": capacity,
                "inventory_ton": inventory,
                "utilization": utilization,
                "age_new_pct": age_new,
                "age_1y_pct": age_one,
                "age_2y_plus_pct": age_two,
                "status": status,
            }
        )
    return rows


def make_investments(warehouses):
    statuses = ["立项中", "建设中", "已投产", "已完成"]
    types = ["仓容扩建", "智能化改造", "烘干塔", "码头泊位", "并购股权", "种业基地", "加工产能"]
    rows = []
    # 32 个项目，分布在主产区
    for i in range(1, 33):
        anchor = random.choice(warehouses)
        amount = round(random.uniform(0.3, 8.0), 2)  # 亿元
        progress = random.randint(0, 100)
        status = statuses[min(3, progress // 26)]
        start = date(2024, 1, 1) + timedelta(days=random.randint(0, 600))
        rows.append(
            {
                "project_id": f"INV{i:03d}",
                "name": f"{anchor['city']}{random.choice(types)}项目",
                "type": random.choice(types),
                "province": anchor["province"],
                "city": anchor["city"],
                "lng": anchor["lng"],
                "lat": anchor["lat"],
                "amount_yi": amount,
                "progress_pct": progress,
                "status": status,
                "start_date": start.isoformat(),
                "expected_complete": (start + timedelta(days=random.randint(180, 900))).isoformat(),
                "linked_warehouse": anchor["warehouse_id"],
            }
        )
    return rows


def make_prices(today: date, days: int = 365):
    """生成过去一年的全国均价（每日，元/吨）。"""
    base = {
        "粳稻": 2780,
        "中籼稻": 2680,
        "早籼稻": 2620,
        "晚籼稻": 2700,
        "小麦": 2780,
        "玉米": 2380,
        "大豆": 4750,
        "油菜籽": 5800,
    }
    # 季节性 + 噪声 + 偶发冲击
    rows = []
    for g in GRAIN_TYPES:
        price = base[g]
        for d in range(days, 0, -1):
            day = today - timedelta(days=d)
            seasonal = 30 * ((day.month - 6) / 6)  # 简化季节项
            shock = 0
            if random.random() < 0.01:
                shock = random.choice([-1, 1]) * random.uniform(40, 120)
            drift = random.uniform(-8, 8)
            price = max(800, price + drift + shock + seasonal * 0.05)
            rows.append(
                {
                    "date": day.isoformat(),
                    "grain": g,
                    "price_yuan_per_ton": round(price, 2),
                    "source": "国家粮油信息中心(样例)",
                }
            )
    return rows


def write_csv(path: Path, rows: list[dict]):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"  -> {path.relative_to(ROOT)}  ({len(rows)} 行)")


def main():
    print("生成样例数据 ...")
    warehouses = make_warehouses()
    write_csv(DATA / "warehouses.csv", warehouses)

    investments = make_investments(warehouses)
    write_csv(DATA / "investments.csv", investments)

    prices = make_prices(date.today())
    write_csv(DATA / "grain_prices.csv", prices)

    print("完成。把这三个 CSV 替换成真实数据即可。")


if __name__ == "__main__":
    main()
