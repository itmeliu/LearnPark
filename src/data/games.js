export const CATEGORIES = [
  { id: 'all', label: '全部项目' },
  { id: 'study', label: '英语与学习' },
  { id: 'typing', label: '打字训练' },
  { id: 'arcade', label: '3D 与街机' }
]

export const GAMES = [
  {
    id: 'typing',
    title: '雷电太空打字大冒险',
    subtitle: '指法训练 · 星际射击',
    description: '在太空航行中练习键盘盲打与指法，快速敲击字母击落来袭目标！',
    icon: '🚀',
    category: 'typing',
    categoryLabel: '打字训练',
    accent: 'linear-gradient(135deg, #38bdf8, #6366f1)',
    path: '/games/typing/index.html',
    tags: ['键盘指法', '速度训练']
  },
  {
    id: 'english-raiden',
    title: '雷电语音英语大冒险',
    subtitle: '开口射击 · 英语朗读',
    description: '大声朗读屏幕上的英文单词触发战机射击，边玩雷电边练英语发音！',
    icon: '🎙️',
    category: 'study',
    categoryLabel: '英语与学习',
    accent: 'linear-gradient(135deg, #f59e0b, #ef4444)',
    path: '/games/english-raiden/index.html',
    tags: ['语音识别', '英语口语'],
    requiresMic: true
  },
  {
    id: 'english-lesson18',
    title: '六年级英语 18 课趣味课件',
    subtitle: 'Famous People in History',
    description: '围绕历史名人的英语互动学习课件，图文并茂轻松掌握课文与词汇。',
    icon: '🏛️',
    category: 'study',
    categoryLabel: '英语与学习',
    accent: 'linear-gradient(135deg, #10b981, #06b6d4)',
    path: '/games/english-lesson18/index.html',
    tags: ['六年级英语', '互动课件']
  },
  {
    id: 'flight-sim',
    title: '3D 驾驶舱光影飞行模拟',
    subtitle: '第一视角 · 飞行体验',
    description: '进入 3D 飞行驾驶舱，感受云端起降与自由翱翔的沉浸式飞行模拟。',
    icon: '✈️',
    category: 'arcade',
    categoryLabel: '3D 与街机',
    accent: 'linear-gradient(135deg, #0ea5e9, #2563eb)',
    path: '/games/flight-sim/index.html',
    tags: ['3D 模拟', '驾驶舱']
  },
  {
    id: 'minecraft-3d',
    title: '我的世界 3D · 无限世界',
    subtitle: '1.21 棘巧试炼版',
    description: '网页版 3D 方块沙盒世界，自由探索、搭建与冒险。',
    icon: '⛏️',
    category: 'arcade',
    categoryLabel: '3D 与街机',
    accent: 'linear-gradient(135deg, #22c55e, #15803d)',
    path: '/games/minecraft-3d/index.html',
    tags: ['3D 沙盒', '创造探索']
  },
  {
    id: 'racing-3d',
    title: '极速光影 3D 赛车',
    subtitle: '竞速漂移 · 极速赛道',
    description: '炫酷光影赛道上的 3D 赛车竞速，体验极速过弯与冲刺快感。',
    icon: '🏎️',
    category: 'arcade',
    categoryLabel: '3D 与街机',
    accent: 'linear-gradient(135deg, #f43f5e, #a855f7)',
    path: '/games/racing-3d/index.html',
    tags: ['3D 竞速', '赛车']
  },
  {
    id: 'mario',
    title: '超级马里奥网页版',
    subtitle: '经典横版闯关',
    description: '致敬经典的横版跳跃闯关游戏，踩蘑菇、顶金币、冲向终点旗杆！',
    icon: '🍄',
    category: 'arcade',
    categoryLabel: '3D 与街机',
    accent: 'linear-gradient(135deg, #ef4444, #f97316)',
    path: '/games/mario/index.html',
    tags: ['经典街机', '横版闯关']
  }
]
