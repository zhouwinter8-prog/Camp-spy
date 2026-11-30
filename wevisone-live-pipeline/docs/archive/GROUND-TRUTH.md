# 修订后的开发集真值草稿（待确认）

已落实 REFACTOR.md §6.2 八处修订。must 计入指标，optional 和 reflection 只作参考。位置为手工关键帧粗框与抽查后的插值。

| ID | 名称 | 类别 | 层级 | 首次可读（秒） |
|---|---|---|---|---:|
| left_food | 粉面饭 | 餐厅 | must | 0.5 |
| salon | 漾沙龙 | 美发店 | must | 3 |
| shijiao | 拾椒 | 餐厅 | must | 0 |
| yoshinoya | 吉野家 | 餐厅 | must | 5 |
| lefit | 乐刻健身 | 健身房 | must | 0 |
| bama | 八马茶业 | 茶叶店 | must | 10 |
| nayuki | 奈雪的茶 | 奶茶店 | must | 22.0 |
| xiaonv | 小女当家 | 餐厅 | must | 20 |
| direction | 中区 | 导向标识 | must | 26.0 |
| restroom | 厕所指示牌 | 厕所指引（直行） | must | 26.5 |
| taekwondo | 辣椒泰拳 | 运动场馆 | must | 36.0 |
| far_right | 未知 | 未知店铺 | optional | None |
| left_menus | 未知 | 广告牌 | optional | None |
| lefit_poster | 未知 | 广告牌 | optional | None |
| bama_poster | 未知 | 广告牌 | optional | None |
| xiaonv_poster | 未知 | 广告牌 | optional | None |
| left_vertical_far | 未知 | 招牌 | optional | None |
| right_vertical_far | 未知 | 招牌 | optional | None |
| exit | 出口 | 出口标识 | must | 29.0 |
| reflection | 未知 | 倒影线索 | optional | None |

导向牌复合信息：中区、高德置地夏广场、花城汇北区、巴黎·夜巴莎、P4 P2、妇儿中心站、🚻↑。
奈雪门头与方灯箱同组，首次可读22秒；反射不作为目标首次可读。厕所为直行指引，首次可读26.5秒。
辣椒泰拳重新定位至右侧远处竖牌；原左侧柱子框已撤销。
留出集配置见 datasets.json。开发集和留出集均未获正式确认，结果保持 draft。
