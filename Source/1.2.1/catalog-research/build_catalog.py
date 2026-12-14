"""Build a normalized, offline catalogue from previously captured public data."""
import json,re,hashlib,html
from pathlib import Path

HERE=Path(__file__).resolve().parent
required_inputs = (
    'site-globaldata.json', 'parsed-static-config.json', 'live-capture/static-config.json',
    'current-inscription-text.json', 'current-weapon-text.json', 'current-prefix-text.json',
)
missing_inputs = [name for name in required_inputs if not (HERE/name).is_file()]
if missing_inputs:
    raise SystemExit('Catalogue inputs are incomplete; existing catalog.json was not changed: ' + ', '.join(missing_inputs))
source=HERE/'site-globaldata.json'
raw=json.loads(source.read_text(encoding='utf-8'))
QUALITY={1:'绿色',2:'蓝色',3:'双子',4:'橙色'}
CATEGORIES={15:'冲锋枪',16:'步枪',17:'手枪',18:'狙击枪',19:'霰弹枪',20:'近战武器'}
PREFIX={13801:(100,None,0,'%'),13802:(100,'MaxBullet',0,'%'),
        13803:(100,None,0,'%'),13804:(100,'AttSpeed',0,'%'),
        13805:(10000,'CrazyEff',1,'倍'),13806:(100,None,0,'%'),
        13807:(1,'LuckyHit',1,'%'),13808:(100,'DebuffProb',0,'%')}


def clean_text(value):
    text=html.unescape(str(value or ''))
    text=re.sub(r'</?(?:color|size|b|i|u|link|sprite|font|material)\b[^>]*>', '', text, flags=re.I)
    text=re.sub(r'#[A-Z_]+#','',text)
    return text.strip()


def suitable(sid,inscription,weapon):
    # Mirrors the game's CheckValidItemByWeapon conditions. Drop weight is
    # separate: weight zero does not itself make an existing inscription invalid.
    tags=set(weapon['wtype'])
    if tags.intersection(inscription.get('ExcludeWeaponType',[])):return False
    if sid in inscription.get('ExcludeWeapon',[]):return False
    ids=inscription.get('LimitWeapon',[])
    types=inscription.get('LimitWeaponType',[])
    at=inscription.get('at',[])
    if ids and sid not in ids:return False
    if not set(types).issubset(tags):return False
    if at and not tags.intersection(at):return False
    return True


weapons=[]
for key,row in raw['weapondata'].items():
    tags=row['wtype']
    category=next((CATEGORIES[t] for t in (20,19,18,17,16,15) if t in tags),'其他武器')
    weapons.append({'id':int(key),'name':row['name'],'type':category,'type_tags':tags,
                    'excluded_prefix_ids':row['exeh'],'known':True,'source':'website'})

inscriptions=[]
for key,row in raw['inspdata'].items():
    if row.get('pf',1)!=1:continue
    compatible=[int(k) for k,w in raw['weapondata'].items() if suitable(int(k),row,w)]
    description=re.sub(r'#[A-Z_]+#','',row['desc'])
    inscriptions.append({'id':int(key),'name':row['name'],'description':description,
        'raw_description':row['desc'],'quality':QUALITY[row['type']],'type':row['type'],
        'weapon_ids':sorted(compatible),'exclude_ids':row['ExcludeInscription'],
        'available':row.get('w',0)>0,'weight':row.get('w',0),'known':True,'source':'website',
        'rules':{k:row.get(k,[]) for k in ['LimitWeapon','LimitWeaponType','ExcludeWeapon','ExcludeWeaponType','at']}})

prefixes=[]
for key,row in raw['enhancedata'].items():
    sid=int(key);scale,stat,component,unit=PREFIX[sid];lo,hi=row['vr']
    prefixes.append({'id':sid,'name':row['desc'],'description':row['desc'],
       'min':lo/scale,'max':hi/scale,'step':1/scale,'unit':unit,
       'raw_min':lo,'raw_max':hi,'raw_scale':scale,'raw_step':1,
       'stat_key':stat,'component_index':component,'mapping_verified':stat is not None,
       'weapon_ids':[w['id'] for w in weapons if sid not in w['excluded_prefix_ids']],
       'known':True,'source':'website + local save EH verification'})

