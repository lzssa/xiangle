# 广告位自动化工具 - FastAPI 后端

## 安装与运行

1. 进入项目目录：
   ```bash
   cd "Workflow Agent"
   ```

2. 安装依赖（建议使用虚拟环境）：
   ```bash
   pip install -r requirements.txt
   ```

3. 启动后端：
   ```bash
   uvicorn backend:app --reload --port 8000
   ```

4. 浏览器访问：
   - API 文档：http://localhost:8000/docs
   - 健康检查：http://localhost:8000/health

## API 说明

- **应用**：`GET/POST /api/apps`，`GET/PUT/DELETE /api/apps/{id}`
- **广告位**：`GET /api/apps/{id}/placements`，`POST /api/apps/{id}/placements`，`PUT/DELETE /api/placements/{id}`
- **任务**：`POST /api/tasks`（创建），`GET /api/tasks`、`GET /api/tasks/{id}`
- **系统配置**：`GET/POST /api/settings`，`POST /api/settings/test`

请求体使用 **snake_case**（如 `topon_app_id`、`rule_remark`、`ad_network_count`）。前端若使用 camelCase，在请求前需做字段转换。

## 下一步

- 在 `POST /api/tasks` 中接入 `ad_id_auto.py` 的 TopOn 创建广告位逻辑。
- 接入 Selenium 自动登录广告联盟并创建广告位，再将 ID 回填 TopOn。
