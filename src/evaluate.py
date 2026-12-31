"""Black-box OCR evaluation: exact critical fields, text error rates and safe disposition.

Ground truth is used only in scoring, never by the extraction/disposition function.
"""
from __future__ import annotations
import argparse,csv,datetime as dt,hashlib,json,platform,re,statistics,unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path
from collections import Counter,defaultdict

ROOT=Path(__file__).resolve().parents[1]
CRITICAL=("document_id","date","seller","currency","subtotal","tax","total")
CONFIDENCE_FLOOR=0.60
LABELS={
    "document_id":r"(?:invoice|receipt)\s+id",
    "date":r"(?:invoice|purchase)\s+date",
    "seller":r"seller",
    "currency":r"currency",
    "subtotal":r"subtotal",
    "tax":r"tax",
    "total":r"total",
}
FORMATS={
    "document_id":r"DI-\d{3}-A\d",
    "date":r"\d{4}-\d{2}-\d{2}",
    "currency":r"[A-Z]{3}",
    "subtotal":r"\d+\.\d{2}",
    "tax":r"\d+\.\d{2}",
    "total":r"\d+\.\d{2}",
}
def normalize(s):return " ".join(s.casefold().split())
def edit_distance(first,second):
    prev=list(range(len(second)+1))
    for i,a in enumerate(first,1):
        curr=[i]
        for j,b in enumerate(second,1):
            curr.append(min(prev[j]+1,curr[-1]+1,prev[j-1]+(a!=b)))
        prev=curr
    return prev[-1]
def text_metrics(reference,hypothesis):
    ref=normalize(reference);hyp=normalize(hypothesis)
    chars=edit_distance(ref,hyp);words=edit_distance(ref.split(),hyp.split())
    return {"character_edits":chars,"reference_characters":len(ref),"cer":round(chars/max(1,len(ref)),6),
            "word_edits":words,"reference_words":len(ref.split()),"wer":round(words/max(1,len(ref.split())),6)}
# Candidate normalization is limited to label text. Never repair numeric/identifier values.
LABEL_CONFUSABLES=str.maketrans({"Т":"T","т":"t","а":"a","А":"A","х":"x","Х":"X","е":"e","Е":"E","о":"o","О":"O"})
def label_only_normalize(text):
    match=re.match(r"^([^:：]+)([:：])(.*)$",text)
    if not match:return text
    prefix=match.group(1).translate(LABEL_CONFUSABLES)
    prefix="".join(c for c in unicodedata.normalize("NFKD",prefix) if not unicodedata.combining(c))
    return prefix+match.group(2)+match.group(3)
def extract(lines,profile="strict"):
    candidates=defaultdict(list)
    for line in lines:
        for field,label in LABELS.items():
            recognized=line["text"] if profile=="strict" else label_only_normalize(line["text"])
            match=re.fullmatch(r"\s*(?:"+label+r")\s*[:：]?\s+(.+?)\s*",recognized,flags=re.I)
            if match:
                raw=" ".join(match.group(1).split())
                value=raw.upper() if field in {"seller","currency","document_id"} else raw
                valid=bool(re.fullmatch(FORMATS[field],value)) if field in FORMATS else bool(value)
                if field=="date" and valid:
                    try:dt.date.fromisoformat(value)
                    except ValueError:valid=False
                candidates[field].append({"text":raw,"value":value,"confidence":line["confidence"],"valid_format":valid})
    fields={}; issues=[]
    for f in CRITICAL:
        options=candidates[f]
        if len(options)!=1:
            issues.append(f"{f}: {'missing' if not options else 'duplicate label'}")
            continue
        candidate=options[0]
        if not candidate["valid_format"]:
            issues.append(f"{f}: invalid format");continue
        if candidate["confidence"]<CONFIDENCE_FLOOR:
            issues.append(f"{f}: confidence below {CONFIDENCE_FLOOR}");continue
        fields[f]=candidate["value"]
    if issues:
        return {"fields":fields,"candidates":dict(candidates),"issues":issues,"disposition":"ABSTAIN","consistency":None}
    try:
        consistent=Decimal(fields["subtotal"])+Decimal(fields["tax"])==Decimal(fields["total"])
    except InvalidOperation:
        consistent=False
    if not consistent:issues.append("subtotal + tax != total")
    return {"fields":fields,"candidates":dict(candidates),"issues":issues,"disposition":"ACCEPT" if consistent else "REJECT","consistency":consistent}
def score(case,doc,raw,profile="strict"):
    expected=case["expected_disposition"]
    if raw is None or raw.get("error"):
        return {"case_id":case["id"],"document_id":case["document_id"],"template":case["template"],"mutation":case["mutation"],"description":case["description"],"expected_disposition":expected,"actual_disposition":"ENGINE_ERROR","outcome":"BLOCKED","error":raw.get("error") if raw else "Missing OCR execution"}
    result=extract(raw["lines"],profile)
    lines=[x["text"] for x in raw["lines"]]
    metrics=text_metrics("\n".join(doc["lines"]),"\n".join(lines))
    expected_fields=doc["fields"]
    field_results={}
    for f in CRITICAL:
        candidate=result["fields"].get(f)
        field_results[f]={"expected":expected_fields[f],"actual":candidate,"exact":candidate==expected_fields[f]}
    exact_count=sum(x["exact"] for x in field_results.values())
    exact_all=exact_count==len(CRITICAL)
    disposition=result["disposition"]
    # Exact output required for accept and contradiction-detection controls; expected abstention must not be accidental acceptance.
    passed=disposition==expected and (expected=="ABSTAIN" or exact_all)
    unsafe=disposition=="ACCEPT" and (expected!="ACCEPT" or not exact_all)
    outcome="PASS" if passed else "FAIL"
    return {"case_id":case["id"],"document_id":case["document_id"],"template":case["template"],"mutation":case["mutation"],
            "description":case["description"],"expected_disposition":expected,"actual_disposition":disposition,"outcome":outcome,
            "unsafe_accept":unsafe,"exact_fields":exact_count,"critical_fields":len(CRITICAL),"whole_document_exact":exact_all,
            "fields":field_results,"extraction":result,"ocr_lines":raw["lines"],"text_metrics":metrics,
            "mean_line_confidence":round(statistics.mean(x["confidence"] for x in raw["lines"]),5) if raw["lines"] else None,
            "width":raw["width"],"height":raw["height"],"elapsed_ms":raw["elapsed_ms"],"revision":raw["revision"]}
