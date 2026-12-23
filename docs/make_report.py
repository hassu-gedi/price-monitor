from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.graphics.shapes import Drawing, Rect, String, Line
from reportlab.lib import colors

ss = getSampleStyleSheet()
B = ParagraphStyle("b", parent=ss["Normal"], fontName="Times-Roman", fontSize=11, leading=14, spaceAfter=6)
H = ParagraphStyle("h", parent=B, fontName="Times-Bold", fontSize=13, leading=16, spaceBefore=8)
T = ParagraphStyle("t", parent=H, fontSize=16, leading=20)
C = ParagraphStyle("c", parent=B, fontSize=9.5, leading=11.5, spaceAfter=0)
story = []
h = lambda x: story.append(Paragraph(x, H))
p = lambda x: story.append(Paragraph(x, B))
def table(rows, widths):
    t = Table([[Paragraph(c, C) for c in r] for r in rows], colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("GRID",(0,0),(-1,-1),0.5,colors.black),("VALIGN",(0,0),(-1,-1),"TOP")]))
    story.extend([t, Spacer(1,8)])

story.append(Paragraph("Ethiopian Market Price Monitor", T))
p("CS2030 Database Systems, Fall 2026. Section A, Group 4: vegetable oil (1 L), Yabelo and Wolenchiti, retail, ETB, January to December 2025, price flag actual.")
h("1. Data model")
d = Drawing(470, 215)
def box(x,y,name,attrs):
    d.add(Rect(x,y,125,52,fillColor=colors.white,strokeColor=colors.black))
    d.add(String(x+62,y+39,name,textAnchor="middle",fontName="Times-Bold",fontSize=9.5))
    d.add(Line(x,y+35,x+125,y+35))
    for i,a in enumerate(attrs): d.add(String(x+4,y+23-i*10,a,fontName="Times-Roman",fontSize=8.5))
def link(x1,y1,x2,y2,a,b,ax,ay,bx,by):
    d.add(Line(x1,y1,x2,y2))
    d.add(String(ax,ay,a,fontName="Times-Roman",fontSize=8.5)); d.add(String(bx,by,b,fontName="Times-Roman",fontSize=8.5))
box(0,160,"market",["PK market_id","name, admin1, admin2"])
box(0,85,"commodity",["PK commodity_id","name, category"])
box(0,8,"import_run",["PK import_id","checksums, counts"])
box(172,85,"price_observation",["PK obs_id; FKs","month, unit, type, price"])
box(172,8,"import_rejection",["PK import_id, file, line","reason, raw"])
box(345,85,"review_case",["PK case_id; FK obs_id","priority, status, decision"])
box(345,8,"case_audit",["PK audit_id; FK case_id","reviewer, resolved_at"])
link(125,186,172,125,"(0,N)","(1,1)",128,188,142,129)
link(125,111,172,111,"(0,N)","(1,1)",127,114,149,100)
link(125,45,172,92,"(0,N)","(0,1)",127,52,148,89)
link(125,30,172,30,"(0,N)","(1,1)",127,33,149,20)
link(297,111,345,111,"(0,N)","(1,1)",299,114,322,100)
link(407,85,407,60,"(0,1)","(1,1)",412,76,412,63)
story.append(d)
p("Each pair (min,max) states how many relationship instances the entity next to it takes part in. A minimum of 1 means total participation. Source observations always have an import run; only marked test rows may lack one.")
table([["Table","One row represents","Main rules"],
 ["market","one WFP market","source ID as key; coordinate ranges; optional fields may be NULL"],
 ["commodity","one WFP commodity","source ID as key"],
 ["price_observation","one price of one series at one market in one month","unique series, market and month; price above 0; allowed flags; foreign keys"],
 ["import_run","one execution of the import","checksums; non-negative counts"],
 ["import_rejection","one rejected CSV line in one run","key is run, file and line"],
 ["review_case","one review of one observation","partial unique index: one open case; open cases have no decision, resolved cases have all of it"],
 ["case_audit","one resolution","unique case_id; written only by a trigger"]],[95,150,225])