catalog={'schema_version':1,'weapons':sorted(weapons,key=lambda r:r['id']),
 'inscriptions':sorted(inscriptions,key=lambda r:r['id']),
 'prefixes':sorted(prefixes,key=lambda r:r['id']),
 'limits':{'max_inscriptions':6,'max_exclusive':3,'max_gemini':1,'max_prefixes':1},
 'metadata':{'source_url':'https://qh.budingserver.com/?get_globaldata',
   'source_announcement':'2026-02-18 / 第七赛季与古木灵歌',
   'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
   'platform':'PC','excluded_mobile_only_inscriptions':3,
   'current_game_coverage_verified':False,'known_missing_current_weapon_ids':[1421,1110,1521,1711],
   'unknown_ids_policy':'preserve','notes':['新版本未收录ID保留原值，不得静默删除或替换。',
      '词条适配表基于原站公开规则；当前游戏数据补录前不代表完整现版本数据库。']}}

# Prefer the installed game's statically parsed configuration over the older website.
static_path=HERE/'parsed-static-config.json'
current_path=HERE/'live-capture/static-config.json'
if static_path.exists() and current_path.exists():
    parsed=json.loads(static_path.read_text(encoding='utf-8'))
    current=json.loads(current_path.read_text(encoding='utf-8'))
    classes={int(r['attrs']['m_SID']):r['attrs'] for r in parsed if 'm_SID' in r['attrs']}
    old_inscriptions={r['id']:r for r in inscriptions}
    type_names={69633:'步枪',69634:'冲锋枪',69635:'霰弹枪',69636:'手枪',
                69637:'狙击枪',69638:'发射器',69639:'喷射器',69640:'近战武器',69641:'秘器/法杖'}
    weapons=[]
    for key,put in current['g_WeaponPut'].items():
        sid=int(key);attrs=classes.get(sid,{})
        if not put or attrs.get('m_Type')==98304:continue
        if sid not in classes:raise RuntimeError('Missing released weapon class '+key)
        weapons.append({'id':sid,'name':attrs['m_Name'],
          'type':type_names.get(attrs['m_Type'],'其他武器'),'type_id':attrs['m_Type'],
          'type_tags':attrs['m_ClassifyTag'],'excluded_prefix_ids':[],
          'known':True,'available':True,'source':'installed game configuration'})
    def rules_for(attrs):
        limit=attrs.get('m_LimitList',[[],[],[]]);exclude=attrs.get('m_ExcludeList',[[],[],[]])
        return {'LimitWeaponType':limit[0] if len(limit)>0 else [],
                'LimitWeapon':limit[1] if len(limit)>1 else [],
                'at':limit[2] if len(limit)>2 else [],
                'ExcludeWeaponType':exclude[0] if len(exclude)>0 else [],
                'ExcludeInscription':exclude[1] if len(exclude)>1 else [],
                'ExcludeWeapon':exclude[2] if len(exclude)>2 else []}
    def compatible(rules,weapon):
        row=dict(rules,w=1)
        return suitable(weapon['id'],row,{'wtype':weapon['type_tags']})
    inscriptions=[];missing_descriptions=[]
    for quality,items in current['g_InscriptionLibrary'].items():
        for key,weight in items.items():
            sid=int(key)
            if sid not in classes:raise RuntimeError('Missing inscription class '+key)
            attrs=classes[sid];rules=rules_for(attrs);old=old_inscriptions.get(sid)
            name=(old['name'] if old else re.sub(r'#[A-Z_]+#','',attrs['m_Name']))
            if old:description=old['description'];desc_source='website'
            else:
                description='现版本词条：'+name+'。详细效果说明尚未收录。'
                desc_source='not available';missing_descriptions.append(sid)
            inscriptions.append({'id':sid,'name':name,'description':description,
              'quality':QUALITY[int(quality)],'type':int(quality),'internal_name':attrs['m_Name'],
              'weapon_ids':[w['id'] for w in weapons if compatible(rules,w)],
              'exclude_ids':rules.pop('ExcludeInscription'),
              'available':weight>0,'weight':weight,'known':True,
              'description_complete':old is not None,'description_source':desc_source,
              'source':'installed game configuration','rules':rules})
    prefixes=[]
    for sid in sorted(PREFIX):
        attrs=classes[sid];stat,limits=next(iter(attrs['m_EnhanceAttr'].items()))
        component=0 if limits[:2]!=[0,0] else 1
        lo,hi=limits[2*component:2*component+2]
        scale=-100 if sid==13803 else 10000 if sid==13805 else 1 if sid==13807 else 100
        display=sorted([lo/scale,hi/scale]);rules=rules_for(attrs)
        allowed=[w['id'] for w in weapons if compatible(rules,w)]
        prefixes.append({'id':sid,'name':attrs['m_Name'],
          'description':'换弹时间减少' if sid==13803 else attrs['m_Name'],
          'min':display[0],'max':display[1],'step':1/abs(scale),
          'unit':'倍' if sid==13805 else '%','raw_min':lo,'raw_max':hi,'raw_scale':scale,'raw_step':1,
          'stat_key':stat,'component_index':component,'mapping_verified':True,
          'weapon_ids':allowed,'known':True,'source':'installed game configuration','rules':rules})
        for weapon in weapons:
            if weapon['id'] not in allowed:weapon['excluded_prefix_ids'].append(sid)
    catalog.update(weapons=sorted(weapons,key=lambda r:r['id']),
                   inscriptions=sorted(inscriptions,key=lambda r:r['id']),prefixes=prefixes)
    catalog['metadata'].update(current_game_coverage_verified=True,
      known_missing_current_weapon_ids=[],
      missing_description_ids=sorted(missing_descriptions),
      installed_configuration_counts={'released_weapons_excluding_starter':len(weapons),
                                    'inscriptions_in_library':len(inscriptions),'prefixes':len(prefixes)},
      source_game_file='Gunfire Reborn_Data/StreamingAssets/game/data1.fls',
      base_vault_capacity=current.get('base_vault_capacity',16),
      notes=['武器投放、词条品质、适配、互斥和前缀属性均取自当前安装游戏。',
             '排除初始武器1202与未投放武器；未知存档ID仍保留。',
             '现有中文效果说明来自原站；新词条未取到说明时明确标注，不编造效果。'])

