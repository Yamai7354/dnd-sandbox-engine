from __future__ import annotations
import uuid
from core.fantasy_constraints import get_genre_template
from core.world_genesis import run_staged_genesis
from core.governance.jurisdiction import CreativeJurisdictionGuard
from core.living_world import WorldEvent, load_living_world, save_living_world


def test_exclusions_prune_dependencies():
    con = get_genre_template('dark').model_copy(update={'excluded_categories':['weapons','monsters']})
    bp,_ = run_staged_genesis(concept='A quiet valley', constraints=con)
    assert not bp.creature_templates
    assert all(i.item_category != 'weapon' for i in bp.item_templates)
    assert not bp.validate_integrity()


def test_canon_authorizes_exact_effect(isolated_db):
    g=CreativeJurisdictionGuard(); db=isolated_db
    assert g.materialize(db,'audit','world',entity_id='door',new_facts={'state':'closed'})[0]
    assert not g.materialize(db,'audit','world',entity_id='door',new_facts={'state':'open'},source_event_id='fake')[0]
    sim=load_living_world(db,'audit','world')
    sim.resolved_events.append(WorldEvent(event_id='real',title='Door opened',status='resolved', branch_generation=0, canon_effect={'action':'materialize','entity_id':'door','facts':{'state':'open'}}))
    save_living_world(db,'audit','world',sim)
    assert not g.materialize(db,'audit','world',entity_id='door',new_facts={'state':'destroyed'},source_event_id='real')[0]
    assert g.materialize(db,'audit','world',entity_id='door',new_facts={'state':'open'},source_event_id='real')[0]


def start(c,starter):
    cid=c.get('/api/v2/adventures/menu').json()['active_campaign_id']
    r=c.post('/api/v2/adventures/start',json={'starter_id':starter,'campaign_id':cid,'request_id':str(uuid.uuid4()),'hero_name':'Audit Hero'})
    assert r.status_code==200,r.text
    return r.json()['session']


def test_second_starter_actual_launch_and_resume(isolated_client):
    c=isolated_client; first=start(c,'open_road'); second=start(c,'dying_kingdom')
    assert second['location']=="King's Ford"
    assert {i['name'] for i in c.get('/api/v2/inventory').json()['items']}=={'Blackiron Halberd','Ashen Rain Cloak'}
    scene=c.get('/api/v2/scene/objects').json()['scene']
    captain=next(e for e in scene['entities'] if e['title']=='Captain Brenna')
    r=c.post('/api/v2/scene/interact',json={'campaign_id':scene['campaign_id'],'world_id':scene['world_id'],'expected_revision':scene['revision'],'action_id':str(uuid.uuid4()),'entity_id':captain['id'],'action':'talk'})
    assert r.status_code==200,r.text
    assert c.post('/api/v2/adventures/resume',json={'campaign_id':first['campaign_id'],'world_id':first['world_id']}).status_code==200
    assert c.get('/api/v2/dm/session').json()['location']=='Stoneglass Harbor'
    assert c.post('/api/v2/adventures/resume',json={'campaign_id':second['campaign_id'],'world_id':second['world_id']}).status_code==200
    assert c.get('/api/v2/dm/session').json()['location']=="King's Ford"


def test_guided_creation_api(isolated_client,mock_llm_router):
    c=isolated_client; initial=start(c,'open_road')
    d=c.post('/api/v2/creation/drafts',json={'genre':'dark','branch_mode':'custom','concept':'A quiet kingdom','seed':12}).json()
    assert not d['can_compile']; path='/api/v2/creation/drafts/'+d['draft_id']
    assert c.post(path+'/hero-options',json={'expected_hash':d['draft_hash']}).status_code==400
    r=c.patch(path,json={'expected_hash':d['draft_hash'],'decisions':{'biome':{'status':'defined','value':'Mistwood'},'settlement':{'status':'defined','value':'Quiet Ford'},'factions':{'status':'delegated'},'magic_tradition':{'status':'excluded'}},'constraints':{'excluded_categories':['monsters','weapons']}})
    assert r.status_code==200,r.text; d=r.json(); assert d['can_compile']
    assert c.post(path+'/launch',json={'expected_hash':'stale'}).status_code==409
    assert c.get('/api/v2/dm/session').json()['world_id']==initial['world_id']
    opts=c.post(path+'/hero-options',json={'expected_hash':d['draft_hash']}); assert opts.status_code==200,opts.text
    assert not opts.json()['options']['magic_allowed']
    bad=c.post(path+'/launch',json={'expected_hash':d['draft_hash'],'race':'dragonborn'});assert bad.status_code==400,bad.text
    r=c.post(path+'/launch',json={'expected_hash':d['draft_hash'],'name':'Mara','race':'human'});assert r.status_code==200,r.text
    assert c.get('/api/v2/dm/session').json()['location']=='Quiet Ford'
    assert c.post(path+'/launch',json={'expected_hash':d['draft_hash']}).status_code==409
    assert not mock_llm_router.calls


