#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MS週一執行 - 訂單狀態報表自動化腳本（DEV 環境）
功能：連線 PostgreSQL DEV 環境，抓取訂單狀態資料，存成 CSV 到「下載項目」資料夾
注意：此檔案連線到 DEV 環境，非正式環境，請勿用於正式資料
"""

import csv
import os
import sys
from datetime import datetime
import psycopg2
import pandas as pd

# ==================== 連線設定（DEV 環境）====================
DB_CONFIG = {
    "host": os.environ.get("MS_DB_HOST", ""),
    "port": int(os.environ.get("MS_DB_PORT", "5432")),
    "dbname": os.environ.get("MS_DB_NAME", "MS_system"),
    "user": os.environ.get("MS_DB_USER", "n8n_auto_bot_01"),
    "password": os.environ.get("MS_DB_PASSWORD", ""),
}

# ==================== SQL 查詢 ====================
# SQL 1: 訂單狀態報表
SQL_ORDER_STATUS = """
select
    o.slug as order_id,
    case
        when o.supplier_status = 'canceled' then 'canceled'
        else o.supplier_status
    end as "訂單狀態",
    o.created_at at TIME ZONE 'UTC' AT TIME ZONE 'Asia/Taipei' as "待確認時間",
    o.confirmed_at AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Taipei' as "待付款時間",
    min(p.paid_at) AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Taipei' as "付款時間",
    o.completed_at AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Taipei' as "已出貨時間",
    min(retailer_stores."name") as "KOL名稱",
    sum(oi.suppliable_quantity*cs.campaign_price) as "訂單金額",
    min(supplier_stores."name") as "供應商名稱",
    min(campaigns.slug) as "活動ID",
    min(campaigns.title) as "活動名稱",
    coalesce(
        case
            when (case when o.supplier_status = 'canceled' then 'canceled' else o.supplier_status end) = 'canceled' then
                nullif(
                    concat_ws('、',
                        case when o.created_at is null then '缺少待確認時間' end,
                        case when o.confirmed_at is null then '缺少待付款時間' end
                    ),
                    ''
                )
            when (case when o.supplier_status = 'canceled' then 'canceled' else o.supplier_status end) = 'completed' then
                nullif(
                    concat_ws('、',
                        case when o.created_at is null then '缺少待確認時間' end,
                        case when o.confirmed_at is null then '缺少待付款時間' end,
                        case when o.completed_at is null then '缺少已出貨時間' end
                    ),
                    ''
                )
            else
                nullif(
                    concat_ws('、',
                        case when o.created_at is null then '缺少待確認時間' end,
                        case when o.confirmed_at is null then '缺少待付款時間' end
                    ),
                    ''
                )
        end,
        '正常'
    ) as "檢查流程"
from orders o
join order_items oi on oi.order_id = o.id
join campaign_sku cs on cs.id = oi.campaign_sku_id
left join payments p on p.order_id = o.id and p.paid_at is not null
left join campaign_retailer cr on cr.id = o.campaign_retailer_id
left join campaigns on campaigns.id = cr.campaign_id
left join suppliers on suppliers.id = campaigns.supplier_id
join stores supplier_stores on supplier_stores.id = suppliers.store_id
    and supplier_stores.is_test = false
left join retailers on retailers.id = cr.retailer_id
join stores retailer_stores on retailer_stores.id = retailers.store_id
    and retailer_stores.is_test = false
