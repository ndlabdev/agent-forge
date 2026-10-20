# Model Advisor — plan

> Created: 2026-10-20 · Trạng thái: **PLAN, chưa triển khai** — chờ các quyết định ở §11.
>
> Ký hiệu bằng chứng: **[code]** đã đọc trong code (có đường dẫn) · **[thử]** đã chạy thật · **[nguồn]** tài liệu bên ngoài (§12).

## 0. Tóm tắt

**Model Advisor** chạy **cùng một bộ eval của agent** trên vài model (Claude, GPT, Gemini, hoặc "auto"), **chấm tất cả bằng cùng một giám khảo**, rồi cho biết model nào đạt chất lượng bạn cần với chi phí thấp nhất. Nó so từng case theo cặp với model đang dùng và chỉ khuyến nghị đổi khi có đủ bằng chứng. Đổi model chỉ là một lần lưu bình thường: ra phiên bản mới, khôi phục được.

**Vì sao đáng làm:** các hãng lớn đã có lịch chạy, connector và agent (§2). Họ không thể khuyên khách dùng model của đối thủ cho rẻ hơn. Heedpilot đứng giữa cả ba nhà cung cấp, nên đây là khác biệt mà các hãng khó sao chép, và lợi ích đo được bằng tiền.

**Khoảng 70% đã có:** bộ eval, "Test before saving" (chạy eval với model khác mà không lưu), router 3 nhà cung cấp, BYOK, chi phí và thời gian của từng case.

**Nghiên cứu tìm ra 7 điều phải xử lý (§3.2).** Quan trọng nhất là giám khảo hiện **đổi theo model được test**, nên nếu dùng nguyên cơ chế này thì điểm của các model **không so sánh được** với nhau.

## 1. Vấn đề, mục tiêu, không làm

**Vấn đề.** Người dùng chọn model theo cảm tính, dẫn đến hai kiểu lãng phí:
- dùng model đắt (5 credit/run) cho việc model 1 credit làm tốt như nhau;
- dùng model rẻ cho việc khó, câu trả lời kém mà không ai biết.

Analytics "model comparison" hiện có không trả lời được câu hỏi này (§3.2, F5).

**Mục tiêu:**
1. So 2–5 model trên **cùng các case**, chấm **công bằng**, với kết quả theo cặp từng case.
2. Báo **chất lượng**, **chi phí** (credit, và USD thật khi dùng key riêng), **tốc độ**, cùng "chi phí cho mỗi câu trả lời đạt".
3. Khuyến nghị **trung thực**: nói "chưa đủ bằng chứng" khi bộ test nhỏ hoặc kết quả sát nhau.
4. Đổi model bằng một lần lưu bình thường (phiên bản mới, khôi phục được, chạy các bộ eval tự động).

**Không làm ở bản đầu:**
- tự đổi model mà không hỏi;
- định tuyến từng câu hỏi theo kết quả (đó là router học được, việc khác và lớn hơn);
- agent nhiều bước (bước đầu cấm bản nháp, §3.1);
- case Deep Research (hệ số credit riêng, mô hình khác);
- so sánh trên lượng truy cập thật (shadow / canary: làm sau, §10).

## 2. Thị trường (2026) — vì sao là khác biệt

- **ChatGPT** (Work từ 7/2026, workspace agents), **Claude** (Managed Agents, Cowork) và **Gemini Enterprise** (Agent Studio, Workspace Studio) đều đã có agent theo lịch, theo sự kiện, connector và phân quyền [nguồn]. Mỗi hãng chỉ bán model của mình.
- **Công cụ eval cho developer** (Braintrust, LangSmith, OpenRouter với Ori Eval) cho phép so model trên tập dữ liệu, nhưng dành cho kỹ sư. Người dùng phải tự dựng bộ chấm, tự chạy, tự đọc số [nguồn].
- Các nguồn đều đồng ý: **bảng xếp hạng công khai là cơ sở yếu** để chọn model cho một công việc cụ thể. Nên đo **chi phí trên mỗi câu trả lời đạt** bằng tiêu chí của chính mình [nguồn].

