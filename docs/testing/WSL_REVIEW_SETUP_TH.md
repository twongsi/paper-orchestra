# เตรียมระบบประเมินบทความบน Windows + WSL2

วันที่ 5 ธันวาคม 2569 ผู้ใช้เลือกเครื่อง Windows ผ่าน WSL เป็นปลายทาง
คู่มือนี้เป็นการเตรียมและทดสอบ candidate ของ PR #2 ยังไม่ใช่หลักฐานว่า deploy แล้ว
ยังไม่ได้เชื่อมต่อหรือรันคำสั่งบนเครื่องผู้ใช้จริง

## 1. ตรวจ WSL ใน PowerShell

```powershell
wsl --status
wsl --list --verbose
```

ต้องใช้ WSL2 หากยังไม่มี WSL ให้เปิด PowerShell แบบ Administrator แล้วรัน
`wsl --install` ทำตามข้อความเรื่อง restart และสร้างบัญชี Linux ให้เสร็จ
หากมี distribution เดิมเป็น VERSION 1 ให้ส่งผลตรวจกลับก่อนเปลี่ยนระบบเดิม
จากนั้นเปิด Ubuntu หรือใช้ `wsl` เพื่อเข้าสู่ Linux

## 2. ติดตั้ง Codex ภายใน WSL

หากมี Codex ใน WSL อยู่แล้วให้ตรวจ `codex --version` และ `codex login status`
ก่อน ไม่จำเป็นต้องติดตั้งซ้ำ หากยังไม่มี ให้ใช้ตัวติดตั้งทางการภายใน WSL:

```bash
curl -fsSL https://chatgpt.com/codex/install.sh | sh
```

ทำตามคำแนะนำ PATH ของตัวติดตั้ง เปิด terminal ใหม่หากจำเป็น แล้วรัน `codex`
เพื่อ Sign in with ChatGPT บนเครื่องนี้ตามปกติ เมื่อเข้าได้แล้วให้ออกจากหน้าจอ
interactive ด้วย Ctrl+C แล้วกลับมาทำขั้นต่อไป
อย่าส่งรหัสผ่าน token หรือไฟล์ auth.json กลับมาในแชต

