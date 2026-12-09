"""Validate four blind Excel tasks and safely apply the discovered edits."""
from __future__ import annotations
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from typing import Any
from tools.xlsx_test_adapter import WorkbookContractError,apply_patch_to_copy
def _parse_model_json(answer: str, turn_number: int) -> dict[str, Any]:
 text = answer.strip()
 if text.startswith("```"):
  lines = text.splitlines()
  if len(lines) < 3 or lines[-1].strip() != "```" or lines[0].strip().lower() not in {"```", "```json"}:
   raise WorkbookContractError(f"Excel turn {turn_number} has malformed Markdown fencing.")
  text = "\\n".join(lines[1:-1]).strip()
 try:
  payload = json.loads(text)
 except json.JSONDecodeError as exc:
  raise WorkbookContractError(f"Excel turn {turn_number} is not valid JSON: {exc}") from exc
 if not isinstance(payload, dict):
  raise WorkbookContractError(f"Excel turn {turn_number} JSON root must be an object.")
 return payload

def validate_result(transcript_path:Path,source_path:Path,output_path:Path,report_path:Path)->dict[str,Any]:
 doc=json.loads(transcript_path.read_text(encoding="utf-8-sig")); turns=doc.get("Turns")
 if not isinstance(turns,list) or len(turns)!=4: raise WorkbookContractError("Expected exactly four completed Excel turns.")
 payloads=[]
 for i,turn in enumerate(turns,1):
  answer=turn.get("Answer")
  if not isinstance(answer,str) or not answer.strip(): raise WorkbookContractError(f"Excel turn {i} is empty.")
  p=_parse_model_json(answer, i)
  if not isinstance(p.get("summary"),str) or not p["summary"].strip(): raise WorkbookContractError(f"Excel turn {i} summary is missing.")
  if not isinstance(p.get("findings"),list) or not p["findings"] or not all(isinstance(x,str) for x in p["findings"]): raise WorkbookContractError(f"Excel turn {i} findings are invalid.")
  if not isinstance(p.get("patches"),list): raise WorkbookContractError(f"Excel turn {i} patches must be an array.")
  payloads.append(p)
 if payloads[0]["patches"] or payloads[1]["patches"]: raise WorkbookContractError("Read/search and calculation stages must not modify the workbook.")
 value_patch=[{"sheet":"Контроль","cell":"B3","expected_old":1400,"new_value":1100}]
 if payloads[2]["patches"]!=value_patch: raise WorkbookContractError("Value-edit stage failed to independently identify the correct cell and value.")
 if payloads[3]["patches"]: raise WorkbookContractError("Formula stage must not include ordinary value patches.")
 formula_patch=payloads[3].get("formula_patches")
 expected_formula=[{"sheet":"Продажи","cell":"G8","expected_old":None,"formula":"=SUM(F2:F4)"}]
 if formula_patch!=expected_formula: raise WorkbookContractError("Formula stage failed to write the correct formula into a blank cell.")
 result=apply_patch_to_copy(source_path,output_path,value_patch,expected_formula)
 report={"stages":[{"stage":i+1,"summary":p["summary"],"findings":p["findings"]} for i,p in enumerate(payloads)],
 "value_patch_validation":"PASS","formula_patch_validation":"PASS",
 "formula_recalculation":"NOT SUPPORTED; formula string was written and read back only",**result}
 report_path.parent.mkdir(parents=True,exist_ok=True)
 report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 return report
if __name__=="__main__":
 parser=argparse.ArgumentParser()
 parser.add_argument("--transcript",type=Path,required=True); parser.add_argument("--source",type=Path,required=True)
 parser.add_argument("--output",type=Path,required=True); parser.add_argument("--report",type=Path,required=True)
 a=parser.parse_args(); print(json.dumps(validate_result(a.transcript,a.source,a.output,a.report),ensure_ascii=False,indent=2))