→ Heedpilot ghép ba thứ mà người không phải kỹ sư cũng dùng được: **bộ test của chính agent** + **ba nhà cung cấp** + **một nút đổi model có kiểm soát phiên bản**.

## 3. Hiện trạng và phát hiện

### 3.1 Đã có [code]

| Thành phần | Ở đâu | Dùng cho Model Advisor |
|---|---|---|
| Bộ eval: tối đa 50 case, kiểm tra tự động (`contains`, `regex`, `equals`…), giám khảo (`judge`), kiểm tra nguồn | `models/eval.py`, `docs/features/evals.md` | Dùng nguyên |
| Eval của bản nháp: `eval_runs.draft = {model_preference: …}`, chạy trên một bản sao agent không được lưu | `eval_runner.apply_draft`, `tasks.py:352` | Mỗi model = một eval bản nháp |
| Kết quả từng case: `passed`, `score`, `output`, `total_cost` (USD), `duration_ms` | `EvalCaseResult` | Đủ số liệu chất lượng, chi phí, tốc độ |
| Lặp lại 1 hoặc 3 lần, đánh dấu "flaky" | `eval_runs.repeats`, `flaky` | Đo độ ổn định |
| Ước tính credit (có tính BYOK, case research, phần chấm điểm) | `eval_harness._estimate` | Cộng cho N model |
| Tool có tác động thật (gửi, ghi, trả tiền) chạy dạng stub trong eval; không chờ duyệt | `tools/dry_run.py` | So các model **an toàn**, như nhau |
| Danh mục model có `supports_tools`, `supports_vision`, `context_window`, `max_output_tokens`, `credit_cost`, giá | `models/ai_model.py` | Lọc model không chạy được agent |
| Cache kết quả chấm 7 ngày theo (giám khảo, tiêu chí, input, output) | `eval_scoring.judge` | Chạy lại rẻ hơn |
| Lưu qua `agent_history`: phiên bản mới, khôi phục được, bộ eval tự chạy | `core/agent_history.py` | Nút "Switch to …" |

### 3.2 Phát hiện khi nghiên cứu (phải xử lý)

| # | Phát hiện | Bằng chứng | Hệ quả |
|---|---|---|---|
| F1 | **Giám khảo đổi theo model được test**: `pick_judge_model` lấy `EVAL_JUDGE_MODEL`, không có thì lấy **model rẻ nhất cùng nhà cung cấp** với model được test | [code] `eval_scoring.py:57`, `eval_runner.py:389–407`; tài liệu evals §6 "The judge goes by the tested model" | Claude bị Haiku chấm, GPT bị Nano chấm, Gemini bị Flash-Lite chấm: **ba thước đo khác nhau**, cộng thiên lệch "cùng nhà" (self-preference [nguồn]). **Phải có một giám khảo cố định cho cả lần so sánh** (§4.4) |
| F2 | Mỗi bộ test chỉ được chạy **1 eval một lúc**; số eval cùng lúc: Pro 2, Business 5 | [code] `eval_harness.py` (`EVAL_ALREADY_RUNNING`, `EVALS_AT_ONCE`) | So N model bằng N eval riêng thì bị chặn ngay. Cần một **lần so sánh** làm cha, có N eval con được phép chạy song song và tính là **1 eval** (§4.3) |
| F3 | Mỗi bộ test giữ **50 eval mới nhất** | [code] `eval_runner.py:300` `KEEP_EVALS_PER_SUITE` | Mỗi lần so 4 model sẽ đẩy 4 eval thường ra khỏi lịch sử. Eval con không được tính vào 50 cái đó (§4.9) |
| F4 | Credit **cố định theo model** (1 / 3 / 5 mỗi run), không theo token. BYOK thì không tốn credit nhưng trả USD thật cho nhà cung cấp | [code] `_estimate`, `get_credit_cost`; PRICING.md | Hiển thị **cả hai**: credit (key của nền tảng) và **USD đo được** (người dùng key riêng quan tâm) |
| F5 | Analytics "model comparison" so **lịch sử run**: các model làm những việc khác nhau, chỉ đếm run thành công | [code] `analytics.py:353` | Không trả lời được "model nào đủ tốt cho việc này". Model Advisor là cách đo đúng, theo cặp |
| F6 | Evals **chỉ có ở Pro và Business** (`_require_paid`), nhưng bảng giá L3 ghi "mọi gói" | [code] `eval_harness.py:46` | **Đã sửa** bảng giá (`0d46495`), thêm test đồng bộ. Model Advisor cũng thuộc Pro và Business |
| F7 | Giám khảo yếu chấm sai: Flash-Lite coi một câu đã được 👍 là lỗi, chấm câu trả lời đã ngắn là "quá dài" | [thử] Auto-Optimize B1/B3, 2026-10-20 | Chất lượng giám khảo **quyết định** chất lượng khuyến nghị. Giám khảo yếu thì phải nói rõ và giảm độ tin của khuyến nghị (§4.4) |