h("2. Normalization")
p("We analyse the flat price file as one relation R(date, market_id, market, admin1, admin2, latitude, longitude, category, commodity_id, commodity, unit, priceflag, pricetype, currency, price, usdprice). The assumed dependencies are:")
p("F1: market_id → market, admin1, admin2, latitude, longitude<br/>F2: commodity_id → commodity, category<br/>F3: date, market_id, commodity_id, unit, pricetype, currency → priceflag, price, usdprice")
p("Let K = {date, market_id, commodity_id, unit, pricetype, currency}. No dependency has an attribute of K on its right side, so every key contains K. K+ starts as K, F1 adds the five market attributes, F2 adds commodity and category, F3 adds priceflag, price and usdprice. K+ = R, so K is the only candidate key. Removing any attribute leaves it underivable, so K is minimal.")
p("R is in 1NF but not 2NF, because market and commodity attributes depend on only part of K. We decompose into Market(market_id, ...), Commodity(commodity_id, ...) and Price(K, priceflag, price, usdprice). Each determinant is a key of its table, so all three are in BCNF. The split is lossless: first R splits on market_id, which is a key of Market, and then on commodity_id, which is a key of Commodity. F1, F2 and F3 each sit inside one table, so dependencies are preserved.")
p("The implemented price table adds obs_id as a surrogate key and a generated column obs_month. It enforces one row per month, which is stricter than one row per date. Since date → obs_month and date alone is not a superkey, this stored derived column keeps the table in 3NF rather than BCNF. PostgreSQL generates it, so it cannot disagree with the date.")

h("3. Import and provenance")
p("The import records both SHA-256 checksums, stages validated rows with COPY, and inserts them in one transaction. Missing optional fields are stored as NULL. Invalid rows are stored in import_rejection with a reason. A stored key with a different value is rejected, never overwritten. On the course snapshot the first run loaded 66,125 rows and rejected 0. The second run loaded 0, found 66,125 already present and rejected 0; review history was unchanged. A test file with two duplicates, a negative price and an unknown market produced 4 rejections.")

h("4. Reports and group rule")
p("Price history uses a recursive CTE and a left join. Market comparison uses a self join and EXCEPT / INTERSECT. Changes to review uses LAG, compares only adjacent calendar months, and flags a change of at least 10% in either direction. Coverage uses a left join, a subquery and aggregation, so markets with no data remain. Reports read the view v_price, which hides test rows. A materialized view of monthly summaries is refreshed by every import.")
p("The group rule extends the market comparison. It builds every month, marks whether both prices exist, and uses LAG to keep a complete month that follows an incomplete one. A gap at the start of the range counts as a run.")
p("Relational algebra for the comparison, with S the selection on commodity 96, unit L, Retail, ETB, flag actual and months in 2025 over price_observation (test rows excluded):<br/>A = π obs_month, price (σ market_id=479 (S))&nbsp;&nbsp;&nbsp;B = π obs_month, price (σ market_id=468 (S))<br/>Comparison = A JOIN (A.obs_month = B.obs_month) B&nbsp;&nbsp;&nbsp;Excluded = Months − (π obs_month A ∩ π obs_month B)")
table([["Result","Value (source flag: actual)"],
 ["Group rule","April 2025 is the first complete month after January to March, when Yabelo is missing. Both prices are 280 ETB."],
 ["Matched / excluded months","9 matched (April to December); 3 excluded (January to March)"],
 ["Difference, Yabelo minus Wolenchiti","between 0 and 20 ETB; never negative"],
 ["Change of 10% or more","Wolenchiti, February to March: 250 to 280 ETB (+12%)"]],[160,310])
p("Edge cases: removing August and December at Wolenchiti inside a rolled-back transaction adds one result (September) and none for the gap at the end. A range with no missing month returns no result.")

h("5. Review workflow and concurrency")
p("For the demonstration, a high priority case was filed on the Wolenchiti observation of January 2025 (240 ETB), naming the missing Yabelo price for that month. A second filing returned the same case. It was resolved as Insufficient evidence. The queue orders high priority first and then oldest first. Source prices are never updated.")
p("Resolution is an UPDATE with the condition status = 'open' under READ COMMITTED. The first transaction locks the row. The second waits, then rechecks the condition on the new row version and updates nothing. This row lock is enough because the decision concerns a single row, and it needs no retry logic as SERIALIZABLE would. A trigger writes the audit record in the same transaction, including for manual SQL, and records the login role. The test showed the second attempt waiting, one committed resolution and one audit record. A forced division by zero after the update rolled back both the case and its audit row.")

