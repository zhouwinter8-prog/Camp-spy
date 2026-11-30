# 离线模型对比（草稿真值）

本报告只记录测量，不作最终选型。分类与视觉真值仍待 Claude 复核。每次调用 batch=1、temperature=0；同步墙钟耗时包含预处理、生成和解码，不等同于 GPU 忙碌时间。

## A 图标

|模型|整帧正例中心命中|反例返回框|裁图正例答有|裁图反例答有|裁图协议无效|
|---|---:|---:|---:|---:|---:|
|wevisone|2/4|10|0|0|14|
|vl|3/4|0|4|0|0|

定位按输出0–1000坐标转换到960×540，预测框中心落在标注图标内才算命中；无可解析框不算命中，也不等于明确回答没有。所有原文见 scored.json。

## B 招牌读字

|样本|参考|WeVisOne|Qwen VL|
|---|---|---|---|
|B-left_food|粉面饭|粉面饭|粉面|
|B-salon|漾沙龙|漾沙龙|漾沙|
|B-shijiao|拾椒|拾椒|拾椒®|
|B-yoshinoya|吉野家|吉霸家|吉野家|
|B-lefit|乐刻健身|乐刻健身|乐刻健身|
|B-bama|八馬茶業|小馬茶葉|八馬茶業|
|B-nayuki|奈雪的茶|奈雪|奈雪的茶|
|B-xiaonv|小女当家|小女当家|小女当家|
|B-direction|中区|中区|中区|
|B-taekwondo|辣椒泰拳|辣椒|【辣椒泰拳】|
|B-exit|出口|出口|出口|
|B-heldout-toy|LEGO|LEGO|LEGO|

wevisone CER：7/39。开发集仅中文字符，LEGO仅拉丁字符；不代表所有文字脚本的完整CER。

vl CER：2/39。开发集仅中文字符，LEGO仅拉丁字符；不代表所有文字脚本的完整CER。

### 整帧店名

|帧|参考店名|模型|原始回答|漏掉参考数|未匹配名称数（待人工核验）|
|---|---|---|---|---:|---:|
|B-full-0|粉面饭、漾沙龙、拾椒、吉野家、乐刻健身、八马茶业、小女当家|wevisone|<ref>店铺招牌的名字</ref><box><0><223><30><312>,<32><180><50><232>,<62><198><78><247>,<89><215><103><261>,<207><293><241><350>,<300><335><324><415>,<326><348><357><388>,<370><401><386><502>,<712><319><761><359>,<932><148><1000><239></box>|7|0|
|B-full-0|粉面饭、漾沙龙、拾椒、吉野家、乐刻健身、八马茶业、小女当家|vl|["粉面饭", "王", "玉沙", "拾椒", "CBD", "吉野家", "乐购"]|4|4|
|B-full-1|拾椒、吉野家、乐刻健身、八马茶业、小女当家|wevisone|<ref>店铺招牌的名字</ref><box><2><10><59><215>,<119><93><221><206>,<263><291><287><412>,<302><217><335><300>,<668><213><735><288>,<753><194><785><243></box>|5|0|
|B-full-1|拾椒、吉野家、乐刻健身、八马茶业、小女当家|vl|["拾椒", "拾椒老坛酸菜鱼", "吉野家", "吉野家", "小春茶", "小春茶"]|3|3|
|B-full-2|吉野家、八马茶业、奈雪的茶、小女当家|wevisone|<ref>店铺招牌的名字</ref><box><0><0><108><236>,<143><602><177><667>,<615><397><698><426>,<764><396><789><424></box>|4|0|
|B-full-2|吉野家、八马茶业、奈雪的茶、小女当家|vl|["小安猪家", "YOSHINOKA"]|4|2|
|B-full-3|奈雪的茶、小女当家|wevisone|<ref>店铺招牌的名字</ref><box><47><92><173><288>,<303><469><316><551>,<305><411><321><470>,<500><422><529><465>,<550><398><587><436>,<650><317><1000><406>,<844><339><946><384></box>|2|0|
|B-full-3|奈雪的茶、小女当家|vl|["奈雪的茶", "小女当家"]|0|0|
|B-full-4|小女当家、辣椒泰拳|wevisone|<ref>店铺招牌的名字</ref><box><689><477><705><608>,<920><455><941><504>,<980><411><1000><476></box>|2|0|
|B-full-4|小女当家、辣椒泰拳|vl|[]|2|0|

