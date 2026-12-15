"""Compile verified results. Targeted reruns replace the same page/width/theme only."""
import csv
import json
import statistics
from collections import Counter
from html import escape
from pathlib import Path

root = Path(__file__).resolve().parent
evidence = root / "evidence"
rows = []
columns = ["Test case ID","Module","Feature","Scenario","Steps","Expected","Actual","Status",
           "Severity","Bug description","Root cause","Modified file","Applied solution","Retest"]


def add(prefix, module, feature, scenario, steps, expected, actual, status, *bug):
    rows.append([f"{prefix}-{len(rows)+1:04}", module, feature, scenario, steps, expected, actual,
                 status, *(bug or ["—"]*6)])


def load(path):
    return json.loads((evidence / path).read_text(encoding="utf8"))


backend = load("backend.json")
assert not backend["failures"] and not backend["errors"]
for case in backend["tests"]:
    key = case["test"]
    module, name = key.rsplit(".",1)
    add("DB",module,name,name.removeprefix("test_").replace("_"," "),
        "Run venv/Scripts/python.exe qa/regression.py " + key,
        "All assertions in the isolated Django case hold", "PostgreSQL test runner returned " + case["result"],case["result"])

timings = []
for engine in ["chrome","msedge","firefox"]:
    result = load(f"after/{engine}/results.json")
    rerun = load(f"retest/{engine}/results.json")
    assert not result["errors"] and not rerun["errors"]
    assert result["version"] == rerun["version"]
    checks = {(row["name"],row["theme"],row["width"]):row for row in result["checks"]+rerun["checks"]}
    assert len(checks)==86*9*2
    timings.append((engine,result["version"],statistics.median(result["timings"].values())))
    for (name, theme, width), check in checks.items():
        ok = check["overflow"] <= 1 and not check["missing"] and (name!="index" or check["charts"]==8)
        add("UI", name, engine, f"{theme} at {width}px", "Load isolated fixture route, set theme, resize, measure root and canvases",
            "No page overflow over 1px and all expected canvases initialized",
            f"Overflow {check['overflow']}px, charts {check['charts']}, missing {check['missing']}", "PASS" if ok else "FAIL")
    for action in rerun["actions"]:
        add("E2E",engine,action,"Playwright workflow","Run qa/browser.py retest " + engine + " index",
            "Browser action sequence reaches its next checkpoint","Checkpoint recorded without a browser error","PASS")
    if engine=="chrome":
        axe = {**result["axe"],**rerun["axe"]}
        assert len(axe)==344
        for key, violations in axe.items():
            name,theme,width=key.rsplit("-",2)
            add("AX",name,"Axe WCAG tags",f"{theme}, {width}px",
                "Load the route and run axe-core with WCAG A/AA tags through 2.2 AA",
                "No automatically detected violations",str(violations) if violations else "No violations returned",
                "FAIL" if violations else "PASS")

