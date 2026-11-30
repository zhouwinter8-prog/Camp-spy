"""Demonstration recipes; durations are estimates, never food-safety guarantees."""

import copy

RECIPES = {
    '番茄炒蛋': {
        'sample': True,
        'ingredients': [('番茄', 2, '个'), ('鸡蛋', 3, '个'), ('食用油', 15, '毫升')],
        'steps': [
            ('prep', '切番茄、打散鸡蛋', 180, 'hands', []),
            ('eggs', '热锅后炒鸡蛋并盛出', 120, 'burner', ['prep']),
            ('tomato', '翻炒番茄至软', 180, 'burner', ['eggs']),
            ('finish', '倒回鸡蛋翻炒，检查熟度后装盘', 60, 'burner', ['tomato']),
        ],
    },
    '紫菜蛋花汤': {
        'sample': True,
        'ingredients': [('紫菜', 5, '克'), ('鸡蛋', 1, '个'), ('水', 600, '毫升')],
        'steps': [
            ('prep', '准备紫菜、打散汤用鸡蛋', 60, 'hands', []),
            ('boil', '加水烧开', 240, 'burner', ['prep']),
            ('finish', '加入紫菜和蛋液，煮开后检查熟度', 120, 'burner', ['boil']),
        ],
    },
    '辣椒炒肉': {
        'sample': True,
        'ingredients': [('青椒', 3, '个'), ('猪肉', 250, '克'), ('食用油', 15, '毫升'), ('生抽', 10, '毫升')],
        'steps': [
            ('prep', '分别切好青椒和肉片，生熟用具分开', 240, 'hands', []),
            ('pepper', '先炒青椒至表面起皱，盛出备用', 180, 'burner', ['prep']),
            ('meat', '将肉片炒散并充分炒熟', 240, 'burner', ['pepper']),
            ('finish', '加入青椒和调味料，炒匀后检查再装盘', 120, 'burner', ['meat']),
        ],
    },
}

# Keep the original catalog intact for persisted tasks that predate versioning.
RECIPES_V2 = copy.deepcopy(RECIPES)
RECIPES_V2['辣椒炒肉']['steps'] = [
    ('prep', '备齐青椒、猪肉、食用油和生抽，生熟用具分开', 60, 'hands', []),
    ('cut_pepper', '将青椒切成块，切好后放在一旁备用', 90, 'hands', ['prep']),
    ('cut_meat', '切好猪肉片，生熟用具分开', 90, 'hands', ['cut_pepper']),
    ('oil', '将计划用量的食用油加入锅中', 20, 'burner', ['cut_meat']),
    ('pepper', '先炒青椒至表面起皱，盛出备用', 180, 'burner', ['oil']),
    ('meat', '将肉片炒散并充分炒熟', 240, 'burner', ['pepper']),
    ('season', '加入炒过的青椒和计划用量的生抽，翻炒均匀', 60, 'burner', ['meat']),
    ('finish', '检查熟度后将辣椒炒肉装盘', 60, 'hands', ['season']),
]
RECIPES_V2['辣椒炒肉']['guidance'] = {
    'prep': dict(label='备齐食材', ingredients=['青椒', '猪肉', '食用油', '生抽'], speech_hint='完成这一步'),
    'cut_pepper': dict(label='切青椒', ingredients=['青椒'], speech_hint='切好了'),
    'cut_meat': dict(label='切肉片', ingredients=['猪肉'], speech_hint='切好了'),
    'oil': dict(label='加入食用油', ingredients=['食用油'], speech_hint='油放好了'),
    'pepper': dict(label='炒青椒', ingredients=['青椒'], speech_hint='完成这一步'),
    'meat': dict(label='炒肉片', ingredients=['猪肉'], speech_hint='完成这一步'),
    'season': dict(label='加入青椒和生抽', ingredients=['青椒', '生抽'], speech_hint='生抽放好了'),
    'finish': dict(label='检查并装盘', ingredients=[], speech_hint='完成这一步'),
}


def recipes_for_version(version):
    return RECIPES_V2 if version == 2 else RECIPES