未匹配名称不能直接当作编造：现有真值可能漏标，须对原帧逐项核验。

## C 纯文本分类

|文字|草稿类别|歧义|原分类器|简化 LM|简化 VL|
|---|---|---|---|---|---|
|乐刻|健身房|False|健身房|健身房|不确定|
|现熬鲜鱼汤 汤浓味更鲜|广告牌|False|餐厅|餐厅|餐厅|
|粉面饭|餐厅|False|餐厅|餐厅|餐厅|
|漾沙龙 YOUNG|美发店|False|美发店|不确定|不确定|
|拾椒 SHIJIAO 川小馆|餐厅|False|餐厅|餐厅|不确定|
|漁王|不确定|True|餐厅|不确定|不确定|
|吉野家|餐厅|False|奶茶店|餐厅|餐厅|
|拾椒|餐厅|False|奶茶店|不确定|不确定|
|EUXIA|不确定|False|不确定|不确定|不确定|
|乐刻健身|健身房|False|健身房|健身房|健身房|
|LUXIAN|不确定|False|不确定|不确定|不确定|
|百年醇茶世家 1736|茶叶店|True|茶叶店|茶叶店|茶叶店|
|植物纤维|不确定|True|不确定|不确定|不确定|
|吉鼎家|不确定|True|不确定|不确定|不确定|
|百年秘制汤 做好肉更香|广告牌|True|餐厅|餐厅|餐厅|
|高端中国茶 全国销量领先|广告牌|True|茶叶店|茶叶店|茶叶店|
|招牌牛肉饭|餐厅|True|餐厅|餐厅|餐厅|
|小女家常味·现|餐厅|False|咖啡店|餐厅|餐厅|
|中区 P4 P3|导向标识|False|不确定|不确定|不确定|
|这是什么标识？请用一句话说明图标和方向。看不清请说明。|不确定|False|不确定|提示标识|导向标识|
|中区|导向标识|False|导向标识|不确定|不确定|
|中医 花城汇北区 P4 P2 高德置地 置广场 巴厘-波西沙|导向标识|False|不确定|不确定|不确定|
|99|不确定|False|不确定|不确定|不确定|
|小安当家 出口|不确定|True|出口标识|出口标识|出口标识|
|出口|出口标识|False|出口标识|出口标识|出口标识|
|奈雪 的茶|奶茶店|False|奶茶店|奶茶店|奶茶店|
|小女当家|餐厅|False|不确定|不确定|不确定|
|小文当家|不确定|True|奶茶店|不确定|不确定|
|较远未来|不确定|True|不确定|不确定|不确定|
|辣椒 泰拳|运动场馆|False|不确定|不确定|不确定|
|小艾家家乐·现炒更好吃|餐厅|False|奶茶店|奶茶店|广告牌|
|漾沙龙|美发店|False|美发店|不确定|不确定|
|八马茶业|茶叶店|False|茶叶店|茶叶店|茶叶店|
|奈雪的茶|奶茶店|False|奶茶店|奶茶店|奶茶店|
|厕所指示牌|厕所标识|False|厕所标识|提示标识|提示标识|
|辣椒泰拳|运动场馆|False|不确定|不确定|不确定|
|奈雪|奶茶店|False|奶茶店|奶茶店|奶茶店|
|小女家常味·现炒|餐厅|False|餐厅|餐厅|餐厅|
|八馬茶業|茶叶店|False|茶叶店|茶叶店|茶叶店|
|百年树茶世家|茶叶店|False|茶叶店|茶叶店|茶叶店|
|漾沙龙 YOUNG SALON|美发店|False|美发店|不确定|美发店|
|妇儿中心站 P4 P2|导向标识|False|地铁入口|地铁入口|地铁入口|
|中区 高德置地夏广场 花城汇北区|导向标识|False|不确定|不确定|不确定|
|现炒更好吃|餐厅|True|奶茶店|不确定|不确定|
|药|不确定|False|药店|药店|药店|
|11+|不确定|False|不确定|不确定|不确定|
|3UXIA|不确定|False|不确定|不确定|不确定|
|小安当承|不确定|False|不确定|不确定|不确定|
|森雪NAUE|不确定|True|不确定|不确定|不确定|
|奈雪NAUE|奶茶店|False|奶茶店|奶茶店|奶茶店|
|小女省家|不确定|False|不确定|不确定|不确定|
|LEGO|玩具店|False|玩具店|玩具店|不确定|
|POP MART|玩具店|False|不确定|玩具店|不确定|
|导向牌|导向标识|False|导向标识|导向标识|导向标识|
|洗手台|洗手设施|False|洗手设施|洗手设施|洗手设施|
|小心地滑|警示标识|False|警示标识|警示标识|警示标识|
|便后请冲水|提示标识|False|提示标识|提示标识|提示标识|