**Ràng buộc môi trường hiện tại [thử]:** chỉ `gemini-3.5-flash-lite` chạy được. Anthropic và OpenAI hết credit API; `gemini-3.8-flash` timeout (có lẽ hết quota miễn phí 20 request/ngày). Muốn chạy thử thật **so sánh giữa các nhà cung cấp** thì phải nạp credit cho ít nhất một nhà cung cấp nữa (§11, Q6).

## 4. Thiết kế

### 4.1 Luồng người dùng

1. **Evals** → chọn một bộ test → **Compare models**.
2. **Chọn model** (2–5): mỗi dòng có credit/run, "your key" nếu có BYOK, và lý do nếu không chọn được (§4.2). Model đang dùng luôn được chọn sẵn, làm **mốc so sánh**. Có thể chọn **"Auto (router)"** để xem router tự chọn có ổn không.
3. **Ước tính trước khi chạy:** tổng credit (theo model và phần chấm điểm), thời gian, giám khảo sẽ dùng. Cảnh báo khi bộ test ít hơn 8 case hoặc có case Deep Research (sẽ bỏ qua).
4. **Đang chạy:** tiến độ theo từng model, huỷ được. Xong thì có thông báo.
5. **Kết quả** (§4.5–4.6): thẻ khuyến nghị, bảng so sánh, ma trận case × model, xem câu trả lời của các model cạnh nhau.
6. **Switch to X**: hộp xác nhận ghi rõ được gì, mất gì ("rẻ hơn 40%, trượt 0 case so với hiện tại") → lưu như mọi lần lưu.

### 4.2 Chọn ứng viên — loại model không chạy được agent

Một model **không chọn được** (kèm lý do) khi:
- agent có tool mà model không có `supports_tools`;
- case có ảnh mà model không `supports_vision` (case hiện là văn bản; kiểm tra để phòng sau này);
- agent có `output_schema` mà nhà cung cấp không hỗ trợ structured output kiểu native (dùng `structured.native_param`). Nếu vẫn chạy được bằng cách kiểm tra rồi sửa (repair) thì cảnh báo chứ không chặn;
- input dài nhất cộng system prompt vượt `context_window` (ước theo ký tự / 4);
- model đã tắt (`is_active = false`).

Theo gói: Model Advisor chỉ có ở Pro và Business (theo Evals); trong đó chọn được mọi model (code hiện tại cho Pro dùng mọi model, xem PENDING_DECISIONS A5). Case **Deep Research** bị bỏ qua và được ghi rõ.

### 4.3 Chạy — một "lần so sánh" và N eval con

