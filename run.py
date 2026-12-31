#!/usr/bin/env python3
"""Reproduce the entire local OCR run on macOS. Non-zero means quality gate blocked."""
import argparse,platform,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",type=Path,default=ROOT/"runs/latest");a=p.parse_args()
    if platform.system()!="Darwin":raise SystemExit("Real OCR requires macOS and Swift Command Line Tools; evaluator unit tests are cross-platform.")
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
    subprocess.run([sys.executable,str(ROOT/"src/test_evaluate.py")],check=True)
    subprocess.run([sys.executable,str(ROOT/"src/generate.py"),"--output",str(out/"corpus.json")],check=True)
    subprocess.run(["swiftc","-O",str(ROOT/"src/vision.swift"),"-o",str(out/"vision-ocr")],check=True)
    with (out/"ocr.jsonl").open("wb") as log:
        subprocess.run([str(out/"vision-ocr"),str(out/"corpus.json"),str(out/"samples")],stdout=log,check=True)
    codes=[]
    for name,profile in [("baseline","strict"),("candidate","normalized-labels")]:
        proc=subprocess.run([sys.executable,str(ROOT/"src/evaluate.py"),"--profile",profile,"--corpus",str(out/"corpus.json"),"--ocr",str(out/"ocr.jsonl"),"--output",str(out/name)])
        if proc.returncode not in (0,1):raise SystemExit(proc.returncode)
        if not (out/name/"report.json").exists():raise RuntimeError("Evaluator did not create evidence")
        codes.append(proc.returncode)
    subprocess.run([sys.executable,str(ROOT/"src/render_report.py"),str(out/"baseline/report.json"),str(out/"candidate/report.json"),"--output",str(out/"index.html")],check=True)
    return int(any(codes))
if __name__=="__main__":raise SystemExit(main())
