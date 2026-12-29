"""Studio V4 regression tests. Use no live providers and a disposable database."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from core.studio4 import author, catalog
from core.studio4.constraints import limits
from core.studio4.directions import directions

ROOT=Path(__file__).resolve().parents[1]
ART=dict(model='image-model',base_url='https://example.invalid',protocol='images',api_key='do-not-print')
CFG=dict(model='writer',base_url='https://example.invalid',api_key='do-not-print')


class Studio(unittest.TestCase):
    @patch.object(catalog.images,'provider',return_value=ART)
    @patch.object(catalog.llm,'resolve_ai_cfg',return_value=CFG)
    def test_all_scenarios(self,*_):
        cases=json.loads((ROOT/'static/studio4/examples.json').read_text())
        self.assertEqual(cases.keys(),catalog.TYPES.keys())
        cap=catalog.capabilities(None)
        self.assertEqual(cap['count'],174)
        seen=set()
        for t in cap['types']:
            k=t['id']
            self.assertIn(cases[k][0],t['scenes'])
            self.assertTrue((ROOT/'static/studio4'/(k+'.webp')).is_file())
            for scene in t['scenes']:
                with self.subTest(k=k,scene=scene):
                    seen.add(scene)
                    self.assertEqual(catalog.detect('创作'+scene),k)
                    data=dict(description='灯塔计划',types=[k],scenes={k:scene})
                    plan=catalog.plan(data,None)
                    self.assertIn(directions()[scene],plan['jobs'][0]['prompt'])
                    items,cfg=catalog.batch_spec(plan,None)
                    self.assertNotIn('do-not-print',json.dumps(cfg))
                    task=dict(target_url=items[0][0])
                    self.assertEqual(catalog.spec_for(cfg,task)['studio']['type'],k)
                    self.assertEqual(plan['fingerprint'],catalog.plan(data,None)['fingerprint'])
        self.assertEqual(set(directions()),seen)

    def test_auto(self):
        for desc,expected in [('做一款网页游戏',['game']),('为官网设计一张海报',['image']),
                              ('中文旁白，不要图像',['audio']),('社区周报的网页',['site']),
                              ('做一套网站、海报和幻灯片',['site','image','slides']),
                              ('物理换算实时工具',['live']),('改版移动端原型',['prototype']),
                              ('做一个能添加和删除的网页应用程序',['app'])]:
            self.assertEqual(catalog.auto_types(desc),expected,desc)

    def test_numbers(self):
        self.assertEqual(limits('slides','制作六页中文演示'),{'pages':5})
        self.assertEqual(limits('slides','第2页写预算'),{})
        self.assertEqual(limits('audio','80 字以内的旁白'),{'speech':80})
        self.assertEqual(limits('video','制作１２秒宣传片'),{'seconds':12})
        for k,s in [('video','1 秒'),('video','45秒'),('slides','40页')]:
            with self.assertRaises(ValueError):
                limits(k,s)
        doc={'title':'试播','speech':'1234567890'}
        job=dict(type='audio',description='不超过 5 字',colors=[],prompt='短句')
        with patch.object(author.llm,'chat_json',side_effect=[doc,dict(doc,speech='你好')]) as call:
            self.assertEqual(author.author(CFG,job,9999999999)['speech'],'你好')
            self.assertEqual(call.call_count,2)
        part=dict(shape='box',size=[1,1,1],at=[0,0,0])
        with self.assertRaisesRegex(ValueError,'完全包裹'):
            author.parse(dict(title='摆件',parts=[part,dict(part,size=[2,2,2])]),dict(type='model',colors=[]))

    def test_api(self):
        with tempfile.TemporaryDirectory() as d:
            env=dict(os.environ,CLONER_DATA_DIR=d,CLONER_SECRET_FILE=str(Path(d)/'cookie'),
                     CLONER_IMAGE_API_KEY='',CLONER_AI_KEY='',OPENAI_API_KEY='',CLONER_AI_ENV_FILE='')
            subprocess.run([sys.executable,'-c','from tests.test_studio4 import api;api()'],
                           env=env,cwd=ROOT,check=True)


def api():
    from core.scheduler import Scheduler
    Scheduler.start=lambda *_:None
    import app
    client=app.app.test_client()
    base='/api/v4/studio/'
    def post(path,body):
        return client.post(base+path,json=body)
    with patch.object(catalog.images,'provider',return_value=ART),patch.object(catalog.llm,'resolve_ai_cfg',return_value=CFG):
        assert client.get(base+'catalog').json['count']==174
        for data in [{},[],dict(description=''),dict(description='hi',types=['unknown']),
                     dict(description='hello',types=['audio'],scenes={'site':'招聘站'}),
                     dict(description='hi',palette='bad')]:
            assert post('plan',data).status_code==400
        body=dict(description='给海洋馆制作文档和旁白',brand='海洋馆',palette='ocean')
        plan=post('plan',body).json
        assert len(plan['jobs'])==2 and 'do-not-print' not in json.dumps(plan)
        body.update(fingerprint=plan['fingerprint'],submission_id=plan['submission_id'])
        assert post('create',dict(body,description='更新后')).status_code==409
        assert post('create',dict(body,project_id=2)).status_code==409
        assert post('create',dict(body,submission_id='')).status_code==400
        with patch.object(app,'_quota_block',return_value=({'error':'quota'},429)):
            assert post('create',body).status_code==429
        r=post('create',body)
        assert r.status_code==201,r.json
        replay=post('create',body)
        assert replay.status_code==200 and replay.json==r.json
        assert len(app.db.list_tasks(workspace_id=1))==2
        tid=r.json['tasks'][0]['id']
        task=client.get('/api/tasks/'+str(tid)).json['task']
        assert task['studio']['type']=='document' and len(task['siblings'])==2
        assert 'do-not-print' not in json.dumps(task)
        download=base+str(tid)+'/files/'
        assert client.get(download+'0').status_code==404
        root=app.config.WORKSPACE_ROOT/str(tid)
        (root/'delivery').mkdir(parents=True)
        (root/'delivery'/'script.txt').write_text('sample')
        stats={'generate':dict(track='studio4',files=[dict(name='script.txt')])}
        app.db.update_task(tid,status='completed',workspace_path=str(root),stats_json=json.dumps(stats))
        assert client.get(download+'0').data==b'sample'
        assert client.get(download+'1').status_code==404
        with patch.object(app,'_can_see_ws',return_value=False):
            assert client.get(download+'0').status_code==404
        with patch.object(app,'_auth_required',return_value=True), patch.object(app,'_current_user',return_value={'id':9}), patch.object(app,'_ws_ctx',return_value=(1,'viewer')):
            assert post('create',body).status_code==403
