"""Generate responsive HTML and JUnit from the actual recorded report files."""
import argparse,html,json
from pathlib import Path
from collections import Counter
import xml.etree.ElementTree as ET
p=argparse.ArgumentParser(description=__doc__);p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
b=json.loads(a.baseline.read_text());v=json.loads(a.candidate.read_text());s=b["summary"];t=v["summary"]
assert s["raw_ocr_sha256"]==t["raw_ocr_sha256"],"Comparison must use identical recorded OCR observations"
def e(x):return html.escape(str(x),quote=True)
def pct(x):return f"{x*100:.2f}%" if x is not None else "N/A"
lookup={c["case_id"]:c for c in v["cases"]}
for path,report in [(a.baseline,b),(a.candidate,v)]:
    counts=Counter(c["outcome"] for c in report["cases"])
    suite=ET.Element("testsuite",name="Document Intelligence "+report["summary"]["profile"],tests=str(len(report["cases"])),failures=str(counts["FAIL"]),errors=str(counts["BLOCKED"]),skipped="0")
    for c in report["cases"]:
        node=ET.SubElement(suite,"testcase",classname=c["template"]+"."+c["mutation"],name=c["case_id"],time=str(round(c.get("elapsed_ms",0)/1000,4)))
        if c["outcome"]!="PASS":ET.SubElement(node,"failure" if c["outcome"]=="FAIL" else "error",message=f"Expected {c['expected_disposition']}; actual {c['actual_disposition']}",type=c["outcome"]).text=str(c.get("extraction",{}).get("issues",c.get("error")))
    ET.indent(suite);ET.ElementTree(suite).write(path.parent/"junit.xml",encoding="utf-8",xml_declaration=True)
metrics=[("Executed OCR cases",s["executed"]),("Baseline pass",f"{s['passed']}/{s['scheduled']}"),("Candidate pass",f"{t['passed']}/{t['scheduled']}"),("Unsafe accept",t["unsafe_accepts"]),("CER",pct(s["cer"])),("WER",pct(s["wer"]))]
cards="".join(f"<article><span>{e(k)}</span><strong>{e(val)}</strong></article>" for k,val in metrics)
rows=""
for k,g in b["by_mutation"].items():
    h=v["by_mutation"][k]
    rows+=f"<tr><td>{e(k.replace('_',' '))}</td><td>{g['scheduled']}</td><td>{g['passed']}</td><td>{h['passed']}</td><td>{h['failed']}</td><td>{pct(g['cer'])}</td><td>{pct(g['wer'])}</td></tr>"
detail=""
for c in b["cases"]:
    d=lookup[c["case_id"]]
    fields=""
    for f,x in d.get("fields",{}).items():
        fields+=f"<li>{e(f)}: expected <b>{e(x['expected'])}</b>, extracted <b>{e(x['actual'])}</b> {'✓' if x['exact'] else '✕'}</li>"
    issues="; ".join(d.get("extraction",{}).get("issues",[])) or "No extraction issues"
    detail+=f'''<tr><td>{e(c["case_id"])}</td><td>{e(c["template"].replace("_"," "))}<br><small>{e(c["mutation"])}</small></td><td>{e(c["expected_disposition"])}</td><td class="{c["outcome"].lower()}">{e(c["outcome"])} / {e(c["actual_disposition"])}</td><td class="{d["outcome"].lower()}">{e(d["outcome"])} / {e(d["actual_disposition"])}</td><td><details><summary>{e(d.get("exact_fields","N/A"))}/7 exact</summary><p>{e(issues)}</p><ul>{fields}</ul><pre>{e(chr(10).join(x["text"] for x in d.get("ocr_lines",[])))}</pre></details></td></tr>'''