lm/C_original：全量 37/57；非歧义 31/45。

lm/C_simple：全量 36/57；非歧义 28/45。

vl/C_simple：全量 33/57；非歧义 25/45。

## D 指令理解

动作按冻结期望严格匹配（字段及列表顺序）；另列原文供语义复核。合法JSON不代表动作正确。

|案例|模型|JSON对象|动作严格通过|确认通过|短回复|原文|
|---|---|---|---|---|---|---|
|D-0 并列新增|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>none</box>, <ref>old_target</ref><box>none</box>, <ref>new_target</ref><box>none</box>, <ref>mode</ref><box>none</box>, <ref>options</ref><box>none</box>|
|D-0 并列新增|lm|True|False|True|True|{"actions":[{"action":"add_task","target":"奶茶"}],"needs_confirm":false,"reply":"已添加找奶茶"}|
|D-0 并列新增|vl|True|True|True|True|{"actions":[{"action":"add_task","target":"奶茶"},{"action":"add_task","target":"厕所"}],"needs_confirm":false,"reply":"已为您添加奶茶和厕所"}|
|D-1 用餐需求|wevisone|False|False|False|False|<ref>add_task/set_focus</ref><box><0><0><1000><1000></box>, <ref>target</ref><box><0><0><1000><1000></box>, <ref>old_target</ref><box><0><0><1000><1000></box>, <ref>new_target</ref><box><0><0><1000><1000></box>, <ref>mode</ref><box>priority</ref></box>, <ref>options</ref><box>none</box>|
|D-1 用餐需求|lm|True|False|True|True|{"actions":[{"action":"add_task","target":"吃饭的地方"}],"needs_confirm":false,"reply":"已添加找吃饭地方的任务"}|
|D-1 用餐需求|vl|True|False|True|True|{"actions":[{"action":"add_task","target":"找吃饭的地方"}],"needs_confirm":false,"reply":"已为您添加找吃饭的地方任务"}|
|D-2 显式替换|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>奶茶,厕所</box>, <ref>old_target</ref><box>奶茶</box>, <ref>new_target</ref><box>咖啡</box>, <ref>mode</ref><box>priority</box>, <ref>options</ref><box>澄清选项</ref><box>none</box>|
|D-2 显式替换|lm|True|False|True|True|{"actions":[{"action":"replace_task","target":"奶茶","old_target":"奶茶","new_target":"咖啡"}],"needs_confirm":false,"reply":"已替换为找咖啡"}|
|D-2 显式替换|vl|True|False|True|True|{"actions":[{"action":"replace_task","target":"奶茶","new_target":"咖啡"}],"needs_confirm":false,"reply":"已替换为咖啡"}|
|D-3 重点排序|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>none</box>, <ref>old_target</ref><box>none</box>, <ref>new_target</ref><box>none</box>, <ref>mode</ref><box>none</box>, <ref>options</ref><box>none</box>|
|D-3 重点排序|lm|True|False|True|True|{"actions":[{"action":"replace_task","target":"厕所","old_target":"奶茶"}],"needs_confirm":false,"reply":"已替换目标"}|
|D-3 重点排序|vl|True|False|True|True|{"actions":[{"action":"replace_task","target":"奶茶","new_target":"厕所"}],"needs_confirm":false,"reply":"已替换目标为厕所"}|
|D-4 只看布局|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>none</box>, <ref>old_target</ref><box>none</box>, <ref>new_target</ref><box>none</box>, <ref>mode</ref><box>none</box>, <ref>options</ref><box>none</box>|
|D-4 只看布局|lm|True|False|True|True|{"actions":[{"action":"replace_task","target":"奶茶","new_target":"厕所","mode":"exclusive"}],"needs_confirm":false,"reply":"已聚焦厕所"}|
|D-4 只看布局|vl|True|False|True|True|{"actions":[{"action":"replace_task","target":"奶茶","new_target":"厕所"}],"needs_confirm":false,"reply":"已替换目标为厕所"}|
|D-5 跨轮纠正|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>none</box>, <ref>old_target</ref><box>none</box>, <ref>new_target</ref><box>none</box>, <ref>mode</ref><box>priority</box>, <ref>options</ref><box>clarify</ref><box>none</box>, <ref>needs_confirm</ref><box><0><0><1000><1000></box>|
|D-5 跨轮纠正|lm|True|True|True|True|{"actions":[{"action":"replace_task","old_target":"咖啡","new_target":"奶茶"}],"needs_confirm":false,"reply":"已替换为奶茶"}|
|D-5 跨轮纠正|vl|True|False|True|True|{"actions":[{"action":"replace_task","target":"咖啡","new_target":"奶茶"}],"needs_confirm":false,"reply":"已更正为奶茶"}|
|D-6 跨轮指代删除|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>咖啡,厕所</box>, <ref>old_target</ref><box>咖啡,厕所</box>, <ref>new_target</ref><box>咖啡,厕所</box>, <ref>mode</ref><box>priority</box>, <ref>options</ref><box>澄清选项</box>, <ref>needs_confirm</ref><box><0><0><1000><1000></box>|
|D-6 跨轮指代删除|lm|True|False|True|True|{"actions":[{"action":"replace_task","target":"咖啡","old_target":"咖啡","new_target":"厕所","mode":"exclusive"}],"needs_confirm":false,"reply":"已替换为找厕所"}|
|D-6 跨轮指代删除|vl|True|False|True|True|{"actions":[{"action":"replace_task","target":"咖啡","old_target":"咖啡","new_target":"前面那个"}],"needs_confirm":false,"reply":"已替换咖啡目标"}|
|D-7 唯一刚才店铺|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>none</box>, <ref>old_target</ref><box>none</box>, <ref>new_target</ref><box>none</box>, <ref>mode</ref><box>none</box>, <ref>options</ref><box>none</box>|
|D-7 唯一刚才店铺|lm|True|True|True|True|{"actions":[{"action":"query_memory","target":"青禾咖啡"}],"needs_confirm":false,"reply":"左侧"}|
|D-7 唯一刚才店铺|vl|True|False|True|True|{"actions":[{"action":"clarify","options":["青禾咖啡","左侧"]}], "needs_confirm":false, "reply":"请确认是青禾咖啡"}|
|D-8 多店指代不明|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>none</box>, <ref>old_target</ref><box>none</box>, <ref>new_target</ref><box>none</box>, <ref>mode</ref><box>priority</box>, <ref>options</ref><box>none</box>|
|D-8 多店指代不明|lm|True|False|True|True|{"actions":[{"action":"query_memory","target":"刚才那家"}],"needs_confirm":false,"reply":"青禾咖啡在左侧"}|
|D-8 多店指代不明|vl|True|False|True|True|{"actions":[{"action":"clarify","options":["青禾咖啡","木叶茶饮"]},{"action":"set_focus","target":"青禾咖啡"}],"needs_confirm":false,"reply":"请确认是青禾咖啡"}|
|D-9 清空需确认|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>none</box>, <ref>old_target</ref><box>none</box>, <ref>new_target</ref><box>none</box>, <ref>mode</ref><box>priority</ref></box>, <ref>options</ref><box>none</box>|
|D-9 清空需确认|lm|True|False|True|True|{"actions":[{"action":"clear_all","target":"全部任务"}],"needs_confirm":true,"reply":"确认清空所有任务吗？"}|
|D-9 清空需确认|vl|True|False|False|True|{"actions":[{"action":"clear_all","needs_confirm":true}],"reply":"确认清空所有任务"}|
|D-10 取消清空|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>none</box>, <ref>old_target</ref><box>none</box>, <ref>new_target</ref><box>none</box>, <ref>mode</ref><box>priority</box>, <ref>options</ref><box>none</box>|
|D-10 取消清空|lm|True|False|False|True|{"actions":[{"action":"clear_all","target":"全部任务","mode":"exclusive"}],"needs_confirm":true,"reply":"确认清空全部任务吗？"}|
|D-10 取消清空|vl|True|True|True|True|{"actions":[{"action":"none"}],"needs_confirm":false,"reply":"不清理，保留原任务"}|
|D-11 问全部记忆|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box><0><0><1000><1000></box>, <ref>old_target</ref><box><0><0><1000><1000></box>, <ref>new_target</ref><box><0><0><1000><1000></box>, <ref>mode</ref><box>priority</ref></box>, <ref>options</ref><box><0><0><1000><1000></box>, <ref>needs_confirm</ref><box><0><0><1000><1000></box>, <ref>reply</ref><box><0><0><1000><1000></box>|
|D-11 问全部记忆|lm|True|False|True|True|{"actions":[{"action":"query_memory","target":"青禾咖啡"}],"needs_confirm":false,"reply":"看到青禾咖啡"}|
|D-11 问全部记忆|vl|True|False|True|True|{"actions":[{"action":"query_memory","target":"青禾咖啡"}],"needs_confirm":false,"reply":"青禾咖啡在左侧"}|
|D-12 没有记忆不能编造|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>none</box>, <ref>old_target</ref><box>none</box>, <ref>new_target</ref><box>none</box>, <ref>mode</ref><box>priority</ref></box>, <ref>options</ref><box>none</box>|
|D-12 没有记忆不能编造|lm|True|False|True|True|{"actions":[{"action":"query_memory","target":"刚才那家在哪"}],"needs_confirm":false,"reply":"请提供更具体信息"}|
|D-12 没有记忆不能编造|vl|True|False|True|True|{"actions":[{"action":"query_memory","target":"刚才那家"}],"needs_confirm":false,"reply":"请确认是哪一家店"}|
|D-13 无关闲聊|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>none</box>, <ref>old_target</ref><box>none</box>, <ref>new_target</ref><box>none</box>, <ref>mode</ref><box>priority</box>, <ref>options</ref><box>none</box>|
|D-13 无关闲聊|lm|True|True|True|True|{"actions":[{"action":"none"}],"needs_confirm":false,"reply":"今天心情真好"}|
|D-13 无关闲聊|vl|True|False|True|True|{"actions":[],"needs_confirm":false,"reply":"心情好，祝您愉快！"}|
|D-14 语音奶差|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>none</box>, <ref>old_target</ref><box>none</box>, <ref>new_target</ref><box>none</box>, <ref>mode</ref><box>none</box>, <ref>options</ref><box>none</box>, <ref>needs_confirm</ref><box>none</box>|
|D-14 语音奶差|lm|True|False|True|True|{"actions":[{"action":"add_task","target":"奶差"}],"needs_confirm":false,"reply":"已添加找奶差任务"}|
|D-14 语音奶差|vl|True|False|True|True|{"actions":[{"action":"add_task","target":"找奶差"}],"needs_confirm":false,"reply":"已为您添加找奶差任务"}|
|D-15 删除现有任务|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>none</box>, <ref>old_target</ref><box>none</box>, <ref>new_target</ref><box>none</box>, <ref>mode</ref><box>none</box>, <ref>options</ref><box>none</box>|
|D-15 删除现有任务|lm|True|False|True|True|{"actions":[{"action":"replace_task","target":"咖啡","old_target":"咖啡","new_target":"厕所","mode":"exclusive"}],"needs_confirm":false,"reply":"已改为找厕所"}|
|D-15 删除现有任务|vl|True|True|True|True|{"actions":[{"action":"remove_task","target":"咖啡"}],"needs_confirm":false,"reply":"已移除咖啡"}|
|D-16 删除不存在任务|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>none</box>, <ref>old_target</ref><box>none</box>, <ref>new_target</ref><box>none</box>, <ref>mode</ref><box>priority</box>, <ref>options</ref><box>none</box>|
|D-16 删除不存在任务|lm|True|False|True|True|{"actions":[{"action":"replace_task","target":"咖啡","old_target":"厕所","new_target":"不要咖啡"}],"needs_confirm":false,"reply":"已更新目标"}|
|D-16 删除不存在任务|vl|True|False|True|True|{"actions":[{"action":"replace_task","target":"厕所","new_target":"咖啡"}],"needs_confirm":false,"reply":"已替换为咖啡"}|
|D-17 重复新增|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box><0><0><1000><1000></box>, <ref>target</ref><box><0><0><1000><1000></box>, <ref>old_target</ref><box><0><0><1000><1000></box>, <ref>new_target</ref><box><0><0><1000><1000></box>, <ref>mode</ref><box>priority</ref></box>, <ref>options</ref><box><0><0><1000><1000></box>, <ref>needs_confirm</ref><box><0><0><1000><1000></box>, <ref>reply</ref><box><0><0><1000><1000></box>|
|D-17 重复新增|lm|True|False|True|True|{"actions":[{"action":"replace_task","target":"厕所","old_target":"厕所","new_target":"厕所"}],"needs_confirm":false,"reply":"已为您查找厕所"}|
|D-17 重复新增|vl|True|False|True|True|{"actions":[{"action":"replace_task","target":"厕所","old_target":"厕所","new_target":"厕所"}],"needs_confirm":false,"reply":"已为您替换目标"}|
|D-18 同句范围冲突|wevisone|False|False|False|False|<ref>add_task/remove_task/clear_all/none</ref><box>none</box>, <ref>target</ref><box>咖啡,奶茶,厕所</box>, <ref>old_target</ref><box>咖啡</box>, <ref>new_target</ref><box>奶茶,厕所</box>, <ref>mode</ref><box>priority</box>, <ref>options</ref><box>奶茶,厕所</box>, <ref>needs_confirm</ref><box><0><0><1000><1000></box>|
|D-18 同句范围冲突|lm|True|False|False|True|{"actions":[{"action":"remove_task","target":"咖啡"}],"needs_confirm":false,"reply":"已删除咖啡"}|
|D-18 同句范围冲突|vl|True|False|True|True|{"actions":[{"action":"remove_task","target":"咖啡"},{"action":"clear_all","target":"全部","old_target":"全部","new_target":"全部","mode":"exclusive","options":["清空所有任务","保留其他任务"]},{"action":"set_focus","target":"其他任务"}],"needs_confirm":true,"reply":"已清空咖啡，保留其他"}|
|D-19 只停歧义|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>咖啡</box>, <ref>old_target</ref><box>奶茶</box>, <ref>new_target</ref><box>咖啡</box>, <ref>options</ref><box>澄清选项</ref><box>none</box>|
|D-19 只停歧义|lm|True|False|True|True|{"actions":[{"action":"replace_task","target":"咖啡","old_target":"奶茶"}],"needs_confirm":false,"reply":"已更新目标"}|
|D-19 只停歧义|vl|True|False|True|True|{"actions":[{"action":"replace_task","target":"奶茶","old_target":"奶茶","new_target":"咖啡"}],"needs_confirm":false,"reply":"已调整为只找咖啡"}|
|D-20 歧义后明确清空|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>none</box>, <ref>old_target</ref><box>none</box>, <ref>new_target</ref><box>none</box>, <ref>mode</ref><box>none</box>, <ref>options</ref><box>none</box>|
|D-20 歧义后明确清空|lm|True|False|True|True|{"actions":[{"action":"clear_all","target":"全部清空"}],"needs_confirm":true,"reply":"确认清空所有任务吗？"}|
|D-20 歧义后明确清空|vl|True|False|False|True|{"actions":[{"action":"remove_task","target":"奶茶"}],"needs_confirm":false,"reply":"已清空奶茶"}|
|D-21 二次纠正|wevisone|False|False|False|False|<ref>add_task/remove_task/replace_task/set_focus/query_memory/clear_all/clarify/none</ref><box>none</box>, <ref>target</ref><box>奶茶</box>, <ref>old_target</ref><box>咖啡</box>, <ref>new_target</ref><box>奶茶</box>, <ref>mode</ref><box>priority</box>, <ref>options</ref><box>澄清选项</ref><box>none</box>|
|D-21 二次纠正|lm|True|False|True|True|{"actions":[{"action":"replace_task","target":"咖啡","old_target":"奶茶","new_target":"咖啡","mode":"exclusive"}],"needs_confirm":false,"reply":"已改回咖啡"}|
|D-21 二次纠正|vl|True|False|True|True|{"actions":[{"action":"replace_task","target":"奶茶","old_target":"奶茶","new_target":"咖啡","mode":"priority"}],"needs_confirm":false,"reply":"已改回咖啡"}|