bugs = [
("P1","Design versions","Delete permission still inherited","Only add and change were denied","myapp/admin.py","Deny delete including Django bulk deletion","Direct POST rejected and row retained"),
("P1","Checkout","Incomplete order response could reach database creation","Order identifier indexed before validation","myapp/views.py","Validate type, presence and field length before opening the transaction","Four invalid payloads create no reservation or payment"),
("P1","Verification","Malformed provider data could crash verification","Assumed complete payment collection and item keys","myapp/views.py","Return a retryable 503 before any state change","Three malformed payloads leave payment pending"),
("P2","Catalog","Duplicate type and style names accepted","No case-insensitive admin check","myapp/admin.py","Reject duplicates excluding current record and safely attach field errors","Django and browser duplicate tests passed"),
("P2","Website accounts","Phone and password policy inconsistent","Unrestricted integer and minimum length alone","myapp/admin.py","Use ten digits and Django password validators","Invalid phone and common password rejected"),
("P2","Catalog uploads","No admin size ceiling","Image validation checked content only","myapp/admin.py, panel.js","Use 10 MB server limit and preview checks","Oversized and invalid images rejected, valid PNG persisted"),
("P2","AI generation","Missing configuration could trigger external request","No credential preflight","myapp/ai_service.py","Stop before provider call","Mock received no call"),
("P2","Package list","Nullable package type could cause per-row queries","Implicit joins skip nullable keys","myapp/admin.py, myproject/admin_site.py","Select related records explicitly","One versus 24 package rows stayed within one extra query"),
("P2","Dashboard","Low contrast for pending status","Amber text measured at 4.35 to 1","project-admin.css","Use theme-specific status tokens","Latest desktop and mobile Axe scans clean"),
("P2","List headings","Muted text contrast below AA","Gray on tinted headings measured at 4.36 to 1","project-admin.css","Darken secondary text on light surfaces","Latest list scans clean"),
("P2","Filters","Small targets and unnamed blank choice","20px links and blank field values","project-admin.css, panel.js","Increase height and label empty values","Filter list Axe checks clean"),
("P2","Permissions","Search label used unsupported ARIA attribute","Generated span had no compatible role","panel.js","Assign image semantics to generated search icons","Permission selector scans clean"),
("P2","Upload fields","Missing accessible names","File controls lacked associated labels","myapp/admin.py, panel.js","Name image widgets and attach form label where available","Reran add and edit forms with Axe"),
("P2","Navigation","Mobile drawer allowed focus behind menu","Only sidebar inert state changed","panel.js, sidebar.html","Inert background, focus close control, restore opener","Mobile toggle and Escape passed"),
("P2","Settings","Mobile actions too close together","Inline buttons wrapped without spacing","workspace.html","Wrap actions in flex tools group","390px light and dark Axe tests clean"),
("P2","Chat","Conversation link contrast measured at 2.26 to 1","Brown link on dark heading","project-admin.css","Set heading link to white","Both themes passed"),
("P2","Delete confirmation","Sidebar logout lost contrast on deletion page","Page selector also styled unrelated forms","project-admin.css","Scope confirmation styles to content","Confirmation Axe checks clean"),
("P2","Cart regression fixture","Authenticated homepage test failed","Fixture only populated the website session","myapp/tests.py","Include the Django identity used by the chat widget","Original three-link assertion passes"),
("P3","Chart access","Canvas offered no detailed text alternative","Only a chart title was exposed","charts.js","Expose expandable values using text nodes","All eight charts initialized, dashboard Axe scans clean"),
("P3","Navigation","Breadcrumb link depended on color","Home lost its non-color affordance","project-admin.css, base_site.html","Separate breadcrumb and restore link distinction","Both dashboard themes passed"),
("P3","Account form","Creation helper implied password optional","Change hint reused for creation","myapp/admin.py","Set required flag and creation-specific guidance","Account lifecycle and form checks passed"),
]
for level,module,issue,cause,files,fix,retest in bugs:
    add("FIX",module,"Regression",issue,"Repeat the corresponding Django or browser check",
        "Issue corrected",retest,"PASS",level,issue,cause,files,fix,retest)
for module,feature,status,reason in [
    ("Safari","Native Safari","BLOCKED","No Safari on this Windows host"),
    ("Accessibility","Physical screen reader walkthrough","NOT TESTED","Axe and automated keyboard checks only"),
    ("Infrastructure","Live database disconnect and server crash","NOT TESTED","No destructive failure injection"),
    ("Performance","Lighthouse and long-session heap profiling","NOT TESTED","Measured navigation timing and query counts only"),
    ("Network","Real slow or disconnected browser session","NOT TESTED","Provider timeouts and connection failures were mocked"),
    ("Providers","Live Razorpay, mail and AI delivery","NOT TESTED","External integrations intentionally mocked"),
    ("Deployment","Production HTTPS, proxies and secret configuration","NOT TESTED","Local test settings only"),
]:
    add("GAP",module,feature,feature,"Requires a separate controlled environment","Independent verification",reason,status)
with (root/"test-cases.csv").open("w",encoding="utf-8-sig",newline="") as stream:
    writer=csv.writer(stream)
    writer.writerow(columns)
    writer.writerows(rows)

gallery = ['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Admin QA screenshots</title>',
    '<style>body{font:16px system-ui;margin:4%;background:#f8f7f4;color:#181c24}section{display:flex;gap:16px;flex-wrap:wrap}figure{flex:1;min-width:260px;margin:0}img{width:100%;height:440px;object-fit:contain;object-position:left top;background:white}figcaption{padding:10px 0}</style>',
    '<h1>Admin screenshot comparison</h1><p>Local synthetic records. Select an image for its full resolution. Baseline captures cover the initial sample only.</p>']
for shot in sorted((evidence/'after/chrome').glob('*.png')):
    gallery.append('<h2>'+escape(shot.stem.replace('_',' '))+'</h2><section>')
    for phase in ['before','retest' if (evidence/'retest/chrome'/shot.name).exists() else 'after']:
        src=evidence/phase/'chrome'/shot.name
        if not src.exists(): continue
        path=src.relative_to(root).as_posix()
        label="Before" if phase=="before" else "After"
        gallery.append(f'<figure><figcaption>{label}</figcaption><a href="{path}"><img loading="lazy" src="{path}" alt="{label} {escape(shot.stem)}"></a></figure>')
    gallery.append('</section>')
(root/'screenshots.html').write_text('\n'.join(gallery)+'</html>',encoding='utf8')
print(len(rows),Counter(r[7] for r in rows),len(bugs),Counter(b[0] for b in bugs),timings)
