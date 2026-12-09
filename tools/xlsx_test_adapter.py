"""Local-only XLSX inspection and safe copy-on-write patching."""
from __future__ import annotations
import hashlib,json,shutil
from pathlib import Path
from typing import Any
from openpyxl import load_workbook
class WorkbookContractError(ValueError): pass
def sha256_file(path:Path)->str:
 h=hashlib.sha256()
 with path.open("rb") as f:
  for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
 return h.hexdigest()
def inspect_workbook(path:str|Path)->dict[str,Any]:
 source=Path(path)
 if not source.is_file() or source.suffix.lower()!=".xlsx": raise WorkbookContractError("Input must be an existing .xlsx file.")
 wb=load_workbook(source,data_only=False,read_only=False)
 try:
  sheets=[]
  for ws in wb.worksheets:
   cells=[{"cell":c.coordinate,"value":c.value,"data_type":c.data_type,"number_format":c.number_format} for row in ws.iter_rows() for c in row if c.value is not None]
   sheets.append({"name":ws.title,"max_row":ws.max_row,"max_column":ws.max_column,"cells":cells})
  return {"file_name":source.name,"sha256":sha256_file(source),"sheet_names":wb.sheetnames,"sheets":sheets,"formula_policy":"Formula strings are reported as stored; this adapter does not calculate formulas."}
 finally: wb.close()
def build_model_prompt(snapshot:dict[str,Any],task:str)->str:
 if not isinstance(task,str) or not task.strip(): raise WorkbookContractError("A non-empty task description is required.")
 return "Проанализируй данные книги Excel ниже. Не выдумывай значения. Формулы показаны как сохранённые выражения и не пересчитаны этим адаптером. Если данных недостаточно, прямо укажи это.\nЗАДАЧА: "+task.strip()+"\nСНИМОК XLSX (JSON):\n"+json.dumps(snapshot,ensure_ascii=False,default=str,sort_keys=True)
def apply_patch_to_copy(source_path:str|Path,output_path:str|Path,patches:list[dict[str,Any]],formula_patches:list[dict[str,Any]]|None=None)->dict[str,Any]:
 source=Path(source_path).resolve(); output=Path(output_path).resolve(); formulas=formula_patches or []
 if source==output: raise WorkbookContractError("Output must be a separate copy; source overwrite is forbidden.")
 if source.suffix.lower()!=".xlsx" or output.suffix.lower()!=".xlsx": raise WorkbookContractError("Source and output must both use .xlsx.")
 if not source.is_file(): raise WorkbookContractError("Source workbook does not exist.")
 if not isinstance(patches,list) or not isinstance(formulas,list) or not (patches or formulas): raise WorkbookContractError("At least one value or formula patch is required.")
 original=sha256_file(source); output.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(source,output)
 wb=load_workbook(output,data_only=False,read_only=False); applied=[]; formula_applied=[]; seen=set()
 try:
  for patch in patches:
   if not isinstance(patch,dict): raise WorkbookContractError("Each value patch must be an object.")
   sheet=patch.get("sheet"); coord=patch.get("cell")
   if not isinstance(sheet,str) or sheet not in wb.sheetnames: raise WorkbookContractError(f"Unknown worksheet: {sheet!r}")
   if not isinstance(coord,str) or not coord: raise WorkbookContractError("Patch cell must be a non-empty A1 coordinate.")
   key=(sheet,coord.upper())
   if key in seen: raise WorkbookContractError(f"Duplicate patch target: {sheet}!{coord}")
   seen.add(key); cell=wb[sheet][coord]
   if cell.value!=patch.get("expected_old"): raise WorkbookContractError(f"Stale patch for {sheet}!{coord}.")
   if cell.data_type=="f": raise WorkbookContractError(f"Formula cell {sheet}!{coord} is protected.")
   cell.value=patch.get("new_value"); applied.append({"sheet":sheet,"cell":coord.upper(),"new_value":cell.value})
  for patch in formulas:
   if not isinstance(patch,dict): raise WorkbookContractError("Each formula patch must be an object.")
   sheet=patch.get("sheet"); coord=patch.get("cell"); formula=patch.get("formula")
   if not isinstance(sheet,str) or sheet not in wb.sheetnames: raise WorkbookContractError(f"Unknown worksheet: {sheet!r}")
   if not isinstance(coord,str) or not coord: raise WorkbookContractError("Formula target must be an A1 coordinate.")
   key=(sheet,coord.upper())
   if key in seen: raise WorkbookContractError(f"Duplicate patch target: {sheet}!{coord}")
   seen.add(key); cell=wb[sheet][coord]
   if cell.value is not None or patch.get("expected_old") is not None: raise WorkbookContractError(f"Formula target {sheet}!{coord} is not blank.")
   if not isinstance(formula,str) or not formula.startswith("="): raise WorkbookContractError("Formula must start with '='.")
   cell.value=formula; formula_applied.append({"sheet":sheet,"cell":coord.upper(),"formula":formula})
  wb.save(output)
 finally: wb.close()
 check=load_workbook(output,data_only=False,read_only=True)
 try:
  for x in applied:
   if check[x["sheet"]][x["cell"]].value!=x["new_value"]: raise WorkbookContractError(f"Read-back mismatch at {x['sheet']}!{x['cell']}.")
  for x in formula_applied:
   c=check[x["sheet"]][x["cell"]]
   if c.value!=x["formula"] or c.data_type!="f": raise WorkbookContractError(f"Formula read-back mismatch at {x['sheet']}!{x['cell']}.")
 finally: check.close()
 if sha256_file(source)!=original: raise WorkbookContractError("Source workbook changed during copy-on-write patch.")
 return {"source_sha256":original,"output_sha256":sha256_file(output),"output_path":str(output),"applied":applied,"formula_applied":formula_applied,"source_preserved":True,"read_back_verified":True}