# A later, read-only extraction of the client's display table can fill these texts.
text_path=HERE/'current-inscription-text.json'
if text_path.exists():
    descriptions=json.loads(text_path.read_text(encoding='utf-8'))
    for row in catalog['inscriptions']:
        text=descriptions.get(str(row['id']))
        if text and text.get('description'):
            row.update(name=clean_text(text.get('name') or row['name']),
                       description=clean_text(text['description']),
                       raw_description=text.get('raw_description',text['description']),
                       description_complete=True,description_source='installed game display table')
    catalog['metadata']['missing_description_ids']=[r['id'] for r in catalog['inscriptions']
                                                    if not r.get('description_complete',True)]
    if not catalog['metadata']['missing_description_ids']:
        catalog['metadata']['description_coverage']='all current inscription IDs'
        catalog['metadata']['description_source']='StreamingAssets/assetbundles/data2116 -> res/configs/encryptedjson/inscriptiondata (gzip JSON)'
        catalog['metadata']['notes']=[
            '武器投放、词条品质、适配、互斥和前缀属性均取自当前安装游戏。',
            '全部词条中文效果说明来自当前游戏客户端简体中文资源。',
            '排除初始武器1202与未投放武器；未知存档ID保留原值。']

for section,filename in [('weapons','current-weapon-text.json'),('prefixes','current-prefix-text.json')]:
    path=HERE/filename
    if not path.exists():continue
    texts=json.loads(path.read_text(encoding='utf-8'))
    for row in catalog[section]:
        text=texts.get(str(row['id']))
        if text:
            row['name']=clean_text(text['name'])
            if text.get('description'):
                row['description']=clean_text(text['description']).replace('资源上限：$num。','').strip()
                row['description_source']='installed game display table'
(HERE.parent/'catalog.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf-8')
print('built',len(catalog['weapons']),len(catalog['inscriptions']),len(catalog['prefixes']),
      'missing_descriptions',len(catalog['metadata'].get('missing_description_ids',[])))
