"""Typed round-trip for AutoTest case exports and compatible legacy spreadsheet import."""
from __future__ import annotations
import json
CASE_COLUMNS=("name","module","priority","preconditions","steps","expected","script_ref","description")
TYPED_COLUMNS=CASE_COLUMNS+("autotest_encoding",)
FORMAT="json-v2"
UNSAFE_PREFIXES=("=","+","-","@","\t","\r","\n","'")

def protect_text(value):
    return "'"+value if isinstance(value,str) and value.startswith(UNSAFE_PREFIXES) else value

def unprotect_text(value):
    return value[1:] if isinstance(value,str) and value.startswith("'") and value[1:].startswith(UNSAFE_PREFIXES) else value

def encode_case(row):
    output={column:row.get(column,"") for column in CASE_COLUMNS}
    for key in ("expected","steps"):
        output[key]=json.dumps(output[key],ensure_ascii=False,allow_nan=False)
    output["autotest_encoding"]=FORMAT
    return output

def decode_case(row):
    clean={k:row[k] for k in CASE_COLUMNS if k in row and row[k] is not None}
    mode=row.get("autotest_encoding")
    if mode==FORMAT:
        clean={k:unprotect_text(v) for k,v in clean.items()}
        for key in ("expected","steps"):
            if key not in clean or not isinstance(clean[key],str): raise ValueError("Typed interchange requires JSON cells")
            clean[key]=json.loads(clean[key])
    elif mode not in (None,""): raise ValueError("Unsupported AutoTest encoding")
    else:
        steps=clean.get("steps",[])
        if isinstance(steps,str):
            try: steps=json.loads(steps)
            except ValueError: steps=steps.splitlines()
            if not isinstance(steps,list): steps=[str(steps)]
        clean["steps"]=steps
    return clean
