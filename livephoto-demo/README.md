# AuraLive · 医美前后对比实况图（Live Photo）批量生成工具（Web Demo）

面向医美行业客户的 Web 演示工具，可部署在普通 Linux CPU 服务器上，支持将普通人像原图或成对术前/术后图批量合成 **苹果实况图（Live Photo，成对 `.jpg` + `.mov`）**，可直接隔空投送至 iPhone 相册并发布到小红书 / 抖音。

## 核心功能

- **模式 A（单图智能生成 · Demo 演示模式）**：批量上传原图，选择医美项目标签（水光嫩肤 / 祛斑提亮 / 轮廓微调 / 紧致抗衰），后端用轻量 OpenCV/Pillow 美颜滤镜生成对比图并合成实况图，已预留远程 GPU ComfyUI 接口 Hook。
- **模式 B（双图精准合成 · 真实可用模式）**：成对上传术前图与术后图（支持单槽拖拽及多图自动顺序配对），直接生成高真实度过渡实况图。
- **参数可配**：自定义 `原图 + 渐变 + 效果图` 时长（默认 `0.8s + 0.9s + 0.8s = 2.5s`）、动效（`fade` / `wipeleft` / `wiperight`）、竖屏分辨率（默认 `1080×1440` 自动等比缩放柔焦补边）。
- **内置演示样例**：页面内置 2 组医美咨询人像示例，点击「一键加载示例图」即可直接体验完整流程。
- **苹果实况图元数据注入**：通过 `FFmpeg` 合成 H.264 (`yuv420p`, `30fps`, `+faststart`) `.mov` 视频，并通过 `ExifTool` 为每组生成唯一 UUID 注入 `.jpg`（`MakerApple:ContentIdentifier`）与 `.mov`（`Keys:ContentIdentifier`）。
- **Demo 防白嫖保护**：默认限制单次最多批量 `3` 组并开启演示水印，均可通过环境变量一键调整或关闭。
- **定时清理**：临时文件按任务 ID 隔离存放，默认每 30 分钟自动清理超过 2 小时的过期文件。

## 快速部署（推荐 Docker）

```bash
cd livephoto-demo
cp .env.example .env   # 按需修改端口、批量上限、水印开关
docker compose up -d --build
```

启动后访问：`http://<服务器IP>:8080`

或直接运行一键脚本：

```bash
chmod +x start.sh && ./start.sh
```

## 非 Docker（Ubuntu / Debian Linux）直接部署

```bash
sudo apt-get update && sudo apt-get install -y python3 python3-venv ffmpeg libimage-exiftool-perl fonts-dejavu-core
./start.sh
```

## Nginx 反向代理

参考 [nginx.conf.example](nginx.conf.example)，支持独立域名或挂载在现有域名子路径（如 `/livephoto/`）。前端所有接口与静态资源均使用相对路径，无需重新构建。

## 后续接入 GPU ComfyUI（架构预留）

单图美颜生成逻辑已完全隔离在 `app/services/ai_generator.py`：
1. 在 `ComfyUIGenerator.generate()` 中对接远程 GPU 服务器的 ComfyUI API（`/upload/image` -> `/prompt` -> `/history` -> `/view`）。
2. 在 `.env` 中设置 `AI_PROVIDER=comfyui` 和 `COMFYUI_API_URL=http://<gpu-host>:8188`。
3. 前端与 Live Photo 视频/元数据合成模块均无需修改。

## iPhone 实况图验证步骤

1. 在页面点击单组下载或「一键批量打包下载 (ZIP)」并解压。
2. 选中同名的 `.jpg` 和 `.mov` 两个文件，**同时**通过隔空投送（AirDrop）发送至 iPhone。
3. 打开 iPhone 相册，左上角出现 `实况`（LIVE）标识，长按即可看到前后平滑渐变动画。