def test_switch_manifest_api(isolated_client):
    c=isolated_client; status=c.get('/api/v2/governance/status').json(); h=status['manifest']['config_hash']
    assert c.post('/api/v2/governance/switches',json={'expected_hash':'wrong','mode':'disabled'}).status_code==409
    assert c.post('/api/v2/governance/switches',json={'expected_hash':h,'use_domain_coordination':False}).status_code==400
    assert c.post('/api/v2/governance/switches',json={'expected_hash':h,'mode':'shadow'}).status_code==200


def test_crafting_authoritative_purchase_and_consumption(isolated_client):
    c=isolated_client; start(c,'open_road')
    def scene():return c.get('/api/v2/scene/objects').json()['scene']
    def action(target,verb,aid=None):
        s=scene(); return c.post('/api/v2/scene/interact',json={'campaign_id':s['campaign_id'],'world_id':s['world_id'],'expected_revision':s['revision'],'action_id':aid or str(uuid.uuid4()),'entity_id':target,'action':verb})
    assert c.post('/api/v2/travel',json={'destination':'Lantern Market','expected_revision':scene()['revision']}).status_code==200
    merchant=next(e for e in scene()['entities'] if e['title']=='Old Bram')
    rid='stoneglass:trail-wrap'
    assert action(rid,'learn_recipe').status_code==200
    assert action(rid,'craft').status_code==400
    for name in ['Salt-Cured Timber','Waxed Linen','Craft Knife']:
        listing=next(i for i in merchant['listings'] if i['name']==name)
        r=action(merchant['id'],'buy:'+listing['id']);assert r.status_code==200,r.text
    aid=str(uuid.uuid4());r=action(rid,'craft',aid);assert r.status_code==200,r.text
    items=c.get('/api/v2/inventory').json()['items']; names={i['name'] for i in items}
    assert 'Weatherproof Trail Wrap' in names and 'Craft Knife' in names
    assert not {'Salt-Cured Timber','Waxed Linen'} & names
    assert action(rid,'craft',aid).json()['duplicate']
    assert action(rid,'craft').status_code==400


def test_host_author_item_preview_and_apply(isolated_app):
    from fastapi.testclient import TestClient
    remote=TestClient(isolated_app)
    start(remote,'open_road')
    proposal={'item':{'name':'Audit Trail Marker','item_category':'utility'}}
    assert remote.post('/api/v2/author/items/preview',json=proposal).status_code==403
    # Simulate an explicit direct-loopback connection without starting a real server.
    async def loopback(scope,receive,send):
        scope={**scope,'client':('127.0.0.1',50000)}
        await isolated_app(scope,receive,send)
    local=TestClient(loopback)
    preview=local.post('/api/v2/author/items/preview',json=proposal);assert preview.status_code==200,preview.text
    assert local.post('/api/v2/author/items/apply',json={**proposal,'plan_hash':'wrong'}).status_code==409
    r=local.post('/api/v2/author/items/apply',json={**proposal,'plan_hash':preview.json()['plan_hash']});assert r.status_code==200,r.text
    assert r.json()['visibility']=='world_local'
    assert not any(i['name']=='Audit Trail Marker' for i in local.get('/api/v2/inventory').json()['items'])
    assert local.post('/api/v2/author/items/apply',json={**proposal,'plan_hash':preview.json()['plan_hash']}).status_code==400


def test_ecology_runs_and_persists_via_wait(isolated_client, isolated_db):
    c=isolated_client; session=start(c,'open_road'); cid,wid=session['campaign_id'],session['world_id']
    before=load_living_world(isolated_db,cid,wid).ecology
    assert before['populations']
    r=c.post('/api/v2/world/wait',json={'minutes':120,'action_id':'ecology-audit'});assert r.status_code==200,r.text
    after=load_living_world(isolated_db,cid,wid).ecology
    assert after['last_interval']==2 and after!=before
    r=c.post('/api/v2/world/wait',json={'minutes':120,'action_id':'ecology-audit'});assert r.status_code==200,r.text
    assert load_living_world(isolated_db,cid,wid).ecology==after
