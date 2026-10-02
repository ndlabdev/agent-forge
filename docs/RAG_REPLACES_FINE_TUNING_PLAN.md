# Kế hoạch: Bỏ Fine-tuning, xây RAG thế hệ mới (bản 2)

> Trạng thái: **Đã triển khai đủ 4 giai đoạn** (branch `feat/rag-v2`) · Cập nhật: 2026-10-02
> Bối cảnh: sản phẩm **chưa deploy, chưa có người dùng thật** → không cần lộ trình chuyển tiếp hay giữ tương thích ngược; thay thẳng và xoá phần lỗi thời.

## 1. Tóm tắt quyết định

| Hạng mục | Quyết định đề xuất |
|---|---|
| Fine-tuning | **Xoá hoàn toàn** (code, bảng, UI, task Celery). Lý do: đang không có tác dụng ("Apply Model" bị router bỏ qua) và OpenAI đang thu hẹp nền tảng fine-tuning. |
| Vector store | **Bỏ Chroma, chuyển sang pgvector** trên Postgres 18 (phân tích ở mục 3). |
| Tìm kiếm | **Hybrid**: full-text Postgres + vector, gộp bằng Reciprocal Rank Fusion, rồi **rerank**. |
| Embedding | `gemini-embedding-2` (đa phương thức, 1536 chiều) qua lớp `EmbeddingProvider` có thể đổi; dự phòng OpenAI `text-embedding-3-large`. |
| Cách agent dùng tri thức | **Agentic RAG**: tool `search_knowledge` / `read_document` + pre-retrieval nhẹ có ngưỡng. |
| Trích dẫn | Claude: **search result content blocks** (trích dẫn gốc). Gemini/GPT: nguồn đánh số `[n]` do hệ thống tự gắn. |
| Thay phần "hành vi" của fine-tuning | **Learned Examples** — few-shot động từ quỹ đạo run tốt. |

## 2. Nghiên cứu — công nghệ RAG đang dẫn đầu (10/2026)