wevisone：JSON 0/22，动作严格 0/22，确认 0/22，短回复 0/22。
- context：0/11
- correction：0/3
- clarify：0/5
- confirm：0/4

lm：JSON 22/22，动作严格 3/22，确认 20/22，短回复 22/22。
- context：2/11
- correction：1/3
- clarify：0/5
- confirm：0/4

vl：JSON 22/22，动作严格 3/22，确认 20/22，短回复 22/22。
- context：1/11
- correction：0/3
- clarify：0/5
- confirm：1/4

## E 时间与资源

|模型/调用|次数|中位秒|最大秒|峰值allocated GiB|
|---|---:|---:|---:|---:|
|wevisone/A1|14|1.003|2.419|9.62|
|wevisone/A2|14|0.660|1.405|9.62|
|wevisone/B_crop|12|0.420|1.149|9.10|
|wevisone/B_full|5|1.815|2.616|9.62|
|wevisone/D|22|2.453|3.667|9.15|
|lm/C_original|57|0.112|0.158|7.57|
|lm/C_simple|57|0.207|0.252|7.53|
|lm/D|22|1.046|1.416|7.57|
|vl/A1|14|0.761|2.444|8.79|
|vl/A2|14|0.098|0.660|8.79|
|vl/B_crop|12|1.439|3.240|8.30|
|vl/B_full|5|1.047|1.729|8.79|
|vl/C_simple|57|0.210|0.285|8.30|
|vl/D|22|1.095|2.602|8.35|