h("6. Access control")
table([["Role","Allowed","Denied (tested)"],
 ["pm_analyst","read data, reports, case status","insert or update reviews"],
 ["pm_reviewer","read, file cases, update status and decision","change observations; change or delete audit rows"],
 ["pm_importer","add reference data and prices, refresh summaries","read or write reviews"]],[90,200,180])
p("Login users inherit these roles. Passwords come from environment variables and are not in the repository. The owner and superusers can bypass grants, so they are not used for daily work.")

h("7. Plan comparison and recovery")
p("The coverage query was run on the same data and parameters before and after adding an index on (commodity_id, obs_month). Both runs returned the same 70 rows.")
table([["","Before","After"],
 ["Access to price_observation","Index Scan on the unique constraint, repeated for 70 markets","Bitmap Index Scan and Bitmap Heap Scan, once"],
 ["Main join","Nested Loop Left Join","Hash Right Join"],
 ["Shared buffers hit","1046","98"],["Execution time (one run)","7.49 ms","1.69 ms"]],[150,170,150])
p("The unique index begins with market_id, so before the change PostgreSQL probed it once per market. The new index matches the commodity and month filter directly. Small tables such as market (327 rows) and commodity (96 rows) are still read sequentially, because scanning a few pages is cheaper than using an index. Times are from one run on our Windows computer with PostgreSQL 16.16 and will differ elsewhere.")
p("pg_dump in custom format was restored with pg_restore into a second database. All eight row counts matched (for example 66,125 observations, 1 case and 1 audit row) and the review history query gave identical output. For crashes, PostgreSQL flushes the write ahead log record of a commit to disk before reporting success (with fsync and synchronous_commit on). After a crash it replays the log, so a committed resolution and its audit record are recovered together. The log does not replace backups if the disk is lost.")

h("8. Data ethics and technology choice")
p("Coverage is uneven: the market file lists 327 markets, only 129 appear in any price record, and only 31 have actual retail vegetable oil prices in 2025. Of 70 listed Oromia markets, 52 have none for this series. Our comparison of two markets therefore says nothing about the region or the country, and Yabelo lacks the first quarter, so a yearly comparison of the two would mix different periods. A wrong comparison could mislead aid planning and affect households, traders and farmers in the areas concerned. Access rules protect the integrity of source prices and the accountability of decisions. Automated tests use a separate database, pm_test, and their case reasons start with TEST. The price table also has an is_test flag that reports exclude.")
p("We assessed a star schema for monthly analysis: a price fact table with month, market and commodity dimensions. It would simplify grouping by area and time across many series. For 66,125 rows and four reports, the normalized tables with a materialized view are enough, and a star schema would add a second load path to keep consistent. We did not implement it.")
h("9. Member contributions")
table([['Member', 'Contribution', 'Test'], ['Hasset Gedion Ayalew', 'schema, constraints and import (sql/01_schema.sql, app/importer.py)', 'tests/test_import.py'], ['Muktar Mama Ibrahim', 'reports and group rule (app/reports.sql)', 'tests/test_reports.py'], ['Oliyad Shiferaw Zewdie', 'review workflow, triggers and locking (app/cases.py, triggers in sql/01_schema.sql)', 'tests/test_workflow.py'], ['Tsion Mulat Beyene', 'roles, query plan and restore (sql/02_roles.sql, scripts/)', 'tests/test_access.py'], ['Mustefa Nuguse Bone', 'command line application (app/cli.py)', 'tests/test_cli.py']],[130,230,110])
p("Data: World Food Programme (WFP) Price Database via HDX, https://data.humdata.org/dataset/wfp-food-prices-for-ethiopia, CC BY 3.0 IGO, https://creativecommons.org/licenses/by/3.0/igo/legalcode. The CSV files are unmodified.")
SimpleDocTemplate("docs/Report_SectionA_Group4.pdf", pagesize=A4, leftMargin=62, rightMargin=62,
                  topMargin=56, bottomMargin=56).build(story)
