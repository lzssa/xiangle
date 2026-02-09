## 广告位自动化管理工具 - 前端原型

这是一个**纯前端的演示网站**，用于配合你的 Python 自动化工具（广告联盟建位 + TopOn API 填充）。

- 不依赖 Node / npm，适合零基础用户。
- 可以直接在本地双击 `index.html` 打开查看。
- 将来如果需要部署到云服务器，只要把整个 `frontend` 目录作为静态网站部署即可。

### 目录结构

- `index.html`：前端入口页面（单页应用）
- `styles.css`：页面样式
- `main.js`：页面逻辑（目前使用浏览器内存 + localStorage 存数据）
- `README_frontend.md`：当前说明文件

### 如何本地运行

1. 确保你有一个现代浏览器（Chrome / Edge / Firefox 等）。
2. 打开本项目目录中的 `frontend` 文件夹。
3. **直接双击 `index.html`**，就会在浏览器中打开前端页面。

> 说明：因为目前所有数据都在浏览器端内存和 localStorage 中，不会真的请求 TopOn 或广告联盟，也不会调用你的 Python 代码，仅作为界面和流程的演示。

### 页面说明

- **仪表盘**：展示应用数、广告位数、最近任务等（从当前浏览器数据计算）。
- **应用与广告位**：
  - 左侧应用列表：可以新增 / 编辑 / 删除游戏应用（包括名称、平台、TopOn `app_id` 等）。
  - 右侧广告位：为某个应用配置具体广告位（名称、广告样式、在广告联盟中的命名规则/备注、是否启用）。
- **任务执行**：
  - 选择应用和广告位，选择执行模式（仅 TopOn / 仅广告联盟 / 全流程），创建任务。
  - 任务目前是前端“伪执行”，会模拟从“执行中”变为“成功”，并写入示例日志。
- **系统配置**：
  - 录入 TopOn Publisher Key、Open API 域名、广告联盟后台登录地址等信息。
  - 目前仅保存在浏览器 localStorage 中，不做真实联网测试。

### 与 FastAPI 后端对接（已实现）

前端已默认连接后端：在 `main.js` 顶部设置 `const API_BASE = "http://localhost:8000"`。

- **先启动后端**：在项目根目录执行 `uvicorn backend:app --reload --port 8000`。
- **再打开前端**：用浏览器打开 `frontend/index.html`（或通过任意方式访问该页面）。
- 若后端未启动，前端会提示“未连接到后端”并回退为使用本地 localStorage 演示数据。

接口与字段约定：

- 应用：`GET/POST /api/apps`，`PUT /api/apps/{id}`，`DELETE /api/apps/{id}`（请求体使用 snake_case：`topon_app_id`, `channel`）。
- 广告位：`GET /api/placements`，`GET /api/apps/{id}/placements`，`POST /api/apps/{id}/placements`，`PUT/DELETE /api/placements/{id}`（`rule_remark`, `ad_network_count`）。
- 任务：`POST /api/tasks`（`app_id`, `mode`, `placement_ids`），`GET /api/tasks`，`GET /api/tasks/{id}`。
- 系统配置：`GET/POST /api/settings`，`POST /api/settings/test`。

如需仅使用本地演示、不请求后端，将 `API_BASE` 改为 `""` 即可。

