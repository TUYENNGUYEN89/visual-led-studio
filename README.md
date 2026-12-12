# LuminaLED Studio — Hệ Thống Full Autopilot Blog + RSS 2.0 + Auto-Pin 1000×1500 (\$0/Tháng)

Hệ thống tự động hóa **khép kín 100% ở mức \$0,00/tháng** cho ngách **Visual LED Design** (Stage/VJ LED + Interior/Neon/Smart LED):
- **01:00 UTC hàng ngày:** Tự rút 1 chủ đề mới từ kho **32 chủ đề SEO** (`data/topics_queue.json`) → tự viết bài mới chuẩn kỹ thuật bằng **Gemini API Free Tier** (hoặc fallback mẫu kỹ thuật nếu không gắn API key) → tự tạo **3 ảnh Pin dọc `1000×1500` khác layout** (xóa sạch EXIF) → tự build lại Blog + **RSS 2.0** + `sitemap.xml` → tự deploy lên **Cloudflare Pages / GitHub Pages**.
- **02:00 / 08:00 / 14:00 / 20:00 UTC hàng ngày:** Tự bắn **4 Pin công khai/ngày** (xoay vòng sóng `v1 → v2 → v3`, lưu sổ chống trùng vào `data/published_pins.json`) qua **Make.com Free Webhook** (chỉ tốn 240/1.000 credits miễn phí mỗi tháng, 0 polling rác) hoặc **Pinterest API v5**.

---

## Cấu trúc dự án

- `site_config.json` — Cấu hình 1 chỗ duy nhất cho tên miền, mã Claim Pinterest và toàn bộ link Payhip / Beehiiv / Affiliate (`valoneon`, `neongrand`, `govee`, `nanoleaf`, `amazon`).
- `data/topics_queue.json` — Hàng đợi **32 chủ đề Visual LED Design** (cộng 3 bài mẫu sẵn có = **35 bài = 105 ảnh Pin `1000×1500`** tự chạy liên tục hơn 1 tháng không cần đụng tay).
- `data/published_pins.json` — Sổ cái chống đăng trùng Pin (miễn phí \$0 trên Git).
- `scripts/auto_write_post.py` — Tự động sinh bài viết Markdown mới từ `topics_queue.json` (hỗ trợ `GEMINI_API_KEY` Free Tier + fallback không cần API).
- `scripts/generate_pins.py` — Tự động tạo 3 ảnh dọc `1000×1500` (`neon_frame`, `split_editorial`, `center_spotlight`), xóa sạch EXIF/C2PA, hỗ trợ tự ghép ảnh thật/render 3D trong `assets/images/<slug>.jpg`.
- `scripts/build_site.py` — Sinh Blog tĩnh Dark-Glow, trang pháp lý (About/Privacy/Affiliate Disclosure), khối Visual Related Posts, `sitemap.xml` và **`rss.xml` chuẩn Pinterest RSS 2.0**.
- `scripts/dispatch_pin.py` — Bắn Pin chống trùng, xoay vòng theo sóng `v1 → v2 → v3`, hỗ trợ Make Webhook & Pinterest API v5 (tự xoay vòng OAuth Refresh Token 30 ngày).
- `.github/workflows/deploy_and_pin.yml` — Vòng lặp Autopilot khép kín trên GitHub Actions (\$0/tháng).
- `automation/make_pinterest_webhook_blueprint.json` — File Blueprint import **1 chạm** vào Make.com Free!
- `automation/n8n_webhook_to_pinterest_workflow.json` — File Workflow import vào self-hosted n8n.
- `setup_zero_cost.ps1` — Script PowerShell cài đặt nhanh, kiểm thử pipeline và khởi tạo Git chỉ bằng 1 lệnh.

---

## Kích hoạt Autopilot **0 Đồng** chỉ trong 4 bước (10 phút)

### Bước 1: Chạy script cài đặt 1 chạm trên Windows
Mở PowerShell trong thư mục dự án và chạy:
```powershell
.\setup_zero_cost.ps1 -InstallDeps
```
*(Script tự nhận Python 3.11, cài Pillow, hỏi 4 thông tin cơ bản vào `site_config.json`, build thử toàn bộ web + ảnh `1000×1500` + kiểm tra RSS 2.0 và khởi tạo Git sẵn sàng push.)*

### Bước 2: Đẩy lên GitHub & Bật Hosting miễn phí (\$0 vĩnh viễn)
1. Tạo 1 repository mới trên GitHub và đẩy nhánh `main` lên:
   ```powershell
   git remote add origin https://github.com/<USERNAME>/<REPO>.git
   git push -u origin main
   ```
2. **Cloudflare Pages (Khuyên dùng, \$0 vô hạn băng thông):**
   - Vào [dash.cloudflare.com](https://dash.cloudflare.com) → **Workers & Pages → Create → Pages → Connect to Git** → chọn repo vừa tạo.
   - **Build command:** `pip install -r requirements.txt && python scripts/generate_pins.py && python scripts/build_site.py`
   - **Build output directory:** `public`
   - Lấy link `https://<project>.pages.dev` điền vào `base_url` trong `site_config.json` → push lại.
3. *(Hoặc dùng GitHub Pages)*: Vào **Settings → Pages → Source: GitHub Actions**, và tạo Repository Variable `ENABLE_GITHUB_PAGES = true`.

### Bước 3: Claim Website Pinterest & Import Make.com Blueprint (1 chạm)
1. **Claim Website:** Vào **Pinterest Business → Settings → Claimed accounts → Websites → Add HTML tag**, copy chuỗi `content="..."` dán vào `pinterest_domain_verify` trong `site_config.json` → push → bấm **Verify**. *(Có thể đồng thời dán `https://<base_url>/rss.xml` vào Pinterest Native RSS!)*
2. **Import Make.com Free (Đăng Pin công khai ngay Ngày 1):**
   - Vào [make.com](https://www.make.com/) → **Create a new scenario → bấm dấu `...` (More) dưới thanh công cụ → Import Blueprint** → chọn file `automation/make_pinterest_webhook_blueprint.json`.
   - Click Module 1 (*Custom Webhook*) → bấm **Add** để tạo URL webhook mới → copy URL.
   - Click Module 2 (*Pinterest Create a Pin*) → kết nối tài khoản Pinterest Business + chọn Board mặc định (hoặc gắn Router chia theo `{{1.category}}`).
   - Bật công tắc **Scheduling = ON**.

### Bước 4: Gắn 2 GitHub Secrets miễn phí để bật Full Autopilot
Vào Repo GitHub → **Settings → Secrets and variables → Actions → New repository secret**:
1. `MAKE_WEBHOOK_URL` *(Bắt buộc để tự đăng Pin)*: Dán link Webhook từ Make.com.
2. `GEMINI_API_KEY` *(Tùy chọn — lấy miễn phí tại [aistudio.google.com](https://aistudio.google.com/apikey))*: Có key này, hệ thống sẽ dùng **Gemini 2.5 Flash Free Tier** tự viết bài chuyên sâu 700–900 từ mỗi ngày; nếu không điền, hệ thống vẫn tự sinh bài bằng template kỹ thuật có sẵn (không bao giờ chết luồng).

Vào tab **Actions → Visual LED Full Autopilot → Run workflow** chọn `full_autopilot` (bật `dry_run: true` test trước, rồi tắt `dry_run` để chạy thật) → từ đó trở đi hệ thống **tự chạy 24/7 hoàn toàn miễn phí!**