- **Kiến trúc chuẩn đã ổn định**: hybrid (BM25 + dense) + reranker, tuỳ chọn graph và vòng lặp agentic ([futureagi](https://futureagi.com/blog/rag-architecture-llm-2025/)). Hybrid với RRF thắng từng phương pháp riêng lẻ trên BEIR/MTEB ([atlan](https://atlan.com/know/advanced-rag-techniques/)).
- **Contextual Retrieval** (Anthropic): thêm ngữ cảnh vào trước mỗi chunk trước khi index; kết hợp rerank giảm **67%** lỗi truy hồi ([substack](https://nandigamharikrishna.substack.com/p/7-advanced-rag-techniques-that-deliver)).
- **Reranker** cross-encoder tăng trung bình ~33% độ chính xác ([substack](https://nandigamharikrishna.substack.com/p/7-advanced-rag-techniques-that-deliver)). Bảng xếp hạng 02/2026: Zerank-2, Cohere Rerank 4 Pro, Voyage rerank-2.5 dẫn đầu ([agentset](https://agentset.ai/rerankers), [futureagi](https://futureagi.com/blog/best-rerankers-for-rag-2026/)).
- **Agentic RAG**: model tự quyết định khi nào tìm, tìm gì, tìm lại ([arxiv 2506.10408](https://arxiv.org/pdf/2506.10408)).
- **Embedding**: Gemini có `gemini-embedding-2` — model embedding **đa phương thức** đầu tiên của Gemini API (text, ảnh, video, audio, tài liệu), 128–3072 chiều (Matryoshka), 8.192 token ([Google](https://ai.google.dev/gemini-api/docs/embeddings)). OpenAI vẫn ở thế hệ `text-embedding-3-*` ([OpenAI](https://developers.openai.com/api/docs/guides/embeddings)).
- **Trích dẫn gốc của Claude**: *search result content blocks* — truyền kết quả truy hồi (qua tool result hoặc user message), Claude tự trích dẫn với `search_result_location` + `cited_text`; mọi model đang hoạt động đều hỗ trợ ([Anthropic](https://platform.claude.com/docs/en/build-with-claude/search-results)).
- **RAG được quản lý bởi nhà cung cấp** (Gemini File Search, OpenAI vector stores): tiện nhưng **khoá vào một nhà cung cấp**; Gemini File Search không kết hợp được với các grounding tool khác ([Google](https://ai.google.dev/gemini-api/docs/file-search)). Không phù hợp nền tảng đa provider → **không dùng làm lõi**.
- **Postgres đã thành search engine**: pgvector 0.8 có *iterative index scans* cho truy vấn có lọc, build HNSW song song, `halfvec` ([dbi-services](https://www.dbi-services.com/blog/pgvector-a-guide-for-dba-part-2-indexes-update-march-2026/)); BM25 thật trong Postgres qua `pg_textsearch` 1.0 (03/2026, PG17/18) hoặc ParadeDB `pg_search` ([Tiger Data](https://www.tigerdata.com/blog/pg-textsearch-bm25-full-text-search-postgres)).

## 3. Chroma hay pgvector?

### Hiện trạng
`chromadb/chroma:0.6.3` + `chromadb-client==0.6.3` — **đã lỗi thời** (bản hiện hành 1.5.x, 04/2026). Postgres đang là `postgres:16-alpine`, chưa có extension vector.

### So sánh

| Tiêu chí | Chroma (tự host, 1.5.x) | pgvector (Postgres 18) |
|---|---|---|
| Hybrid (từ khoá + vector) | **Không làm được khi tự host**: sparse/BM25 báo lỗi *"Sparse vector indexing is not enabled in local"* ([issue #6185](https://github.com/chroma-core/chroma/issues/6185)); Hybrid Search API nằm trong tài liệu Chroma **Cloud** | Có: full-text Postgres sẵn có (+ BM25 thật qua `pg_textsearch` nếu cần) + vector, gộp RRF **trong 1 câu SQL** |
| Lọc theo quyền / KB / agent | Lọc metadata, phân quyền phải tự làm ở app | `WHERE user_id/kb_id/...` + JOIN thẳng với dữ liệu thật; iterative scans giữ recall khi lọc |
| Tính nhất quán | Hai nơi lưu (Postgres + Chroma) → lệch khi xoá/sửa, lỗi một nửa | **Một transaction**: xoá tài liệu là xoá luôn chunk + vector; backup/restore một chỗ |
| Vận hành | Thêm 1 service, 1 volume, 1 client, nâng cấp riêng | Không thêm service; dùng lại PgBouncer, backup, giám sát sẵn có |
| Hiệu năng ở quy mô của sản phẩm | Tốt | Tốt tới hàng chục triệu vector với HNSW; `halfvec` / binary quantization khi lớn hơn |
| Quy mô cực lớn (trăm triệu+) | Bản distributed / Cloud mạnh hơn | Cần tinh chỉnh, pgvectorscale, hoặc tách sau này |
| Đa phương thức | Có | Có (chỉ là vector — model embedding quyết định) |
| Khoá nhà cung cấp | Tính năng mạnh nhất nằm ở Cloud trả phí | Mã nguồn mở, chạy mọi nơi có Postgres |

### Kết luận
**Chọn pgvector.** Lý do quyết định: hybrid search là yêu cầu cốt lõi mà Chroma tự host không đáp ứng; gộp về một Postgres giúp nhất quán dữ liệu và bớt một service. Chroma chỉ đáng cân nhắc lại nếu sau này cần quy mô trăm triệu vector **và** chấp nhận dùng Chroma Cloud.

## 4. Kiến trúc đích

```
Ingest:  file ─► trích xuất (PDF/ảnh/text) ─► chunk theo cấu trúc ─► contextualize (model rẻ, prompt cache)
              ─► embed (EmbeddingProvider) ─► Postgres: kb_chunks(text, tsvector, embedding, metadata)

Query:   truy vấn ─► [full-text top 50] + [vector top 50] ─► RRF ─► rerank top 20 ─► ngưỡng ─► top k
              ─► Claude: search_result blocks (trích dẫn gốc) | Gemini/GPT: khối nguồn đánh số [n]

Agent:   bước 1: pre-retrieval nhẹ (chỉ chèn nếu vượt ngưỡng)
         mọi bước: tool search_knowledge(query, kb?) / read_document(doc_id, range)
         + Learned Examples (≤2 ví dụ vượt ngưỡng) trong user message → không phá prompt cache
```

**Bảng dữ liệu (Postgres)**: `kb_chunks`, `agent_examples`, `agent_memories` (thêm cột vector) — mỗi bảng có `embedding vector(1536)` + chỉ mục HNSW, `search_tsv tsvector` (cấu hình `simple` + `unaccent` để tiếng Việt có/không dấu đều tìm được) + chỉ mục GIN, và cột `embedding_model` để biết vector sinh từ model nào.

## 5. Loại bỏ phần lỗi thời

| Thành phần | Hành động |
|---|---|
| Fine-tuning: `api/v1/fine_tuning.py`, `api/admin/fine_tuning.py`, `models/fine_tune.py`, `schemas/fine_tune.py`, `utils/fine_tune_data.py`, task `start_fine_tune` / `poll_fine_tune_jobs` + lịch beat, `FineTuneTab` + `components/agent/fine-tune/*`, trang admin, types, constants, validations | **Xoá**; migration xoá bảng `fine_tune_*` (job đang chạy trên dev: huỷ) |
| `chromadb/chroma:0.6.3`, `chromadb-client`, `CHROMA_*`, `get_chroma_client` | **Xoá** sau khi chuyển dữ liệu sang pgvector |
| Embedding cứng `text-embedding-3-small` trong `memory.py` | Thay bằng `EmbeddingProvider` |
| Run memory "lưu mọi run, cắt 500 ký tự" | Thay bằng memory có lọc + Learned Examples |
| Chèn cố định top-5 KB vào mọi run | Thay bằng agentic + pre-retrieval có ngưỡng |
| `postgres:16-alpine` | Nâng lên `pgvector/pgvector:pg18` |

## 6. Hạn chế của RAG và cách xử lý

| # | Hạn chế | Xử lý |
|---|---|---|
| L1 | Vector trượt từ khoá chính xác (mã, tên riêng) | Hybrid full-text + vector + RRF |
| L2 | Chunk mất ngữ cảnh | Contextual retrieval lúc ingest; chunk theo cấu trúc (tiêu đề, đoạn, bảng) |
| L3 | Nhồi ngữ cảnh không liên quan | Rerank + ngưỡng; không đủ ngưỡng thì không chèn |
| L4 | Truy vấn cố định, không tìm lại | Agentic tool `search_knowledge`, tìm nhiều lần |
| L5 | Chunk thiếu phần trước/sau | Tool `read_document` mở rộng cửa sổ |
| L6 | Memory nhiễu / trùng | Chỉ lưu run tốt, khử trùng lặp, giới hạn / agent; Learned Examples tách riêng |
| L7 | Prompt injection qua tài liệu | Khung `<past_context>` + chính sách tĩnh trong system prompt (đã có); nội dung truy hồi là dữ liệu, không phải lệnh |
| L8 | Khoá nhà cung cấp embedding | `EmbeddingProvider` + cột `embedding_model` + job re-embed |
| L9 | Không đo được | Trace truy hồi trong debug; hit@k + tỉ lệ trích dẫn đúng trong Eval Harness |
| L10 | Không kiểm chứng được câu trả lời | Trích dẫn gốc (Claude) / `[n]` (khác) + UI danh sách nguồn |
| L11 | Độ trễ / chi phí | Một SQL cho hybrid; cache embedding truy vấn (Redis); rerank chỉ top 20; ngữ cảnh trong user message → giữ prompt cache |
| L12 | Tài liệu nhiều hình ảnh / bảng | Embedding đa phương thức (`gemini-embedding-2`) cho ảnh và trang PDF |

## 7. Learned Examples (thay phần "hành vi" của fine-tuning)

- **Nguồn**: nút "Use as example" trên run / tin nhắn thành công; gợi ý tự động từ run được 👍. *(Đính chính: hệ thống đã có sẵn 👍/👎 — `runs.rating` = +1/−1, không phải 1–5 sao; dữ liệu dev có 24 run 👍 — nên không cần thêm nút mới.)*
- **Lưu**: task, tóm tắt quỹ đạo (tool, input chính, kết quả rút gọn), câu trả lời — giới hạn token mỗi ví dụ.
- **Dùng**: ≤ 2 ví dụ gần nhất vượt ngưỡng, chèn `<examples>` vào user message: "làm theo cách tiếp cận, không chép nội dung".
- **Quản lý**: tab **Examples** thay tab Fine-tune; tối đa ~200 ví dụ / agent.

## 8. Lộ trình

| Giai đoạn | Nội dung | Ước lượng |
|---|---|---|
| **1. Nền móng** ✅ | Postgres 18 + pgvector; `EmbeddingProvider`; bảng `kb_chunks` / `agent_examples` / vector cho memory; chuyển ingest + recall sang Postgres; re-ingest dữ liệu dev; xoá Chroma; **xoá toàn bộ fine-tuning** | 3–4 ngày |
| **2. Chất lượng truy hồi** ✅ | Hybrid + RRF; rerank; ngưỡng; chunk theo cấu trúc; contextual retrieval | 4–5 ngày |
| **3. Agentic + trích dẫn + Examples** ✅ | Tool `search_knowledge` / `read_document`; search result blocks cho Claude, `[S#]` cho provider khác; UI nguồn; Learned Examples (gợi ý từ run 👍 sẵn có) + tab Examples | 5–6 ngày |
| **4. Đo lường** ✅ | Trace truy hồi; hit@k và trích dẫn trong Eval Harness; metrics Prometheus | 2 ngày |

## 9. Đo thành công

| Chỉ số | Mục tiêu |
|---|---|
| Retrieval hit@5 (bộ câu hỏi có nhãn) | ≥ 85% |
| Ngữ cảnh không liên quan được chèn | Giảm ≥ 50% |
| Token ngữ cảnh / run | Không tăng |
| Câu trả lời có trích dẫn đúng nguồn (agent có KB) | ≥ 90% |
| Số service hạ tầng | Giảm 1 (bỏ Chroma) |

## 10. Quyết định đã chốt (2026-10-02)

1. **Embedding**: `gemini-embedding-2`, 1536 chiều, qua `EmbeddingProvider` (OpenAI `text-embedding-3-large` làm dự phòng cấu hình được).
   Lưu ý kỹ thuật đã kiểm chứng: truyền một danh sách chuỗi cho `gemini-embedding-2` trả về **một** vector gộp — phải truyền mỗi văn bản là một `Content` riêng; giới hạn 8.192 token là **mỗi văn bản**; vượt quota trả 429 → retry có backoff.
2. **Reranker**: model rẻ sẵn có (Gemini 3.5 Flash-Lite) làm listwise reranker; thiết kế pluggable để đổi sang Cohere / Voyage sau.
3. **Tìm theo từ khoá**: full-text sẵn có của Postgres (`simple` + `unaccent`, GIN); nâng lên `pg_textsearch` khi cần.
4. **Chi phí contextual retrieval**: nền tảng chịu (không trừ credit người dùng), dùng model rẻ nhất có prompt caching; có giới hạn số chunk được tạo ngữ cảnh mỗi tài liệu.
5. **Thư viện**: nâng các SDK LLM (anthropic 1.11 / openai 3.23 — chuyển sang httpx2, google-genai 2.27), SQLAlchemy 2.1, Alembic 1.20, pypdf 6, cùng các bản minor tương thích; giữ nguyên các bản major không liên quan (redis 8, stripe 16, aioboto3 15, aiofiles 25, aiomysql 0.3) để review riêng.
