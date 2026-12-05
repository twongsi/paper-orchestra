# Energy Technology journal assessment

Use this optional profile to add the 17 questions supplied by the user on
5 December 2026 to the existing cross-file and visual audit. The source profile
is [journals/energy-technology.json](journals/energy-technology.json); it preserves
the visible wording, choice labels, required markers and screenshot hashes.
The journal identification is supplied by the user, not independently visible in
the cropped screenshots. Do not generalize this form to all Wiley journals.

## Run

```bash
python3 .claude/skills/codex-review/scripts/codex_review.py \
  --manifest /absolute/path/bundle.json --round 1 \
  --report-dir /absolute/path/energy-review \
  --journal-profile energy-technology --prepare-only
```

Remove `--prepare-only` only for an authorized live review of the supplied
documents. Follow the existing bundle workflow for model execution, all-page
visual coverage and round 2. The profile is opt-in; the legacy contract is retained.

Add explicit context to the existing manifest when known:

```json
{
  "journal_context": {
    "is_revision": true,
    "literature_document_ids": ["LITERATURE"],
    "scope_document_ids": ["JOURNAL_SCOPES"]
  }
}
```

These IDs must identify real `supporting` documents already in `documents`.
Use a dated search record plus verified primary-source excerpts, DOI/year and
comparison rationale for LITERATURE. Include current publisher scope excerpts
with access dates for JOURNAL_SCOPES when proposing another journal. These names
are examples, not documents automatically supplied by the system. Preparation
does not browse or verify external literature. The reviewer must inspect the
adequacy, date, comparability and provenance of the supplied evidence.

Omitted context means unknown revision status and no comparison sources. Leave
unsupported questions `cannot_assess`. `is_revision=false` means an explicitly
initial submission; it conflicts with supplied response/reviewer-comment roles.
Round 2 retains the profile hash, version, context, document IDs and roles so a
review cannot silently relax its criteria. Source content may change as usual.

## Question mapping

| ID | ประเด็น | หลักฐานและการปรับปรุงระบบ |
|---|---|---|
| ET01 | ความสำคัญ | ผลต่อองค์ความรู้หรือการใช้งาน เทียบงานตีพิมพ์ที่ตรวจสอบได้ |
| ET02 | ความใหม่ | ระบุสิ่งใหม่ที่พิสูจน์ได้ แยกจาก ET01 และจากการเปลี่ยนวัสดุเพียงอย่างเดียว |
| ET03 | ข้อกังวลด้านจริยธรรม | ข้อสังเกตพร้อมหลักฐาน ส่งไปส่วนบรรณาธิการ ไม่สรุปว่าเป็น misconduct โดยอัตโนมัติ |
| ET04 | ชื่อเรื่อง | สอดคล้องวัสดุ วิธี ผล และขอบเขตจริง |
| ET05 | บทคัดย่อ | ตรวจตัวเลข หน่วย ข้อค้นพบ และข้อสรุปเทียบไฟล์ปัจจุบัน |
| ET06 | วัสดุและวิธีการ | ตรวจเงื่อนไขการทดลอง เครื่องมือ การสอบเทียบ สมการ และฐานการรายงาน |
| ET07 | การทำซ้ำและชุดควบคุม | แยก independent runs กับ analytical repeats; ตรวจ raw data และ lineage |
| ET08 | สถิติ | ตรวจ experimental unit, n, SD/SE, assumptions, uncertainty และ ML leakage เมื่อเกี่ยวข้อง |
| ET09 | ผลและการตีความ | เชื่อมตาราง กราฟ และข้อความ แยกผลวัดกับข้ออนุมานเชิงกลไก |
| ET10 | ข้อสรุป | ทุกข้อค้นพบมีผลรองรับและไม่อ้างเกินขอบเขตทดลอง |
| ET11 | เอกสารอ้างอิง | ตรวจความเกี่ยวข้อง ความครอบคลุม และงานใหม่กับผลค้นที่ระบุวันที่ |
| ET12 | ส่วนที่ควรปรับปรุง | เลือกได้หลายข้อ; เชื่อมภาษา ตาราง/ภาพ และ SI กับ finding และวิธีแก้ |
| ET13 | ผลประโยชน์ทับซ้อน | รอผู้ประเมินยืนยัน ไม่เลือก No อัตโนมัติ |
| ET14 | การใช้ GenAI | รอผู้ประเมินแจ้งการใช้จริง; live Codex เป็นการใช้ GenAI |
| ET15 | ผู้ช่วยรีวิว | รอผู้ประเมินยืนยันตามความจริงและข้อกำหนดของวารสาร |
| ET16 | การตอบ revision | ต้องตาม request → response → actual revision; N/A ใช้เฉพาะ initial submission ที่ยืนยันแล้ว |
| ET17 | วารสารอื่นที่เหมาะสม | เป็นคำถามมีเงื่อนไข; หากเสนอชื่อ ต้องมีข้อมูล scope ที่ตรวจสอบได้ |

The Top 5/20/50% and Bottom 50/20% labels are the journal's qualitative choices.
Do not infer numerical percentile estimates, weights or acceptance thresholds.
No score can erase a reproducibility defect or missing evidence.

## Evidence and verdict contract

Every question has an ID, status, exact draft answer(s), rationale, submission
evidence, comparison evidence and linked finding IDs. The validator checks the
17 unique IDs, choice membership, citation locators and exact textual quotations.
Comparative questions require designated supplied comparison sources. Substantive
concerns require existing source-backed findings and actionable fixes.

`assessed`, `cannot_assess`, and `reviewer_required` are internal statuses, not
extra Wiley answer options. Never turn unavailable evidence into `Not applicable`.
The three personal declarations must have empty answers and remain pending.

Missing scientific assessments (ET01–12 or ET16) force `INCOMPLETE`, even if the
model proposes PASS. A supported negative/partial criterion forces at least
`REVISE`. Optional ET17 may remain unassessed. Existing coverage and source
findings still apply. A positive audit is not an editorial decision. The code
does not validate the scientific truth of every model rationale or detect every
semantic contradiction: human scientific review remains necessary.

## Outputs and missing form details

- Preparation: `journal-profile.json`, `journal-assessment-template.json` with
  all 17 unanswered records, expanded schema and prompt, and source-hashed bundle.
- Validated model execution: original internal JSON/Markdown report with the
  17-question record and `journal_audit`; an author-facing draft and separate
  confidential editorial/declaration draft. ET03 and ET13–15 are excluded from
  the author export, as are finding IDs explicitly linked to ET03. Check free
  text manually for sensitive editorial content before any reuse or sending.
- Recommendation is required on the visible form, but the dropdown is closed.
  Its options remain `null`, not guessed. The confidential-note control is also
  collapsed. Tooltips and conditional follow-up fields are unknown.
- Web of Science recognition is a separate human preference, not a scientific
  criterion. The form states that report and recommendation become visible to
  other involved reviewers after a decision. Draft exports are never submitted.

The implementation creates no Wiley session, uploads nothing, and does not
change account preferences. No manuscript-specific rating is implied by
configuring this profile. Before using it for confidential external peer review,
check the applicable journal instructions on assistance, GenAI and confidentiality.
