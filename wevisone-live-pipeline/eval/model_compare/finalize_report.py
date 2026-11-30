import hashlib,json,time
from pathlib import Path
H=Path(__file__).resolve().parent;R=H.parents[1]
before=json.loads((H/'product-before.json').read_text());changes=[p for p,v in before.items() if not (R/p).exists() or hashlib.sha256((R/p).read_bytes()).hexdigest()!=v];(H/'product-verified.json').write_text(json.dumps(dict(at=time.time(),checked=len(before),changed_paths=changes),indent=2))
apps=json.loads((H/'final-apps.json').read_text());ids=[json.loads(p.read_text())['app_id'] for p in (H/'raw').glob('*/modal-app.json')];apps=[r for r in apps if r['app_id'] in ids or r.get('description')=='irisview-model-compare'];bill=json.loads((H/'billing-all.json').read_text());cost=bill['matched_cost_usd']
with (H/'REPORT.md').open('a') as f:
 f.write('''
## 复核说明与失败样例

- 图标：WeVisOne A-pos-0 整帧给出较大牌子框，中心未落在厕所图标；Qwen A-pos-3 回答 `There are none.`，漏检。两者裁图方向均存在错误。
- 读字：WeVisOne 将“吉野家”读成“吉霸家”、“八馬茶業”读成“小馬茶葉”。Qwen 正确读出这两条，但粉面饭、漾沙龙两条生成达到96 token上限，JSON被截断，仅有前两字；CER只使用已实际生成的text_content，不补齐丢失字。所有任务均固定生成上限，未因输出较长而单独调参重跑。
- 分类：吉野家＝奶茶店/餐厅/餐厅，拾椒＝奶茶店/不确定/不确定；小女家常味·现＝咖啡店/餐厅/餐厅；小艾家家乐·现炒更好吃＝奶茶店/奶茶店/广告牌。顺序为原分类器、简化LM、简化VL。
- 指令：LM在“找奶茶和厕所”只添加奶茶；VL正确添加两项。两者都在“只看厕所”输出替换任务，未正确保留其他任务并改变显示焦点。VL在清空案例中把needs_confirm放进动作内部，严格接口校验不通过，虽原文表达了确认意图。

### 整帧输出人工核验

已对照五张原帧（assets/B-full-contact.jpg），以下为输出条目而非独立店铺计数：

|帧|VL额外输出|核验|
|---|---|---|
|0|王、玉沙、CBD、乐购|“王”为招牌残片，不构成完整店名；“玉沙”“乐购”与对应漾沙龙、乐刻健身不符，2项错读/虚构名称；CBD在该帧无法可靠确认，保留未知1项|
|1|拾椒老坛酸菜鱼、重复吉野家、小春茶两次|拾椒扩展名对应同一可见店铺，不计编造；吉野家重复1项；小春茶未得到画面支持，2次输出合计1个错误名称|
|2|小安猪家、YOSHINOKA|分别与小女当家及吉野家英文拼写不符，2项错误名称|
|3|奈雪的茶、小女当家|与画面一致|
|4|空列表|无额外输出|

5帧VL至少6个错误名称条目（去重5个），另1项残片、1项未知；精确真值匹配漏13/20个已标注店名。WeVisOne五帧均未列出店名，而输出“店铺招牌的名字”的框，接口任务失败，漏20/20；不能把没有列名称解释为零幻觉能力。远处标注可能并不可读，因此漏检计数只是当前草稿口径。

## 费用、清理和范围

首轮加载返回torch版本对象导致本机反序列化失败，未开始答题；保留raw/base。第一次VL镜像打包时report.py变化，构建中止，未启动答题；保留raw/vl。修正只涉及测量工具，不改提问或输入。成功阶段为raw/base-retry与raw/vl-retry，共327次模型答题，未重新跑已成功的样本。

''')
 f.write(f'开跑前预计600–1100 GPU秒、总计$0.50–$0.80，硬上限$1，1500秒全程截止；实际结束早于截止。账单查询时间 {bill["at"]}，本次App已入账合计 **${cost:.6f}**，含首轮失败费用、CPU、内存、GPU及已列网络费用。各App分项见billing-all.json。\n\n')
 f.write('账单未给本次Volume及镜像构建单独归属行，因此不能把App合计冒充最终全口径账单；原预算另预留$0.20覆盖这些项，当前App已入账加预留低于$1。专用临时权重Volume已删除，final-volumes.json确认无该名称，避免继续积累存储。构建缓存由平台管理，最终结算可能延迟。\n\n')
 f.write('本任务有App ID的全部应用最终状态：\n```json\n'+json.dumps(apps,ensure_ascii=False,indent=2)+'\n```\n')
 f.write(f'产品文件共校验{len(before)}项，变化{len(changes)}项。新文件仅eval/model_compare/，没有commit；没有启动模拟器、bridge、feed，RESTORE-GROUND实跑保持暂停。已有其他会话的进程未操作。\n')
