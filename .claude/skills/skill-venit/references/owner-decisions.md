# The owner's decisions (keep them — do not ask again)

Quotes are the owner's words; dates are 2026 (Buddhist year 2569).

## Working rules
- Reply in Thai; programs in Thai; no brand names (Word/Excel) in the UI.
- Screenshots → «อนุมัติ» → only then an installer. Unapproved work is committed with `[skip ci]`.
- «ห้ามเผยแพร่ จนกว่าจะอนุมัติให้เผยแพร่» — installers `release=false`; Release only on order.
- Record everything for the next session (handoff + this skill), «สร้างสกิลเก็บไว้ด้วย ตั้งแต่ต้น».
- Study commercial programs (QuickDesign) and Thai-Pave/Thai-Slope for the **workflow only** — never copy code/UI/files.
- Signature everywhere: นายเวนิช ธัมมะวงษ์ · วิศวกรสำรวจ. Developer panel (photo, QR LINE, phone 093-5838348, Krungsri
  666-1-32472-1, free to use) is mandatory.
- Ask when unsure; «ตามที่แนะนำ» / «อนุมัติ» = proceed.
- (1 Dec) Installing libraries in the cloud environment allowed («ติดตั้งไปลบารี») — the setup script is saved.
- Facebook links cannot be read here (login) — ask for screenshots.

## Structure and calculation
- (27 Nov) Reserve: first «กำลังที่เหลือ ≥ 1 เท่า» (≤ 50 %), then after seeing the cost (+80–90 % steel) the owner
  ordered «แก้ไข ใช้มาตรฐาน วสท.» — default `max_use` 1.0 (วสท. alone); 50 % stays an option in the basis dialog.
  Soil and piles keep their own FS; deflection/least thickness always 100 %.
- (27 Nov) Foundations: user chooses spread or piles (`data["foundation"]`).
- (30 Nov) Auto foundation **by the soil, not the storeys** («ไม่ต้องคำนึงว่าอาคารจะมีกี่ชั้น ให้คำนึงถึงแรงต้านของดิน»):
  spread footings, but where they would crowd (clear gap < 0.30 m) → I piles (`data["foundation_auto"]`).
- (30 Nov) «กรณีคำนวณไม่ผ่าน ผมต้องการให้คุณแก้ปัญหาให้ผ่าน» — recalculation fixes failures itself (bars, sections,
  fire cover, deeper beams against deflection); footing mesh = needed + 2 bars («19 → 21 ทุกฐาน»).
- (30 Nov) Calc book: every slab of every floor, named «ชั้น n · พื้น<ห้อง>».
- (27 Nov) Separate buildings: calc book, BOQ and drawing set split per building (`B.building_data`).
- (27 Nov) Tell the owner first which requested items are already done (avoid duplicates).
- Basis: SDM วสท. (WSD กทม. 2522 optional), current seismic/wind standards with the old formulas optional.
- «ห้ามลดเองตามประเภทอาคาร» — live-load reduction never automatic for the ข้อ 14 uses.
- «หุ้มเสาอัตโนมัติ» — fire cover of columns set automatically.
- Stairs: head/tail swap, landing at the column line, SB2 spans to the far column, no stair across a column line.
- (25 Nov) «รายการที่ออกแบบผ่านแล้ว แบบ PDF และ DXF ต้องตรงกัน โดยยึดรายการคำนวณเป็นหลัก».
- (25 Nov) «เมื่อมีการเปลี่ยนโมเดล ต้องคำนวณโครงสร้างใหม่ ทุกรายการ ทุกรายการต้องสัมพันธ์กัน».
- (25 Nov) «รวมไปถึงการถอดแบบแปลนเพื่อประมาณราคาด้วย แก้ไข 1 จุด อัปเดตทั้งหมด».
- Decided 15 Dec («ไม่ต้องห้ามส่งออก ให้เตือนเหมือนเดิม»): exports (drawings, DXF, PDF, BOQ) are **not** blocked while items fail — they warn only, as now; the calc book stays blocked.

## Model and drawings (30 Nov – 1 Dec)
- Stairs: every storey reaches the next (a storey without a stair takes the one below); rails on **both** sides,
  balusters **10 cm** in from the concrete; the guard rail round the opening leaves the arrival and the way onto the next
  flight open; U stair flights joined (no well gap); soffit straight into the landing's bottom edge («ก»);
  landing 1.00 m deep (≥ stair width); SB1 never doubles a floor beam (BOQ).
- King posts stand on the tie (ขื่อ) — «เป็นรูปขื่อรับ».
- Wet rooms −0.05 shown on every tag; the drop detail always on the slab sheet.
- ห้องหน้าบ้าน/ระเบียง: open on its outer sides, entry steps worked out from the floor height, handrails both sides,
  black steel-tube guard rail (owner's reference photos) — 3-D, plan, BOQ.
- Gutters joined round corners, one downspout per ≤ 12 m; gable tie columns = steel box 6" (8" over 3 m), welded on the
  column-head plate, checked for wind.
- «สร้างเพิ่มเติม» buttons (wall, beam, column, roof, footing): in the calculation, priced, noted «สร้างเพิ่มเติม» in BOQ.
- AC and bathroom fittings never in a door's/window's way; plan rooms tinted by type; box-select + Delete (no orphans).
- Simple architects' sections (roof labels «หลังคา…» + «โครงหลังคา ดูแบบวิศวกรรมโครงสร้าง») by default; family10 studied
  (no human figures — «ยกเว้นรูปคน»).
- Wants: the default 3-D figure replaced by the owner himself in a WanicnSurvey helmet (poster photo); luxury bathing
  room with a bathtub; LandsMaps deed search for the site plan (tambon/amphoe/province + deed no.); road AI 1970 with
  every field of his Excel (TA identical) + the full ทช. standard set for comparison; no N/E grid lines in the road 3-D.

## Prices and BOQ
- (30 Nov) Button «🖨 พิมพ์ ปร.4 เฉพาะที่ยังไม่มีราคา» (price tab). Cutting list shows the unit (ท่อน / ตัว).
- (27 Nov) Furniture in the model is billed as หมวด 16 ครุภัณฑ์จัดซื้อ: no Factor F, + VAT 7 %, labour ≤ 30 % of
  the material (editable option); never in the construction categories 1–15.
- Prices 0 until a province is chosen; sources ว480 labour → พาณิชย์จังหวัด → central → neighbouring province → orange
  rows to type; no ปร. export until every line is priced.
- สพฐ. prices «เฉพาะงาน สพฐ.» — never in another job or the province book.

