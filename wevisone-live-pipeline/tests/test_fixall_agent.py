import json,tempfile,unittest
from pathlib import Path
from assistant.agent.brain import generate,validate
from assistant.agent.core import Agent
from assistant.agent.fallback import action
from assistant.memory.store import UnifiedMemory
from tests.unified_helpers import envelope

class Engine:
 def __init__(self,value):self.value=value;self.calls=[]
 def generate(self,*args,**kwargs):self.calls.append(kwargs);return dict(raw=json.dumps(self.value),gpu_seconds=.1)
class UnifiedTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.m=UnifiedMemory(Path(self.tmp.name)/'m.sqlite','test');self.a=Agent(self.m,lambda c:self.output)
 def tearDown(self):self.m.close();self.tmp.cleanup()
 def send(self,*items):self.output=envelope(*items);return self.a.command('非固定测试输入')
 def test_one_call_no_reply(self):
  value=envelope(action('add_task',target='药店'));e=Engine(value);r=generate(e,dict(input='寻找药房'));self.assertEqual(len(e.calls),1);self.assertNotIn('reply',json.loads(r['raw']));validate(r['raw'])
 def test_risk_blocks_mutation(self):
  for flag in ('ambiguous','conflict'):
   self.output=envelope(action('clear_all'));self.output['analysis'][flag]=True;self.output['analysis']['referents']=['只删除药店','删除所有任务'];self.a.add('药店');self.a.command('任意');self.assertTrue(self.a.tasks());self.assertEqual(len(self.a.state['agent']['options']),2)
 def test_r1_repairs_once(self):
  calls=[]
  def brain(c):
   calls.append(c);return 'bad' if len(calls)==1 else envelope(action('add_task',target='药店'))
  self.a.brain=brain;self.a.command('任意');self.assertEqual(len(calls),2);self.assertIn('validation_error',calls[1]);self.assertFalse(self.a.state['agent']['fallback'])
 def test_single_explicit_add_starts_without_a_choice_or_extra_model_call(self):
  calls=[]
  invalid=envelope(action('add_task',target='折叠伞',target_kind='object',visual_description='可折叠的伞'))
  invalid['analysis'].update(ambiguous=True,referents=['折叠伞'])
  def brain(context):
   calls.append(context)
   return invalid
  self.a.brain=brain;self.a.command('找折叠伞')
  self.assertEqual(len(calls),1)
  self.assertEqual(len(self.a.tasks()),1)
  self.assertEqual(json.loads(self.a.tasks()[0]['rule'])['target_kind'],'object')
  self.assertEqual(self.a.state['agent']['options'],[])
  self.assertFalse(self.a.state['agent']['fallback'])
 def test_single_target_normalization_never_guesses_or_removes(self):
  for op in ('add_task','remove_task'):
   value=envelope(action(op,target='折叠伞'));value['analysis'].update(ambiguous=True,referents=['折叠伞'])
   with self.assertRaisesRegex(ValueError,'two distinct'):validate(value,utterance='处理刚才那个')
   if op=='remove_task':
    with self.assertRaisesRegex(ValueError,'two distinct'):validate(value,utterance='不找折叠伞')
  value=envelope(action('add_task',target='折叠伞'));value['analysis'].update(conflict=True,referents=['折叠伞'])
  with self.assertRaisesRegex(ValueError,'two distinct'):validate(value,utterance='找折叠伞')
 def test_risk_cannot_offer_duplicate_or_blank_interpretations(self):
  for flag in ('ambiguous','conflict'):
   for refs in ([],['  '],['目标'],['目标',' 目标 '],['ATM','ａｔｍ']):
    value=envelope(action('none'));value['analysis'].update({flag:True,'referents':refs})
    with self.subTest(flag=flag,refs=refs),self.assertRaisesRegex(ValueError,'two distinct'):validate(value)
 def test_r2_confirmation_snapshot(self):
  self.a.add('药店');self.assertEqual(self.send(action('clear_all')),'清空全部任务？');self.assertTrue(self.a.tasks());self.send(action('confirm'));self.assertFalse(self.a.tasks())
 def test_r3_unknown_name_and_missing_query(self):
  self.send(action('add_task',target='蓝鲸文具'));self.assertEqual(self.a.tasks()[0]['kind'],'按名称查找');reply=self.send(action('query_memory',kind='observations',target='不存在店铺',target_type='name'));self.assertIn('没看到',reply)
 def test_r5_option_mapping(self):
  self.a.add('药店');self.a.add('厕所');self.output=envelope(action('remove_task',target='药店'));self.output['analysis'].update(ambiguous=True,referents=['药店','厕所']);self.a.command('任意');self.send(action('answer_pending',option='厕所'));self.assertEqual(len(self.a.tasks()),1);self.assertEqual(self.a.tasks()[0]['kind'],'药店')
 def test_cards_not_model_copy_and_pages(self):
  self.output=envelope(action('add_task',target='一个非常非常非常长而且有明确名称的文具店'));self.a.command('任意');v=self.a.state['agent'];self.assertNotIn('发现',v['reply']);self.assertGreater(len(v['pages']),1);self.assertTrue(all(len(x)<=12 for x in v['pages']));self.assertLessEqual(len(v['pages']),3)
 def test_preemption_separate_and_bounded(self):
  from eval.agent.reliability import retry_preemptions
  ExecutionError=type('ExecutionError',(Exception,),{})
  calls=[];events=[]
  def call(payload):
   calls.append(payload)
   if len(calls)<3:raise ExecutionError('container was terminated due to preemption')
   return 'ok'
  self.assertEqual(retry_preemptions(call,{},events),'ok');self.assertEqual(len(events),2)
  def invalid(payload):raise ValueError('bad model output')
  with self.assertRaises(ValueError):retry_preemptions(invalid,{},events)
 def test_blank_acceptance_has_no_implicit_history(self):
  from eval.agent.acceptance import run_case
  seen=[]
  def brain(ctx):seen.append(ctx);return envelope(action('none'))
  run_case(dict(input='问候',effect='unchanged'),brain)
  self.assertEqual(seen[0]['tasks'],[]);self.assertEqual(seen[0]['evidence'],[]);self.assertEqual(seen[0]['profiles'],[]);self.assertEqual(seen[0]['history'],[])
 def test_replay_repair_does_not_consume_next_case(self):
  from eval.agent.replay_agent2 import replay
  root=Path(self.tmp.name)
  cases=[dict(input='甲',effect='unchanged'),dict(input='乙',effect='has_tasks',expected_actions=[action('add_task',target='药店')])]
  (root/'cases.json').write_text(json.dumps(cases))
  records=[dict(input='甲',prefix=[],model_raw='{}'),dict(input='乙',prefix=[],model_raw=json.dumps(envelope(action('add_task',target='药店'))))]
  (root/'recorded.json').write_text(json.dumps(records))
  rows=replay(root/'cases.json',root/'recorded.json',root/'out.json')
  self.assertTrue(rows[0]['state']['fallback']);self.assertTrue(rows[1]['pass_effect']);self.assertFalse(rows[1]['state']['fallback'])
