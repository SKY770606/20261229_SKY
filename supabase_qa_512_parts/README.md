# Supabase 分批匯入

原始完整 SQL 約 2.17 MB，超過 SQL Editor 的單次查詢大小限制。此目錄將資料拆成 6 批，每批 50 筆；最大 SQL 檔為 365,730 bytes，低於 1 MB。

在 Supabase SQL Editor 使用 `postgres` 角色，依下表順序執行。每次開啟空白查詢，貼上一個檔案的全部內容，再按 Run。

| 順序 | 檔案 | 用途與預期結果 |
| --- | --- | --- |
| 1 | [00_create_table.sql](00_create_table.sql) | 啟用 pgvector、建立 `public.qa_512`，並啟用 RLS。 |
| 2 | [01_insert_001_050.sql](01_insert_001_050.sql) | 匯入 ID 1～50，結果 `imported_batch_rows = 50`。 |
| 3 | [02_insert_051_100.sql](02_insert_051_100.sql) | 匯入 ID 51～100，結果 `imported_batch_rows = 50`。 |
| 4 | [03_insert_101_150.sql](03_insert_101_150.sql) | 匯入 ID 101～150，結果 `imported_batch_rows = 50`。 |
| 5 | [04_insert_151_200.sql](04_insert_151_200.sql) | 匯入 ID 151～200，結果 `imported_batch_rows = 50`。 |
| 6 | [05_insert_201_250.sql](05_insert_201_250.sql) | 匯入 ID 201～250，結果 `imported_batch_rows = 50`。 |
| 7 | [06_insert_251_300.sql](06_insert_251_300.sql) | 匯入 ID 251～300，結果 `imported_batch_rows = 50`。 |
| 8 | [07_verify.sql](07_verify.sql) | 同步 ID 序列、更新統計資料、檢查筆數與向量維度，以及列出缺少的 ID。 |

每個 SQL 檔都有自己的交易，執行成功即會提交。每批採用 upsert；若中途失敗，修正後可重跑該批，已有相同 ID 的資料會更新。

新建資料表完成匯入後，驗證查詢應顯示：

- `total_rows = 300`、`imported_rows = 300`。
- `min_id = 1`、`max_id = 300`。
- `min_dimensions = 512`、`max_dimensions = 512`。
- `missing_id` 查詢沒有任何資料列。

若原資料表已有 ID 1～300 以外的資料，這些資料會保留，`total_rows` 可能大於 300。

已在本機逐筆核對所有 QA 文字與 512 維向量，確認與 `qa_512.csv` 一致。尚未連線至 Supabase 執行。

資料表維持 RLS，未新增前端讀寫政策。語義查詢應繼續使用 `BAAI/bge-small-zh-v1.5` 與相同的正規化設定。

參考：[Supabase 公告的 SQL Editor 1 MB 查詢大小限制](https://supabase.com/changelog/29239-dashboard-weekly-updates-02-09-24-09-09-24)。
