# AI 線上客服系統

在 Streamlit 聊天介面輸入室內裝修問題，即可查看最相近的答案，並展開另外兩筆相關問答。

## 安裝與啟動

在專案根目錄使用 uv 與 Python 3.14。已有 `.venv` 時，可直接執行安裝與啟動指令。

```powershell
uv sync --locked
uv run --no-sync streamlit run main.py --server.address 127.0.0.1 --server.port 8502
```

開啟 [本機客服頁面](http://127.0.0.1:8502)。首次查詢時會載入 CPU 向量模型。已有相同版本的模型快取時，會直接沿用。

## Supabase 設定

在專案根目錄的 `.env` 填入專案 URL，以及有權讀取資料表的 API 金鑰。

```dotenv
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-server-side-key
```

儲存設定後重啟 Streamlit。金鑰只由 Python 後端讀取，請將 `.env` 留在本機。

資料表使用 `public.merged_qa_768`，欄位為 `id`、`question`、`answer`、`embedding`。`id` 必須唯一，`embedding` 為 `vector(768)`，可從既有的 `merged_qa_768.csv` 匯入。

## 查詢方式

1. 在本機用與原始 CSV 相同版本的 `BAAI/bge-base-zh-v1.5` 把問句轉為正規化的 768 維向量。
2. 從 Supabase 分頁取得既有問答及向量並快取五分鐘。
3. 在 Python 計算餘弦相似度，顯示排名前 3 的問答。

若 Supabase 無法讀取資料列，應用程式會使用專案內的向量 CSV，並在答案下方標明來源。若 Supabase 回傳權限不足，請確認金鑰對應的資料庫角色可以 SELECT 該資料表。

此模型僅供教學展示。

## Local data

This repository contains the application code. Provide an authorized copy of
`merged_qa_768.csv` in the project root to enable the local fallback when
Supabase cannot be reached.