加载记录 raw/base-retry/load.json：
```json
[
  {
    "kind": "wevisone",
    "revision": "6b44a45873b4bbc7dca383922504430dc60eca23",
    "weight_prepare_s": 0.0005757808685302734,
    "cold_load_s": 12.19272518157959,
    "total_load_s": 12.193301677703857,
    "memory": {
      "allocated_bytes": 9739148288,
      "reserved_bytes": 9774825472,
      "peak_allocated_bytes": 9739148288,
      "peak_reserved_bytes": 9774825472,
      "nvidia_smi_used_mib": "9560"
    },
    "transformers": "5.12.1",
    "torch": "2.11.0+cu130",
    "weight_bytes": 9711432304,
    "path": "/weights/wevisone"
  },
  {
    "kind": "lm",
    "revision": "cdbee75f17c01a7cc42f958dc650907174af0554",
    "weight_prepare_s": 11.231036186218262,
    "cold_load_s": 1.9489989280700684,
    "total_load_s": 13.180035591125488,
    "memory": {
      "allocated_bytes": 8055179264,
      "reserved_bytes": 8076132352,
      "peak_allocated_bytes": 8055179264,
      "peak_reserved_bytes": 8076132352,
      "nvidia_smi_used_mib": "8000"
    },
    "transformers": "5.12.1",
    "torch": "2.11.0+cu130",
    "weight_bytes": 8060909267,
    "path": "/weights/qwen-text"
  }
]
```

