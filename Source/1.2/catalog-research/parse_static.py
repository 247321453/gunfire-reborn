"""Read constant class assignments only. Does not execute downloaded/game code."""
import json,sys,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from read_pyc36 import parse_pyc,walk_codes,Code
mapping=json.loads((HERE/'opmap.json').read_text(encoding='utf-8'))['mapping']
mapping.update({'239':'STORE_NAME','199':'LOAD_NAME','47':'LOAD_BUILD_CLASS'})
constants=json.loads((HERE/'live-capture/static-config.json').read_text(encoding='utf-8'))['constants']
UNKNOWN={'unknown':True}


def assignments(code):
    cut=code.code.index(106);ops=code.code[:cut];args=code.code[cut+1:];stack=[];pos=0;attrs={}
    wide={'JUMP_FORWARD','JUMP_ABSOLUTE','POP_JUMP_IF_FALSE','POP_JUMP_IF_TRUE','JUMP_IF_FALSE_OR_POP','JUMP_IF_TRUE_OR_POP','FOR_ITER','SETUP_LOOP','SETUP_EXCEPT','SETUP_FINALLY','SETUP_WITH','SETUP_ASYNC_WITH','EXTENDED_ARG'}
    def take(n):
        if n==0:return []
        if len(stack)<n:
            stack.clear();return [UNKNOWN]*n
        values=stack[-n:];del stack[-n:];return values
    def pop():return take(1)[0]
    for op in ops:
        name=mapping.get(str(op),'UNKNOWN_'+str(op));width=2 if name in wide else 1
        arg=int.from_bytes(args[pos:pos+width],'little');pos+=width
        if name=='LOAD_CONST':stack.append(code.consts[arg])
        elif name in ('LOAD_NAME','LOAD_GLOBAL'):
            key=code.names[arg];stack.append(attrs.get(key,constants.get(key,{'symbol':key})))
        elif name=='STORE_NAME':attrs[code.names[arg]]=pop()
        elif name in ('BUILD_LIST','BUILD_TUPLE','BUILD_SET'):stack.append(take(arg))
        elif name=='BUILD_MAP':
            values=take(2*arg)
            try:stack.append(dict(zip(values[::2],values[1::2])))
            except TypeError:stack.append(UNKNOWN)
        elif name=='BUILD_CONST_KEY_MAP':
            keys=pop();values=take(arg)
            try:stack.append(dict(zip(keys,values)))
            except TypeError:stack.append(UNKNOWN)
        elif name=='LOAD_ATTR':stack.append({'symbol':str(pop())+'.'+code.names[arg]})
        elif name=='UNARY_NEGATIVE':
            value=pop();stack.append(-value if isinstance(value,(int,float)) else UNKNOWN)
        elif name=='MAKE_FUNCTION':
            take(2+sum(bool(arg & bit) for bit in (1,2,4,8)));stack.append(UNKNOWN)
        elif name.startswith('CALL_FUNCTION'):
            take(arg+1);stack.append(UNKNOWN)
        elif name=='POP_TOP':pop()
        elif name=='RETURN_VALUE':break
        else:stack.clear()
    return {k:v for k,v in attrs.items() if k.startswith('m_')}


result=[];errors=[]
for entry in json.loads((HERE/'fls-modules/index.json').read_text()):
    try:
        top=parse_pyc((HERE/'fls-modules'/entry['file']).read_bytes())
        for code in walk_codes(top):
            if code.name in ('CItem','CPerform'):
                attrs=assignments(code)
                result.append({'module':entry['name'],'attrs':attrs})
    except Exception as error:errors.append({'file':entry['file'],'error':str(error)})
(HERE/'parse-errors.json').write_text(json.dumps(errors,indent=2),encoding='utf-8')
if errors or not result:
    raise SystemExit('Static extraction incomplete; existing parsed-static-config.json was not changed. See parse-errors.json.')
(HERE/'parsed-static-config.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print('parsed',len(result),'errors',errors)
for r in result:
    if r['attrs'].get('m_SID') in (1110,1421,1521,1711,4971,13150):print(r)