# Relative links are robust for both run path and checked-in evidence.
base_rel=a.baseline.parent.name;candidate_rel=a.candidate.parent.name
samples=sorted((a.output.parent/"samples").glob("*.png"))
sample_html="".join(f'<figure><a href="samples/{e(path.name)}"><img loading="lazy" src="samples/{e(path.name)}" alt="{e(path.stem)}"></a><figcaption>{e(path.stem)}</figcaption></figure>' for path in samples)
doc=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Document Intelligence QA · Execution evidence</title><style>body{{margin:0;background:#f4f5f2;color:#1c252b;font:15px/1.55 system-ui,sans-serif}}main{{max-width:1180px;margin:auto;padding:30px 20px}}h1{{font-size:38px;line-height:1.15;margin:10px 0}}h2{{font-size:24px;margin-top:32px}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px}}article{{background:white;padding:15px;border:1px solid #cfdad9;border-radius:8px}}article span{{display:block;color:#526166}}article strong{{display:block;font-size:27px}}.notice{{background:#fff4e8;border-left:4px solid #a44d16;padding:14px;margin:24px 0}}.table{{overflow:auto;background:#fff;border:1px solid #d7dedb;border-radius:8px}}table{{border-collapse:collapse;width:100%}}td,th{{padding:9px;text-align:left;vertical-align:top;border-bottom:1px solid #e4e8e5}}th{{background:#dfe9e7}}.pass{{color:#18532c;font-weight:650}}.fail,.blocked{{color:#9c341d;font-weight:650}}small{{color:#526166}}pre{{white-space:pre-wrap;max-width:420px;background:#f1f4f3;padding:8px}}details summary{{cursor:pointer}}a{{color:#185b68}}figure{{margin:0;padding:10px;background:#fff;border:1px solid #d4deda;border-radius:6px}}figure img{{width:100%;max-height:220px;object-fit:contain}}figcaption{{font-size:11px;overflow-wrap:anywhere}}@media(max-width:600px){{h1{{font-size:29px}}td,th{{font-size:12px;padding:7px}}}}</style></head><body><main><p><small>Independent QA portfolio · synthetic data · real local OCR</small></p><h1>Document intelligence reliability</h1><p>24 fictional invoices and receipts across four layouts, nine acquisition conditions, seven critical fields. Real Apple Vision OCR followed by independently scored exact values and structured safety decisions.</p><div class="grid">{cards}</div>
<div class="notice"><b>Release gate blocked.</b> Baseline 33 failures; label normalization replays identical OCR evidence and reduces failures to 14. The candidate is a same-corpus regression improvement, not an independent holdout or new OCR run. Zero observed unsafe accepts is not proof of universal safety.</div>
<p>Critical-field exact accuracy: {pct(s['field_accuracy'])} → {pct(t['field_accuracy'])}. Unoccluded cases: {pct(s['unoccluded_field_accuracy'])} → {pct(t['unoccluded_field_accuracy'])}. CER/WER include deliberately hidden text and stay unchanged across parser profiles. The normalized-label candidate never modifies numeric or document ID values.</p><p><small>{e(s['engine'])} · revision {e(s['engine_revisions'])} · {e(s['host'])} · {e(s['timestamp_utc'])}</small></p>
<p><a href="{e(base_rel)}/report.json">Baseline JSON</a> · <a href="{e(candidate_rel)}/report.json">Candidate JSON</a> · <a href="{e(base_rel)}/cases.csv">Baseline cases CSV</a> · <a href="{e(candidate_rel)}/cases.csv">Candidate cases CSV</a> · <a href="{e(candidate_rel)}/field_results.csv">Field-level CSV</a> · <a href="ocr.jsonl">Raw OCR JSONL</a></p>
<h2>Risk breakdown</h2><div class="table"><table><thead><tr><th>Acquisition risk</th><th>Cases</th><th>Strict pass</th><th>Candidate pass</th><th>Candidate fail</th><th>CER</th><th>WER</th></tr></thead><tbody>{rows}</tbody></table></div>
<h2>Synthetic document samples</h2><div class="grid">{sample_html}</div><h2>Case-level evidence</h2><div class="table"><table><thead><tr><th>ID</th><th>Template / risk</th><th>Expected</th><th>Baseline</th><th>Candidate</th><th>Expected and observed fields</th></tr></thead><tbody>{detail}</tbody></table></div>
<p><small>Actual OCR evidence from fictional inputs. Not testing any employer's system; no production SLA or VLM-model claim.</small></p></main></body></html>'''
a.output.write_text(doc)
