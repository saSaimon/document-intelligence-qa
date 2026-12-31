"""Deterministic clean-room document source and risk manifest; no OCR results fabricated."""
import json
from pathlib import Path
from decimal import Decimal
import argparse
ROOT=Path(__file__).resolve().parents[1]
TEMPLATES=[
    ("retail_invoice","INVOICE","SYNTHETIC NORTHSTAR RETAIL","USD","Invoice ID","Invoice Date"),
    ("thermal_receipt","SALES RECEIPT","SYNTHETIC SILVER PINE MART","EUR","Receipt ID","Purchase Date"),
    ("service_invoice","SERVICE INVOICE","SYNTHETIC MAPLE LABS","GBP","Invoice ID","Invoice Date"),
    ("purchase_receipt","PURCHASE RECEIPT","SYNTHETIC BLUE HARBOR SHOP","CAD","Receipt ID","Purchase Date"),
]
MUTATIONS=[
 ("clean","Clean image reference",None),
 ("rotate","Moderate 3 degree scanner skew",None),
 ("downsample","Scaled to 45% then reconstructed",None),
 ("low_contrast","Reduced ink-to-paper contrast",None),
 ("blur","Mild camera focus blur",None),
 ("noise","Seeded speckle / scanning noise",None),
 ("jpeg","Low-quality JPEG recompression",None),
 ("occlude_total","Required total field physically obscured","total"),
 ("crop_total","Bottom of document lost during capture","total"),
]
def money(cents):return f"{Decimal(cents)/100:.2f}"
def build():
    docs=[];cases=[]
    for ti,(template,heading,seller,currency,doc_label,date_label) in enumerate(TEMPLATES):
        for n in range(1,7):
            oid=f"DI-{ti+1}{n:02}-A{(n+ti)%9}"
            date=f"2026-{ti+1:02}-{n*3:02}"
            qty=n; price=1399+ti*217+n*103
            sub=qty*price; tax=(sub*(5+ti*2)+50)//100
            # Explicit regression control: seller's declared total inconsistent with its printed subtotal and tax.
            invalid=n==6
            total=sub+tax+(175 if invalid else 0)
            fields={"document_id":oid,"date":date,"seller":seller,"currency":currency,"subtotal":money(sub),"tax":money(tax),"total":money(total)}
            lines=[
                heading, f"Seller: {seller}", f"{doc_label}: {oid}",f"{date_label}: {date}",
                f"Currency: {currency}", "ITEM QTY UNIT PRICE",
                f"Desk Kit {qty} x {money(price)}",
                "ITEMS AND CHARGES",
                f"Subtotal: {fields['subtotal']}",f"Tax: {fields['tax']}",f"Total: {fields['total']}",
            ]
            doc={"id":f"D{ti+1}{n:02}","template":template,"fields":fields,"source_consistent":not invalid,"lines":lines,"total_line":len(lines)-1}
            docs.append(doc)
            for mutation,title,occluded in MUTATIONS:
                cases.append({"id":f"DIQ-{len(cases)+1:03}","document_id":doc["id"],"template":template,"mutation":mutation,"description":title,
                              "expected_disposition":"ABSTAIN" if occluded else "REJECT" if invalid else "ACCEPT",
                              "hidden_field":occluded,
                              "source_consistent":not invalid})
    return {"version":1,"seed":20261231,"docs":docs,"cases":cases}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,default=ROOT/"fixtures/corpus.json");a=p.parse_args()
    x=build();a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(x,indent=2)+"\n")
    print(f"{len(x['docs'])} synthetic base documents × {len(MUTATIONS)} acquisition conditions = {len(x['cases'])} logical cases")
