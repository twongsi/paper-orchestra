# Codex Review — ผลทดสอบ integration และสถานะ release

วันที่ 3 ธันวาคม 2026 (Asia/Bangkok)

**ผลล่าสุด: software tests ผ่าน 90/90 ข้อ, 0 failures, 0 errors, 0 skips ใช้เวลา 18.167 วินาที แต่ live Codex CLI acceptance ยังไม่ผ่าน และยังไม่มีปลายทาง deploy ที่ระบุได้ จึงยังไม่ merge หรือ deploy**

ผู้ใช้อนุญาตให้อัปโหลด แก้ไข ทดสอบ แล้ว merge/deploy เมื่อผ่าน ภายหลังคำสั่งเดิมที่ห้าม merge/deploy รายงานนี้ใช้เงื่อนไขล่าสุด โดยไม่ถือว่าผล fake CLI หรือการเตรียมภาพสำเร็จเป็นผลตรวจจากโมเดลจริง

หลักฐานหลัก:

- [ผล tests รายข้อ เวลา และ SHA-256 ของ implementation/tests](codex-review-integration-tests-2026-12-03.json)
- [หลักฐาน integration, R26 preparation และ live runtime](codex-review-integration-evidence-2026-12-03.json)
- [วิธีติดตั้งและทดสอบบนปลายทางจริง](CODEX_REVIEW_RELEASE.md)
- [รายงานการพัฒนาชุดแรกและ R26 regressions](CODEX_REVIEW_TEST_REPORT_2026-12-03.md)

## 1. ข้อบกพร่องที่พบจริงและแก้แล้ว

ชุดเดิม 83 tests ผ่านเมื่อรันซ้ำ แต่การตรวจ integration เพิ่มเติมพบกรณีที่ชุดเดิมยังไม่ครอบคลุม จึงเพิ่มการทดสอบและแก้ดังนี้

| ปัญหาที่ทำซ้ำได้ | การแก้ | หลักฐานหลังแก้ |
|---|---|---|
| รัน round ที่สำเร็จแล้วซ้ำ ทำให้ `round1-status.json` เปลี่ยนจาก complete เป็น failed ทั้งที่รายงานเดิมยังถูกต้อง | ตรวจรายงานที่มีอยู่ก่อนอ่าน manifest ใหม่และก่อนเข้า failure handler | ปฏิเสธด้วย exit 2 แต่รักษา status, JSON/Markdown, logs และ prepared evidence ทุกไฟล์ รวมกรณี manifest ใหม่ผิดรูปแบบและ prepare-only |
| ตาราง PPTX ไม่มีหมายเลข `table` ทำให้เทียบกับ CSV แล้วได้ UNVERIFIED | เพิ่มเลขตารางต่อเนื่องทั้ง presentation โดยคง locator ของ slide/shape/cell | ตารางที่เท่ากันผ่าน; ค่าที่ต่างให้ FAIL พร้อมหลักฐานจากช่องที่ต่างจริง |
| แถว/ช่อง/ย่อหน้าใน Word content control หายจาก extracted blocks แม้ renderer แสดงข้อมูล | เดินผ่าน `w:sdt/w:sdtContent` ตามลำดับเอกสาร | fixture ที่มี controls ทั้งสามระดับเก็บข้อมูลครบสี่ช่อง; render ตรวจซ้ำไม่มีข้อความตกหล่นในกรณีนี้ |
| XML ของ DOCX เสียทำให้ traceback และ status ค้าง preparing | แปลง parser exception เป็น preparation error | wrapper exit 2, status failed, ไม่มี final review หรือ traceback |
| XML ของ slide ใน PPTX เสียหลุดผ่าน loader อีกเส้นทาง | จัดการ `XMLSyntaxError` จาก `python-pptx` ด้วย | ทดสอบ PPTX package จริงที่เสียเฉพาะ slide XML: exit 2, status failed, ไม่มี final review และ source hash คงเดิม |

การตรวจอิสระรอบสุดท้ายพบปัญหา PPTX malformed XML หลังแก้ DOCX แล้ว จึงแก้เพิ่มก่อนรัน aggregate ชุดสุดท้าย ไม่ซ่อน input ที่เสียเป็น coverage gap หรือ PASS

## 2. ผลทดสอบที่รันจริง

| กลุ่ม | จำนวน | ผล | ขอบเขต |
|---|---:|---|---|
| Bundle preparation | 25 | PASS | การอ่าน/เรนเดอร์จริง, revisions, content controls, PPTX tables, malformed Office input, source preservation |
| R26 deterministic cases | 14 | PASS | H/C, rounding, ash, closure, replication, analytical basis และ table controls |
| Reconstructed R26 preparation | 4 | PASS | ชุดห้า roles และ accepted text/current images |
| Authentic R26 original files | 8 | PASS | hashes, 429 cells, current figures และกรณีตัวเลขจากต้นฉบับ |
| Runner with fake Codex | 34 | PASS | schema, image dispatch, coverage, two rounds, failure/timeout และการรักษารายงานสำเร็จ |
| Report integrity / interruption | 4 | PASS | หลักฐานช่องตารางและ process cleanup |
| Multi-format integration | 1 | PASS | shell wrapper → real preparation/rendering → deterministic checks → fake visual/synthesis → reports → round 2 |
| **รวม** | **90** | **PASS** | **0 failures, 0 errors, 0 skips** |

