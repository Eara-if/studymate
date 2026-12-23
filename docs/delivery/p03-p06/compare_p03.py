# -*- coding: utf-8 -*-
"""对照李佳桐与王天宇的 P03 独立审核表：一致率、平均用时、分歧清单。

用法（仓库根目录）：
    python docs/delivery/p03-p06/compare_p03.py \
        docs/delivery/p03-p06/p03-review-table-lijiatong.csv \
        docs/delivery/p03-p06/p03-review-table-wangtianyu-filled.csv
两份 CSV 均需具有编号、判断（支持／否定／不确定）、用时秒 列。
"""
import csv
import sys

KEYS = ("支持", "否定", "不确定")


def load(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return {r["编号"]: r for r in csv.DictReader(f) if r.get("编号")}


def num(v):
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def main(a_path, b_path):
    a, b = load(a_path), load(b_path)
    common = sorted(set(a) & set(b))
    filled = [k for k in common if a[k].get("判断（支持／否定／不确定）", "").strip() in KEYS
              and b[k].get("判断（支持／否定／不确定）", "").strip() in KEYS]
    agree = [k for k in filled if a[k]["判断（支持／否定／不确定）"].strip() == b[k]["判断（支持／否定／不确定）"].strip()]
    print(f"共同编号: {len(common)}  双方均有效判断: {len(filled)}  一致: {len(agree)}")
    print(f"一致率: {len(agree) / len(filled) * 100:.1f}%" if filled else "一致率: 待测（双方尚未填完）")
    for name, rows in (("第一评审", a), ("第二评审", b)):
        times = [num(rows[k].get("用时秒")) for k in filled]
        times = [t for t in times if t is not None]
        print(f"{name}平均用时: {sum(times) / len(times):.1f} 秒（{len(times)}/{len(filled)} 行有数值）"
              if times else f"{name}平均用时: 待测（无用时数据）")
    diff = [k for k in filled if k not in agree]
    print(f"分歧: {len(diff)} 条")
    for k in diff:
        print(f"  {k} {a[k].get('知识点','')} | {a[k].get('候选前置','')} | "
              f"李佳桐={a[k]['判断（支持／否定／不确定）']} / 王天宇={b[k]['判断（支持／否定／不确定）']}")
        print(f"    李依据: {a[k].get('依据','')}")
        print(f"    王依据: {b[k].get('依据','')}")
    if len(filled) < len(common):
        missing = [k for k in common if k not in filled]
        print("未完成编号:", "、".join(missing))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