## Roads
- Cross sections «ตามมาตรฐาน ทช. หรือ ทล.»; no 3D model without «6. สรุปการออกแบบ»; layer table waits for the design.
- THAI-PAVE manual (uploaded PDF) for the steps. (3 Dec «ทำ ข และ ค») embankment slope stability added (Bishop/Ordinary/Janbu); **(3 Dec, owner) «ไม่ยกเลิกงาน 5 งานถนน ให้คุณทำไปก่อน ผมจะตรวจดูอีกที» — overrides the 27 Nov PCA cancellation for now**: AASHTO 1993 added as a check appendix; PCA 1984 waits for a source of its equations/tables (the owner's PDF).
- (27 Nov) Pavement methods: **only AI 1970 (asphalt) and Road Note 29 (concrete)**, both tabs selectable;
  PCA 1984 cancelled — do not add it. The owner will send a new brief for the whole road part.
- Curves smooth, PC/PT/R/V shown in survey and plan; tables explained in plain words for everyone.
- «ปรับค่ากึ่งกลาง» — CL shots onto the line to be built, N E Z follow.
- Site check from LandsMaps (done from parcel files — LandsMaps unreachable); «ใส่ค่าพิกัด E N และโซน» on the report.
- Permission text on every sheet; road set without drainage pipes; no symbol over text; glossary on every sheet
  («ทุกแผ่น … คนที่ไม่เข้าใจภาษาช่าง ก็ได้เข้าใจตรงกัน» — chose «กรอบเล็กทุกแผ่น + แผ่นรวม»).

## Start screen and programs
- Update window like ReadWanicn2027 **with the download button** (overrides the 7 Nov «ติดต่อผู้พัฒนาเพื่อรับรุ่นใหม่»).
- Seven languages: ไทย, English, ລາວ, Tiếng Việt, Bahasa Indonesia, 简体中文, 繁體中文 (台灣).
- PDF import into the 2D program as DXF.
- Paper blocks A0–A4 with a beautiful default font named «เวนิช» — chose base «ค. ลายมือ (Charm)».

## 2 Dec 2026
- Gable ends closed with a waterproof board on a frame (no brick); barge boards cover the purlin ends; purlins flat on the rafter; ties full length.
- Roof styles: add Nordic (steep gable, short eaves); a shed (เพิงหมาแหงน) is locked at ≤ 10° and its walls close every side up to the roof, over a porch too.
- Wiring always in surface conduit (ไม่เจาะผนัง) with the consumer unit; the BOQ measures the conduit drawn.
- Every free beam and slab touching the building goes into the structural calculation.
- Concrete roads: Road Note 29 only, compared with the DRR ทถ-2-201 sets; asphalt: AI 1970 only.
- A button under «สร้าง/อัปเดตโมเดล» that rebuilds only what changed.
- Thai roof: skirts (ปีกนก) ≤ 1 m on all four sides, gable ends included; every gable of every roof style closed by the board on its frame, front and back, with barge boards.
- The 3-D scale figure: the owner in his own clothes (no Thai dress) with an RTK rover beside him.
- Site plan workflow: deed → จังหวัด/อำเภอ/เลขที่ → LandsMaps → ไร่-งาน-ตร.ว. → the lot (shape from the deed's drawing) → the building placed with the legal setbacks.
- Rebar always round and bent round (no kinks); ties wrap outside the main bars, 135° hooks as the usual picture; no bar inside another.
- Free beams and every slab must pass and appear in the calc book; a free beam is sized on its own.
- The original ground shows as green grass on its own layer.
- Wiring is fixed to walls or concrete columns, never hanging.
- PDF plans import into the model floor by floor, roof to piles; then every tool (calc, BOQ, drawings) works on it.
- DXF and DWG plans import the same way as PDF (one button), straight to the 3-D model.
- An imported drawing that leaves parts out: the program builds them, tells the user what the file lacked, and every BOQ line involved says «สร้างเพิ่มเติม ไม่มีในต้นฉบับ».
- What an imported drawing has in the wrong place is corrected too, and the notes say «ได้แก้ไขให้แล้ว».
- Roof ends are finished like a builder's: every cap end piece closes its own cap along its line, nothing sticks out, no plate shows on a gable face.
- จั่วซ้อน: the front gable comes down to the main eave, carried on steel wall plates and a tie with posts, soffit outside, fixings complete.
- A 4D button shows the finished model being built on the project's own plan (same CPM / S-curve / value as the BOQ), handsome and complete, and leaves the model as it was.
- After 1 year the programs stop; to go on the user shows the computer's number (หมายเลขเครื่อง) and gets a user name and password from the owner (never share the key).
- The password works once a year; at the end of each year the user asks for a new one.
- Reading the drawing may go roof → piles or piles → roof, but the model is always BUILT from the piles up to the roof, floor by floor; an incomplete read makes a 3D that does not match the plans.
- Before calculating the structure: check the model exists and is complete by building-engineering rules, count cantilever beams and slabs; say «ข้อมูลครบ พร้อมคำนวณโครงสร้าง» or say what is missing and fill it.
- The structural values (piles to roof) are read from the drawing itself after import, from the text or, when the lettering is drawn as lines, by OCR; each value shows the page it came from and the user checks it.
- Sizes a drawing does not give in numbers are estimated close (the structure is recalculated anyway); everything estimated is said.
- Every material in the model has its own layer, location and price; formwork is a layer; two ticks hide all / show all.
- The BOQ shows only what is in the model and shown; it goes to ปร.1–ปร.4 with the model as the source.
- Doors snap to the left edge, the middle or the right edge of a wall span, by where the user clicks.
- Rooms are picked from a menu and clicked onto the plan, furnished.
- The road gets a second set: the finished road with every designed layer, signs, lines, guard rail, start/end and length (also in Google Earth), its own report and take-off.
- A road runs from one start along the original CL pins to its ends (main line + branches); every road gets the finished set, report and Google Earth.
- Shoulders and layer edges slope by the standard (the template's side slope); a concrete slab keeps a square edge with a sloped crushed-rock shoulder beside it.
- Minimal roofs come in 3 sets (flat shed, split-level ≤ 1 m, with a carport); interior finishes (tray ceiling + LED, stair finishes) are in the model and the BOQ.
- Windows: the user picks from the 30-set chart (7 families) plus arched and round windows; what is picked is what the 3D shows and the BOQ prices.
- On a split-level roof each level has its own soffit at its own eave; the low roof tucks under the high overhang up to the step wall.
- Separate roofs are independent in everything (covering, caps, frame, plates, fascia, soffit) — in the model and in the BOQ.
- Where two roof levels meet, no frame ends show: the slot is closed with fascia/barge boards.
- Roof corners at a level step must be flush: nothing (fascia ends, board ends) may stick out.
- Renewal/registration: the user sends e-mail + หมายเลขเครื่อง; the owner sets the password; e-mail, machine number and password work on one computer only; the start screen shows who the user is, with user/password boxes and a «จำ» tick.
- Every object created goes on an automatic layer named for what it is; its price uses ว480 labour and the province's พาณิชย์จังหวัด material prices; with บัญชี สพฐ. chosen, both material and labour come from สพฐ.
- Minimal set 4 (MB Design House references): split-level lean-to, wood-look siding under the roof, canopy over the front door — selectable among the roof types.
- The title block has a «เจ้าของอาคาร» box (name + sign line).
- Every house type may have a car port, standing apart from the house; the program asks whether one is wanted. Its design was left to us («ออกแบบมาได้เลย สวย ๆ»): modern steel frame, metal sheet, white fascia, wood-look slats.
- BOQ is split per building (each separate building and the car port its own bill and files), with the combined one too.
- Materials the commerce office does not list get a market reference price (marked as such), editable.
- 8 Dec «ทำให้ครบทั้งหมดก่อนครับ»: finish every open item (car port calc + cutting list + 3 cars, per-building summary, mini4 on elevations, generic object prices, CAD owner field) before the next installer.
- 8 Dec «บ้านทรงมินิมอลจัดมาให้สวยๆ ตามภาพ · โรงจอดรถให้กลมกลืนกับทรงหลังคาบ้าน»: minimal = white walls, grey plinth, light grey sheet roof, oak boards, black frames; the car port takes the house's roof form (lean-to or gable), pitch and colours.
- 8 Dec «เมื่อย้ายห้องให้ลบออกได้เลยครับ»: a moved room's leftover furniture/fixtures are deleted, not moved along; the roof list must keep the minimal choice (never show หมาแหงน).
- 8 Dec «แก้ไขความโปร่งใส ให้เป็นแบบใส่เครื่องหมายถูก»: transparency is switched by a tick box; ticked = as clear as the footing in the rebar view (bars seen inside).
- 8 Dec «ท้องบันไดทะลุกัน»: U stair flights staggered one tread at the landing, soffits never cross.
- 8 Dec: fixtures only in ห้องนอน(ใหญ่) ห้องน้ำ ห้องอาบน้ำ ห้องครัว ห้องประชุม ห้องรับประทานอาหาร ห้องนั่งเล่น ห้องทำงาน ห้องซักล้าง ห้องพระ; every other room empty; a stair room holds only the stair; furniture never blocks doors/windows; wood treads on the concrete; U stair = picture 2 (upper flight soffit down to the landing soffit, one line) — no stagger.

- 8 Dec «เลือกที่จอดรถ 1 คัน ไม่แสดงผล»: the first-build car port answer must always take effect.
- 8 Dec «มินิมอลต้องเป็นแบบนี้ … ล็อครูปแบบไว้เลยว่าชุดอะไร พร้อมถอด BOQ ได้ทุกรายการ» + «ทั้งประตูหน้าต่าง ห้อง อื่น ๆ จะแตกต่างจากชุดอื่น ๆ จัดมาได้เลย สวยๆ»: ready-made minimal sets each with their own plan, doors, windows, colours and facade, locked by set name (unlock tick to change), every piece on its own BOQ line.
- 8 Dec «คุณออกแบบให้เหมือนที่สุด ทั้งสี ยื่น วัสดุ อื่นๆ»: the minimal sets follow the MB references as closely as possible (white, oak, light grey roof, round window with wood ring, wood steps, breeze-block pier).
- 8 Dec «ระยะห่าง ประมาณ 4-5 เมตร»: car port 4.50 m from the house wall by default, adjustable.
- 8 Dec «เก็บรายละเอียด เส้นที่เกินมาให้เรียบร้อย»: no frame, stud, duplicate wall or stray board showing at the split-roof step; the high soffit runs out to the side fascia.
- 9 Dec «ทุกข้อครับ» (all open items): J11 Muji set built from the 18 MB J11 references sent 8 Dec.
- 9 Dec «ทำให้ครบค่อยรันทีเดียว»: finish every open item (incl. the full CAD 2D translation into the 7 start-screen languages) before building one installer (release=false); still needs «อนุมัติ» for the build and «อนุมัติเผยแพร่» to publish.
- 9 Dec: every car port gets a drive-in ramp (owner «ให้มีสโลบ ทางรถขึ้นไปจอดด้วย»); a minimal-3 roof is one plane with no inner eaves (owner «หลังคาซ้อนกัน … ไม่ให้ซ้อนกัน»).
- 9 Dec: the 3-D model shows the plan grid (1,2,3 left→right, A,B,C front→back from the front-left corner) — owner «เส้นกริดในโมเดล ผู้ใช้จะได้เข้าใจได้ง่าย».
- 15 Dec «อนุมัติ title block»: the redesigned title block (licence numbers under each sign line, เขียนแบบ, revision table, owner/office addresses, copyright footer) is approved — keep this layout.
- 15 Dec: Rb answered — fy เหล็กกลม RB 2400 in the design-values dialog is what the owner meant; furniture must never cross a wall in the model.
- 15 Dec «ทำ 4.(ก)(ข)(ค)»: design values automatic by building use, the last values remembered for new projects, and the use read from the room names.
- 15 Dec «อนุมัติหน้าโครงข้อแข็ง»: the plane-frame pages per grid line (d3b5aff — summary + most loaded line each way, deflection/reaction/shear/moment/axial per case) are approved — keep this layout.
- 15 Dec «ตรวจสอบกับ วสท กับ มยผ …»: values follow the standards' texts; where the program and the owner's older notes differ (exterior slab cover 30 → 40 mm, ground beams 40/50 mm by มยผ. 1101-64 ตาราง 13), the standard wins.
- 15 Dec «ทำทั้ง 2 ข้อเลย»: exterior beams 40 mm cover (ตาราง 13 (2)); impact loads of ข้อ 16 selectable on extra beam loads.
- 15 Dec: «ใช้คอนกรีตลูกบาศก์ 280» — the BOQ prices structural concrete as ready-mixed cube 280 กก./ตร.ซม. (= cylinder fc′ 240, the design strength); mixed on site it is ค.4 (recipe 2.3). Price key «คอนกรีตผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์)» (sample 2,450). The design stays at fc′ 240.
- 15 Dec «ทำ»: ทาบเหล็ก = ค่ามากกว่าของ มยผ. 1103-52 กับ ACI 318 class B (SD40 51d/62d) · แรงดันใต้ฐานรากรวมดินถมบนฐาน (qa แบบ gross) — ฝั่งปลอดภัย
- 16 Dec: «เลือกจังหวัดที่สร้าง ในช่องที่ 4 ใต้ 3 และให้นำรายการคำนวณโครงสร้างของแต่ละจังหวัดเข้ามาใช้ เพื่อความปลอดภัยของผู้อยู่อาศัย» — the sample house is built only after a province is chosen; its wind group and seismic area size the structure.
- 16 Dec: «เพิ่มห้องแถว 2 ห้อง 3 ห้อง 4 ห้อง หลังคาหลายๆ ทรง อย่าง 100 แบบ» — 100 per number of units; «เพิ่มข้อความ ค่าก่อสร้าง ตารางเมตรละ....บาท» on the sheet (R.RATE 14,000 / 14,500).
- 16 Dec: «ตรวจดูว่า แต่ละห้องที่สร้างขึ้นมา มีความกว้าง หรือ มีพื้นที่ ไม่น้อยกว่า พรบ.ควบคุมอาคาร และกฎกระทรวง… ห้องนอนต้องไม่น้อยกว่า 8 ตารางเมตร» — every generated room meets กฎกระทรวง 55/39 minimums; a user-drawn plan gets a warning (not a block).
- 16 Dec: «เพิ่มเติมกฎกระทรวงที่เหลือ… เกี่ยวกับระยะร่น แนวอาคาร» with กฎกระทรวง 55 (consolidated to 68), 68, 71 — use that text as the authority for setbacks, open space, room sizes and wastewater.
- 16 Dec: «เปลี่ยนเป็นบ้านแถว และเพิ่มเติมบ้าน พูลวิลล่า 2–6 ห้องนอน ไม่เกิน 2 ชั้น มาอย่างละ 100 หลัง หลังคาหลายๆ ทรง มีสระว่ายน้ำ มีอุปกรณ์ในสระว่ายน้ำ» — rows are บ้านแถว (คูหา); pool villas ≤ 2 storeys, pool + equipment in the model and BOQ.
- 16 Dec: every room gets screed + tiles by use, the user picks the colour, all in BOQ. จับเซี้ยม มุมเสา/ขอบช่องเปิด กว้าง ~3 ซม. in BOQ (methods: ปูนล้วน, เซี้ยม PVC/เหล็ก, ปูนจับเซี้ยมสำเร็จรูป); «ไม่ต้องโฆษณาปูน» — never name a cement brand.
- 16 Dec: «ทุกห้องที่สร้างออกมาให้เป็นไปตาม พรบ.ควบคุมอาคาร และ กฎกระทรวง ที่บังคับใช้» — every generated plan must pass G.room_law (rooms, corridor, storey height, stairs ข้อ 23, rows) before it enters the catalogue.
- 16 Dec: «รายการคำนวณยังไม่ผ่าน ช่วยแก้ไขให้ผ่านด้วย โดยการเพิ่มเหล็ก หรือ คอนกรีต หรือทั้ง 2 อย่าง… ผมต้องการให้คุณแก้ไข ออโต้ได้เลย» — «แก้ไขให้ผ่าน» must fix every failing footing itself (combined footings, the car port footing) by size, thickness, depth or steel; never leave «แก้อัตโนมัติไม่ได้» for a footing.
- 16 Dec: «ภาพที่ออกมา ผมต้องการให้เหมือนกับรูปภาพต้นฉบับ ตอนเลือก… ทั้งประตู หน้าต่าง และส่วนอื่น ๆ… ให้สวย ๆ เหมือนเรนเดอร์» — the 3-D model built from a sample house must look like its gallery picture (colours of walls, frames, glass, trims).

- 16 Dec «การขยายฐานรากต้องไม่ชนกัน หากชนกัน หรือชิดกันมาก ให้ใช้เสาเข็มแทน»: spread footings closer than 0.30 m (B.CROWD_GAP) → piles when the foundation is auto; a warning when spread was chosen.
- 16 Dec «เพิ่มปุ่มรูปตัดอาคารให้ตัดผ่านห้องน้ำ … อย่างน้อย ให้เห็น 2 รูป» + «ผมหมายถึงการสร้างรูปตัดให้สวยๆ แบบนี้ครับ ไม่ใช่รูปตัดใน pdf»: the section buttons show pretty 3-D cut-away pictures (ก-ก through a bathroom, ข-ข the other way), never the drawing sheet.
- 16 Dec «ตรวจสอบรายการคำนวณโครงสร้าง … ตั้งแต่หลังคาถึงเสาเข็ม … ตรวจห้อง ทางเดิน ระยะร่น ตาม พรบ.ควบคุมอาคาร»: pile caps d ≥ 0.30 m; stair wells carry no slab in the calc.
- 16 Dec «รูปภาพหลายภาพยังมั่ว ๆ ให้ภาพชัด ๆ ใส่ ๆ ดูแล้วน่าสนใจ»: pictures are rendered at the size they are shown (never blown up); the house sheet at 2×.
- 16 Dec «จัดเรียงหน้ารายงานใหม่ ให้เรียงเริ่มต้นตั้งแต่หลังคา ถึงฐานราก … แต่ละจุดที่ส่งถ่ายน้ำหนักให้เขียนขั้น»: the calc book goes roof → roof beams → top columns → each floor (slabs, stairs, beams, columns under) → ground beams, stumps → footings → piles, with a per-column load-trace chapter (beam reactions with their span loads, column service/Pu/capacity, footing, piles). «ขยับตัวหนังสือไม่ให้ทับกัน»: no text over text or over the signature on any page.
- 16 Dec «รายการคำนวณโครงสร้างสำคัญมากและโมเดลต้องสร้างตามรายการคำนวณ … ดูให้ละเอียดตามมาตรฐาน … อย่าให้ผิดพลาด»: check engineering numbers against the standards (one-way slab wS/2 to the long beams, column weight by its own section and height).
- 16 Dec «ถังบำบัดน้ำเสีย … ให้ห่างจากสระไม่น้อยกว่า 3 เมตร … ทุกอาคารที่มีสระ»: septic tank and grease trap ≥ 3.0 m (MEP.POOL_CLEAR) from the pool's coping and equipment pit.
- 16 Dec «เพิ่มข้อ 1.1 … เฉพาะแบบอาคารของกรมโยธาธิการและผังเมืองที่แจกให้กับประชาชน ทุกแบบ … จากนั้นก็เริ่มข้อ 2 ตามขั้นตอน» and «เพิ่ม 1.2 อาคารราชการ … ที่ทำการอำเภอ จังหวัด อบต. เทศบาล อบจ. สำนักงานที่ดิน และส่วนราชการอื่น ๆ»: build the agency's own layout (never a guess); a room the agency's design makes smaller than กฎกระทรวง is kept as the design and told.
- 16 Dec «เอาอาคารต้านแผ่นดินไหว ของกรมโยธาธิการ มาให้หมดด้วย»: the DPT earthquake-resistant houses are their own group in 1.1 and are read in first; the seismic load comes from the chosen province (กฎกระทรวง 2564).
- 16 Dec «คำนวณโครงสร้างแบบแผ่นดินไหว … แก้ไขได้เลย»: under the earthquake add column bars before a bigger section; ground beams take the column feet (stumps pinned on spread footings); column end ties @0.075 like the DPT earthquake houses. Owner decided 16 Dec «เลือก R3»: R = 3 (ordinary RC frame) stays the default for every building; R = 5 only when the user sets it by hand in «แรงด้านข้าง».
- 16 Dec «ถอดแปลนที่เหลือต่อให้ครบทุกแบบ»: a design with only structural sheets (no room plan) is not built (never guessed) and told; a temple's mihrab, minaret, spire, spiral stair, chedi or crematorium oven is noted, not modelled; a large public room is read in grid pieces so its columns stand where the agency's do.
- 16 Dec «นำข้อมูลที่ได้เรียนรู้จากจุดนี้ ไปพัฒนา ในโปรแกรมของเรา ในส่วนที่ยังขาดอยู่ ทุกจุด โดยอ้างอิงมาตรฐาน»: every gap found while reading the agencies' designs is built into the program with the standard named; a figure is used only when its source can be read (the law text or the agency's own drawing), never from memory.
- 16 Dec «ลบชื่อยี่ห้อ ซีแพคโมเนีย»: the concrete roof tile is shown without its brand everywhere the program writes it (catalogue, sheets, BOQ, labour rows); the ministry's own price-list titles are left as the ministry writes them, to match its prices.
- 17 Dec «ทำในสิ่งคุณมีข้อมูล แล้วแจ้งมา»: do every open item whose source can be read now (the agency drawings in hand), then report; items whose law text cannot be read (public stair width, fire exits, number of accessible toilets) wait for the file. A roof kind the program does not have yet (e.g. an RC flat roof) is laid as the nearest kind the program has and said in the note.
- 17 Dec «เพิ่มชุดนี้เข้าไปในอาคารสาธารณะ» (set A01, a private 3-storey apartment block): a set the owner sends goes into 1.2 as its own group, without the names of the project owner, architect or engineers and without a link; built from its plans like the agency designs.
- 17 Dec «เริ่มต่อตามคำแนะนำครับ» (after the pending list): build the RC flat roof first, then columns on the drawing's grid lines. A roof slab is designed as ดาดฟ้า 200 kg/m²; a member size the drawing does not give (A01's roof posts) is the program's, checked and said so in the note.
- 17 Dec «เริ่มต่อครับ»: columns on the drawing's grid lines go in after the RC roof — the engineer's set governs where columns stand; a beam off the grid is a secondary beam on the main beam.
- 17 Dec «ทำครับ»: every grid line of the engineer's set has its beam, also where it crosses a room with no wall (not over a stair opening).
- 17 Dec «ทำต่อ»: the beam detail sheets and the frame model follow the grid columns — a support is drawn only where a column stands; a secondary beam's end is shown resting on its beam («วางบนคาน»).
- 17 Dec «ทุกชิ้นส่วน จะต้องมี แรงกระทำ แรงรับ การถ่ายโหลด จึงจะเป็นการออกแบบอาคาร» + «Dl. และ ll» + «ตามมาตราฐาน และ กฎหมาย กฎกระทรวง»: every member in the calc states its DL and LL (unfactored, with the standard / clause — live loads กฎกระทรวง 2566 ข้อ 11), what it can take, and where its load goes; a balcony past the floor below hangs on cantilever beams (no posts) unless the drawing shows posts.
- 17 Dec «ทำสามชิ้นนี้ต่อ»: the RC cantilever slab (พื้นยื่น/กันสาด ค.ส.ล.), the steel door canopy and the wheelchair ramp each get their full calc — loads (DL, LL by กฎกระทรวง 2566 ข้อ 11, wind), capacity and the load path into the building or the ground; a figure with no readable source (anchor capacity, handrail load) is stated as the demand only, never invented.
- 17 Dec «เว้นฌาปนสถาน หอระฆัง»: the wheelchair ramp goes on every public building except the crematoria and the bell towers (`PP.NO_RAMP`).
- 17 Dec «ทาสีให้เหมือนกับรูปต้นฉบับ … เพื่อความเป็นมืออาชีพ» + «คุณทาสีมาได้เลย … หวาน ๆ บ้าง แข็ง ๆ บ้าง» + «คิดค่า Boq ด้วย ทุกหลัง»: every sample house is painted in a scheme that suits its style; the model and the picture use the same colours; the BOQ names them.
- 17 Dec «ยังมีวัสดุ ที่เกินมา ช่วยแก้ไขด้วยครับ ทุกหลัง ตรวจสอบใหม่»: no wall or post in the roof space unless it closes a real step between two roofs; check all houses after roof changes.
- 17 Dec «ช่วยแก้ไข ใน 2D ด้วยครับ อย่าให้ทับตัวอักษร»: no stroke or fill over text in the 2D program.
- 17 Dec licence: «ให้ใช้ 1 เดือนนับจากวันที่ลงโปรแกรม ครับ» + «แล้วจึงล๊อค» + «ตัวเดิมไม่เป็นไร ตั้งแต่ เวอร์ใหม่ ที่จะ ทำ.exe»: from the next installer, an unrenewed installation runs one month from its first start, then all three programs lock until the developer's password.
- 20 Dec «ออกแบบโครงสร้างให้ใช้ fs (working-stress) เพื่อความปลอดภัย»: WSD is the default method (fs SD40 = 2,000 ksc per ประกาศ มท. 2567); a saved SDM project stays SDM.
- 21 Dec «ถ้าหน้าตัดเสา มีขนาดไม่เท่ากัน ให้มีขนาดเสา เท่ากัน … ใส่ไว้ในรายการคำนวณโครงสร้างด้วย»: upper-storey columns keep the ground column's section (b × h); only the standing bars may be lighter, and the calc book says so. This replaces the 14 Dec smaller upper columns.
- 21 Dec «หลังคาต้องไม่ซ้อนกันกับ ผนัง»: a lean-to roof against a taller storey stops 10 cm short of that wall (`SHED_BUTT`), its soffit too; the low wall closes up under its own roof.
- 21 Dec «ฝ้าภายนอกอาคาร ให้ช่องระบายอากาศด้วย»: aluminium soffit vent grilles with insect mesh, 60 × 10 cm, at most 1.20 m apart along every eave (`SOFFIT_VENT`), in the 3D and the BOQ (no price until a source price is given).
- 22 Dec «ใช้ fs 2,000 … RB จะใช้ ประมาณ 1200 และ DB ด้วย»: WSD steel stresses fs = 0.5 fy — SD40 2,000 (fy ≥ 4,000), SD30 1,500, RB (SR24) 1,200; column bars in compression 0.40 fy (1,600 for SD40). Every beam, column and footing note in the calc book states them (`fs_line`).
- 22 Dec (from «หลังคาต้องไม่ซ้อนกันกับ ผนัง», all buildings): a lower roof never goes on into a taller storey's wall — a small part (rise ≤ 1.50 m, `LEANTO_RISE`) is a lean-to off the wall draining away from it; a big one keeps its gable / hip, cut back 10 cm short of the wall (or of a gap) like an L roof.
- 22 Dec: a corridor (โถงทางเดิน / ทางเดิน) gets no air conditioner (it read as «โถง» = living room).
- 20 Dec «ราวบันไดชนเสา»: a stair railing or the stair-opening guard rail stops at a column's face; no baluster inside a column (3D and BOQ alike).
- 22 Dec (later, replaces the fs 2,000 line above) «แก้ไข ใช้ fs 1700 ตามมาตราฐาน rb1200 db 1500»: SD40 fs = 1,700 (`WSD_FS_SD40`), SD30 1,500, RB 1,200 ksc.
- 20 Dec «บันไดขึ้นชั้น 2 ไม่ตัดผนัง»: an inside wall over the stair opening (floor above) or across a flight (own floor) is cut back to its edge (`walls_clear_of_stairs`); a sample house's stair is fitted to its stair room (U → narrower U → straight), else slid the least to stay inside the building (`fit_stair`).
- 22 Dec «เพิ่มเติมข้อมูลตารางเหล็กครับ» + steel-frame handbook «อ่านและนำไปใช้ ที่มีประโยชน์»: section properties come from the มอก. 1227/1228/107 tables (`core/wanic_steel_tables.py`, 242 sizes, values read from the sheets; the 9 lipped channels already in `STEEL_TABLE` kept — C 75×45×15×2.3 keeps the lower, safer figures); the handbook's portal-frame tables 1–6 in `core/wanic_portal_tables.py` (12–30 m span, 7–9 m, crane 0–5 t; the next row up, never below; past the tables → engineer). The handbook's basis confirms fs SD40 1,700 · RB 1,200. No maker names in the program.
- 22 Dec «ทางขึ้นบันไดยังไม่เจาะพื้น»: nothing covers a stair opening — slab, screed, tiles, ceiling all cut round it.
- 22 Dec «ท่อปะปา และท่อน้ำทิ้งให้วางแนวทางเดินใหม่ … ให้เดินเรียบ ให้สวยงามและไม่ขวางทางเดิน และห้องใช้สอย»: a pipe that stands up through a storey stands against a wall on every storey (never mid-room, in a doorway, in the stair well or on a column); horizontal runs go square in the ceiling void or under the floor.
- 22 Dec «เมื่อผู้ใช้เลือกทั้งหมด และ กดปุ่มอัฟเดลโมเดล … เสริมเหล็ก RB DB หรือ ขยายหน้าตัดคอนกรีต หรือ เพิ่มความหนา … ถ้าได้ ให้ทำได้เลย»: select-all in the fail dialog must bring every member to pass where a standard size exists (bars, bigger concrete, thicker slab/footing, bigger steel incl. the car-port column); what still fails is listed as «ต้องแก้เอง».
- 18 Dec image 430 «บันไดจะมีความหนาประมาณ 12 เซนติเมตร ให้คำนวณโครงสร้างด้วย»: a stair up to a raised floor is a 12 cm waist slab, open underneath, with its calc; a long flight gets mid-span beams on posts rather than a thicker slab.
- 18 Dec «ให้มีบันไดทางลงด้านเดียว» / «ถ้าเป็นอาคารลักษณะนี้ให้มีบันไดขึ้นด้วยครับ ทุกหลัง»: one way down (the front); every raised house has a way up (steps, or the public ramp).
- 22 Dec «ยกเลิกรูปที่ 496 เป็นงานของ VENIT SUPPLY»: item 65 dropped.
- 19–20 Dec (item 55) «เพิ่มเมนูงานสำรวจ … เมอเกเตอร์ ยีออเดซี ยีออพิสิก … การสำรวจในประเทศไทย มีมาตรฐานอะไรบ้าง ใส่เข้ามาได้เลย» + the DOL law page: a «งานสำรวจ» entry on the start screen's side menu (the empty slot in image 467) and a 3D panel; standards only from sources that can be read, each with its page.
- 19–20 Dec (item 56) roads «ถนน คสล ถนนลาดยาง มีชั้นทางให้เลือก ตามมาตรฐาน ทช และ ทล … มีไหล่ทาง มีวัสดุ … เหล็กเดือย เหล็กยึด เหล็กตะแกรง ไม้แบบ … boq» in the Profile panel (image 468): the program's own ทช./ทล. tables, the BOQ from the model.
- 20 Dec (item 57) 20 photos of front-door sets → a «ประตูทางเข้าหลัก» family that follows them; sizes are usual sets the user resizes.
- 20 Dec (item 61) «เอ็กเทนชั่นเสริม … ไอคอน ตั้งแต่ กริด เสาเข็ม ถึง หลังคา ให้ผู้ใช้เลือกสร้างได้ตามความชอบ» «ปรับให้ใช้งานได้ง่ายกว่านี้»: one icon per part with its name under it; a click shows/builds the part, nothing deleted.
- 20 Dec (item 62) «สร้างเหล็กในเอ็กเทนชั่นแบบนี้» + «รูปแบบฐานราก»: footing types (spread, 1–6 piles, triangle/pentagon/hexagon caps) with every bar, by the program's own rules.
- 20 Dec (item 64) «ศึกษาและนำมาประยุกต์ใช้ … อย่างเคร่งครัด และมีมาตรฐานอ้างอิงได้»: only what the papers state in readable text or tables goes in, each with its source; engfanatic stays blocked (owner declined the host).
- 19–20 Dec (items 18/19) «วัสดุทุกชิ้นในโมเดลรวมเสาเข็มต้องมีราคา» «ตรวจทานการถอดแบบ BOQ เทียบกับโมเดล ตามหลักการค้าและกรมบัญชีกลาง บันทึกไว้ในโปรแกรม» → review button saves its result in the job; piles priced per ต้น from the BOQ price table; prices still only from พาณิชย์จังหวัด / market reference / the user (never guessed).
- 22 Dec «ใช้ 0.375fc'» → WSD concrete fc = 0.375fc′ everywhere (was 0.45fc′, the notice's upper limit). «เรื่องโค้ง ใช้ตามนั้น» → widening stays ทถ-2-104 (not the DOH chart in design.xls). «ราคาวัสดุ ยึดตามเดิม ให้เพิ่มการค้นหา หาไม่มีในราคาพาณิชย์จังหวัดให้โปรแกรมหาราคาวัสดุในจังหวัดมาใส่ได้เลย โดยแจ้งแหล่งที่มา» → search สนค. lists (province, neighbours, region, ส่วนกลาง), source + month in the note, never a guessed price.
- 18 Dec image 453 «ใส่ประตูให้ครบด้วยครับ»: a house's porch / ชาน / car park meets its hall or corridor through a wall with a door, never an open edge (public buildings keep open ways).
- 18 Dec image 461: the user chooses «ใส่ประตู หน้าต่าง อัตโนมัติ» and the program lays doors and windows by the house style.
- 23 Dec «โปรแกรมใหม่ให้ใช้งาน 1 เดือน นับตั้งแต่วันที่สร้างโฟลเดอร์ หลังจากนั้นให้ขอรหัสผ่านกับผม (ก่อนหน้านี้ 1 ปี นับจากวันที่สร้างโฟลเดอร์) … รหัสผ่านใช้ต่อได้ครั้งละ 1 ปีเท่านั้น และให้ขอใหม่ทุกครั้งที่มีการต่อ» → confirmed as built: unrenewed = TRIAL_MONTHS 1 from the folder's first day (an update of an older install that is past its month locks at once — owner: correct); each password is for this computer + e-mail + renewal number n, opens PERIOD_DAYS 365 once; the same password again only signs in (no more days); the next year needs the n+1 password.
- 23 Dec «ยกเลิกข้อ 39 ครับ ผมตรวจสอบเวอร์ชันใหม่ก่อน» → item 39 (image 443) cancelled; the owner is testing 2026.12.23.1 first. Still open: 21/22 (files not sent).
- 23 Dec «ใช้ทาง ก ทำโปรแกรมสร้างรหัสผ่านให้ผม» → developer password program (tools/wanicnsurvey_passgen.py, built as wanicnsurvey-passgen.exe); key kept only on the owner's computer. «ทาง ข: หากตรวจพบว่ามีผู้เข้าใช้ซ้ำกันในเวลาเดียวมากกว่า 1 เครื่อง ให้แจ้งผู้ใช้ทุกคน … ว่ากำลังละเมิดลิขสิทธิ์ ใช้ได้เพียงเครื่องเดียว จากนั้นให้โปรแกรมปิดตัวเอง» → needs an online check-in; waiting for the owner's choice of service.
- 23 Dec «อนุมัติ 5 รายการ» → survey tabs สมุดสนาม, สมุดระดับ, สายระดับ ไป-กลับ, ความสูง GNSS → รทก. and the Indian 1975 shift (RTSD 204.4798/837.8940/294.7765 default, กมร. 102-2551 option) approved. Work done in the «สำรวจไดรฟ์ E» session is merged into claude/youthful-pascal-ctgtr0 on request.
- 23 Dec «ขยับกริดออก อย่าซ้อนสระ · บอกความลึก · อุปกรณ์ช่วยเหลือ · ที่วงสี่คืออะไร ไม่จำเป็นเอาออก» → the circled block was the entry steps drawn as a solid in the water: removed (the stainless ladder stays); depth marks, rescue gear, grid round the deck.
- 23 Dec «เพิ่มช่องให้แนบเอกสารที่ดิน … สร้างหมุด … แสดง ไร่-งาน-ตารางวา», «ตัวอย่างหมุด ให้เล็กกว่านี้ พอประมาณ» (the four-quarter peg symbol), «หมุด จำนวนเนื้อที่ ให้สร้างเป็นพื้นผิวตามหมุด» → survey tab «เอกสารที่ดิน → หมุด»; the peg 0.60 m across in 3-D, 2.2 mm on sheets; a deed sketch without coordinates is clicked and scaled to the deed's area.
- 23 Dec «อนุมัติ สร้างตัวติดตั้งทดสอบ และดำเนินการงานที่ค้างให้เสร็จ» → remaining review-23-Dec calc items fixed; test installer build (release=false) after the full workflow suite.
- 24 Dec «ข้าม 2 เรื่องนี้ไปก่อน ใช้วงรอบ 1/5,000 ตาม FGCC»: traverse RTSD class 3 type 2 = 1:5,000 (FGCC), confirmed; handrail load and ramp rest landings skipped for now (no law text).
- 24 Dec «ต่อไปนี้ทุกครั้งที่มีการแก้ไขข้อมูลให้คุณนำสิ่งที่แก้ไขเข้ามาปรับปรุงในโปรแกรมก่อนทำ exe ทุกครั้ง»: every data change goes into the program (and is committed) before any installer build.
- 24 Dec «ทำงานที่ค้างต่อให้จบ และ เอา รหัสผ่าน ที่มีปัญหาออกให้หมด ไม่ต้องมีรหัสผ่านแล้ว ให้เปิดได้ และหยุดที่ 1 ปี ก็เพียงพอแล้ว» → wanic_license.PASSWORD = False, TRIAL_MONTHS = 12: no password, no sign-in box, no machine binding; one year from the first start, 30-day reminder on the start screen, then a notice and close. Supersedes 17 Dec (1 month then password) and 8 Dec (e-mail + password on one computer). The ทาง ข online check is no longer needed.
- 24 Dec «ออกแบบถนนวิธี PCA 1984: รอไฟล์มาตรฐาน ยกเลิก» → PCA 1984 cancelled by the owner (not to be built).
- 24 Dec «งานที่ยังทำไม่ได้ เพราะต้องรอข้อมูลจากคุณ 3 อย่าง ยกเลิกทั้งหมด» → cancelled: PCA 1984 road design, handrail load + ramp rest landings, Chiang Mai price book. Nothing left waiting on the owner's data.
- 25 Dec «แม้ว่าจะมีค่าวัสดุค่าแรงไม่ครบให้ส่งออกพร้อมกับแบบแปลนและส่งออก BOQ ได้เลยเพื่อให้ผู้ใช้ไปตรวจสอบ»: BOQ / ปร. and the drawing set with its BOQ sheets export with missing prices, no blocking question; unpriced lines marked «ยังไม่มีราคา», the summary warns.
- 25 Dec «การถอดแบบวัตถุ ในโมเดล มีชื่อทุกวัตถุ มีปริมาณงาน ที่ถอดแบบถูกต้องทุกชิ้น ก่อนที่จะนำไปคำนวณราคา» → the BOQ takes its quantities from the model's own pieces wherever the model draws them; «ตรวจทาน BOQ» checks every object has a name, kind and quantity and compares walls, tiles, doors/windows, pipes, fish plates and concrete with the model.
- 25 Dec «ทำ ที่ยังไม่ได้ทำ» → vent pipe Ø 2" in the model (out of the wall under the eaves, insect cap, per the SN standard 4.1/4.2) and billed from it; the 0.40 screen pit SP of the SN sheets drawn on the treated-water line and billed once.
- 25 Dec «เพิ่มรูป เวนิช จูเนียร์ เข้าไปโปรแกรม เป็นค่าเริ่มต้น» → the default scale figure of a new document is «Venit Junior» (0.90 m); the RTK picture stays selectable.
- 25 Dec «อนุมัติ สร้างตัวติดตั้งทดสอบ» → test installer 2026.12.25.1 built (release=false, not published).
- 26 Dec «ทำต่อให้ครบทุกข้อเลยครับ» → wall plate on the ring beam checked for wind lift between J-bolts (BOQ + 3-D); Ss/S1 by district and the Bangkok basin zones from the owner's มยผ. 1301/1302-61 rev.1 PDF (values only from the PDF).
- 26 Dec «ตรวจสอบกับ ประกาศ ฉบับ นี้ … ว่า โปรแกรมเรา เป็นไปตาม มาตราฐาน» (หลักเกณฑ์ราคากลาง 2569) → material prices follow clause 9 (lowest, lowest neighbour, ส่วนกลาง 4 provinces, survey record beyond neighbours); ว480/ว481 kept as the newest lists.
- 26 Dec «เอกสารชุดไหนใหม่กว่าให้ใช้ชุดนั้น และ หากชุดเก่ายังไม่ยกเลิก ให้ใช้ ลักษณะปรับปรุง หากชุดเก่ายกเลิก ให้ใช้ชุดใหม่ทั้งชุด» → STANDING RULE for every standard/list/table: the newest set wins; old set not cancelled → old + new amendments (new rows override, old rows the new set lacks still apply); old set cancelled → the new set alone. Applied 26 Dec: หลักเกณฑ์ราคากลาง 2569 (ราชกิจจาฯ 8 มิ.ย. 2569) ข้อ 2 cancels ฉบับ 2560/2561/2561/2565 → new set only; ว809 (19 พ.ย. 2568) cancelled the earlier labour list and is older than ว480 (26 มิ.ย. 2569) → ว480; Factor F 7 % (ว 2566) older than ว481 6 % (26 มิ.ย. 2569) → ว481. Not yet seen: ว480's cover letter (whether it cancels ว809). Owner sent (26 Dec) a web-search summary: no notice cancels ว480; it is the list in use with the 2569 criteria (with ว481) → ว480 stays; ว809 rows would be added only if an official text shows ว809 still in force.
- 26 Dec แบ็กอัพชีต: from piles to roof, member by member on the grid, checked against the BOQ; with a plain picture for every part «สำหรับผู้ที่ไม่มีความรู้ด้านช่าง จะได้สื่อสารได้ เข้าใจตรงกัน».
- 26 Dec: «ตัด 3 ออก» — the items waiting on the owner's files or decisions (ปร.4-6 PDF, TikTok uploads, metal-sheet wall price source, publishing 2026.12.25.1, ว809 rows) are dropped from the open list; do not ask about them again unless he brings them up.
- 26 Dec: test build 2026.12.26.1 findings (BOQ/export/rebar/formwork place/PDF save) fixed in the next version; every data folder the code reads must be in ingetrazo.spec (test enforces it). Saves default to Documents\WANICNSURVEY, never the install folder.
- 27 Dec: หลังคาเพิงผังตัว L — «ยื่นออกมารับ เฉพาะจุดที่วงกลม เพื่อให้สมดุลกัน ไม่ใช่ยื่นออกมาจนสุดมุม»: มุมบากเว้นว่าง จันทันตัวบ้านยื่นยาวรับปั้นลมมุมบาก ห้ามคลุมหลังคาเต็มสี่เหลี่ยม. อุปกรณ์ไฟฟ้า/ตู้ไฟ «เก็บเข้ามุม หรือ เสาให้เรียบร้อย» — ห้ามลอยกลางช่องเปิด.