where o.created_at >= '2026-01-01 00:00:00'::timestamp
group by o.id, o.slug, o.supplier_status, o.created_at, o.confirmed_at, o.completed_at
order by o.id asc
;
"""

# SQL 2: KOL 每月訂單金額統計（依付款時間）
SQL_KOL_RANKING = """
with kol_monthly as (
    select
        to_char(
            p.paid_at AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Taipei',
            'YYYY-MM'
        ) as "月份",
        min(retailer_stores."name") as "KOL名稱",
        count(distinct o.id) as "當月訂單數量",
        sum(oi.suppliable_quantity * cs.campaign_price) as "金額加總"
    from orders o
    join order_items oi on oi.order_id = o.id
    join campaign_sku cs on cs.id = oi.campaign_sku_id
    join payments p on p.order_id = o.id and p.paid_at is not null
    left join campaign_retailer cr on cr.id = o.campaign_retailer_id
    left join campaigns on campaigns.id = cr.campaign_id
    left join suppliers on suppliers.id = campaigns.supplier_id
    join stores supplier_stores on supplier_stores.id = suppliers.store_id
        and supplier_stores.is_test = false
    left join retailers on retailers.id = cr.retailer_id
    join stores retailer_stores on retailer_stores.id = retailers.store_id
        and retailer_stores.is_test = false
    where p.paid_at >= '2026-01-01 00:00:00'::timestamp
      and o.created_at >= '2026-01-01 00:00:00'::timestamp
    group by
        to_char(
            p.paid_at AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Taipei',
            'YYYY-MM'
        ),
        retailer_stores."name"
),
monthly_totals as (
    select
        "月份",
        sum("金額加總") as "當月全KOL加總金額"
    from kol_monthly
    group by "月份"
),
ranked_kol as (
    select
        km."月份",
        km."KOL名稱",
        km."當月訂單數量",
        km."金額加總",
        mt."當月全KOL加總金額",
        dense_rank() over (
            partition by km."月份"
            order by km."金額加總" desc
        ) as "排行名次"
    from kol_monthly km
    join monthly_totals mt on mt."月份" = km."月份"
)
select
    current_timestamp AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Taipei' as "最後抓取時間",
    rk."月份",
    rk."排行名次",
    rk."KOL名稱",
    rk."當月訂單數量",
    rk."金額加總",
    round(
        (rk."金額加總"::numeric / rk."當月全KOL加總金額"::numeric * 100)::numeric,
        2
    ) as "該KOL當月總額占比%",
    rk."當月全KOL加總金額"