- Bảng mới **`model_comparisons`** (§4.9) gồm: agent, bộ test, người tạo, danh sách model, model mốc, **giám khảo**, số lần lặp, trạng thái, credit ước tính và đã dùng, khuyến nghị (JSON).
- Mỗi model là **một eval con** (`eval_runs.comparison_id`, `draft = {model_preference}`). Mọi thứ khác dùng lại nguyên: đưa case ra chạy, chấm, sweep, tính tiền, huỷ.
- **Ngoại lệ cho F2:** eval con của cùng một lần so sánh được chạy song song trên cùng bộ test. Cả lần so sánh tính là **1 eval** trong `EVALS_AT_ONCE`.
- **Công bằng về thời điểm:** các eval con đưa case ra **xen kẽ** (case 1 của mọi model, rồi case 2…), không chạy hết model này rồi mới sang model khác. Nhờ vậy độ tải của nhà cung cấp và cache ảnh hưởng đều nhau. Tổng số case chạy cùng lúc vẫn trong giới hạn của gói (`get_concurrent_limit`).
- **Lỗi của nhà cung cấp ≠ model kém:** "overloaded / quota / timeout" (đã gặp thật ngày 2026-10-20) được thử lại tối đa 2 lần với thời gian chờ tăng dần. Vẫn lỗi thì case ghi **"couldn't run (provider)"**, không tính là trượt. Model có quá 20% case không chạy được thì **không được khuyến nghị**.
- **Mốc:** model đang dùng chạy như một eval con có `draft = null` nếu agent đang lưu đúng model đó, để khớp với lịch sử eval thường.
- **Huỷ:** dừng đưa case mới cho mọi eval con; case đang chạy chạy nốt; kết quả từng phần vẫn hiển thị, đánh dấu "partial".

### 4.4 Chấm công bằng (lõi của tính năng)

Nghiên cứu [nguồn] chỉ ra giám khảo AI có thiên lệch:
- **tự ưu ái** câu trả lời của mình hoặc của cùng họ model (self-preference; có giả thuyết do text "quen" với nó);
- **ưu ái câu dài** (verbosity);
- **thứ tự** khi so cặp (position).

Một **ban giám khảo** gồm nhiều model nhỏ khác họ (PoLL) khớp với đánh giá của người hơn một giám khảo lớn, ít thiên lệch hơn và rẻ hơn khoảng 7 lần [nguồn].

**Quy tắc chọn giám khảo cho một lần so sánh** (cố định cho mọi model, lưu vào `model_comparisons.judge`):
1. Có `EVAL_JUDGE_MODEL` thì dùng nó cho mọi ứng viên (thay cho quy tắc "theo nhà cung cấp" của F1).
2. Không có: **ban giám khảo** gồm model rẻ nhất của **mỗi nhà cung cấp đang hoạt động** (ví dụ Haiku, GPT-5.4 Nano, Flash-Lite), lấy **đa số**. Mỗi ứng viên được chấm bởi cả ba, tức có cả giám khảo "khác nhà", nên thiên lệch cùng nhà triệt tiêu một phần.
3. Chỉ một nhà cung cấp hoạt động: dùng một giám khảo, **ghi rõ** "judged by one model of the same family as some candidates" và hạ độ tin của khuyến nghị (§4.6).

Biện pháp chung:
- Giám khảo **không biết** câu trả lời do model nào viết (hiện đã như vậy).
- Chấm **từng câu trả lời độc lập** theo tiêu chí của case, không so cặp, nên không có thiên lệch thứ tự.
- Thêm vào prompt giám khảo: "độ dài không phải chất lượng, trừ khi tiêu chí nói vậy" (chống verbosity).
- Ban giám khảo **không thống nhất** (2–1) thì case được đánh dấu **"uncertain"** và hiển thị riêng.
- Ưu tiên kiểm tra **tự động** (`contains`, `regex`, `equals`): không thiên lệch. Bộ test chỉ có kiểm tra bằng giám khảo thì cảnh báo.
- **Tiền:** ban 3 giám khảo tốn 3 lần gọi chấm, nhưng mỗi lần dùng model rẻ nhất; tính theo `JUDGE_CALLS_PER_CREDIT` (1 credit / 10 lần) như hiện nay. Cache dùng lại kết quả.

### 4.5 Đo gì (mỗi model)