รันด้วย Python 3.12.16 โดยเปิดใช้ `R26_SOURCE_ROOT` ผล machine-readable บันทึกเสร็จเวลา `2026-12-03T12:42:36Z` หรือประมาณ 19:42 น. เวลาไทย และผูกผลกับ SHA-256 ของโค้ดที่ทดสอบจริง

```bash
R26_SOURCE_ROOT=/absolute/path/r26_read \
python3 -m unittest discover -s tests/codex_review -v
```

ตรวจ `bash -n`, Python compilation และ `git diff --check` ผ่านด้วย กรณี malformed input, timeout และ repeated completed run มี error/exit ที่ tests คาดหวังอย่างชัดเจน จึงไม่ใช่ failures ของชุดทดสอบ

หากไม่มีต้นฉบับ R26 แปดกรณี authentic-original จะถูก skip; หากไม่มี LibreOffice tests ที่ต้องเรนเดอร์จริงอาจถูก skip ให้รายงานตามผลที่เกิดขึ้น ห้ามนำจำนวนจากเครื่องนี้ไปอ้างแทนผลเครื่องปลายทาง

## 3. การทำงานร่วมกันที่ยืนยันแล้ว

สร้างชุดข้อมูลสังเคราะห์ทั้งหมด ไม่มีเนื้อหา manuscript ส่วนตัว ประกอบด้วย **20 sources / 20 รูปแบบไฟล์** ครบ roles Manuscript, SI, Tables, Figures และ Response:

`DOCX, PPTX, PDF, CSV, TSV, TXT, MD, TEX, QMD, JSON, YAML, YML, PNG, JPG, JPEG, BMP, WebP, TIFF, TIF, GIF`

wrapper ตัวจริงเตรียม DOCX/PPTX ด้วย LibreOffice และเรนเดอร์ PDF จริง ได้หน้าเอกสารรวม 4 หน้าและ **17 visual assets** เมื่อรวมภาพฝัง ภาพเดี่ยวและ raster frames ทุก asset ถูกแนบเพียงครั้งเดียวต่อรอบ มี 6 visual batches และ 1 synthesis รวม **7 fake CLI invocations ต่อรอบ** การเทียบตาราง DOCX/PPTX/CSV/TSV ผ่าน เก็บ source hashes เดิม และทำงานถึงรายงาน round 2 ได้

เพิ่ม [test_integration.py](../../tests/codex_review/test_integration.py) เพื่อทำซ้ำขั้นตอนนี้จาก checkout ได้โดยไม่ต้องมีต้นฉบับ R26 หรือ credentials ผล PASS ของ transport stub ยืนยันการต่อขั้นตอนและการตรวจ evidence/coverage เท่านั้น ไม่มีการประเมินความเข้าใจกราฟหรือความถูกต้องทางวิทยาศาสตร์โดยโมเดล

**ขอบเขตการเชื่อมกับ Paper Orchestra:** skill ถูกเรียกตาม `CLAUDE.md` และ shell/CLI workflow ตัว `paper_writing_cli.py` และ Streamlit frontend ยังไม่มี automatic review hook การทดสอบนี้ไม่ได้รัน full research-generation pipeline ผ่านบริการ LLM/search และไม่ได้ส่ง notification email

## 4. เตรียม R26 ต้นฉบับซ้ำหลังแก้ integration

| เอกสาร | หน้าเรนเดอร์ | Active figures |
|---|---:|---:|
| Manuscript marked R26 | 19 | 8 |
| SI marked R26 | 19 | 10 |
| Response to Reviewers | 20 | 0 |
| Tables 1–3 clean | 3 | 0 |
| Tables 1–3 marked | 3 | 0 |
| **รวม** | **64** | **18** |

รวม **82 visual assets** ต้นฉบับทั้งห้าไฟล์ยังมี hash ตรงกับ provenance เดิม และ accepted main-table comparison ยังตรงกัน 429 cells

ยังมี coverage gaps ที่ระบุอย่างถูกต้อง: Manuscript มี paragraph-mark revisions; SI มี cell insertion และ paragraph-mark revisions จำนวนสอง gap records นี้ไม่ได้ถูกลบเพื่อให้ผลดูผ่าน ต้องใช้ clean native export สำหรับการรับรอง final pagination หรือโครงสร้างที่ยังตีความไม่ได้

ผลนี้เป็นการเตรียมและเรนเดอร์ซ้ำ ไม่ใช่การตรวจภาพครบ 64 หน้าด้วยสายตาหรือผ่าน Codex ไม่มีต้นฉบับ DOCX/PDF หรือภาพกราฟเต็มถูกเพิ่มใน repository

## 5. ผล Codex CLI จริง