- 27 Dec «เสาวางกลางบันไดไม่ถูกต้อง ขยับบันได หรือย้ายเสา หากไม่ได้ ให้เอาเสาออก» → stair slides first; an inner column still in a flight is removed (beam carries). «แก้ไขทุกข้อ» → all 11 review findings fixed; a covering below its maker's slope fails and is changed to metal sheet by «แก้ให้ผ่าน».
- 27 Dec «แก้ไขเพิ่มเติม ทุกวัสดุ ต้องมีใน Boq»: every material the model lays has a BOQ line (or is named in the line it belongs to); unpriced items stay unpriced, never guessed. «ให้แก้ไขงานทั้งหมด ก่อนจะสร้างตัวติดตั้ง»: no installer until every fix is in.
- 27 Dec: new house styles from owner pictures get their own menu item per bedroom count, colours as the originals («สีให้เหมือนต้นฉบับ»); no brand marks or the mouse-ears motif. Every roof must be changeable on a built house and applied by the update button («ทุกทรงหลังคา … ให้สามารถเปลียนได้ เมื่อกดปุ่มอับเดส») — a roof change unlocks a locked set.
- 28 Dec «แก้ไขทุกข้อ» (15 items, 1-bed พังงา house) and «แก้ไข15ข้อของบ้านให้เสร็จก่อน» — the house fixes before the sports dome. Seismic values by district once a district is chosen. Location-map road names only from what the user types (never guessed).
- 28–29 Dec: «Start sports dome» — dome over courts by the sports' rules; run-off is the user's own (never guessed). «สร้างโมเดล ค่ายมวย 3 ขนาด เล็ก กลาง ใหญ่ … เพิ่มโครงแบบนี้อีกอย่างละชุด» — each size with a portal frame and with the arched truss past the columns (1.50 m). «วัสดุมวลรวม ให้ดูเอกสารอัปเดต … ให้ใช้ชุดนั้น» — the 2569 recipes, not the 2560 PDF. «ให้หลังคายื่นออกมาอีก 10 ซม.» over the step of a split-level roof. «คุณทำเรื่องโดมให้จบก่อน» — finish one job before the next.
- 29 Dec «จันทันและแป คุณสามารถจัดให้โปรแกรมทำระยะห่างได้เลย ตามแรงที่รับได้ ตามหลักวิศวกรรม อย่าให้วิบัติ และเป็นไปตาม วสท และตัวอย่างที่เคยสั่งให้» — the program picks the spacings (AD.roof_spacing) inside the covering rules and the owner's caps (minimal rafters ≤ 0.80 m). Zoning: «หาประกาศอย่างน้อย 2 ฉบับ … ประกาศเดิมยกเลิกหรือไม่ หากไม่ยกเลิกให้ปรับปรุง หากยกเลิกใช้ประกาศใหม่» — wanic_zoning.add_document(cancels=…).
- 29 Dec (relief house type 2 screenshots, «ให้ดูและแก้ไขในทุกโมเดล»): no fitting through a wall; the entry spot is a door; the gable edge is a barge board (ปั้นลม) lined up with the purlins, not a rafter, with fascia meeting it at both corners; supply/drain pipes never pass through a column (or any structure): 90° elbows or bends, neat.
- 2 Jan (restated twice) «ให้ใช้ฉบับใหม่ และให้ดูว่าฉบับก่อนนี้ยกเลิกหรือไม่ หากไม่ยกเลิกให้ใช้ปรับปรุงทั้ง 2 ฉบับ หากยกเลิกให้ใช้ฉบับใหม่เท่านั้น» → the same STANDING RULE (26 Dec) for laws and DOL regulations too: read the newer one's repeal clause (usually ข้อ ๓) — repealed in full → the new one only; amended in part / not repealed → both, the new clauses over the old. Applied 2 Jan: DOL สอบเขต แบ่งแยก รวมโฉนด 2566 repeals 2527 + amendments → 2566 only; RTK GNSS Network 2562 repeals RTK Network 2558 → 2562 only; RTK (ฉบับที่ 2) 2566 amends 2562 → 2562 + its changes once its text is at hand (the DOL page's link serves the 2562 file; dol.go.th's bare host fails TLS); 2542 detail-survey regulation not repealed → in full.
- 2 Jan STANDING RULE «เมื่อผมส่งข้อมูลให้คุณ คุณสามารถค้นหาข้อมูลใหม่ๆ หรืออัปได้เลย จากเน็ต แล้วแจ้งผมมา เหมือนกรณีค้นหา rtk ฉบับที่ 2» — whenever the owner sends a document, link or data: search the web for the newer / official / complete version yourself (Royal Gazette ratchakitcha.soc.go.th, the agency's own site, the standard's publisher), check whether it repeals or amends the older one (rule above), put it into the program straight away (with its source cited, tests, docs), then tell the owner what was found, where from, and what changed. No need to ask first. Still: never bypass sites that refuse automated access or weaken TLS; no guessed values — if the official text cannot be found, say so and ask for the file; never repeat personal data from documents.
- 2 Jan STANDING RULE (owner chose «2»): do NOT start, cancel or restart an installer build after each fix. Keep fixing, testing and pushing ([skip ci]); build only when the owner says «สร้างได้» (one build for the whole batch). The build already running at that moment (2027.1.1.3, run 53290967873) is left to finish. Publishing still needs «อนุมัติเผยแพร่ …».
