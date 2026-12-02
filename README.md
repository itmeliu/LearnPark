# LearnPark · 趣学小游戏乐园

基于 Vue 3 + Vite 的学习与小游戏集合站，统一管理打字练习、英语互动与 3D 网页小游戏。

## 目录结构

```text
learnpark/
├── public/games/          # 各个独立 HTML 小游戏（打包时原样输出到 dist/games/）
│   ├── typing/            # 雷电太空打字大冒险
│   ├── english-raiden/    # 雷电语音英语大冒险
│   ├── english-lesson18/  # 六年级英语 18 课趣味课件
│   ├── flight-sim/        # 3D 驾驶舱光影飞行模拟
│   ├── minecraft-3d/      # 我的世界 3D
│   ├── racing-3d/         # 极速光影 3D 赛车
│   └── mario/             # 超级马里奥网页版
└── src/
    ├── data/games.js      # 游戏清单配置（新增游戏只需在这里加一条）
    └── App.vue            # 乐园首页 + 内置游戏播放壳
```

## 本地开发与打包

```bash
npm install
npm run dev      # 启动本地预览
npm run build    # 构建生产产物到 dist/
```

## 新增小游戏

1. 将单文件 HTML 放到 `public/games/<英文目录名>/index.html`
2. 在 `src/data/games.js` 的 `GAMES` 数组中新增一条配置即可。

## 关联远程 Git 仓库

```bash
git remote add origin <你的仓库地址>
git push -u origin main
```