| Chỉ số | Cách tính | Ghi chú |
|---|---|---|
| **Đạt** | số case mà mọi lần lặp đều đạt / số case chạy được | dùng nguyên quy tắc passed / failed / flaky hiện có |
| **Flaky** | số case lúc đạt lúc trượt (khi lặp 3 lần) | nên khuyên lặp 3 khi kết quả sát nhau |
| **Không chạy được** | lỗi nhà cung cấp, quá context, tool không hỗ trợ | tách khỏi "trượt" |
| **Điểm giám khảo trung bình** | trung bình `score` của các case có giám khảo | phụ |
| **Credit / run** | `credit_cost` của model (0 với BYOK) | người dùng key của nền tảng trả cái này |
| **USD đo được / run** | trung bình `EvalCaseResult.total_cost` | người dùng key riêng trả cái này |
| **Chi phí / câu trả lời đạt** | tổng chi phí / số case đạt | chỉ số chính khi chọn [nguồn] |
| **Thời gian** | trung vị và p90 của `duration_ms` | |

### 4.6 Khuyến nghị — thống kê trung thực

Bộ test thường nhỏ (5–50 case), nên tỉ lệ đạt có **sai số lớn**. Đánh giá nên báo khoảng tin cậy, và **so theo cặp trên cùng câu hỏi** cho sai số nhỏ hơn hẳn so với so hai tỉ lệ riêng [nguồn: Miller 2024]. Ví dụ: 9/10 với 10/10 **không** nói được model nào tốt hơn.

**Quy tắc (rõ ràng, giải thích được):** gọi M là model mốc (đang dùng), X là ứng viên.
1. **Đủ bằng chứng:** ít nhất 8 case chạy được ở cả M và X, và không case nào "uncertain" ở chỗ chúng khác nhau. Không đủ thì kết luận là **"Not enough evidence"**, kèm gợi ý thêm case hoặc lặp 3 lần.
2. **"Cheaper, same quality":** X rẻ hơn M **và** đạt **mọi** case M đạt (mất 0 case theo cặp) **và** không quá 20% case không chạy được. Có thể nới thành "mất tối đa k case" nếu người dùng chọn; mặc định 0.
3. **"Better, costs more":** X đạt thêm ít nhất 2 case mà M trượt, không mất case nào. Ghi rõ chi phí tăng bao nhiêu.
4. **"Faster":** chất lượng như (2), trung vị nhanh hơn từ 30% trở lên.
5. Không có gì ở trên thì: **"Keep your current model"**.
6. Mỗi tỉ lệ đạt hiển thị kèm khoảng Wilson 95%. Mỗi khuyến nghị liệt kê **các case làm nên khác biệt**, bấm vào được để xem.
7. Giám khảo là một model duy nhất cùng họ với một ứng viên (§4.4, mục 3): khuyến nghị kèm cảnh báo, không gắn nhãn "Recommended".

**Không bao giờ tự đổi.** Khuyến nghị chỉ là gợi ý. Nút đổi luôn có hộp xác nhận.

### 4.7 Đổi model

`POST /agents/{id}/model-comparisons/{cid}/apply {model}`:
- cần quyền **manage** agent (giống lưu cấu hình);
- lưu qua `agent_history`: ra phiên bản mới, khôi phục được, bộ eval tự động chạy;
- agent đã được lưu lại sau khi so sánh xong thì hộp xác nhận báo (giống "Save these settings" hiện có);
- ghi audit "model_switched_by_advisor" với lần so sánh làm căn cứ.

### 4.8 Chi phí, giới hạn

- **Ước tính** = Σ theo model (số case × lặp × credit/run của model, = 0 nếu BYOK) + credit phần chấm điểm (số lần chấm × số giám khảo × số model / 10). Không đủ credit thì từ chối trước khi chạy.
- **Ví dụ:** 10 case, 4 model (1, 3, 3, 5 credit), lặp 1 lần, 1 tiêu chí giám khảo mỗi case, ban 3 giám khảo → 10 × 12 = 120 credit chạy + 120 lần chấm ≈ 12 credit → **khoảng 132 credit** (gói Pro có 1.200 credit/tháng). Phải hiển thị **trước** khi chạy.
- **Giới hạn:** tối đa 5 model; tối đa 50 case × 3 lần lặp; dùng chung `EVAL_STARTS_PER_HOUR` và tính là 1 eval trong `EVALS_AT_ONCE`.

### 4.9 Dữ liệu và API