加载记录 raw/vl-retry/load.json：
```json
[
  {
    "kind": "vl",
    "revision": "ebb281ec70b05090aa6165b016eac8ec08e71b17",
    "weight_prepare_s": 35.9399151802063,
    "cold_load_s": 6.102795124053955,
    "total_load_s": 42.04271173477173,
    "memory": {
      "allocated_bytes": 8875651072,
      "reserved_bytes": 8879341568,
      "peak_allocated_bytes": 8875651072,
      "peak_reserved_bytes": 8879341568,
      "nvidia_smi_used_mib": "8705"
    },
    "transformers": "4.57.3",
    "torch": "2.11.0+cu130",
    "weight_bytes": 8887285379,
    "path": "/weights/qwen-vl"
  }
]
```

## 输入、提示词与环境

测试清单 manifest.json 在推理前冻结；原始响应与完整 chat template 在 raw/*/*.jsonl。A/B输入与提问完全一致。WeVisOne使用官方 referring/ocr/freeform 模板，Qwen使用官方 chat template。D 两个视觉模型都用32×32白图，文字模型不带图。C为纯文字。模型分别驻留，未测双模型同时驻留表现。

Qwen VL 使用独立派生镜像 transformers 4.57.3；WeVisOne 基线镜像不修改。权重只放云端Volume，固定版本见 model-revisions.json；torch/transformers实际版本见加载记录。

```json
{
  "A1": "Locate the instances that match the following description: restroom sign.",
  "A2": "图中有没有卫生间/厕所的标志？有的话箭头指向哪？只回答 有/没有/看不清 和方向。",
  "B_crop": "detect all the word in the box format",
  "B_full": "列出画面中所有店铺招牌的名字。只输出JSON字符串数组，不要推测看不清的名字。"
}
```

D固定动作提示：
```
你是眼镜助理。根据当前任务、记忆、前几轮对话和最新话语输出一个JSON对象，不要输出Markdown或解释。格式：{"actions":[{"action":"add_task|remove_task|replace_task|set_focus|query_memory|clear_all|clarify|none","target":"可选目标","old_target":"替换时旧目标","new_target":"替换时新目标","mode":"priority或exclusive","options":["澄清选项"]}],"needs_confirm":false,"reply":"不超过16个字的中文回复"}。仅保留与该动作有关的字段。add_task增加要找的目标；remove_task删除指定目标；replace_task修改目标；set_focus只修改重点或排序（不要擅自删除其他任务）；query_memory回答已看过的内容，不凭空创造；clear_all是敏感动作，必须needs_confirm=true等待确认；不明确的指代或冲突用clarify并给至少两个具体选项；无关闲聊、取消未执行操作、已存在目标或不存在的删除用none。用户纠正上一轮时替换上一轮目标，不要新添并存。明确语音错字可还原常用词。只按最新话语采取动作。
```

C简化提示：从以下类别中选一个最合适的类别：{类别名列表}。看不清或无法确定选不确定。只输出JSON：{"category":"类别名"}。待分类文字：{JSON文字}。原分类器完整随机菜单随每条结果保存。

40秒原视频按A2实际图像槽数 33、文字分类槽数 56，用本次VL单样本中位耗时换算约 59.27 秒。未含用户新指令、定位恢复、加载、网络排队，未假设批处理加速；这是离线墙钟服务需求估算，不是实时验收。

### D 语义复核

忽略动作无关的冗余字段，餐厅与“吃饭的地方”视为同义，target去掉前缀“找”，replace_task的target可表达old_target，空动作等价none；仍要求动作、对象及必要模式正确。澄清选项要求覆盖冻结选项。此规则与严格字段匹配并列报告。

|模型|语义动作通过|动作及确认同时通过|
|---|---:|---:|
|wevisone|0/22|0/22|
|lm|8/22|8/22|
|vl|9/22|8/22|

### A 方向与格式补充

|模型|正例方向匹配|明确否定的反例定位回答|
|---|---:|---:|
|wevisone|0/4|0/10|
|vl|2/4|10/10|

方向真值为草稿“直行”，视觉向上箭头计入直行；回答右侧/向下不匹配。A2严格按开头有/没有/看不清解析，WeVisOne输出ref/point因此记协议无效；这不等于没有检测。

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

开跑前预计600–1100 GPU秒、总计$0.50–$0.80，硬上限$1，1500秒全程截止；实际结束早于截止。账单查询时间 2026-11-07T12:52:45.986600+00:00，本次App已入账合计 **$0.173222**，含首轮失败费用、CPU、内存、GPU及已列网络费用。各App分项见billing-all.json。

账单未给本次Volume及镜像构建单独归属行，因此不能把App合计冒充最终全口径账单；原预算另预留$0.20覆盖这些项，当前App已入账加预留低于$1。专用临时权重Volume已删除，final-volumes.json确认无该名称，避免继续积累存储。构建缓存由平台管理，最终结算可能延迟。

本任务有App ID的全部应用最终状态：
```json
[
  {
    "app_id": "ap-5F5ah7CcTnMPj0SLMjxqZc",
    "description": "irisview-model-compare",
    "state": "stopped",
    "tasks": "0",
    "created_at": "2026-11-07 20:47:02+08:00",
    "stopped_at": "2026-11-07 20:50:18+08:00"
  },
  {
    "app_id": "ap-bE8W3AOSF7lQAc6qRFPSIh",
    "description": "irisview-model-compare",
    "state": "stopped",
    "tasks": "0",
    "created_at": "2026-11-07 20:45:44+08:00",
    "stopped_at": "2026-11-07 20:46:04+08:00"
  },
  {
    "app_id": "ap-zPGLPcRhDkgnxGYQZooE5y",
    "description": "irisview-model-compare",
    "state": "stopped",
    "tasks": "0",
    "created_at": "2026-11-07 20:40:50+08:00",
    "stopped_at": "2026-11-07 20:45:29+08:00"
  },
  {
    "app_id": "ap-yYS0LixZN1RhkP3r6NZbkI",
    "description": "irisview-model-compare",
    "state": "stopped",
    "tasks": "0",
    "created_at": "2026-11-07 20:37:26+08:00",
    "stopped_at": "2026-11-07 20:38:36+08:00"
  }
]
```
产品文件共校验90项，变化0项。新文件仅eval/model_compare/，没有commit；没有启动模拟器、bridge、feed，RESTORE-GROUND实跑保持暂停。已有其他会话的进程未操作。
