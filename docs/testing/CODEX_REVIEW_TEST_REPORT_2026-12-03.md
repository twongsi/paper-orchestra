# Codex Review — รายงานการพัฒนาและผลทดสอบจริง

> บันทึกนี้เป็นผลชุดแรกก่อนการทดสอบ integration เพิ่มเติม ผู้ใช้อนุญาต merge/deploy ภายหลังโดยมีเงื่อนไขว่าทดสอบผ่าน ดูผลล่าสุด การแก้ข้อบกพร่อง และสถานะ release ใน [รายงาน integration](CODEX_REVIEW_INTEGRATION_REPORT_2026-12-03.md) ตัวเลข 83 tests และข้อความไม่ merge/deploy ด้านล่างเป็นสถานะของ snapshot เดิม

วันที่ 3 ธันวาคม 2026 (Asia/Bangkok)
Repository: `twongsi/paper-orchestra`
ฐานที่อ่านและใช้พัฒนาต่อ: [PR #1](https://github.com/twongsi/paper-orchestra/pull/1), head `3f95e60d045e7678c5a96b4faf516802b1f43152`
Branch บน GitHub สำหรับตรวจทาน: [codex/cross-file-review-r26](https://github.com/twongsi/paper-orchestra/tree/codex/cross-file-review-r26)

สถานะ GitHub: **อัปโหลดสำเร็จหลังผู้ใช้อนุญาตอย่างชัดเจน** และดึงกลับมาเทียบแล้วว่า implementation snapshot ตรงกับชุดในเครื่องทุกไฟล์ ส่วน PR #1 และ main ยังอยู่ที่ commit เดิม ไม่มีการ merge หรือ deploy

## ผลหลัก

**การทดสอบซอฟต์แวร์ผ่าน 83/83 tests, 0 failures, 0 errors, 0 skips** ใช้เวลา 13.179 วินาทีในการรันรวมครั้งสุดท้าย พร้อมเปิดใช้ไฟล์ R26 ต้นฉบับจริง การเตรียมชุด R26 จริง 5 ไฟล์เรนเดอร์ได้ **64 หน้า และ 18 ภาพกราฟ รวม 82 visual assets** โดยไม่เปลี่ยนต้นฉบับ

**ยังไม่มีผลการตรวจโดยโมเดลผ่าน Codex CLI ที่สำเร็จ** การตรวจความหมายของภาพ ความเพียงพอของคำตอบ reviewer และการสรุปข้ามไฟล์โดยโมเดลจริงอยู่ในสถานะ `BLOCKED / NOT VERIFIED` ผล tests ที่ใช้ fake CLI พิสูจน์พฤติกรรมโปรแกรม ไม่ใช่คุณภาพการตัดสินทางวิทยาศาสตร์ของโมเดล

งานนี้เป็นการพัฒนา skill และทดสอบระบบ ไม่มีการ merge, deploy หรือแก้เอกสารวิจัยต้นฉบับ การพัฒนาต่อยู่บน branch แยกจาก head เดิมของ PR #1

## 1. สิ่งที่เปลี่ยนจาก PR #1

PR เดิมรับหนึ่งไฟล์ แปลง DOCX/PPTX/PDF เป็นข้อความ แล้วส่งให้ `codex exec` จึงไม่มีหลักฐานภาพและความครอบคลุมทั้งชุดให้ตรวจสอบย้อนกลับ รุ่นนี้เพิ่ม:

1. **Manifest หลายไฟล์** ระบุ ID, role, version, view และ SHA-256 ของแต่ละแหล่ง รองรับ Manuscript, SI, Tables, Figures, Response, reviewer comments และ supporting material โดยไม่ชนกันเมื่อชื่อไฟล์เหมือนกัน
2. **Accepted-view extraction** อ่าน OOXML โดยเก็บข้อความ/ภาพปัจจุบัน แยก tracked deletions และ moveFrom ออกจาก current view สร้าง locators ระดับย่อหน้าและช่องตาราง รวม header/footer/footnote ที่รองรับ
3. **ภาพและการเรนเดอร์จริง** สร้าง Office derivative → PDF → ภาพทุกหน้า ดึง active embedded figures และเชื่อม caption/ตำแหน่งต้นทาง รวมภาพเดี่ยวและ PDF พร้อมบันทึก hash และจำนวนหน้า
4. **Codex visual batches และ cross-file synthesis** ส่ง visual assets ทุกชิ้นผ่าน `--image` เป็นชุดจำกัดขนาด แล้วรวมกับข้อความ ตาราง หลักฐานตัวเลข และคำตอบ reviewer ให้ประเมินความสอดคล้องและความเพียงพอ
5. **ตรวจตัวเลขแบบมีหลักฐาน** ใช้ selectors ที่ระบุแหล่งและตำแหน่งชัดเจน รองรับ numeric consistency, sum, product และ table equality; ระบุ unit/basis; ยอมรับการปัดเศษที่ถูกต้อง และไม่จับตัวเลขที่ไม่เกี่ยวข้องมาเทียบกัน
6. **ป้องกัน PASS ที่ไม่มีหลักฐาน** ตรวจ schema, document/asset IDs, quotations, locators และ coverage; คง finding บังคับไว้แม้ขั้น synthesis พยายามลด severity; บังคับ `INCOMPLETE` เมื่อ coverage ขาด
7. **Round 2 ที่ตรวจย้อนกลับได้** ต้องเป็น bundle เดิมและ roles เดิม ปิด finding ด้วย structured current evidence; `fixed` ต้องมี source hash ของไฟล์ที่ finding เดิมอ้างอิงเปลี่ยนจริง การเปลี่ยนไฟล์อื่นไม่เพียงพอ จำกัดสองรอบ
8. **จัดการความล้มเหลว** มี prepare-only, timeout, process-group cleanup เมื่อ interrupt, ตรวจ output ว่าง/ผิดรูปแบบ และป้องกันเขียนทับรายงานสำเร็จเดิม

ยังคงใช้คำสั่ง single-file แบบเดิมได้ และแยกการเตรียมข้อมูลออกจากการเรียกโมเดล

## 2. ผล tests ที่รันจริง

| ชุดทดสอบ | จำนวน | ผล | หลักฐานที่ยืนยันได้ |
|---|---:|---|---|
| Bundle preparation | 20 | PASS | Accepted/deleted text และ images, move/row changes, real DOCX/PDF rendering, missing renderer, timeout, source preservation, resource gaps |
| R26 deterministic cases | 14 | PASS | H/C, rounding controls, 7 ash discrepancies, closure, sample counts, bases, ambiguous selectors และ table controls |
| R26 reconstructed DOCX/PNG | 4 | PASS | จัดชุดครบห้า roles, current/deleted extraction, numeric checks หลัง extraction, no-render gaps |
| Authentic R26 originals | 8 | PASS | ตรวจ hash และรันกับต้นฉบับจริง, 429 cells, 8 current manuscript figures, H/C/ash/n/closure และ revision gaps |
| Runner ผ่าน fake Codex | 33 | PASS | argv/image dispatch, coverage/schema validation, failure/timeout, two rounds, false-PASS guards และ closure evidence |
| Report integrity / interruption | 4 | PASS | ชี้ช่องตารางที่ต่างจริง, blank/missing cells, cancellation cleanup |
| **รวม** | **83** | **PASS** | **ไม่มี test ถูก skip ในการรันนี้** |

ตรวจเพิ่มแล้ว: `bash -n`, Python compilation, `git diff --check`, skill frontmatter validator และ JSON examples ในคู่มือ ทั้งหมดผ่าน รายการ tests รายข้อ เวลา และ SHA-256 ของ implementation อยู่ใน [machine-readable results](codex-review-tests-2026-12-03.json)

คำสั่งเทียบเท่าสำหรับรันซ้ำ:

```bash
R26_SOURCE_ROOT=/absolute/path/r26_read \
python3 -m unittest discover -s tests/codex_review -v
```

หากไม่กำหนด `R26_SOURCE_ROOT` tests ที่ใช้ต้นฉบับ 8 ข้อจะถูกแสดงเป็น skipped ไม่ควรนำผลที่เหลือไปอ้างว่าตรวจต้นฉบับแล้ว

## 3. ผลจากไฟล์ R26 ต้นฉบับ

| เอกสาร | หน้าเรนเดอร์ | Active figures | สถานะการเตรียม |
|---|---:|---:|---|
| Manuscript marked R26 | 19 | 8 | สำเร็จ พร้อม revision gap |
| SI marked R26 | 19 | 10 | สำเร็จ พร้อม revision gap |
| Response to Reviewers R26 | 20 | 0 | สำเร็จ |
| Tables 1–3 clean R26 | 3 | 0 | สำเร็จ |
| Tables 1–3 marked R26 | 3 | 0 | สำเร็จ |
| **รวม** | **64** | **18** | **82 visual assets** |

ตัวเลขนี้คือจำนวนหลักฐานที่เตรียมและเรนเดอร์สำเร็จ ไม่ใช่จำนวนภาพที่ Codex ตรวจสำเร็จ มีการตรวจภาพตัวอย่างด้วยตา ได้แก่ current Figure 5, Manuscript หน้า 9 และ Tables clean หน้า 1; ไม่ได้ทำ manual visual audit ครบทั้ง 64 หน้า

สอง coverage gaps ที่ตรวจพบจริง:

- Manuscript: `paragraph-mark-revision`
- SI: `cellIns` และ `paragraph-mark-revision`

โครงสร้างเหล่านี้อาจกระทบการรวมย่อหน้า/ช่องตารางและ pagination ระบบจึงระบุ `accepted_view_complete=false` และไม่รับรองว่า derivative render เท่ากับ final native Word export การเทียบข้อความกับ render ใช้ normalized token coverage เป็นตัวตรวจ drift เบื้องต้น ไม่ได้พิสูจน์ความเท่ากันทุกตัวเลขหรือทุกตำแหน่ง

สรุป source hashes, จำนวน blocks/ภาพ/หน้า และ gaps อยู่ใน [R26 preparation evidence](r26-preparation-2026-12-03.json)

## 4. Regression cases ที่อิง R26

| กรณี | หลักฐาน/ค่าที่ตรวจ | สิ่งที่ tests ยืนยัน |
|---|---|---|
| R1.7 longan seed 500°C | Response 0.65 เทียบ Table 3 0.617 | จับ mismatch; ตัวควบคุม 0.62 เทียบ 0.617 ผ่าน |
| R1.7 corn cob 700°C | Response 0.28 เทียบ Table 3 0.254 | จับ mismatch; ตัวควบคุม 0.25 เทียบ 0.254 ผ่าน |
| Ash Table 2 / SI S11 | ต่าง 0.01 percentage point 7 ตำแหน่ง | พบครบ 7 ตำแหน่ง ไม่กลบด้วย tolerance จากการปัดเศษ |
| Raw rice-husk closure | 61.98 + 19.42 + 18.57 = 99.97% | พบส่วนต่าง 0.03 ซึ่งเกินขอบเขตปัดเศษ 0.015 ที่กำหนด |
| SI S12 sample counts | 3 runs/condition, 50 conditions, 150 total แต่ช่อง per condition ระบุ 150 | แยก per-condition กับ total; total 150 ถูกต้อง |
| Main-table negative control | MS / clean Tables / accepted marked Tables | **429 cells รวม headers ตรงกันทั้งหมด** |
| Current figures | 11 drawing nodes แต่เป็นภาพปัจจุบัน 8 ภาพ | เลือก current Fig. 5 `image_r10_fig5.png`; ไม่ใช้ deleted Fig. 3–5 |
| Figure 5 semantics | แกน QOCY กับ faded/hatched ungated 300°C bars | ยืนยันการเตรียมภาพที่ถูกต้อง; การตีความโดยโมเดลจริงยังต้องทดสอบ |
| Figure 8 labels | ภาพแสดง LSH/LSD/CP | เก็บเป็น live acceptance case; ไม่สมมติว่า LP/LS/CH เป็น key ที่อนุมัติแล้ว |
| Singh mapping / S2 footnote / line drift | บันทึก source cases และข้อจำกัดการยืนยัน | ยังไม่อ้างว่า semantic model checks ผ่าน |

[Provenance](../../tests/codex_review/fixtures/r26/provenance.json) ระบุ 12 กรณีที่ตรวจจากต้นฉบับ พร้อม hashes และ locators ส่วน miniature DOCX/PNG ใน tests เป็น **reconstructed fixtures** และค่าที่แก้ให้ผ่านเป็น **synthetic controls** ไม่ใช่เอกสาร revision ที่ผู้วิจัยอนุมัติ ต้นฉบับและภาพกราฟเต็มไม่ได้รวมใน repository

## 5. ข้อบกพร่องที่พบและแก้ระหว่างพัฒนา

- การรวม findings ตาม ID เคยเปิดช่องให้ synthesis ใช้ ID เดิมแต่ลด high เป็น low แล้วออก PASS: แก้ให้คง mandatory finding และหลักฐานต้นทาง
- Round 2 เคยยอมรับข้อความสั้น ๆ ว่า fixed โดยไฟล์ไม่เปลี่ยน: เปลี่ยนเป็น structured evidence, ตรวจ current locator/quote/asset และ source hash ที่เกี่ยวข้อง
- Table equality เคยอ้าง header แรกแทนช่องที่ต่าง และอาจได้ quote ว่างที่ validator ไม่ยอมรับ: แก้ให้ชี้ actual differing cells พร้อมจัดการ blank/missing cells อย่างมีหลักฐาน และตรวจ merged findings ก่อนออกรายงาน
- เมื่อ interrupt เคยเสี่ยงเหลือ detached child process: เพิ่ม signal handling, terminate process group และ reap ก่อนรายงาน failure
- ปรับชนิด table block `cell`/`table_cell` ให้ทำงานร่วมกันได้

ทุกประเด็นมี regression tests ที่รันผ่านในชุดสุดท้าย

## 6. ผลลอง Codex CLI จริงและสิ่งที่ยังไม่ผ่าน

Environment: Python 3.12.16, Linux; `codex-cli 0.172.0-alpha.2`; `codex login status` แสดง `Logged in using ChatGPT` รุ่นแพ็กเกจและหลักฐานสถานะอยู่ใน [environment record](codex-review-environment-2026-12-03.json)

การเรียกจริงผ่าน runner เริ่มต้น visual batch แรก แต่ CLI จบด้วย exit 1 ก่อนให้ผลจากโมเดล และ wrapper จบ exit 3:

```text
Error: failed to initialize in-process app-server client: Read-only file system (os error 30)
```

Forward-use จาก agent ที่เริ่มโดยไม่มีข้อสรุปการทดสอบก่อนหน้า อ่าน skill และเตรียมชุด selected R26 evidence ได้ 6 sources / 2 figures แล้วรายงานว่า independent review ไม่สมบูรณ์ตามหลักฐาน ไม่สร้าง PASS แทนโมเดล

ระหว่าง polling การลองดังกล่าว **automatic approval review ปฏิเสธ action** โดยระบุความเสี่ยงการส่งเนื้อหา manuscript/SI/tables/response/figures จากไฟล์ภายในไปยัง `ab.chatgpt.com` โดยยังไม่มีการอนุญาต disclosure ของ payload อย่างชัดเจน ไม่มีการ retry หรือ bypass การปฏิเสธนี้ ข้อจำกัด runtime และ approval rejection เป็นคนละหลักฐาน และทั้งคู่ไม่ใช่ผลตรวจทางวิทยาศาสตร์

ดังนั้น **ยังไม่ผ่าน live image interpretation, live cross-file synthesis, reviewer-response adequacy หรือ round-2 review โดยโมเดลจริง** การลองใหม่ในสภาพแวดล้อมนี้ต้องแก้ runtime ด้วยวิธีที่ได้รับอนุญาตและมีการอนุญาตส่งชุดเอกสารที่เลือกผ่านบริการ Codex ก่อน

## 7. Acceptance tests ที่ต้องทำต่อใน Codex CLI

| งานที่เหลือ | เกณฑ์ยอมรับ |
|---|---|
| Full-bundle review | ทุก source/version และทุก prepared asset ได้รับการตรวจ มี evidence ที่ค้นย้อนกลับได้ ไม่มี coverage omissions ที่ถูกซ่อน |
| Figure 5 | อ่านภาพ current จริง อธิบาย ungated/qualified yield ambiguity โดยคำนึงถึงข้อความกำกับ hatching |
| Figure 8 | อ่าน labels จริงและตรวจเทียบ key ที่ผู้วิจัยยืนยัน |
| Rendered pages | ตรวจ clipping, glyphs, table alignment, superscript และ caption/page/line references ในภาพจริง |
| Reviewer response matrix | เทียบ original requests → response → claimed changes → actual evidence พร้อมเหตุผลว่าครบ/เพียงพอหรือยัง |
| Round 2 | ใช้ไฟล์ที่แก้จริง ตรวจหลักฐานใหม่และปิด/คงทุก prior finding |
| Runtime failure cases | ยืนยัน authentication, read-only execution, image/schema transport, cancellation และ timeout ด้วย CLI จริง |
| Final pagination | ใช้ clean PDF ของ submission ที่ระบุ hash ชัดเจน ไม่รับรองจาก reconstructed marked DOCX |

คำสั่งเตรียมชุดโดยไม่เรียกโมเดล:

```bash
bash .claude/skills/codex-review/scripts/codex_review.sh \
  --manifest /absolute/path/bundle.json --round 1 \
  --report-dir /absolute/path/review --prepare-only
```

เมื่อ environment และ authorization พร้อม ให้ใช้คำสั่งเดียวกันโดยเอา `--prepare-only` ออก และกำหนด `--image-batch-size 6 --timeout 900` จากนั้นแก้ finding ที่ได้รับอนุญาตและรัน `--round 2` ใน report directory เดิม รายละเอียด manifest และข้อจำกัดอยู่ใน [bundle-format.md](../../.claude/skills/codex-review/references/bundle-format.md) และ [cli-validation.md](../../.claude/skills/codex-review/references/cli-validation.md)

## 8. สถานะการบันทึกโค้ดและการเผยแพร่

**อัปโหลดสำเร็จแล้ว** หลังผู้ใช้อนุญาตให้เผยแพร่ชุดที่อธิบายไว้ไปยัง GitHub โดยยังคงเงื่อนไขไม่ merge และไม่ deploy

- Repository: [twongsi/paper-orchestra](https://github.com/twongsi/paper-orchestra)
- Branch: [codex/cross-file-review-r26](https://github.com/twongsi/paper-orchestra/tree/codex/cross-file-review-r26)
- Implementation commit บน GitHub: [c0a9ea76cadf19f6a705b45d635c9e8fb2d807b6](https://github.com/twongsi/paper-orchestra/commit/c0a9ea76cadf19f6a705b45d635c9e8fb2d807b6)
- Git tree ของ implementation snapshot: `c8b5b685840e7168314ecd54cce8554c7b2d626a` ตรงกับ local snapshot ทุกไฟล์
- จำนวนไฟล์ที่เพิ่ม/แก้จาก PR #1: **21 text files**

เผยแพร่โค้ด, tests, bounded reconstructed R26 fixtures, source hashes และรายงานผลทดสอบตามขอบเขตที่ผู้ใช้อนุญาต ไม่มีต้นฉบับ DOCX/PDF หรือภาพกราฟเต็มเพิ่มเข้า repository

การปฏิเสธโดย automatic approval review ในครั้งก่อนถูกแก้ด้วยการรับอนุญาตจากผู้ใช้โดยตรง ครั้งนี้ Git command ติดข้อจำกัด credentials ในเครื่อง จึงใช้การเชื่อมต่อ GitHub ที่ได้รับอนุญาตสร้าง tree/commit/branch แล้วใช้ `git fetch` และ `git diff --exit-code` ตรวจเทียบกับชุดในเครื่อง ผลตรงกันทั้งหมด SHA-256 ของ implementation ยังคงตรงกับหลักฐาน 83 tests ที่ผ่าน

PR #1 ยัง open/unmerged ที่ `3f95e60d045e7678c5a96b4faf516802b1f43152`; main ยังอยู่ที่ `d9bae997e793a015ed38bb1605be9eb58c00284f` รายงานส่วนนี้อัปเดตหลังยืนยัน implementation upload เพื่อแทนสถานะรออนุญาตเดิม

**สถานะส่งมอบ:** โค้ดและ regression tests อยู่บน GitHub branch แล้ว; local implementation tests ผ่าน 83/83; live independent Codex review ยังต้องทำเพิ่มเติมตามข้อ 6–7 ไม่มีการ merge หรือ deploy