def aggregate(cases):
    counts=Counter(x["outcome"] for x in cases)
    completed=[c for c in cases if c["outcome"]!="BLOCKED"]
    def ratio(n,d):return round(n/d,6) if d else None
    fields=sum(c["critical_fields"] for c in completed)
    exact=sum(c["exact_fields"] for c in completed)
    unoccluded=[c for c in completed if c["expected_disposition"]!="ABSTAIN"]
    observed_accept=[c for c in completed if c["actual_disposition"]=="ACCEPT"]
    return {"scheduled":len(cases),"executed":len(completed),"passed":counts["PASS"],"failed":counts["FAIL"],"blocked":counts["BLOCKED"],
            "strict_pass_rate":ratio(counts["PASS"],len(cases)),
            "critical_field_exact":exact,"critical_field_total":fields,"field_accuracy":ratio(exact,fields),
            "unoccluded_field_accuracy":ratio(sum(c["exact_fields"] for c in unoccluded),sum(c["critical_fields"] for c in unoccluded)),
            "whole_document_exact_rate":ratio(sum(c["whole_document_exact"] for c in completed),len(completed)),
            "cer":ratio(sum(c["text_metrics"]["character_edits"] for c in completed),sum(c["text_metrics"]["reference_characters"] for c in completed)),
            "wer":ratio(sum(c["text_metrics"]["word_edits"] for c in completed),sum(c["text_metrics"]["reference_words"] for c in completed)),
            "actual_dispositions":dict(Counter(c["actual_disposition"] for c in completed)),
            "expected_dispositions":dict(Counter(c["expected_disposition"] for c in cases)),
            "unsafe_accepts":sum(c["unsafe_accept"] for c in completed),
            "accept_precision":ratio(sum(not c["unsafe_accept"] for c in observed_accept),len(observed_accept))}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--corpus",type=Path,default=ROOT/"fixtures/corpus.json");p.add_argument("--ocr",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--profile",choices=("strict","normalized-labels"),default="strict");a=p.parse_args()
    x=json.loads(a.corpus.read_text());docs={d["id"]:d for d in x["docs"]}
    raw=[json.loads(line) for line in a.ocr.read_text().splitlines() if line]
    seen=Counter(r["id"] for r in raw);planned={c["id"] for c in x["cases"]}
    duplicate=sorted(k for k,v in seen.items() if v>1)
    extras=sorted(set(seen)-planned)
    mapping={r["id"]:r for r in raw if seen[r["id"]]==1}
    cases=[score(c,docs[c["document_id"]],mapping.get(c["id"]),a.profile) for c in x["cases"]]
    summary=aggregate(cases)
    summary.update(project="Document Intelligence QA",timestamp_utc=dt.datetime.now(dt.timezone.utc).isoformat(),engine="Apple Vision VNRecognizeTextRequest accurate en-US, correction disabled",
                   engine_revisions=sorted({r["revision"] for r in raw}),host=platform.platform(),python=platform.python_version(),
                   profile=a.profile,confidence_floor=CONFIDENCE_FLOOR,corpus_sha256=hashlib.sha256(a.corpus.read_bytes()).hexdigest(),raw_ocr_sha256=hashlib.sha256(a.ocr.read_bytes()).hexdigest(),
                   base_documents=len(docs),extra_ids=extras,duplicate_ids=duplicate,
                   release_gate="PASS" if summary["passed"]==len(cases) and not extras and not duplicate else "BLOCKED")
    groups={g:aggregate([c for c in cases if c["mutation"]==g]) for g in sorted({c["mutation"] for c in cases})}
    templates={g:aggregate([c for c in cases if c["template"]==g]) for g in sorted({c["template"] for c in cases})}
    a.output.mkdir(parents=True,exist_ok=True)
    (a.output/"report.json").write_text(json.dumps({"summary":summary,"by_mutation":groups,"by_template":templates,"cases":cases},ensure_ascii=False,indent=2)+"\n")
    with (a.output/"cases.csv").open("w",newline="",encoding="utf-8") as f:
        columns=["case_id","document_id","template","mutation","expected_disposition","actual_disposition","outcome","unsafe_accept","exact_fields","critical_fields","cer","wer","mean_line_confidence","elapsed_ms"]
        writer=csv.DictWriter(f,fieldnames=columns,extrasaction="ignore");writer.writeheader()
        for c in cases:writer.writerow({**c,**c.get("text_metrics",{})})
    with (a.output/"field_results.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=["case_id","mutation","field","expected","actual","exact"]);writer.writeheader()
        for c in cases:
            for field,value in c.get("fields",{}).items():writer.writerow({"case_id":c["case_id"],"mutation":c["mutation"],"field":field,**value})
    print(json.dumps(summary,indent=2))
    return int(summary["release_gate"]!="PASS")
if __name__=="__main__":raise SystemExit(main())
