"""Explicit synthetic fixtures; never imported automatically into user data."""

def campaign():
    return {'name':'Silicone cure · reference study', 'family':'silicone.addition_cure',
            'description':'Fictional ingredients and cure proxy for software evaluation only.',
            'formulation':{'basis':'mass_as_supplied','ingredients':[
                {'id':'demo-vinyl','name':'Fictional vinyl base','amount':100,'reactive':{'vinyl_mol_per_kg':0.1,'hydride_mol_per_kg':0,'basis':'as_supplied'}},
                {'id':'demo-hydride','name':'Fictional crosslinker','amount':10,'reactive':{'vinyl_mol_per_kg':0,'hydride_mol_per_kg':1,'basis':'as_supplied'}}]},
            'requirements':[{'property':'conversion_proxy','min':0.9,'unit':'fraction','method_revision':'toy-cure/1'}],
            'adapter':'simulation','demo':True}


def seed(service):
    existing = [r for r in service.ledger.list('campaign') if r['payload'].get('demo')]
    if existing:
        return {'campaign_id':existing[0]['id'],'created':False}
    source = service.record('source', {'title':'Fictional cure model · demonstration note',
        'content':'First-order Arrhenius dose with lumped thermal lag. Invented inputs, no measured chemistry. Alpha is a mathematical proxy only. No physical experiments or supplier certification.',
        'origin':'local','permitted_uses':['research','software_testing'],'nature':'synthetic'})
    service.record('claim',{'text':'Synthetic dose model illustrates how a process history changes a mathematical cure proxy.',
        'source_id':source['id'],'scope':{'domain':'fictional demonstration'}})
    record = service.record('campaign',campaign(),[source['id']])
    plan = service.operate('compile_campaign', {'campaign_id':record['id']})['record']
    service.operate('simulate_cure', {'temperature_c':150,'duration_s':600,'thermal_lag_s':30,'plan_id':plan['id']})
    service.operate('propose_experiments',{'temperatures_c':[120,140,160],'durations_s':[120,300,600],'target_alpha':0.9,'budget':5})
    return {'campaign_id':record['id'],'created':True}
