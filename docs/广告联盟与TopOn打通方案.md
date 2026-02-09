# 广告联盟 ID 与 TopOn 打通方案

## 一、整体流程

```
┌─────────────────┐    ① 创建广告位     ┌──────────────────┐    ② 添加广告源并绑定   ┌─────────────┐
│  广告联盟后台    │ ──────────────────► │ 拿到 广告位 ID   │ ─────────────────────► │   TopOn     │
│ (vivo/小米/…)   │     (API 或 Selenium) │ (slot_id / unit_id)│   TopOn Adsource API  │ placement   │
└─────────────────┘                      └──────────────────┘     (v3/units)        └─────────────┘
                                                                          │
                                                                          │ ③ 已在前面步骤完成
                                                               ┌─────────▼─────────┐
                                                               │ 本系统 TopOn 建位  │
                                                               │ (deal_placement)  │
                                                               └───────────────────┘
```

- **已实现**：
  1. 本系统 → TopOn `deal_placement` 创建广告位，得到 `placement_id`。
  2. **广告联盟侧（小米）**：Selenium 在米盟后台建位，拿到广告位 ID（32 位 unit_id）。
  3. **回填 TopOn**：在 **full 模式**下，小米建位成功后自动调用 TopOn **Adsource API (v3)**（`POST /v3/units`），为每个 TopOn 广告位添加广告源，`adsource_token` 填入米盟的 `app_id`、`app_name`、`unit_id`，完成「小米广告位 ID ↔ TopOn placement」绑定。需在系统配置-小米渠道中填写 **TopOn 小米 Network ID**、**米盟 APP ID**、**米盟 应用名称**。  
  **已实现**：创建广告源成功后会自动调用 TopOn 聚合管理接口，将广告源绑定到该广告位的「默认分组」并设置排序价格（第 1 个为 1，第 2 个为 2…）、启用，无需在后台手动添加。

## 二、TopOn 回填（广告源 API）

- **文档**：https://help.toponad.com/docs/Adsource-API-v3  
- **创建广告源**：`POST https://api.toponad.net/v3/units`（注意：当前对接用 `openapi.toponad.com` 时，若该接口在 api.toponad.net，需与 Placement API 一致，按实际文档选择域名）。  
- **必填**：
  - `placement_id`：本系统在 TopOn 已创建的广告位 ID（如 `b1h4eqdfukmj3m`）。
  - `items[].network_id`：TopOn 后台该广告联盟对应的 **Network ID**（如 vivo、穿山甲、小米各自一个数字 ID，需在 TopOn 文档或后台查）。
  - `items[].name`：广告源名称（可自定义，便于区分）。
  - `items[].type`：2=常规广告源。
  - `items[].adsource_token`：第三方参数，例如：
    - vivo：一般包含 `app_id`、`slot_id` 等（具体见 TopOn「三方广告平台详细参数」）。
    - 穿山甲(CSJ)：示例中有 `app_id`、`slot_id`、`personalized_template` 等。

拿到广告联盟的 **slot_id / unit_id** 后，在任务执行「全流程」或「仅广告联盟建位」里调用上述 API，即可把广告联盟 ID 与 TopOn 打通。

## 三、广告联盟侧：拿广告位 ID 的两种方式

### 方式 A：该联盟有开放 API（推荐）

- 若 vivo / 小米 / OPPO 等提供「创建广告位」或「查询广告位」的 Open API，可直接在本系统后端用 `requests` 调其接口：
  - 创建广告位 → 返回 **广告位 ID**；
  - 再拿该 ID 调 TopOn Adsource API 回填。
- **需要你提供**：具体是哪家广告联盟（vivo / 小米 / 其他）、是否有官方 API 文档或链接，便于按文档实现。

### 方式 B：无 API，用 Selenium 自动化

- 在系统配置里已预留 **广告联盟后台登录地址**、**登录账号**（密码建议用环境变量，不落库）。
- 流程设想：
  1. 用 Selenium 打开登录页，填账号密码登录。
  2. 进入「创建广告位」或对应菜单，按「广告联盟命名规则/备注」生成名称，选择广告样式（与 TopOn 一致：激励/插屏/Banner 等）。
  3. 提交后从页面或接口响应中解析出新建的 **广告位 ID**。
  4. 将该 ID 与当前任务、TopOn `placement_id` 一起传给后端，后端再调 TopOn Adsource API 完成绑定。
- **注意**：每家联盟后台页面结构不同，需要针对该联盟单独写一套操作步骤（选择器、点击顺序、解析 ID 的方式）。

## 四、建议实施顺序

| 步骤 | 内容 | 说明 |
|------|------|------|
| 1 | 确定先对接的广告联盟 | 例如：先做 vivo 或小米，把一条链路跑通。 |
| 2 | 查该联盟是否提供 Open API | 若有，优先用 API 建位并拿 ID，再实现「仅广告联盟建位」模式。 |
| 3 | 实现「仅广告联盟建位」模式 | 后端在 `mode=adnetwork-only` 时只调广告联盟（API 或 Selenium），把拿到的 ID 写入任务日志或本系统广告位扩展字段，便于下一步回填。 |
| 4 | 实现 TopOn 广告源回填 | 在 `ad_id_auto.py` 或新模块中封装 TopOn **v3/units** 的签名与 POST，根据 placement_id + network_id + 广告联盟 ID 调用，完成「广告联盟 ID ↔ TopOn」打通。 |
| 5 | 实现「全流程」模式 | `mode=full` 时：先 TopOn 建位 → 再广告联盟建位 → 再 TopOn 添加广告源并写入 adsource_token。 |

## 五、需要你补充的信息

1. **先做哪家广告联盟？**（vivo / 小米 / OPPO / 其他）  
2. **该联盟是否有「创建广告位」或管理广告位的 Open API？** 若有，请提供文档链接或接口说明（URL、鉴权、请求体示例）。  
3. **TopOn 后台里该联盟的 Network 名称或 ID**（在 TopOn 广告平台/广告源管理里可查，用于 `network_id`）。  

把以上三点发给我后，可以按你选的联盟和方式（API 或 Selenium）从「仅广告联盟建位」或「全流程」中的一步开始写具体代码（接口封装、任务模式分支、回填逻辑等）。

---

## 六、小米渠道（已实现 Selenium 自动化）

- **模块**：`ad_network_xiaomi.py`，依赖 `selenium`、`webdriver-manager`（见 `requirements.txt`）。
- **使用方式**：
  - 在「系统配置」中填写 **广告联盟后台登录地址**（如 `https://ssp.xiaomi.com`）、**广告联盟后台登录账号**（小米账号）。
  - 密码通过 **环境变量** 传入，不写入配置：`AD_NETWORK_PASSWORD` 或 `XIAOMI_AD_PASSWORD`。
- **任务模式**：创建任务时选择「仅广告联盟建位」或「全流程」，且应用的 **渠道** 为「小米」时，后端会调用 `create_placements_xiaomi` 在米盟后台自动创建广告位，执行结果与新建的广告位 ID 会写入任务日志。
