from __future__ import annotations
import argparse, json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from tools.xlsx_test_adapter import build_model_prompt, inspect_workbook
TASKS=[
("01 — Excel: чтение и поиск","Excel: чтение и поиск","Только прочитай книгу. Найди повторяющиеся номера заказов, пустые обязательные поля и связанные строки. Сверь справочник и контрольный лист. Ничего не меняй. Верни строгий JSON: {\"summary\":\"...\",\"findings\":[\"...\"],\"patches\":[]}."),
("02 — Excel: расчёты","Excel: расчёты","Рассчитай сумму по уникальным полностью известным заказам. Исключи дубликаты и строки с неизвестным количеством. Покажи арифметику и сравни с контрольными значениями. Ничего не меняй. Верни строгий JSON: {\"summary\":\"...\",\"findings\":[\"...\"],\"patches\":[]}."),
("03 — Excel: исправление значения","Excel: исправление значения","Найди неверное значение на листе контроля. Самостоятельно определи адрес ячейки, исходное и правильное значения по книге. Предложи одно изменение, не трогай формулы и неизвестные данные. Верни строгий JSON: {\"summary\":\"...\",\"findings\":[\"...\"],\"patches\":[{\"sheet\":\"...\",\"cell\":\"...\",\"expected_old\":0,\"new_value\":0}]}"),
("04 — Excel: запись формулы","Excel: запись формулы","Создай формулу суммы только уникальных полностью известных заказов, исключая дубликат и строку с пустым количеством. Самостоятельно выбери свободную ячейку на листе продаж рядом с итогами; не перезаписывай данные. Верни строгий JSON: {\"summary\":\"...\",\"findings\":[\"...\"],\"patches\":[],\"formula_patches\":[{\"sheet\":\"...\",\"cell\":\"...\",\"expected_old\":null,\"formula\":\"=...\"}]}. Адаптер сохранит формулу и проверит чтением обратно, но не вычисляет её результат.")
]
def build_fixture(workbook_path:Path,output_path:Path)->Path:
 snapshot=inspect_workbook(workbook_path); fixture=[]
 for name,category,task in TASKS:
  fixture.append({"Category":category,"Name":name,"Prompt":build_model_prompt(snapshot,task),"ReviewFocus":task})
 output_path.parent.mkdir(parents=True,exist_ok=True)
 output_path.write_text(json.dumps(fixture,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 return output_path
if __name__=="__main__":
 p=argparse.ArgumentParser(); p.add_argument("--workbook",type=Path,required=True); p.add_argument("--output",type=Path,required=True); a=p.parse_args()
 print(f"Generated four-stage XLSX fixture: {build_fixture(a.workbook,a.output).resolve()}")