**Bảng mới `model_comparisons`:** `id`, `agent_id`, `suite_id`, `user_id`, `org_id`, `models` (JSONB, có thứ tự), `reference_model`, `judge` (JSONB: `{mode: "single"|"panel", models: [...]}`), `repeats`, `status` (running / completed / partial / cancelled / failed), `estimated_credits`, `credits_used`, `recommendation` (JSONB), `agent_version`, `suite_revision`, `created_at`, `completed_at`. Index `(agent_id, created_at)` và `(user_id, status)` (tìm lần so sánh đang chạy).

**`eval_runs`:** thêm `comparison_id` (FK, có thể null, `ON DELETE CASCADE`), index một phần `WHERE comparison_id IS NOT NULL`.
- `KEEP_EVALS_PER_SUITE` chỉ đếm eval **không** có `comparison_id`.
- Giữ 20 lần so sánh mới nhất mỗi agent.

**API** (`api/v1/model_comparisons.py`; scope `evals:read` / `evals:run`, thêm `agents:write` cho apply):

| Method | Path | |
|---|---|---|
| GET | `/agents/{id}/model-comparisons/candidates?suite_id=` | model chọn được, lý do không chọn được, BYOK, credit/run |
| POST | `/agents/{id}/model-comparisons/estimate` | ước tính cho `{suite_id, models, repeats}` |
| POST | `/agents/{id}/model-comparisons` | bắt đầu; mọi kiểm tra như start eval + §4.2 |
| GET | `/agents/{id}/model-comparisons` | danh sách |
| GET | `/agents/{id}/model-comparisons/{cid}` | kết quả: số liệu từng model, ma trận case × model, khuyến nghị |
| POST | `/agents/{id}/model-comparisons/{cid}/cancel` | |
| POST | `/agents/{id}/model-comparisons/{cid}/apply` | `{model}` → lưu agent |

**Thay đổi trong lõi:**
1. `eval_runner.score`: eval con dùng **giám khảo của lần so sánh**, không gọi `pick_judge_model`. Ban giám khảo thì gọi N lần rồi lấy đa số.
2. Bỏ qua `EVAL_ALREADY_RUNNING` giữa các eval con của cùng một lần so sánh.
3. Đưa case ra xen kẽ.
4. Thử lại khi nhà cung cấp lỗi.
5. Khi eval con cuối cùng kết thúc: tính khuyến nghị (hàm thuần, có unit test) và gửi thông báo.

### 4.10 An toàn và riêng tư

- Run của case là `origin = eval`: tool có tác động thật chạy dạng stub, không chờ duyệt, không gọi webhook, không vào thống kê (như eval hiện nay).
- **Dữ liệu đi đâu:** input của case gửi tới **mọi nhà cung cấp** được chọn, và câu trả lời gửi tới các giám khảo. Hộp chọn model ghi rõ "Your test cases are sent to: Anthropic, OpenAI, Google". Trang Privacy đã liệt kê cả ba.
- BYOK: run của nhà cung cấp nào dùng key người dùng của nhà cung cấp đó (như run thường). Giám khảo chạy key của nền tảng, trừ khi người dùng có key của nhà cung cấp giám khảo.
- Agent của tổ chức: gói và credit của tổ chức; xem cần quyền như Evals, đổi model cần quyền **manage**.

## 5. Giao diện

- **Evals tab:** nút **Compare models** trên mỗi bộ test, và danh sách các lần so sánh trước.
- **Hộp chọn:** danh sách model theo nhà cung cấp, credit/run, nhãn "your key", lý do bị khoá; chọn số lần lặp; ước tính (credit, thời gian, giám khảo); dòng ghi nơi dữ liệu được gửi tới.
- **Kết quả:**
  1. Thẻ khuyến nghị: một câu, các case làm nên khác biệt, nút **Switch to X**.
  2. Bảng: model / đạt (khoảng 95%) / flaky / không chạy được / credit / USD / chi phí cho mỗi câu đạt / thời gian.
  3. Ma trận case × model (✓ ✗ ~ ?) để thấy ngay case nào chỉ model đắt mới đạt.
  4. Bấm một ô để xem câu trả lời của các model cạnh nhau, kèm lý do của giám khảo.
