"""Independent regression checks against raw game configuration, without game execution.

The reference follows the branch-by-branch checks in
cl_perform.inscription.CheckValidItemByWeapon, confirmed against data1.fls.
It consumes original m_LimitList/m_ExcludeList rather than normalized catalog rules.
"""
from pathlib import Path
import ast
import json

HERE=Path(__file__).resolve().parent


def read_json(name):
    return json.loads((HERE/name).read_text(encoding='utf-8'))


def game_reference(weapon_id, tags, limits, excludes):
    required_tags=limits[0]
    weapon_whitelist=limits[1]
    any_tags=limits[2] if len(limits)>2 else []
    if weapon_whitelist:
        if weapon_id not in weapon_whitelist:
            return False
    for required in required_tags:
        if required not in tags:
            return False
    for excluded in excludes[0]:
        if excluded in tags:
            return False
    if weapon_id in excludes[2]:
        return False
    if any_tags:
        for alternative in any_tags:
            if alternative in tags:
                break
        else:
            return False
    return True


def load_builder_predicate():
    # Isolate our own pure function, so importing a build script cannot rewrite files.
    tree=ast.parse((HERE/'build_catalog.py').read_text(encoding='utf-8'))
    node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='suitable')
    isolated=ast.Module(body=[node],type_ignores=[])
    namespace={}
    exec(compile(ast.fix_missing_locations(isolated),'catalog-suitable','exec'),namespace)
    return namespace['suitable']


def main():
    catalog=json.loads((HERE.parent/'catalog.json').read_text(encoding='utf-8'))
    before=read_json('compatibility-before-v1_1.json')
    parsed=read_json('parsed-static-config.json')
    current=read_json('live-capture/static-config.json')
    attrs={r['attrs']['m_SID']:r['attrs'] for r in parsed if 'm_SID' in r['attrs']}
    weapons={r['id']:r for r in catalog['weapons']}
    inscriptions={r['id']:r for r in catalog['inscriptions']}
    prefixes={r['id']:r for r in catalog['prefixes']}
    expected_ids={int(k) for group in current['g_InscriptionLibrary'].values() for k in group}
    expected_weapons={int(k) for k,put in current['g_WeaponPut'].items()
                      if put and attrs[int(k)]['m_Type']!=98304}
    assert set(inscriptions)==expected_ids and len(inscriptions)==334
    assert set(weapons)==expected_weapons and len(weapons)==76
    assert len(prefixes)==8
    predicate=load_builder_predicate()
    pair_checks=0
    for inscription_id,row in inscriptions.items():
        original=attrs[inscription_id]
        for weapon_id,weapon in weapons.items():
            tags=attrs[weapon_id]['m_ClassifyTag']
            assert tags==weapon['type_tags'],weapon_id
            expected=game_reference(weapon_id,tags,original['m_LimitList'],original['m_ExcludeList'])
            actual=weapon_id in row['weapon_ids']
            assert actual==expected,(inscription_id,weapon_id,expected,actual)
            assert predicate(weapon_id,dict(row['rules'],w=row['weight']),{'wtype':tags})==expected
            pair_checks+=1
    changed=[];removed=[];added=[]
    for sid,row in inscriptions.items():
        old=set(before['inscriptions'][str(sid)]);new=set(row['weapon_ids'])
        if old!=new:changed.append(sid)
        removed.extend((sid,wid) for wid in sorted(old-new))
        added.extend((sid,wid) for wid in sorted(new-old))
    assert sorted(changed)==[13077,13078,13079,13080,13081,13087],changed
    assert len(removed)==92 and not added,(len(removed),added)
    assert inscriptions[13087]['weapon_ids']==[1701,1703,1711]
    assert all(1521 not in inscriptions[sid]['weapon_ids'] for sid in changed)
    assert all(1521 in inscriptions[sid]['weapon_ids'] for sid in [13094,4849,13146,4975,4988])
    prefix_checks=0
    for sid,row in prefixes.items():
        assert row['weapon_ids']==before['prefixes'][str(sid)],sid
        for wid,weapon in weapons.items():
            expected=game_reference(wid,attrs[wid]['m_ClassifyTag'],attrs[sid]['m_LimitList'],attrs[sid]['m_ExcludeList'])
            assert (wid in row['weapon_ids'])==expected,(sid,wid)
            prefix_checks+=1
    cases=[
        ({'LimitWeaponType':[23,24]},[24],False),
        ({'LimitWeaponType':[23,24]},[23,24],True),
        ({'LimitWeapon':[1521],'LimitWeaponType':[23]},[24],False),
        ({'LimitWeapon':[1701],'LimitWeaponType':[23]},[23],False),
        ({'LimitWeapon':[1521],'LimitWeaponType':[23]},[23],True),
        ({'at':[7,12]},[12],True),
        ({'at':[7,12]},[18],False),
        ({'LimitWeaponType':[23],'at':[24,26]},[23,24],True),
        ({'LimitWeaponType':[23],'at':[24,26]},[23],False),
        ({'LimitWeapon':[1521],'at':[24,26]},[18],False),
        ({'LimitWeapon':[1521],'at':[24,26]},[26],True),
        ({'LimitWeapon':[1521],'ExcludeWeaponType':[24]},[24],False),
        ({'LimitWeaponType':[23,24],'ExcludeWeapon':[1521]},[23,24],False),
        ({'w':0},[],True),
    ]
    for rules,tags,expected in cases:
        assert predicate(1521,rules,{'wtype':tags})==expected,(rules,tags)
    assert catalog['metadata']['missing_description_ids']==[]
    report={'status':'passed','game_execution':False,
      'inscription_weapon_pairs_checked':pair_checks,'prefix_weapon_pairs_checked':prefix_checks,
      'synthetic_condition_cases':len(cases),'changed_inscription_ids':sorted(changed),
      'incorrectly_allowed_pairs_removed':len(removed),'new_allowed_pairs':len(added),
      'inscription_13087_allowed_weapons':[1701,1703,1711],
      'other_five_user_inscriptions_still_valid_for_1521':True,'prefix_compatibility_unchanged':True,
      'removed_pairs':removed}
    (HERE/'compatibility-validation-v1_1.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('PASS:',pair_checks,'inscription/weapon pairs;',prefix_checks,'prefix/weapon pairs;',len(cases),'direct regressions')
    print('Corrected',len(changed),'inscriptions and removed',len(removed),'invalid pairs; prefixes unchanged')


if __name__=='__main__':
    main()