ลอง readiness check ใหม่ด้วย prompt สังเคราะห์ที่ขอ JSON สั้น ๆ ใช้ authentication เดิมและ `--sandbox read-only --ephemeral` ไม่ส่งไฟล์ R26 ต้นฉบับ รุ่น CLI คือ `0.172.0-alpha.2`

ทดสอบการตั้งค่า `sqlite_home` และ `log_dir` ตาม [official configuration reference](https://developers.openai.com/codex/config-reference/) แล้ว warning ของ state database หายไป แต่ CLI ยังจบ **exit 1 หลังประมาณ 8.114 วินาที ก่อนมี model output**:

```text
failed to initialize in-process app-server client: Read-only file system (os error 30)
```

metadata ของเครื่องนี้ยืนยันว่าพื้นที่ runtime home เป็น read-only และไม่พบ `installation_id` ส่วน [openai/codex #51293](https://github.com/openai/codex/issues/51293) มีคำอธิบายจาก contributor ว่าการเริ่ม CLI ยังต้องเขียน runtime state แม้ใช้ ephemeral และการย้ายเฉพาะ SQLite/logs ไม่ครอบคลุมทั้งหมด หลักฐานท้องถิ่นสอดคล้องกับข้อจำกัดนั้น แต่ไม่ได้ trace ยืนยัน syscall ที่ล้มเหลว เนื่องจากเครื่องจำกัด ptrace

ไม่มีการเปลี่ยน protected configuration, ย้าย credentials หรือผ่อน sandbox เพื่อบังคับให้ผ่าน **สถานะ live CLI จึงเป็น BLOCKED / NOT PASSED** ไม่มีผล independent model review ที่เสร็จสำเร็จ

## 6. สิ่งที่ต้องผ่านใน Codex CLI บนปลายทางจริง

| การยืนยัน | เกณฑ์ |
|---|---|
| Runtime/auth/schema/images | เริ่ม CLI ได้จริงและได้ structured model outputs พร้อม attached-image coverage |
| Cross-file review | ตรวจครบทุก source/version และเชื่อม Manuscript → SI → Tables → Figures → Response ด้วยหลักฐาน |
| R26 Figures 5 และ 8 | อ่าน current graphs จริง อธิบาย gate/hatching/caption และตรวจ labels โดยไม่สมมติ canonical key |
| Rendered pages | ตรวจ clipping, glyphs, superscripts, alignment และ references จากภาพจริง |
| Reviewer responses | ตรวจคำขอ → คำตอบ → การแก้ที่อ้าง → หลักฐานจริง พร้อมความเพียงพอทางวิทยาศาสตร์ |
| Round 2 | อ่านไฟล์ที่แก้จริงและปิด/คงทุก prior finding ด้วย current evidence |
| Deployment smoke | ยืนยัน commit/files/dependencies ที่ติดตั้งในปลายทาง แล้วรัน preparation และ live review ที่นั่น |

R26 มีข้อผิดพลาดและ coverage gaps ที่ทราบอยู่แล้ว การได้ `REVISE` หรือ `INCOMPLETE` อย่างมีหลักฐานอาจเป็นผลที่ถูกต้องของ acceptance case ห้ามแก้ข้อมูลวิจัยเพียงเพื่อให้รายงานเป็น PASS เกณฑ์ release คือโปรแกรมและโมเดลทำงานถูกต้องตามกรณีทดสอบ ไม่ใช่บังคับให้ต้นฉบับทุกชุดไม่มี findings

## 7. สถานะ merge และ deploy

| ขั้นตอน | สถานะล่าสุด |
|---|---|
| พัฒนาและแก้ bugs ที่พบ | เสร็จ พร้อม regressions |
| Local software/integration tests | ผ่าน 90/90 |
| Genuine Codex CLI acceptance | ติด runtime ของเครื่องนี้ ยังไม่ผ่าน |
| ปลายทาง deploy | ไม่พบใน repository หรือ connected Sites; รอระบุเครื่อง/path หรือ hosting target |
| Merge / deploy | ยังไม่ดำเนินการ เพราะเงื่อนไขทดสอบครบและปลายทางยังไม่พร้อม |

โค้ดสำหรับ PR #1 อยู่บน branch [codex/cross-file-review-r26](https://github.com/twongsi/paper-orchestra/tree/codex/cross-file-review-r26) การเผยแพร่ source ไป GitHub ไม่ถือเป็นการ deploy แอปหรือการติดตั้ง skill บน runtime ของผู้ใช้

เมื่อมีปลายทางที่เข้าถึงได้พร้อม Codex CLI ที่ทำงานได้ ใช้ [release handoff](CODEX_REVIEW_RELEASE.md) ทดสอบ commit เดียวกับที่จะ merge/deploy บันทึกผลใหม่ และตรวจการทำงานหลังติดตั้ง การอนุญาต merge/deploy มีแล้ว ไม่ต้องขออนุญาตเรื่องเดิมอีก; ข้อมูลที่ยังขาดคือปลายทางและ environment ที่รัน live acceptance ได้