- **Trợ năng:** ma trận là `<table>` có tiêu đề hàng và cột; ký hiệu có chữ cho trình đọc màn hình; màu đạt AA (theo `.primary-aa`).

## 6. Rủi ro và cách giảm

| Rủi ro | Cách giảm |
|---|---|
| Giám khảo sai → khuyến nghị sai (F7) | Ban giám khảo, đánh dấu "uncertain", ưu tiên kiểm tra tự động, khuyến nghị thận trọng (mất 0 case) |
| Bộ test quá nhỏ hoặc không đại diện | Tối thiểu 8 case để khuyến nghị; gợi ý "Add to test suite" từ các run thật; báo khoảng tin cậy |
| Model thay đổi theo thời gian (nhà cung cấp cập nhật) | Kết quả ghi ngày và phiên bản model; gợi ý so sánh lại sau 30 ngày hoặc khi danh mục model đổi (`model_lifecycle`) |
| Tốn credit ngoài dự tính | Ước tính và xác nhận trước; kiểm tra credit trước khi chạy; dừng ở trạng thái "partial" khi hết credit (như eval) |
| Nhà cung cấp quá tải hoặc hết quota | Thử lại; tách "không chạy được"; không khuyến nghị model có trên 20% case không chạy được |
| Đổi model làm hỏng việc chưa có trong bộ test | Phiên bản mới khôi phục được; gợi ý bật eval tự động; hộp xác nhận nói rõ chỉ đã kiểm trên N case |
| Lộ dữ liệu cho nhà cung cấp người dùng không muốn | Ghi rõ nơi gửi; người dùng tự chọn model |

## 7. Kiểm thử

- **Unit (không cần LLM):**
  - quy tắc khuyến nghị: bảng các tình huống (mốc tốt nhất; rẻ hơn mà như nhau; tốt hơn mà đắt hơn; chưa đủ bằng chứng; flaky; quá nhiều case không chạy được; giám khảo đơn);
  - khoảng Wilson;
  - lọc ứng viên (tool, structured output, context);
  - ước tính credit;
  - đa số của ban giám khảo, case "uncertain".
- **Tích hợp (Postgres):**
  - bắt đầu, có N eval con, tính là 1 eval;
  - không vướng `EVAL_ALREADY_RUNNING`;
  - lưu trữ 50 + 20;
  - huỷ, hết credit, "partial";
  - đổi model ra phiên bản mới và bộ eval tự động chạy;
  - quyền: viewer không đổi được, agent tổ chức;
  - scope của API key.
- **Thử ngược:** gỡ giám khảo cố định thì test "cùng một giám khảo cho mọi model" phải trượt.
- **Giao diện (Playwright, thao tác thật):** chọn model, xác nhận, xem kết quả, bấm đổi rồi huỷ; axe; 390 px.
- **Chạy thật:** cần **ít nhất 2 nhà cung cấp** hoạt động (Q6):
  - T1: agent hỗ trợ khách, 10 case có kiểm tra tự động; so Flash-Lite, model đang dùng, model 3 credit.
  - T2: bộ test có case model rẻ trượt; kỳ vọng không khuyến nghị model rẻ.
  - T3: bộ 4 case; kỳ vọng "Not enough evidence".
  - T4: nhà cung cấp quá tải giả lập; kỳ vọng "couldn't run", không khuyến nghị.
  - T5: BYOK; kỳ vọng 0 credit và hiện USD.

## 8. Giai đoạn

| GĐ | Nội dung | Cổng |
|---|---|---|
| **MA0** | Thử trước: đo độ thống nhất của ban giám khảo trên bộ case có đáp án (khi có ≥ 2 nhà cung cấp); chốt các ngưỡng (8 case, 20%, 30%) | Số liệu ghi vào plan |
| **MA1** | Backend: bảng và migration, API, eval con, giám khảo cố định / ban giám khảo, xen kẽ, thử lại, lưu trữ | Unit + Postgres xanh; thử ngược |
| **MA2** | Khuyến nghị (hàm thuần), Wilson, đổi model qua `agent_history`, thông báo, audit | Bảng tình huống xanh |
| **MA3** | Giao diện: hộp chọn, kết quả, ma trận, so câu trả lời, đổi model | Playwright + axe |
| **MA4** | Chạy thật T1–T5; tài liệu `docs/features/model-advisor.md`; chỉ sau đó mới thêm vào landing | Kết quả chạy thật đạt |