from ranked_kol rk
order by rk."月份" asc, rk."排行名次" asc
;
"""

# ==================== 主程式 ====================
def main():
    conn = None
    try:
        # 1. 連線到資料庫
        print("=" * 60)
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 開始執行")
        print("=" * 60)
        print("📡 正在連線到 PostgreSQL...")
        print(f"   主機: {DB_CONFIG['host']}:{DB_CONFIG['port']}")
        print(f"   資料庫: {DB_CONFIG['dbname']}")
        print(f"   使用者: {DB_CONFIG['user']}")

        conn = psycopg2.connect(**DB_CONFIG)
        print("✅ 資料庫連線成功！")

        # 準備輸出檔案路徑
        downloads = os.path.join(os.path.expanduser("~"), "Downloads")
        os.makedirs(downloads, exist_ok=True)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

        # ========== 查詢 1: 訂單狀態報表 ==========
        print("\n" + "=" * 60)
        print("📊 查詢 1: 訂單狀態報表")
        print("=" * 60)
        print("正在執行 SQL 查詢...")
        df_order = pd.read_sql_query(SQL_ORDER_STATUS, conn)

        row_count_order = len(df_order)
        if row_count_order == 0:
            print("⚠️  警告：訂單狀態查詢結果為 0 筆資料！")
        else:
            print(f"✅ 成功抓取資料：共 {row_count_order} 筆訂單")

        filename_order = os.path.join(downloads, f"order_status_report_{timestamp}.csv")
        print(f"\n💾 正在儲存 CSV 檔案...")
        print(f"   檔案路徑: {filename_order}")
        df_order.to_csv(filename_order, index=False, encoding="utf-8-sig")

        if os.path.exists(filename_order):
            file_size = os.path.getsize(filename_order)
            file_size_mb = file_size / (1024 * 1024)
            print(f"✅ CSV 檔案成功建立！")
            print(f"   檔案大小: {file_size_mb:.2f} MB ({file_size:,} bytes)")
        else:
            raise Exception("❌ 錯誤：訂單狀態報表檔案建立失敗！")

        # ========== 查詢 2: KOL 每月總金額排行 ==========
        print("\n" + "=" * 60)
        print("📊 查詢 2: KOL 每月總金額排行")
        print("=" * 60)
        print("正在執行 SQL 查詢...")
        df_ranking = pd.read_sql_query(SQL_KOL_RANKING, conn)

        row_count_ranking = len(df_ranking)
        if row_count_ranking == 0:
            print("⚠️  警告：KOL 排行查詢結果為 0 筆資料！")
        else:
            print(f"✅ 成功抓取資料：共 {row_count_ranking} 筆排行記錄")
            # 顯示月份統計
            if "月份" in df_ranking.columns:
                month_counts = df_ranking["月份"].value_counts().sort_index()
                print(f"   涵蓋月份：{', '.join(month_counts.index.tolist())}")

        filename_ranking = os.path.join(downloads, f"MS總金額排行_{timestamp}.csv")
        print(f"\n💾 正在儲存 CSV 檔案...")
        print(f"   檔案路徑: {filename_ranking}")
        df_ranking.to_csv(filename_ranking, index=False, encoding="utf-8-sig")

        if os.path.exists(filename_ranking):
            file_size = os.path.getsize(filename_ranking)
            file_size_mb = file_size / (1024 * 1024)
            print(f"✅ CSV 檔案成功建立！")
            print(f"   檔案大小: {file_size_mb:.2f} MB ({file_size:,} bytes)")
        else:
            raise Exception("❌ 錯誤：KOL 排行報表檔案建立失敗！")

        # ========== 資料摘要 ==========
        print("\n" + "=" * 60)
        print("📈 資料摘要")
        print("=" * 60)

        if row_count_order > 0:
            print("【訂單狀態報表】")
            status_counts = df_order["訂單狀態"].value_counts()
            print("訂單狀態分布：")
            for status, count in status_counts.items():
                print(f"   {status}: {count} 筆")

        if row_count_ranking > 0:
            print("\n【KOL 總金額排行】")
            if "月份" in df_ranking.columns:
                print("各月份 KOL 數量：")
                month_counts = df_ranking["月份"].value_counts().sort_index()
                for month, count in month_counts.items():
                    print(f"   {month}: {count} 位 KOL")

                # 驗算：用原始報表(付款時間)重算每月總額，應與排行檔一致
                try:
                    df_check = df_order.copy()
                    df_check["付款時間"] = pd.to_datetime(df_check["付款時間"], errors="coerce")
                    df_check["訂單金額"] = pd.to_numeric(df_check["訂單金額"], errors="coerce").fillna(0)
                    df_check = df_check[df_check["付款時間"].notna()]
                    df_check["月份"] = df_check["付款時間"].dt.strftime("%Y-%m")
                    paid_month_sum = (
                        df_check.groupby("月份", as_index=False)["訂單金額"]
                        .sum()
                        .rename(columns={"訂單金額": "原始報表(付款)月總額"})
                    )
                    rank_month_sum = (
                        df_ranking[["月份", "當月全KOL加總金額"]]
                        .drop_duplicates()
                        .sort_values("月份")
                    )
                    merged = paid_month_sum.merge(rank_month_sum, on="月份", how="outer").fillna(0)
                    merged["差額"] = merged["原始報表(付款)月總額"] - merged["當月全KOL加總金額"]
                    print("\n【驗算：原始報表 vs KOL排行（按付款月份）】")
                    mismatch = 0
                    for _, r in merged.sort_values("月份").iterrows():
                        print(
                            f"   {r['月份']}: 原始={r['原始報表(付款)月總額']:.1f}, "
                            f"排行={r['當月全KOL加總金額']:.1f}, 差額={r['差額']:.1f}"
                        )
                        if abs(float(r["差額"])) > 0.1:
                            mismatch += 1
                    if mismatch == 0:
                        print("✅ 驗算一致：每月總額皆相同")
                    else:
                        print(f"⚠️ 驗算有差異：共 {mismatch} 個月份不一致")
                except Exception as e:
                    print(f"⚠️ 驗算步驟略過：{e}")

        print("\n" + "=" * 60)
        print("✅ 執行完成！共產生 2 個 CSV 檔案")
        print("=" * 60)
        print(f"📄 檔案 1: order_status_report_{timestamp}.csv")
        print(f"📄 檔案 2: MS總金額排行_{timestamp}.csv")
        print("=" * 60)

    except psycopg2.Error as e:
        print("\n" + "=" * 60)
        print("❌ 資料庫錯誤")
        print("=" * 60)
        print(f"錯誤類型: {type(e).__name__}")
        print(f"錯誤訊息: {str(e)}")
        if hasattr(e, 'pgcode'):
            print(f"PostgreSQL 錯誤代碼: {e.pgcode}")
        if hasattr(e, 'pgerror'):
            print(f"PostgreSQL 詳細錯誤: {e.pgerror}")
        sys.exit(1)

    except Exception as e:
        print("\n" + "=" * 60)
        print("❌ 執行錯誤")
        print("=" * 60)
        print(f"錯誤類型: {type(e).__name__}")
        print(f"錯誤訊息: {str(e)}")
        import traceback
        print("\n詳細錯誤堆疊：")
        traceback.print_exc()
        sys.exit(1)

    finally:
        # 關閉資料庫連線
        if conn:
            conn.close()
            print("\n🔌 資料庫連線已關閉")

if __name__ == "__main__":
    main()