แหล่งอ้างอิงทางการที่ตรวจวันที่ 5 ธันวาคม 2569:
[Codex CLI](https://learn.chatgpt.com/docs/codex/cli) และ
[Codex on WSL](https://learn.chatgpt.com/docs/windows/wsl)
คู่มือ WSL ระบุว่ารุ่นปัจจุบันใช้ WSL2 และแนะนำเก็บ checkout ใน Linux home

## 3. เตรียม candidate แยกจากงานเดิม

คำสั่งแพ็กเกจต่อไปนี้ใช้กับ Ubuntu ภายใน WSL โดย sudo จะถามรหัสผ่าน Linux
ติดตั้ง Python dependencies ใน virtual environment แยกต่างหาก:

```bash
sudo apt-get update
sudo apt-get install -y git python3 python3-venv libreoffice
mkdir -p ~/code
review_root="$(mktemp -d "$HOME/code/paper-review.XXXXXX")"
git clone --branch codex/energy-technology-review-profile --single-branch \
  https://github.com/twongsi/paper-orchestra.git "$review_root/source"
cd "$review_root/source"
git switch --detach
git rev-parse HEAD
python3 -m venv "$review_root/venv"
source "$review_root/venv/bin/activate"
python -m pip install -r .claude/skills/codex-review/scripts/requirements.txt
mkdir "$review_root/evidence"
```

ทำทีละขั้นและหยุดเมื่อมี error หาก Git ขอสิทธิ์ ให้ใช้การเข้า GitHub ตามปกติ
ของเครื่องนี้ ค่า commit จาก `git rev-parse HEAD` ต้องตรงกับ candidate ที่จะตรวจ
โฟลเดอร์ใหม่นี้เก็บต่อได้ ไม่ทับ checkout หรือการติดตั้งเดิม

## 4. ตรวจ runtime และทดสอบข้อความสังเคราะห์

ใน terminal เดิม รัน:

```bash
codex --version
codex login status
python .claude/skills/codex-review/scripts/runtime_check.py \
  --report "$review_root/evidence/runtime-inspection.json"
```

ถ้าพบ `BLOCKED_RUNTIME_HOME` ให้หยุดและส่ง JSON นี้กลับมา
ถ้าเป็น `UNVERIFIED_RUNTIME_HOME` ให้ตรวจการติดตั้งและ sign-in ก่อน
เมื่อเป็น `LIVE_PROBE_REQUIRED` ให้ทดสอบจริงด้วยข้อความสังเคราะห์เท่านั้น:

```bash
mkdir "$review_root/evidence/synthetic"
codex exec --sandbox read-only --skip-git-repo-check --ephemeral \
  -C "$review_root/evidence/synthetic" \
  -o "$review_root/evidence/synthetic-response.txt" \
  'Synthetic readiness check only. Reply exactly READY. Do not use tools.'
review_probe_exit=$?
printf 'Codex exit code: %s\n' "$review_probe_exit"
cat "$review_root/evidence/synthetic-response.txt"
```

ต้องได้ exit code 0 และคำตอบจริง `READY` จึงถือว่าผ่านการเริ่มโมเดล
ยังไม่ใช่ผลผ่านการประเมินบทความครบวงจร หากเกิดปัญหาให้เก็บข้อความ error
พร้อมผล runtime โดยไม่เปลี่ยน HOME/CODEX_HOME หรือปิด sandbox เพื่อฝืนให้ผ่าน

## 5. รันทดสอบซอฟต์แวร์บนเครื่องปลายทาง

```bash
python -m unittest discover -s tests/codex_review -v \
  > "$review_root/evidence/regression-tests.log" 2>&1
review_test_exit=$?
printf 'Regression exit code: %s\n' "$review_test_exit"
tail -n 8 "$review_root/evidence/regression-tests.log"
git status --short
```

หากไม่มีต้นฉบับ R26 บนเครื่องนี้ จะข้าม 8 กรณีที่ต้องใช้ต้นฉบับ ต้องบันทึกตามจริง
ไม่ใช่นับเป็นผ่าน หากมีไฟล์เดิมที่ตรวจ hash แล้ว จึงกำหนด
`R26_SOURCE_ROOT=/absolute/path/r26_read` หน้าคำสั่งทดสอบ

ส่งกลับเฉพาะ commit, รุ่น Codex, runtime-inspection.json, exit code/คำตอบ
จากข้อความสังเคราะห์ และสรุป regression พร้อมจำนวนที่ข้าม
เปิดโฟลเดอร์ผลจาก WSL ด้วย `explorer.exe "$(wslpath -w "$review_root/evidence")"`
เพื่อเลือกไฟล์ได้ ไม่ต้องส่ง credential หรือข้อมูลบัญชี

## 6. ขั้นก่อน merge และ deploy

เมื่อ runtime พร้อม ต้องทดสอบ bundle จริงสองรอบตาม
[runtime readiness](CODEX_RUNTIME_READINESS_2026-12-05.md) และ
[live acceptance cases](../../.claude/skills/codex-review/references/cli-validation.md)
ให้ครอบคลุม Manuscript, SI, Tables, Figures, Response และแบบประเมิน 17 ข้อ
พร้อมตรวจหลักฐานและการเรนเดอร์ ไม่ใช้ผลจาก fake CLI แทนผลโมเดลจริง

เมื่อหลักฐานยืนยันว่าผ่าน จึง merge PR #1 และ PR #2 ตามลำดับความสัมพันธ์
และติดตั้ง commit ที่ merge แล้วใน working checkout ของ WSL พร้อมทดสอบซ้ำ
บันทึก path, commit และรุ่นเดิมสำหรับ rollback การมีโค้ดใน GitHub หรือ clone
candidate สำเร็จยังไม่ใช่การ deploy รุ่นที่ผ่านการตรวจรับ