## 9. Đo thành công

- Tỉ lệ lần so sánh có kết luận rõ (không phải "Not enough evidence"); thấp thì bộ test của người dùng đang quá nhỏ, cần giúp họ thêm case.
- Tỉ lệ khuyến nghị được áp dụng, và **eval tự động sau khi đổi** vẫn đạt (đổi mà không hồi quy).
- Credit tiết kiệm được mỗi tháng nhờ đổi xuống model rẻ hơn. Đây là con số đưa lên landing **khi đã có thật**.

## 10. Làm sau

- Agent nhiều bước: so model **từng bước**.
- Chạy song song trên lượng truy cập thật (shadow / canary) trước khi đổi hẳn.
- Gợi ý so sánh lại khi danh mục có model mới (`model_lifecycle`).
- Định tuyến theo loại câu hỏi (dựa trên dữ liệu so sánh tích luỹ).

## 11. Cần bạn quyết định

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Giám khảo mặc định: **ban 3 giám khảo rẻ** (mỗi nhà cung cấp một) hay **một model mạnh** cố định (`EVAL_JUDGE_MODEL`)? | Ban giám khảo (ít thiên lệch hơn, rẻ hơn [nguồn]); cho phép cấu hình một model mạnh |
| Q2 | Gói nào có? | Pro và Business (như Evals); Business được 5 model, Pro 3 model |
| Q3 | Mức chặt mặc định khi khuyến nghị model rẻ hơn: mất **0** case hay cho phép mất **1**? | 0 (an toàn); người dùng tự nới được |
| Q4 | Có so cả **"Auto (router)"** không? | Có: kiểm tra luôn router |
| Q5 | Tối thiểu bao nhiêu case để khuyến nghị? | 8 (dưới mức đó chỉ hiện số liệu) |
| Q6 | **Môi trường kiểm thử thật:** nạp credit cho Anthropic hoặc OpenAI (hoặc bật trả phí Gemini) | Cần cho MA0 và MA4: hiện chỉ một model chạy được |
| Q7 | Đưa lên landing khi nào? | Chỉ sau khi MA4 đạt, kèm số liệu thật |

## 12. Nguồn

- Thị trường: [ChatGPT Enterprise release notes](https://help.openai.com/en/articles/10128477-chatgpt-enterprise-and-edu-release-notes) · [Workspace agents](https://openai.com/index/introducing-workspace-agents-in-chatgpt/) · [Claude Managed Agents (eesel)](https://www.eesel.ai/blog/claude-managed-agents) · [Anthropic 2026 launches](https://linas.substack.com/p/anthropic-claude-2026-every-launch-guide) · [Gemini Enterprise](https://cloud.google.com/blog/products/ai-machine-learning/the-new-gemini-enterprise-one-platform-for-agent-development) · [Cloud Next 2026](https://thenextweb.com/news/google-cloud-next-ai-agents-agentic-era)
- Công cụ so sánh model: [Braintrust — OpenRouter alternatives](https://www.braintrust.dev/articles/openrouter-alternatives-2026) · [Braintrust — LLM routers](https://braintrust.dev/articles/best-llm-routers-2026) · [Leaderboards are cost traps](https://tkmxai.it.com/llm-leaderboards-are-cost-traps)
- Thiên lệch của giám khảo AI: [Self-Preference Bias in LLM-as-a-Judge](https://arxiv.org/pdf/2410.21819) · [LLMs-as-Judges survey](https://arxiv.org/pdf/2412.05579) · [CALM — Justice or Prejudice?](https://arxiv.org/html/2410.02736v1) · [Replacing Judges with Juries (PoLL)](https://arxiv.org/pdf/2404.18796)
- Thống kê cho eval: [Adding Error Bars to Evals (Miller, 2024)](https://arxiv.org/abs/2411.00640)
