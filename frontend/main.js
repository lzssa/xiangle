// ============================================================
// 前端状态 + 与 FastAPI 后端对接
// 设置 API_BASE 后使用后端接口，否则使用 localStorage 演示。
// ============================================================

/** 后端地址：同一端口打开页面时用空（同源），否则用 localhost:8000 */
const API_BASE =
  typeof window !== "undefined" &&
  window.location.port === "8000" &&
  (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1")
    ? ""
    : "http://localhost:8000";

/**
 * 整体应用状态（内存中的“数据库”）
 */
const appState = {
  apps: [],
  placements: [],
  tasks: [],
  settings: {
    toponKey: "",
    toponSecret: "",
    toponBaseUrl: "https://openapi.toponad.com",
    toponV3BaseUrl: "",
    adnetworkUrl: "",
    adnetworkUsername: "",
    adnetworkChannels: {
      xiaomi: { loginUrl: "", accounts: [] },
      oppo: { loginUrl: "", accounts: [] },
      vivo: { loginUrl: "", accounts: [] },
    },
  },
};

const STORAGE_KEY = "ad_auto_tool_state_v1";
const TASK_FORM_STATE_KEY = "ad_auto_task_form_selection_v1";

function getTaskFormState() {
  try {
    const raw = window.localStorage.getItem(TASK_FORM_STATE_KEY);
    if (!raw) return null;
    const o = JSON.parse(raw);
    return o && typeof o === "object" ? o : null;
  } catch (e) {
    return null;
  }
}

function saveTaskFormState() {
  const appSelect = document.getElementById("task-app-select");
  const modeSelect = document.getElementById("task-mode-select");
  const placementCheckboxGroup = document.getElementById("task-placement-checkboxes");
  const showBrowserEl = document.getElementById("task-show-browser");
  if (!appSelect) return;
  const placementIds = [];
  if (placementCheckboxGroup) {
    placementCheckboxGroup.querySelectorAll("input[type=checkbox]").forEach((cb) => {
      if (cb.checked) placementIds.push(cb.value);
    });
  }
  const state = {
    appId: (appSelect.value || "").trim() || null,
    mode: (modeSelect && modeSelect.value) ? modeSelect.value : "full",
    placementIds,
    showBrowser: !!(showBrowserEl && showBrowserEl.checked),
  };
  try {
    window.localStorage.setItem(TASK_FORM_STATE_KEY, JSON.stringify(state));
  } catch (e) {}
}

// ---------- 后端 API 请求封装（snake_case <-> camelCase 由调用方转换） ----------

async function apiGet(path) {
  const res = await fetch(API_BASE + path);
  if (!res.ok) throw new Error(res.status + " " + (await res.text()));
  return res.json();
}

async function apiPost(path, body) {
  const res = await fetch(API_BASE + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(res.status + " " + (await res.text()));
  return res.json();
}

async function apiPut(path, body) {
  const res = await fetch(API_BASE + path, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(res.status + " " + (await res.text()));
  return res.json();
}

async function apiDelete(path) {
  const res = await fetch(API_BASE + path, { method: "DELETE" });
  if (!res.ok) throw new Error(res.status + " " + (await res.text()));
  return res.status === 200 ? res.json().catch(() => ({})) : {};
}

// ---------- 后端返回 snake_case -> 前端 camelCase ----------

function appFromApi(a) {
  return {
    id: a.id,
    name: a.name,
    toponAppId: a.topon_app_id || "",
    channel: a.channel || "xiaomi",
    publisherEntity: a.publisher_entity || "",
    xiaomiToponNetworkId: a.xiaomi_topon_network_id != null ? a.xiaomi_topon_network_id : 0,
    xiaomiAppId: a.xiaomi_app_id || "",
    xiaomiAppName: a.xiaomi_app_name || "",
    packageName: a.package_name || "",
    platform: a.platform != null ? a.platform : 1,
    storeOnSale: a.store_on_sale != null ? a.store_on_sale : 1,
    storeUrl: a.store_url || "",
    category: a.category || "Game",
    subCategory: a.sub_category || "Casual",
    screenOrientation: a.screen_orientation != null ? a.screen_orientation : 3,
    coppa: a.coppa != null ? a.coppa : 1,
    ccpa: a.ccpa != null ? a.ccpa : 1,
    vivoMediaId: a.vivo_media_id || "",
  };
}

function placementFromApi(p) {
  return {
    id: p.id,
    appId: p.app_id,
    name: p.name,
    adformat: p.adformat,
    ruleRemark: p.rule_remark || "",
    adNetworkCount: p.ad_network_count ?? 1,
    enabled: p.enabled !== false,
    adNetworkUnits: (p.ad_network_units || []).map((u) => ({
      unitId: u.unit_id || "",
      backfilled: !!u.backfilled,
      toponPlacementId: u.topon_placement_id || "",
    })),
    lastToponPlacementId: p.last_topon_placement_id || "",
    xiaomiSpecificType: p.xiaomi_specific_type || "",
    xiaomiScreenOrientation: p.xiaomi_screen_orientation || "",
    vivoDisplayOrientation: p.vivo_display_orientation != null ? p.vivo_display_orientation : 1,
    vivoInterstitialMaterial: (p.vivo_interstitial_material || "half").toLowerCase(),
    vivoNativeRenderType: p.vivo_native_render_type != null ? p.vivo_native_render_type : 1,
    vivoNativeRenderStyles: (p.vivo_native_render_styles || "").trim(),
    vivoBannerStyles: (p.vivo_banner_styles || "").trim(),
  };
}

/** 按广告样式返回小米联盟「具体类型」选项（文案与联盟后台一致） */
function getXiaomiSpecificTypeOptions(adformat) {
  const map = {
    banner: ["宽版1080*314", "窄版1080*180"],
    interstitial: ["半屏插屏", "全屏视频插屏"],
    rewarded_video: ["激励视频-竖版", "激励视频-横版"],
    splash: ["开屏"],
    native: [
      "左文右图(带标题)",
      "左图右文(带标题A版)",
      "左图右文(带标题B版)",
      "上图下文(大图)",
      "上文下图(组图)",
      "icon样式(悬浮球)",
      "icon样式A版",
      "icon样式B版",
    ],
  };
  return map[adformat] || [];
}

function taskFromApi(t) {
  return {
    id: t.id,
    appId: t.app_id,
    appName: t.app_name,
    mode: t.mode,
    placementIds: t.placement_ids || [],
    status: t.status,
    createdAt: t.created_at,
    log: t.log || "",
  };
}

function settingsFromApi(s) {
  if (!s || typeof s !== "object") s = {};
  const channels = s.adnetwork_channels && typeof s.adnetwork_channels === "object" ? s.adnetwork_channels : {};
  const defaultCh = () => ({ loginUrl: "", accounts: [] });
  const norm = (ch) => {
    if (!ch || typeof ch !== "object") return defaultCh();
    const url = (ch.login_url != null && ch.login_url !== "") ? String(ch.login_url) : (ch.loginUrl != null && ch.loginUrl !== "") ? String(ch.loginUrl) : "";
    const arr = Array.isArray(ch.accounts) ? ch.accounts : [];
    const accounts = arr.map((a) => ({
      id: (a && a.id) ? String(a.id) : "id-" + Math.random().toString(36).slice(2, 10),
      name: (a && a.name != null) ? String(a.name) : "",
      username: (a && a.username != null) ? String(a.username) : "",
      password: (a && a.password != null) ? String(a.password) : "",
    }));
        return { loginUrl: url, accounts };
  };
  const adnetworkChannels = {
    xiaomi: norm(channels.xiaomi),
    oppo: norm(channels.oppo),
    vivo: norm(channels.vivo),
  };
  const oldUrl = s.adnetwork_url != null ? String(s.adnetwork_url).trim() : "";
  const oldUser = s.adnetwork_username != null ? String(s.adnetwork_username).trim() : "";
  if ((oldUrl || oldUser) && !(channels.xiaomi && (channels.xiaomi.login_url || channels.xiaomi.loginUrl))) {
    adnetworkChannels.xiaomi = {
      loginUrl: oldUrl,
      accounts: oldUser ? [{ id: "id-" + Math.random().toString(36).slice(2, 10), name: "默认", username: oldUser }] : [],
    };
  }
  return {
    toponKey: (s.topon_key != null) ? String(s.topon_key) : "",
    toponSecret: (s.topon_secret != null) ? String(s.topon_secret) : "",
    toponBaseUrl: (s.topon_base_url != null && s.topon_base_url !== "") ? String(s.topon_base_url) : "https://openapi.toponad.com",
    toponV3BaseUrl: (s.topon_v3_base_url != null) ? String(s.topon_v3_base_url).trim() : "",
    adnetworkUrl: (s.adnetwork_url != null) ? String(s.adnetwork_url) : "",
    adnetworkUsername: (s.adnetwork_username != null) ? String(s.adnetwork_username) : "",
    adnetworkChannels,
  };
}

/** 从后端加载全部数据到 appState，成功返回 true。带超时与 AbortController，避免请求挂起导致页面一直打转。 */
async function loadStateFromApi(timeoutMs) {
  const ms = timeoutMs || 8000;
  const ac = new AbortController();
  const id = setTimeout(() => ac.abort(), ms);
  const opts = { signal: ac.signal };
  try {
    const [apps, placements, tasks, settings] = await Promise.all([
      fetch(API_BASE + "/api/apps", opts).then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status + " " + (r.statusText || ""))))),
      fetch(API_BASE + "/api/placements", opts).then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status + " " + (r.statusText || ""))))),
      fetch(API_BASE + "/api/tasks", opts).then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status + " " + (r.statusText || ""))))),
      fetch(API_BASE + "/api/settings", opts).then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status + " " + (r.statusText || ""))))),
    ]);
    clearTimeout(id);
    appState.apps = (apps || []).map(appFromApi);
    appState.placements = (placements || []).map(placementFromApi);
    appState.tasks = (tasks || []).map(taskFromApi);
    appState.settings = settingsFromApi(settings || {});
    return true;
  } catch (e) {
    clearTimeout(id);
    throw e;
  }
}

function loadStateFromStorage() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return;
    const data = JSON.parse(raw);
    if (data.apps) appState.apps = data.apps;
    if (data.placements) appState.placements = data.placements;
    if (data.tasks) appState.tasks = data.tasks;
    if (data.settings && typeof data.settings === "object") {
      const merged = { ...appState.settings, ...data.settings };
      if (!merged.adnetworkChannels || typeof merged.adnetworkChannels !== "object") {
        merged.adnetworkChannels = {
          xiaomi: { loginUrl: "", accounts: [] },
          oppo: { loginUrl: "", accounts: [] },
          vivo: { loginUrl: "", accounts: [] },
        };
      }
      ["xiaomi", "oppo", "vivo"].forEach((k) => {
        if (!merged.adnetworkChannels[k] || typeof merged.adnetworkChannels[k] !== "object") {
          merged.adnetworkChannels[k] = { loginUrl: "", accounts: [] };
        }
        if (!Array.isArray(merged.adnetworkChannels[k].accounts)) merged.adnetworkChannels[k].accounts = [];
      });
      appState.settings = merged;
    }
  } catch (e) {
    console.warn("加载本地数据失败，仅使用内存数据。", e);
  }
}

function saveStateToStorage() {
  try {
    const data = {
      apps: appState.apps,
      placements: appState.placements,
      tasks: appState.tasks,
      settings: appState.settings,
    };
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
  } catch (e) {
    console.warn("保存数据到本地失败。", e);
  }
}

// ============================================================
// 工具函数
// ============================================================

function uuid() {
  return "id-" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
}

function formatTime(ts) {
  const d = new Date(ts);
  const pad = (n) => (n < 10 ? "0" + n : "" + n);
  return (
    d.getFullYear() +
    "-" +
    pad(d.getMonth() + 1) +
    "-" +
    pad(d.getDate()) +
    " " +
    pad(d.getHours()) +
    ":" +
    pad(d.getMinutes()) +
    ":" +
    pad(d.getSeconds())
  );
}

function showToast(message) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = message;
  el.classList.remove("hidden");
  setTimeout(() => {
    el.classList.add("hidden");
  }, 2500);
}

// 渠道显示名称
function renderChannelLabel(app) {
  const channel = app.channel || app.platform || "android";
  switch (channel) {
    case "xiaomi":
      return "小米";
    case "vivo":
      return "vivo";
    case "huawei":
      return "华为";
    case "oppo":
      return "OPPO";
    case "ios":
      return "iOS";
    case "android":
    default:
      return "Android";
  }
}

function renderAppLabel(app) {
  return `${app.name}（${renderChannelLabel(app)}）`;
}

// ============================================================
// 视图切换（仪表盘 / 应用与广告位 / 任务执行 / 系统配置）
// ============================================================

function setupNavigation() {
  const sidebarItems = document.querySelectorAll(".sidebar li");
  const views = document.querySelectorAll(".view");

  sidebarItems.forEach((item) => {
    item.addEventListener("click", () => {
      const viewName = item.getAttribute("data-view");
      // 高亮导航
      sidebarItems.forEach((i) => i.classList.remove("active"));
      item.classList.add("active");
      // 显示对应视图
      views.forEach((v) => {
        if (v.id === `view-${viewName}`) {
          v.classList.add("active");
        } else {
          v.classList.remove("active");
        }
      });

      // 每次切换到某个视图时，刷新该视图的数据展示
      if (viewName === "dashboard") {
        renderDashboard();
      } else if (viewName === "apps") {
        renderAppsAndPlacements();
      } else if (viewName === "tasks") {
        renderTaskFormAndTable();
      } else if (viewName === "settings") {
        renderSettingsForm();
      }
    });
  });

  // 仪表盘上的快捷按钮
  const btnGoCreateApp = document.getElementById("btn-go-create-app");
  if (btnGoCreateApp) {
    btnGoCreateApp.addEventListener("click", () => {
      // 切换到“应用与广告位”视图
      const targetItem = document.querySelector('.sidebar li[data-view="apps"]');
      if (targetItem) targetItem.click();
      // 并弹出应用表单
      openAppFormModal();
    });
  }

  const btnQuickRun = document.getElementById("btn-quick-run");
  if (btnQuickRun) {
    btnQuickRun.addEventListener("click", () => {
      showToast("这里只做演示，真实执行请在“任务执行”页面创建任务。");
    });
  }
}

// ============================================================
// 仪表盘渲染
// ============================================================

function renderDashboard() {
  const appCountEl = document.getElementById("stat-app-count");
  const placementCountEl = document.getElementById("stat-placement-count");
  const taskSummaryEl = document.getElementById("stat-task-summary");
  const taskTableBody = document.querySelector("#dashboard-task-table tbody");

  const appCount = appState.apps.length;
  const placementCount = appState.placements.length;
  let successCount = 0;
  let failedCount = 0;
  appState.tasks.forEach((t) => {
    if (t.status === "success") successCount++;
    if (t.status === "failed") failedCount++;
  });

  if (appCountEl) appCountEl.textContent = String(appCount);
  if (placementCountEl) placementCountEl.textContent = String(placementCount);
  if (taskSummaryEl) taskSummaryEl.textContent = `${successCount} / ${failedCount}`;

  if (taskTableBody) {
    taskTableBody.innerHTML = "";
    // 只取最近 5 条任务
    const latestTasks = [...appState.tasks]
      .sort((a, b) => b.createdAt - a.createdAt)
      .slice(0, 5);
    latestTasks.forEach((task) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${task.id}</td>
        <td>${task.appName}</td>
        <td>${task.mode}</td>
        <td>${renderStatusPill(task.status)}</td>
        <td>${formatTime(task.createdAt)}</td>
      `;
      taskTableBody.appendChild(tr);
    });
  }
}

function renderStatusPill(status) {
  let label = "";
  let cls = "";
  let spinner = "";
  switch (status) {
    case "pending":
      label = "排队中";
      cls = "status-pending";
      break;
    case "running":
      spinner = '<span class="task-status-spinner" aria-hidden="true"></span>';
      label = "执行中";
      cls = "status-running";
      break;
    case "success":
      label = "成功";
      cls = "status-success";
      break;
    case "failed":
      label = "失败";
      cls = "status-failed";
      break;
    case "cancelled":
      label = "已取消";
      cls = "status-cancelled";
      break;
    default:
      label = status || "未知";
      cls = "status-pending";
  }
  return `<span class="status-pill ${cls}">${spinner}${label}</span>`;
}

// ============================================================
// 应用与广告位管理视图
// ============================================================

let currentAppId = null;

function renderAppsAndPlacements() {
  const appListEl = document.getElementById("app-list");
  const placementTitleEl = document.getElementById("placement-panel-title");
  const placementTableBody = document.querySelector("#placement-table tbody");
  const btnAddPlacement = document.getElementById("btn-add-placement");
  const filterInput = document.getElementById("app-filter-input");

  if (!appListEl || !placementTableBody || !placementTitleEl || !btnAddPlacement) return;

  const keyword = filterInput ? filterInput.value.trim().toLowerCase() : "";
  const appsToRender = appState.apps.filter((app) =>
    !keyword || app.name.toLowerCase().includes(keyword)
  );

  // 渲染应用列表
  appListEl.innerHTML = "";
  appsToRender.forEach((app) => {
    const li = document.createElement("li");
    li.className = "app-item" + (app.id === currentAppId ? " active" : "");
    li.dataset.appId = app.id;

    const nameSpan = document.createElement("span");
    nameSpan.className = "app-item-name";
    nameSpan.textContent = app.name;

    const platformSpan = document.createElement("span");
    platformSpan.className = "app-item-platform";
    platformSpan.textContent = renderChannelLabel(app);

    const leftPart = document.createElement("div");
    leftPart.appendChild(nameSpan);
    leftPart.appendChild(platformSpan);

    const actionsDiv = document.createElement("div");
    actionsDiv.className = "app-item-actions";
    const editBtn = document.createElement("button");
    editBtn.textContent = "编辑";
    editBtn.className = "secondary";
    editBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      openAppFormModal(app);
    });
    const delBtn = document.createElement("button");
    delBtn.textContent = "删除";
    delBtn.className = "secondary";
    delBtn.style.marginLeft = "4px";
    delBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      if (confirm(`确定要删除应用「${app.name}」及其所有广告位配置吗？`)) {
        deleteApp(app.id);
      }
    });
    actionsDiv.appendChild(editBtn);
    actionsDiv.appendChild(delBtn);

    li.appendChild(leftPart);
    li.appendChild(actionsDiv);

    li.addEventListener("click", () => {
      currentAppId = app.id;
      renderAppsAndPlacements();
    });

    appListEl.appendChild(li);
  });

  // 没有选中应用时，禁用“新增广告位”
  if (!currentAppId) {
    placementTitleEl.textContent = "请选择左侧的应用";
    btnAddPlacement.disabled = true;
  } else {
    const currentApp = appState.apps.find((a) => a.id === currentAppId);
    placementTitleEl.textContent = currentApp
      ? `应用：${currentApp.name}（${renderChannelLabel(currentApp)}）`
      : "未找到应用";
    btnAddPlacement.disabled = false;
  }

  btnAddPlacement.onclick = () => {
    if (!currentAppId) return;
    openPlacementFormModal(null, currentAppId);
  };

  const btnAddApp = document.getElementById("btn-add-app");
  if (btnAddApp) {
    btnAddApp.onclick = () => openAppFormModal();
  }

  // 绑定筛选框事件
  if (filterInput && !filterInput._bound) {
    filterInput.addEventListener("input", () => {
      renderAppsAndPlacements();
    });
    filterInput._bound = true;
  }

  // 渲染广告位表格
  placementTableBody.innerHTML = "";
  if (!currentAppId) return;

  const currentPlacements = appState.placements.filter((p) => p.appId === currentAppId);
  currentPlacements.forEach((p) => {
    const tr = document.createElement("tr");
    const tdCount = document.createElement("td");
    tdCount.className = "placement-alliance-ids-cell";
    const units = p.adNetworkUnits || [];
    const toponPlacementId = (p.lastToponPlacementId || "").trim() || (units[0] && (units[0].toponPlacementId || "").trim()) || "";
    if (units.length === 0 && !toponPlacementId) {
      tdCount.textContent = typeof p.adNetworkCount === "number" ? String(p.adNetworkCount) : "—";
    } else {
      const frag = document.createDocumentFragment();
      if (toponPlacementId) {
        const toponLine = document.createElement("div");
        toponLine.className = "placement-topon-id-row";
        const label = document.createElement("span");
        label.className = "placement-topon-label";
        label.textContent = "Topon 广告位";
        const code = document.createElement("code");
        code.className = "placement-unit-id";
        code.title = toponPlacementId;
        code.textContent = toponPlacementId;
        toponLine.appendChild(label);
        toponLine.appendChild(code);
        frag.appendChild(toponLine);
      }
      units.forEach((u, idx) => {
        const shortId = (u.unitId || "").slice(-8) || u.unitId || "—";
        const line = document.createElement("div");
        line.className = "placement-unit-row";
        const statusClass = u.backfilled ? "placement-unit-status filled" : "placement-unit-status unfilled";
        line.innerHTML = `<code class="placement-unit-id" title="${(u.unitId || "").replace(/"/g, "&quot;")}">${shortId}</code><span class="${statusClass}">${u.backfilled ? "已回填" : "未回填"}</span>`;
        frag.appendChild(line);
        if (!u.backfilled && (u.toponPlacementId || p.lastToponPlacementId)) {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "secondary placement-backfill-btn";
          btn.textContent = "手动回填";
          btn.addEventListener("click", async () => {
            const placementId = (u.toponPlacementId || p.lastToponPlacementId || "").trim();
            if (!placementId) {
              showToast("该广告位暂无 TopOn placement_id，请先执行「仅创建 TopOn 广告位」或全流程任务。");
              return;
            }
            btn.disabled = true;
            btn.textContent = "回填中…";
            try {
              const res = await apiPost("/api/test-adsource-callback", {
                app_id: currentAppId,
                placement_id: placementId,
                unit_id: u.unitId || "",
              });
              if (res.ok) {
                showToast("回填成功");
                await loadStateFromApi();
                renderAppsAndPlacements();
              } else {
                showToast("回填失败：" + (res.log || "").slice(0, 80), true);
              }
            } catch (err) {
              showToast("请求失败：" + (err.message || "").slice(0, 60), true);
            } finally {
              btn.disabled = false;
              btn.textContent = "手动回填";
            }
          });
          line.appendChild(btn);
        }
      });
      tdCount.appendChild(frag);
    }
    tr.innerHTML = `
      <td>${p.name}</td>
      <td>${renderAdFormat(p.adformat)}</td>
      <td>${p.ruleRemark || ""}</td>
      <td></td>
      <td>${p.enabled ? "是" : "否"}</td>
      <td>
        <button class="secondary btn-edit-placement" data-id="${p.id}">编辑</button>
        <button class="secondary btn-del-placement" data-id="${p.id}" style="margin-left:4px;">删除</button>
      </td>
    `;
    tr.replaceChild(tdCount, tr.children[3]);
    placementTableBody.appendChild(tr);
  });

  // 操作按钮事件
  placementTableBody.querySelectorAll(".btn-edit-placement").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-id");
      const placement = appState.placements.find((p) => p.id === id);
      if (placement) {
        openPlacementFormModal(placement, placement.appId);
      }
    });
  });

  placementTableBody.querySelectorAll(".btn-del-placement").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-id");
      const placement = appState.placements.find((p) => p.id === id);
      if (placement && confirm(`确定删除广告位「${placement.name}」吗？`)) {
        deletePlacement(id);
      }
    });
  });
}

function renderAdFormat(adformat) {
  switch (adformat) {
    case "banner":
      return "横幅（banner）";
    case "interstitial":
      return "插屏（interstitial）";
    case "rewarded_video":
      return "激励视频（rewarded_video）";
    case "splash":
      return "开屏（splash）";
    case "native":
      return "原生（native）";
    default:
      return adformat || "未知";
  }
}

// ============================================================
let editingApp = null;
let editingPlacement = null;
let editingPlacementAppId = null;

function openAppFormModal(existingApp) {
  editingApp = existingApp || null;
  const modal = document.getElementById("app-modal");
  const titleEl = document.getElementById("app-modal-title");
  const nameInput = document.getElementById("app-name-input");
  const toponInput = document.getElementById("app-topon-id-input");
  const packageNameInput = document.getElementById("app-package-name-input");
  const publisherEntityInput = document.getElementById("app-publisher-entity-input");
  const xiaomiNetworkIdInput = document.getElementById("app-xiaomi-network-id");
  const xiaomiAppIdInput = document.getElementById("app-xiaomi-app-id");
  const xiaomiAppNameInput = document.getElementById("app-xiaomi-app-name");
  const storeUrlInput = document.getElementById("app-store-url-input");
  const categoryInput = document.getElementById("app-category-input");
  const subCategoryInput = document.getElementById("app-sub-category-input");
  const channelRadios = document.querySelectorAll('input[name="app-channel"]');
  const platformRadios = document.querySelectorAll('input[name="app-platform"]');
  const storeOnSaleRadios = document.querySelectorAll('input[name="app-store-on-sale"]');
  const screenOrientationRadios = document.querySelectorAll('input[name="app-screen-orientation"]');

  if (!modal || !titleEl || !nameInput || !toponInput || channelRadios.length === 0) return;

  if (editingApp) {
    titleEl.textContent = "编辑应用";
    nameInput.value = editingApp.name || "";
    toponInput.value = editingApp.toponAppId || "";
    if (packageNameInput) packageNameInput.value = editingApp.packageName || "";
    if (publisherEntityInput) publisherEntityInput.value = editingApp.publisherEntity || "";
    if (xiaomiNetworkIdInput) xiaomiNetworkIdInput.value = editingApp.xiaomiToponNetworkId != null ? editingApp.xiaomiToponNetworkId : "";
    if (xiaomiAppIdInput) xiaomiAppIdInput.value = editingApp.xiaomiAppId || "";
    if (xiaomiAppNameInput) xiaomiAppNameInput.value = editingApp.xiaomiAppName || "";
    if (storeUrlInput) storeUrlInput.value = editingApp.storeUrl || "";
    if (categoryInput) categoryInput.value = editingApp.category || "Game";
    if (subCategoryInput) subCategoryInput.value = editingApp.subCategory || "Casual";
    const platform = editingApp.platform != null ? String(editingApp.platform) : "1";
    platformRadios.forEach((r) => { r.checked = r.value === platform; });
    const storeOnSale = editingApp.storeOnSale != null ? String(editingApp.storeOnSale) : "1";
    storeOnSaleRadios.forEach((r) => { r.checked = r.value === storeOnSale; });
    const so = editingApp.screenOrientation != null ? String(editingApp.screenOrientation) : "3";
    screenOrientationRadios.forEach((r) => { r.checked = r.value === so; });
  } else {
    titleEl.textContent = "新增应用";
    nameInput.value = "";
    toponInput.value = "";
    if (packageNameInput) packageNameInput.value = "";
    if (publisherEntityInput) publisherEntityInput.value = "";
    if (xiaomiNetworkIdInput) xiaomiNetworkIdInput.value = "";
    if (xiaomiAppIdInput) xiaomiAppIdInput.value = "";
    if (xiaomiAppNameInput) xiaomiAppNameInput.value = "";
    if (storeUrlInput) storeUrlInput.value = "";
    if (categoryInput) categoryInput.value = "Game";
    if (subCategoryInput) subCategoryInput.value = "Casual";
    platformRadios.forEach((r) => { r.checked = r.value === "1"; });
    storeOnSaleRadios.forEach((r) => { r.checked = r.value === "1"; });
    screenOrientationRadios.forEach((r) => { r.checked = r.value === "3"; });
  }

  const currentChannel = (editingApp && editingApp.channel) ? String(editingApp.channel).toLowerCase() : "xiaomi";
  channelRadios.forEach((radio) => {
    radio.checked = radio.value === currentChannel;
  });

  const vivoMediaIdDisplay = document.getElementById("app-vivo-media-id-display");
  if (vivoMediaIdDisplay) vivoMediaIdDisplay.value = (editingApp && editingApp.vivoMediaId) ? editingApp.vivoMediaId : "";

  toggleAppChannelParams(currentChannel);
  modal.classList.remove("hidden");
}

function toggleAppChannelParams(channel) {
  const ch = (channel || "").toLowerCase();
  const xiaomiBlock = document.getElementById("app-xiaomi-params-block");
  const vivoBlock = document.getElementById("app-vivo-params-block");
  if (xiaomiBlock) xiaomiBlock.classList.toggle("hidden", ch !== "xiaomi");
  if (vivoBlock) vivoBlock.classList.toggle("hidden", ch !== "vivo");
}

function closeAppFormModal() {
  const modal = document.getElementById("app-modal");
  if (modal) modal.classList.add("hidden");
}

async function deleteApp(appId) {
  if (API_BASE) {
    try {
      await apiDelete("/api/apps/" + encodeURIComponent(appId));
      await loadStateFromApi();
      if (currentAppId === appId) currentAppId = appState.apps[0] ? appState.apps[0].id : null;
      renderAppsAndPlacements();
      renderDashboard();
      renderTaskFormAndTable();
      showToast("已删除应用。");
    } catch (e) {
      showToast("删除失败：" + (e.message || "网络错误"));
    }
    return;
  }
  appState.apps = appState.apps.filter((a) => a.id !== appId);
  appState.placements = appState.placements.filter((p) => p.appId !== appId);
  if (currentAppId === appId) currentAppId = null;
  saveStateToStorage();
  renderAppsAndPlacements();
  renderDashboard();
  renderTaskFormAndTable();
}

function openPlacementFormModal(existingPlacement, appId) {
  editingPlacement = existingPlacement || null;
  editingPlacementAppId = appId || (existingPlacement && existingPlacement.appId) || currentAppId;

  const modal = document.getElementById("placement-modal");
  const titleEl = document.getElementById("placement-modal-title");
  const nameInput = document.getElementById("placement-name-input");
  const ruleInput = document.getElementById("placement-rule-input");
  const countInput = document.getElementById("placement-count-input");
  const enabledInput = document.getElementById("placement-enabled-input");
  const adformatRadios = document.querySelectorAll('input[name="placement-adformat"]');

  if (
    !modal ||
    !titleEl ||
    !nameInput ||
    !ruleInput ||
    !countInput ||
    !enabledInput ||
    adformatRadios.length === 0
  ) {
    return;
  }

  if (editingPlacement) {
    titleEl.textContent = "编辑广告位";
    nameInput.value = editingPlacement.name || "";
    ruleInput.value = editingPlacement.ruleRemark || "";
    countInput.value =
      typeof editingPlacement.adNetworkCount === "number" && editingPlacement.adNetworkCount > 0
        ? editingPlacement.adNetworkCount
        : 1;
    enabledInput.checked = editingPlacement.enabled !== false;
  } else {
    titleEl.textContent = "新增广告位";
    nameInput.value = "";
    ruleInput.value = "";
    countInput.value = 1;
    enabledInput.checked = true;
  }

  const currentAdformat = (editingPlacement && editingPlacement.adformat) || "rewarded_video";
  adformatRadios.forEach((radio) => {
    radio.checked = radio.value === currentAdformat;
  });

  const appIdForModal = editingPlacementAppId || currentAppId;
  const currentApp = appIdForModal ? appState.apps.find((a) => a.id === appIdForModal) : null;
  const isXiaomi = currentApp && (currentApp.channel || "").toLowerCase() === "xiaomi";
  const xiaomiOptsRow = document.getElementById("placement-xiaomi-options");
  const xiaomiOrientRow = document.getElementById("placement-xiaomi-orientation-row");
  const specificTypeSelect = document.getElementById("placement-xiaomi-specific-type");
  const orientationRadios = document.querySelectorAll('input[name="placement-xiaomi-orientation"]');
  if (xiaomiOptsRow && xiaomiOrientRow) {
    if (isXiaomi) {
      xiaomiOptsRow.classList.remove("hidden");
      xiaomiOrientRow.classList.remove("hidden");
      if (specificTypeSelect) {
        const options = getXiaomiSpecificTypeOptions(currentAdformat);
        specificTypeSelect.innerHTML = '<option value="">— 请选择（可选）—</option>' + options.map((t) => `<option value="${(t || "").replace(/"/g, "&quot;")}">${(t || "").replace(/</g, "&lt;")}</option>`).join("");
        const currentSpec = (editingPlacement && editingPlacement.xiaomiSpecificType) || "";
        specificTypeSelect.value = options.includes(currentSpec) ? currentSpec : (options[0] || "");
      }
      if (orientationRadios.length) {
        const orient = (editingPlacement && editingPlacement.xiaomiScreenOrientation) || "";
        orientationRadios.forEach((r) => { r.checked = r.value === orient; });
      }
    } else {
      xiaomiOptsRow.classList.add("hidden");
      xiaomiOrientRow.classList.add("hidden");
    }
  }

  const vivoInterstitialBlock = document.getElementById("placement-vivo-interstitial-block");
  const vivoInterstitialMaterialRow = document.getElementById("placement-vivo-interstitial-material-row");
  const vivoNativeBlock = document.getElementById("placement-vivo-native-block");
  const vivoNativeStylesRow = document.getElementById("placement-vivo-native-styles-row");
  const vivoBannerBlock = document.getElementById("placement-vivo-banner-block");
  const vivoOrientationRadios = document.querySelectorAll('input[name="placement-vivo-orientation"]');
  const vivoMaterialRadios = document.querySelectorAll('input[name="placement-vivo-interstitial-material"]');
  const vivoNativeRenderRadios = document.querySelectorAll('input[name="placement-vivo-native-render"]');
  const vivoNativeStyleCheckboxes = document.querySelectorAll('input[name="placement-vivo-native-style"]');
  const vivoBannerStyleCheckboxes = document.querySelectorAll('input[name="placement-vivo-banner-style"]');
  const isInterstitial = currentAdformat === "interstitial";
  const isNative = currentAdformat === "native";
  const isBanner = currentAdformat === "banner";
  if (vivoInterstitialBlock) vivoInterstitialBlock.classList.toggle("hidden", !isInterstitial);
  if (vivoInterstitialMaterialRow) vivoInterstitialMaterialRow.classList.toggle("hidden", !isInterstitial);
  if (vivoNativeBlock) vivoNativeBlock.classList.toggle("hidden", !isNative);
  if (vivoNativeStylesRow) vivoNativeStylesRow.classList.toggle("hidden", !isNative);
  if (vivoBannerBlock) vivoBannerBlock.classList.toggle("hidden", !isBanner);
  if (isInterstitial && vivoOrientationRadios.length) {
    const vo = (editingPlacement && editingPlacement.vivoDisplayOrientation) != null ? String(editingPlacement.vivoDisplayOrientation) : "1";
    vivoOrientationRadios.forEach((r) => { r.checked = r.value === vo; });
  }
  if (isInterstitial && vivoMaterialRadios.length) {
    const vm = (editingPlacement && editingPlacement.vivoInterstitialMaterial) || "half";
    vivoMaterialRadios.forEach((r) => { r.checked = r.value === vm; });
  }
  if (isNative && vivoNativeRenderRadios.length) {
    const vn = (editingPlacement && editingPlacement.vivoNativeRenderType) != null ? String(editingPlacement.vivoNativeRenderType) : "1";
    vivoNativeRenderRadios.forEach((r) => { r.checked = r.value === vn; });
  }
  if (isNative && vivoNativeStyleCheckboxes.length) {
    const styles = ((editingPlacement && editingPlacement.vivoNativeRenderStyles) || "").split(",").map((s) => s.trim()).filter(Boolean);
    vivoNativeStyleCheckboxes.forEach((cb) => { cb.checked = styles.includes(cb.value); });
  }
  if (isBanner && vivoBannerStyleCheckboxes.length) {
    const styles = ((editingPlacement && editingPlacement.vivoBannerStyles) || "").split(",").map((s) => s.trim()).filter(Boolean);
    vivoBannerStyleCheckboxes.forEach((cb) => { cb.checked = styles.includes(cb.value); });
  }

  function syncXiaomiSpecificTypeOptions() {
    if (!isXiaomi || !specificTypeSelect) return;
    const adformat = (document.querySelector('input[name="placement-adformat"]:checked') || {}).value || "rewarded_video";
    const options = getXiaomiSpecificTypeOptions(adformat);
    const prevVal = specificTypeSelect.value;
    specificTypeSelect.innerHTML = '<option value="">— 请选择（可选）—</option>' + options.map((t) => `<option value="${(t || "").replace(/"/g, "&quot;")}">${(t || "").replace(/</g, "&lt;")}</option>`).join("");
    specificTypeSelect.value = options.includes(prevVal) ? prevVal : (options[0] || "");
  }
  function syncVivoInterstitialVisibility() {
    const adformat = (document.querySelector('input[name="placement-adformat"]:checked') || {}).value || "rewarded_video";
    if (vivoInterstitialBlock) vivoInterstitialBlock.classList.toggle("hidden", adformat !== "interstitial");
    if (vivoInterstitialMaterialRow) vivoInterstitialMaterialRow.classList.toggle("hidden", adformat !== "interstitial");
    if (vivoNativeBlock) vivoNativeBlock.classList.toggle("hidden", adformat !== "native");
    if (vivoNativeStylesRow) vivoNativeStylesRow.classList.toggle("hidden", adformat !== "native");
    if (vivoBannerBlock) vivoBannerBlock.classList.toggle("hidden", adformat !== "banner");
  }
  adformatRadios.forEach((r) => {
    r.addEventListener("change", syncXiaomiSpecificTypeOptions);
    r.addEventListener("change", syncVivoInterstitialVisibility);
  });

  modal.classList.remove("hidden");
}

function closePlacementFormModal() {
  const modal = document.getElementById("placement-modal");
  if (modal) modal.classList.add("hidden");
}

async function deletePlacement(placementId) {
  if (API_BASE) {
    try {
      await apiDelete("/api/placements/" + encodeURIComponent(placementId));
      await loadStateFromApi();
      renderAppsAndPlacements();
      renderDashboard();
      renderTaskFormAndTable();
      showToast("已删除广告位。");
    } catch (e) {
      showToast("删除失败：" + (e.message || "网络错误"));
    }
    return;
  }
  appState.placements = appState.placements.filter((p) => p.id !== placementId);
  saveStateToStorage();
  renderAppsAndPlacements();
  renderDashboard();
  renderTaskFormAndTable();
}

// ============================================================
// 任务执行视图
// ============================================================

function renderTaskFormAndTable() {
  const appSelect = document.getElementById("task-app-select");
  const placementCheckboxGroup = document.getElementById(
    "task-placement-checkboxes"
  );
  const taskTableBody = document.querySelector("#task-table tbody");

  if (!appSelect || !placementCheckboxGroup || !taskTableBody) return;

  // 填充应用下拉
  appSelect.innerHTML = "";
  if (appState.apps.length === 0) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "请先在“应用与广告位”页面新增应用";
    appSelect.appendChild(opt);
    appSelect.disabled = true;
  } else {
    appSelect.disabled = false;
    appState.apps.forEach((app) => {
      const opt = document.createElement("option");
      opt.value = app.id;
      opt.textContent = renderAppLabel(app);
      appSelect.appendChild(opt);
    });
  }

  // 恢复上次保存的选择
  const saved = getTaskFormState();
  if (saved && saved.appId && appState.apps.some((a) => a.id === saved.appId)) {
    appSelect.value = saved.appId;
  }
  // 当选择应用变化时，重新渲染可选广告位并保存
  if (!appSelect.dataset.saveBound) {
    appSelect.dataset.saveBound = "1";
    appSelect.addEventListener("change", () => {
      renderTaskPlacementOptions();
      saveTaskFormState();
    });
  }

  renderTaskPlacementOptions();

  // 恢复模式、广告位勾选、显示浏览器
  const modeSelect = document.getElementById("task-mode-select");
  const showBrowserEl = document.getElementById("task-show-browser");
  if (saved) {
    if (modeSelect && saved.mode) modeSelect.value = saved.mode;
    if (showBrowserEl) showBrowserEl.checked = !!saved.showBrowser;
    if (saved.placementIds && Array.isArray(saved.placementIds)) {
      placementCheckboxGroup.querySelectorAll("input[type=checkbox]").forEach((cb) => {
        cb.checked = saved.placementIds.indexOf(cb.value) !== -1;
      });
    }
  }
  // 模式、显示浏览器、广告位勾选变化时保存
  if (modeSelect && !modeSelect.dataset.saveBound) {
    modeSelect.dataset.saveBound = "1";
    modeSelect.addEventListener("change", saveTaskFormState);
  }
  if (showBrowserEl && !showBrowserEl.dataset.saveBound) {
    showBrowserEl.dataset.saveBound = "1";
    showBrowserEl.addEventListener("change", saveTaskFormState);
  }
  placementCheckboxGroup.querySelectorAll("input[type=checkbox]").forEach((cb) => {
    cb.addEventListener("change", saveTaskFormState);
  });

  // 渲染任务列表
  taskTableBody.innerHTML = "";
  const sortedTasks = [...appState.tasks].sort(
    (a, b) => b.createdAt - a.createdAt
  );
  sortedTasks.forEach((task) => {
    const tr = document.createElement("tr");
    const canCancel = task.status === "pending" || task.status === "running";
    tr.innerHTML = `
      <td>${task.id}</td>
      <td>${task.appName}</td>
      <td>${task.mode}</td>
      <td>${renderStatusPill(task.status)}</td>
      <td>${formatTime(task.createdAt)}</td>
      <td>
        <button class="secondary btn-task-detail" data-id="${task.id}">查看</button>
        ${canCancel ? `<button class="secondary btn-task-cancel" data-id="${task.id}">取消</button>` : ""}
      </td>
    `;
    taskTableBody.appendChild(tr);
  });

  taskTableBody.querySelectorAll(".btn-task-cancel").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-id");
      if (!id) return;
      btn.disabled = true;
      try {
        const res = await apiPost("/api/tasks/" + encodeURIComponent(id) + "/cancel", {});
        if (res && res.id) {
          showToast("已提交取消，任务将标记为已取消。");
          await loadStateFromApi();
          renderTaskFormAndTable();
        } else {
          showToast("取消失败", true);
        }
      } catch (err) {
        showToast("取消失败：" + (err.message || "").slice(0, 60), true);
      } finally {
        btn.disabled = false;
      }
    });
  });

  // 任务详情弹窗
  const modal = document.getElementById("task-detail-modal");
  const modalCloseBtn = document.getElementById("task-detail-close");
  const detailText = document.getElementById("task-detail-text");
  const btnTestAdsource = document.getElementById("btn-test-adsource-callback");
  const callbackResultEl = document.getElementById("task-detail-callback-result");
  const overridePlacementInput = document.getElementById("task-detail-override-placement-id");
  const overrideUnitInput = document.getElementById("task-detail-override-unit-id");

  function parsePlacementAndUnitIdFromLog(log) {
    if (!log || typeof log !== "string") return null;
    const re = /回填 TopOn 广告源 (\S+) <- ([0-9a-f]{32})/gi;
    let last = null;
    let m;
    while ((m = re.exec(log)) !== null) last = [m[1], m[2]];
    return last;
  }

  if (modal && modalCloseBtn && detailText) {
    modalCloseBtn.onclick = () => {
      modal.classList.add("hidden");
    };

    taskTableBody.querySelectorAll(".btn-task-detail").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-id");
        const task = appState.tasks.find((t) => t.id === id);
        if (!task) return;
        if (modal) modal.dataset.currentTaskId = id;
        detailText.textContent = task.log || "暂无详细日志。";
        const parsed = parsePlacementAndUnitIdFromLog(task.log);
        if (modal) {
          modal.dataset.placementId = parsed ? parsed[0] : "";
          modal.dataset.unitId = parsed ? parsed[1] : "";
        }
        if (overridePlacementInput) overridePlacementInput.value = parsed ? parsed[0] : "";
        if (overrideUnitInput) overrideUnitInput.value = parsed ? parsed[1] : "";
        if (callbackResultEl) callbackResultEl.textContent = "";
        modal.classList.remove("hidden");
      });
    });
  }

  if (btnTestAdsource && callbackResultEl && modal) {
    btnTestAdsource.addEventListener("click", async () => {
      const taskId = modal.dataset.currentTaskId;
      const placementId = (overridePlacementInput && overridePlacementInput.value.trim()) || (modal.dataset.placementId || "").trim();
      const unitId = (overrideUnitInput && overrideUnitInput.value.trim()) || (modal.dataset.unitId || "").trim();
      const task = appState.tasks.find((t) => t.id === taskId);
      if (!task) {
        callbackResultEl.textContent = "未找到当前任务。";
        return;
      }
      if (!placementId || !unitId) {
        callbackResultEl.textContent = "请填写 Placement ID 与小米广告位 ID，或打开含回填日志的任务以自动解析。";
        return;
      }
      callbackResultEl.textContent = "正在调用 TopOn 回填接口…";
      try {
        const res = await apiPost("/api/test-adsource-callback", {
          app_id: task.appId,
          placement_id: placementId,
          unit_id: unitId,
        });
        callbackResultEl.textContent = (res.ok ? "回填成功。\n\n" : "回填失败。\n\n") + (res.log || "");
      } catch (err) {
        callbackResultEl.textContent = "请求失败：" + (err.message || "网络错误");
      }
    });
  }

  // 绑定任务创建表单提交事件（带执行中状态，请求返回后立即刷新列表）
  const taskForm = document.getElementById("task-form");
  const btnStartTask = document.getElementById("btn-start-task");
  const btnStartTaskOriginalText = btnStartTask ? btnStartTask.textContent : "开始执行（正式环境）";
  if (taskForm) {
    taskForm.onsubmit = async (e) => {
      e.preventDefault();
      saveTaskFormState();

      if (appState.apps.length === 0) {
        alert("请先在“应用与广告位”页面新增应用。");
        return;
      }

      const appId = appSelect.value;
      const modeSelect = document.getElementById("task-mode-select");
      const mode = modeSelect ? modeSelect.value : "full";

      const selectedPlacementIds = [];
      placementCheckboxGroup
        .querySelectorAll('input[type="checkbox"]:checked')
        .forEach((cb) => selectedPlacementIds.push(cb.value));

      if (!appId) {
        alert("请选择应用。");
        return;
      }
      if (selectedPlacementIds.length === 0) {
        alert("请至少选择一个广告位。");
        return;
      }

      if ((mode === "topon-only" || mode === "full") && !confirm("将在 TopOn 正式环境创建所选广告位，是否继续？")) {
        return;
      }

      if (btnStartTask) {
        btnStartTask.disabled = true;
        btnStartTask.textContent = "提交中…";
      }
      try {
        await createTask(appId, mode, selectedPlacementIds);
      } catch (e) {
        showToast("创建任务失败：" + (e && e.message ? e.message : "请检查网络与后端"), true);
      } finally {
        if (btnStartTask) {
          btnStartTask.disabled = false;
          btnStartTask.textContent = btnStartTaskOriginalText;
        }
      }
    };
  }

  const btnSaveSelection = document.getElementById("btn-save-task-selection");
  if (btnSaveSelection) {
    btnSaveSelection.onclick = () => {
      saveTaskFormState();
      showToast("已保存当前选择");
    };
  }

  // 真实环境测试：直接调 TopOn 创建广告位并显示结果
  const btnTestTopon = document.getElementById("btn-test-topon");
  const taskDetailModal = document.getElementById("task-detail-modal");
  const taskDetailTitle = taskDetailModal ? taskDetailModal.querySelector(".modal-header h3") : null;
  const taskDetailText = document.getElementById("task-detail-text");
  if (btnTestTopon && taskDetailModal && taskDetailText) {
    btnTestTopon.onclick = async () => {
      const appId = appSelect.value;
      const selectedPlacementIds = [];
      placementCheckboxGroup
        .querySelectorAll('input[type="checkbox"]:checked')
        .forEach((cb) => selectedPlacementIds.push(cb.value));
      if (!appId) {
        alert("请先选择应用。");
        return;
      }
      if (selectedPlacementIds.length === 0) {
        alert("请至少勾选一个要测试的广告位。");
        return;
      }
      if (!API_BASE) {
        alert("真实环境测试需要连接后端，请通过 http://localhost:8000 打开页面。");
        return;
      }
      btnTestTopon.disabled = true;
      taskDetailText.textContent = "正在请求 TopOn 接口…";
      if (taskDetailTitle) taskDetailTitle.textContent = "真实环境测试结果";
      taskDetailModal.classList.remove("hidden");
      try {
        const res = await apiPost("/api/test-topon", {
          app_id: appId,
          mode: "topon-only",
          placement_ids: selectedPlacementIds,
        });
        let log = res.log || "";
        if (res.ok && res.placements_created && res.placements_created.length > 0) {
          log += "\n\n--- 已创建的广告位 ---\n";
          res.placements_created.forEach((p) => {
            log += `placement_id: ${p.get("placement_id", "")}  name: ${p.get("placement_name", "")}  adformat: ${p.get("adformat", "")}\n`;
          });
        }
        taskDetailText.textContent = (res.ok ? "【成功】\n\n" : "【失败】\n\n") + log;
        showToast(res.ok ? "TopOn 创建成功，请查看详情。" : "TopOn 请求失败，请查看详情。");
      } catch (err) {
        taskDetailText.textContent = "请求失败：" + (err.message || "网络错误");
        showToast("测试请求失败");
      }
      btnTestTopon.disabled = false;
    };
  }
}

function renderTaskPlacementOptions() {
  const appSelect = document.getElementById("task-app-select");
  const placementCheckboxGroup = document.getElementById(
    "task-placement-checkboxes"
  );
  if (!appSelect || !placementCheckboxGroup) return;

  const appId = appSelect.value;
  placementCheckboxGroup.innerHTML = "";
  if (!appId) return;

  const placements = appState.placements.filter(
    (p) => p.appId === appId && p.enabled
  );
  if (placements.length === 0) {
    const info = document.createElement("div");
    info.textContent = "当前应用还没有启用的广告位，请先在“应用与广告位”页面添加并启用。";
    info.style.fontSize = "12px";
    info.style.color = "#6b7280";
    placementCheckboxGroup.appendChild(info);
    return;
  }

  placements.forEach((p) => {
    const label = document.createElement("label");
    label.className = "checkbox-item";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.value = p.id;
    label.appendChild(cb);
    label.appendChild(
      document.createTextNode(
        ` ${p.name}（${renderAdFormat(p.adformat)}）`
      )
    );
    placementCheckboxGroup.appendChild(label);
  });
}

/** 任务队列轮询：存在排队中/执行中任务时定期刷新列表，无则停止。 */
let taskQueuePollTimer = null;
const TASK_QUEUE_POLL_MS = 2500;

function startTaskQueuePollIfNeeded() {
  if (taskQueuePollTimer) return;
  if (!appState.tasks.some((t) => t.status === "pending" || t.status === "running")) return;
  taskQueuePollTimer = setInterval(async () => {
    try {
      await loadStateFromApi(6000);
      renderDashboard();
      renderTaskFormAndTable();
      const modal = document.getElementById("task-detail-modal");
      const detailText = document.getElementById("task-detail-text");
      if (modal && detailText && modal.dataset.currentTaskId) {
        const cur = appState.tasks.find((t) => t.id === modal.dataset.currentTaskId);
        if (cur) detailText.textContent = cur.log || "暂无详细日志。";
      }
      if (!appState.tasks.some((t) => t.status === "pending" || t.status === "running")) {
        clearInterval(taskQueuePollTimer);
        taskQueuePollTimer = null;
      }
    } catch (_) {}
  }, TASK_QUEUE_POLL_MS);
}

/**
 * 创建任务并加入队列；立即返回，不等待执行完成。
 * 返回 Promise<task> 为刚创建的任务（status 可能为 pending 或 running）。
 */
async function createTask(appId, mode, placementIds) {
  const app = appState.apps.find((a) => a.id === appId);
  if (!app) {
    alert("未找到所选应用。");
    throw new Error("未找到所选应用");
  }

  const showBrowserEl = document.getElementById("task-show-browser");
  const headless = !(showBrowserEl && showBrowserEl.checked);
  const task = await apiPost("/api/tasks", {
    app_id: appId,
    mode,
    placement_ids: placementIds,
    headless,
  });
  appState.tasks.unshift(taskFromApi(task));
  renderDashboard();
  renderTaskFormAndTable();
  showToast("任务已加入队列");
  const taskTable = document.querySelector("#task-table");
  if (taskTable) taskTable.scrollIntoView({ behavior: "smooth", block: "nearest" });
  startTaskQueuePollIfNeeded();
  return task;
}

// ============================================================
// 系统配置视图
// ============================================================

const ADNETWORK_CHANNEL_KEYS = [
  { key: "xiaomi", label: "小米" },
  { key: "oppo", label: "OPPO" },
  { key: "vivo", label: "Vivo" },
];

function renderSettingsForm() {
  const keyInput = document.getElementById("setting-topon-key");
  const secretInput = document.getElementById("setting-topon-secret");
  const baseUrlInput = document.getElementById("setting-topon-base-url");
  const v3BaseUrlInput = document.getElementById("setting-topon-v3-base-url");
  const channelsContainer = document.getElementById("setting-adnetwork-channels");
  const form = document.getElementById("settings-form");
  const btnTest = document.getElementById("btn-test-settings");
  const testResult = document.getElementById("settings-test-result");

  if (!keyInput || !baseUrlInput || !form || !btnTest || !testResult) {
    return;
  }

  keyInput.value = (appState.settings && appState.settings.toponKey) || "";
  if (secretInput) secretInput.value = (appState.settings && appState.settings.toponSecret) || "";
  baseUrlInput.value = (appState.settings && appState.settings.toponBaseUrl) || "https://openapi.toponad.com";
  if (v3BaseUrlInput) v3BaseUrlInput.value = (appState.settings && appState.settings.toponV3BaseUrl) || "";

  function newAccountId() {
    return "id-" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-6);
  }

  if (channelsContainer) {
    const ch = (appState.settings && appState.settings.adnetworkChannels) || {};
    function renderChannelBlock(chKey, chLabel, chData) {
      const block = document.createElement("div");
      block.className = "adnetwork-channel-block";
      block.dataset.channel = chKey;
      const loginUrl = (chData && chData.loginUrl) ? String(chData.loginUrl) : "";
      const accounts = Array.isArray(chData && chData.accounts) ? chData.accounts : [];
      const isVivo = chKey === "vivo";
      const loginUrlLabel = isVivo ? "登录地址 URL（vivo 使用 Open API，无需填写）" : "登录地址 URL";
      const loginUrlPlaceholder = isVivo ? "留空即可" : "例如：https://ssp.xiaomi.com";
      const xiaomiExtraRows = chKey === "xiaomi"
        ? '<div class="form-row"><label class="checkbox-label"><input type="checkbox" class="xiaomi-show-browser" /> 显示浏览器窗口（可实时观看操作步骤）</label></div><div class="form-row"><button type="button" class="btn-test-xiaomi-login">验证登录</button><span class="xiaomi-login-test-result"></span></div><div class="form-row xiaomi-log-row" style="display:none;"><label>执行日志</label><pre class="xiaomi-login-log"></pre></div>'
        : "";
      const vivoHint = isVivo ? '<p class="form-hint channel-type-hint">vivo 使用 Open API，无需登录地址。参数类型：备注 String 可选；联盟账户名 String 必填；Open API 密钥 String 必填（在联盟平台「接入管理」中获取）。</p>' : "";
      block.innerHTML =
        '<h4>' + chLabel + '</h4>' +
        (vivoHint || "") +
        '<div class="form-row"><label>' + loginUrlLabel + '</label><input type="text" class="channel-login-url" placeholder="' + loginUrlPlaceholder + '" value="' + (loginUrl.replace(/"/g, "&quot;")) + '" /></div>' +
        '<div class="form-row"><label>账号列表</label><div class="adnetwork-accounts" data-accounts></div><button type="button" class="btn-add-account">+ 添加账号</button></div>' +
        xiaomiExtraRows;
      const accountsEl = block.querySelector("[data-accounts]");
      const btnAdd = block.querySelector(".btn-add-account");

      const namePlaceholder = isVivo ? "备注（匹配应用上架主体）String 可选" : "备注（匹配应用上架主体）";
      const usernamePlaceholder = isVivo ? "联盟账户名 accountName String 必填" : "登录账号（手机/邮箱）";
      const pwdPlaceholder = isVivo ? "Open API 密钥 secretKey String 必填" : "密码（可选）";

      function addAccountRow(acc) {
        const row = document.createElement("div");
        row.className = "adnetwork-account-row";
        row.dataset.accountId = (acc && acc.id) ? String(acc.id) : newAccountId();
        const name = (acc && acc.name != null) ? String(acc.name).replace(/"/g, "&quot;") : "";
        const username = (acc && acc.username != null) ? String(acc.username).replace(/"/g, "&quot;") : "";
        const pwd = (acc && acc.password != null) ? String(acc.password).replace(/"/g, "&quot;") : "";
        row.innerHTML =
          '<input type="text" class="account-name" placeholder="' + namePlaceholder + '" value="' + name + '" />' +
          '<input type="text" class="account-username" placeholder="' + usernamePlaceholder + '" value="' + username + '" />' +
          '<span class="password-wrap"><input type="password" class="account-password" placeholder="' + pwdPlaceholder + '" value="' + pwd + '" /><button type="button" class="btn-toggle-pwd" title="显示密码" aria-label="显示密码">👁</button></span>' +
          '<button type="button" class="btn-remove-account">删除</button>';
        accountsEl.appendChild(row);
        row.querySelector(".btn-remove-account").onclick = () => row.remove();
        const pwdInput = row.querySelector(".account-password");
        const toggleBtn = row.querySelector(".btn-toggle-pwd");
        if (toggleBtn && pwdInput) {
          toggleBtn.onclick = () => {
            const isPwd = pwdInput.type === "password";
            pwdInput.type = isPwd ? "text" : "password";
            toggleBtn.textContent = isPwd ? "🙈" : "👁";
            toggleBtn.title = isPwd ? "隐藏密码" : "显示密码";
          };
        }
      }
      accounts.forEach((a) => addAccountRow(a));
      btnAdd.onclick = () => addAccountRow({ id: newAccountId(), name: "", username: "", password: "" });
      if (chKey === "xiaomi") {
        const btnTestLogin = block.querySelector(".btn-test-xiaomi-login");
        const resultEl = block.querySelector(".xiaomi-login-test-result");
        if (btnTestLogin && resultEl) {
          btnTestLogin.onclick = async () => {
            // 先保存当前配置（与表单保存一致），再测试
            const adnetworkChannels = {};
            channelsContainer.querySelectorAll(".adnetwork-channel-block").forEach((b) => {
              const key = b.dataset.channel;
              const urlInput = b.querySelector(".channel-login-url");
              const rows = b.querySelectorAll(".adnetwork-account-row");
              const accs = [];
              rows.forEach((r) => {
                const u = (r.querySelector(".account-username") && r.querySelector(".account-username").value) || "";
                if (u.trim()) accs.push({ id: r.dataset.accountId || newAccountId(), name: (r.querySelector(".account-name") && r.querySelector(".account-name").value) || "", username: u.trim(), password: (r.querySelector(".account-password") && r.querySelector(".account-password").value) || "" });
              });
              adnetworkChannels[key] = { login_url: (urlInput && urlInput.value) ? urlInput.value.trim() : "", accounts: accs };
            });
            const payload = {
              topon_key: (keyInput && keyInput.value) || "",
              topon_secret: (secretInput && secretInput.value) || "",
              topon_base_url: (baseUrlInput && baseUrlInput.value) || "https://openapi.toponad.com",
              topon_v3_base_url: (v3BaseUrlInput && v3BaseUrlInput.value) ? v3BaseUrlInput.value.trim() : "",
              adnetwork_channels: adnetworkChannels,
            };
            try {
              await apiPost("/api/settings", payload);
            } catch (_) { /* 保存失败也继续用当前表单发测试 */ }
            const logRow = block.querySelector(".xiaomi-log-row");
            const logPre = block.querySelector(".xiaomi-login-log");
            resultEl.textContent = "验证中…";
            resultEl.className = "xiaomi-login-test-result";
            if (logRow && logPre) {
              logRow.style.display = "none";
              logPre.textContent = "";
            }
            btnTestLogin.disabled = true;
            const verifyTimeoutMs = 310000;
            const ac = new AbortController();
            const toId = setTimeout(() => ac.abort(), verifyTimeoutMs);
            const showBrowser = block.querySelector(".xiaomi-show-browser") && block.querySelector(".xiaomi-show-browser").checked;
            try {
              const res = await fetch(API_BASE + "/api/test-xiaomi-login", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ headless: !showBrowser }),
                signal: ac.signal,
              }).then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status + " " + (r.statusText || "")))));
              clearTimeout(toId);
              resultEl.textContent = res.ok ? "登录成功" : "登录失败";
              resultEl.className = "xiaomi-login-test-result " + (res.ok ? "success" : "error");
              if (res.log) resultEl.title = res.log;
              if (logRow && logPre) {
                logPre.textContent = res.log || "";
                logRow.style.display = (res.log && res.log.trim()) ? "block" : "none";
              }
              showToast(res.ok ? "小米联盟登录验证成功" : "登录验证未通过，请查看下方执行日志");
            } catch (err) {
              clearTimeout(toId);
              const isTimeout = err && err.name === "AbortError";
              resultEl.textContent = isTimeout ? "验证超时" : "请求失败";
              resultEl.className = "xiaomi-login-test-result error";
              const msg = isTimeout ? "验证超时（约 3 分钟）。请检查网络或小米后台，或稍后重试。" : (err.message || String(err));
              resultEl.title = msg;
              if (logRow && logPre) {
                logPre.textContent = msg;
                logRow.style.display = "block";
              }
              showToast(isTimeout ? "验证超时，请查看下方执行日志" : "验证登录失败：" + (err.message || "请检查后端与配置"));
            } finally {
              btnTestLogin.disabled = false;
            }
          };
        }
      }
      channelsContainer.appendChild(block);
    }
    channelsContainer.innerHTML = "";
    ADNETWORK_CHANNEL_KEYS.forEach(({ key, label }) => renderChannelBlock(key, label, ch[key]));
  }

  form.onsubmit = async (e) => {
    e.preventDefault();
    const adnetworkChannels = {};
    if (channelsContainer) {
      channelsContainer.querySelectorAll(".adnetwork-channel-block").forEach((block) => {
        const chKey = block.dataset.channel;
        const urlInput = block.querySelector(".channel-login-url");
        const rows = block.querySelectorAll(".adnetwork-account-row");
        const accounts = [];
        rows.forEach((row) => {
          const name = (row.querySelector(".account-name") && row.querySelector(".account-name").value) || "";
          const username = (row.querySelector(".account-username") && row.querySelector(".account-username").value) || "";
          const pwd = (row.querySelector(".account-password") && row.querySelector(".account-password").value) || "";
          if (chKey === "vivo") {
            if (username.trim() && !pwd.trim()) {
              return;
            }
            if (username.trim() && pwd.trim()) accounts.push({ id: row.dataset.accountId || newAccountId(), name: name.trim(), username: username.trim(), password: pwd.trim() });
          } else {
            if (username.trim()) accounts.push({ id: row.dataset.accountId || newAccountId(), name: name.trim(), username: username.trim(), password: pwd.trim() });
          }
        });
        adnetworkChannels[chKey] = { login_url: (urlInput && urlInput.value) ? urlInput.value.trim() : "", accounts };
      });
      const vivoBlock = channelsContainer.querySelector('.adnetwork-channel-block[data-channel="vivo"]');
      if (vivoBlock) {
        const vivoRows = vivoBlock.querySelectorAll(".adnetwork-account-row");
        for (const row of vivoRows) {
          const u = (row.querySelector(".account-username") && row.querySelector(".account-username").value) || "";
          const p = (row.querySelector(".account-password") && row.querySelector(".account-password").value) || "";
          if (u.trim() && !p.trim()) {
            showToast("vivo 渠道：联盟账户名与 Open API 密钥均为必填，请补全后保存。");
            return;
          }
        }
      }
    } else {
      const ch = (appState.settings && appState.settings.adnetworkChannels) || {};
      ADNETWORK_CHANNEL_KEYS.forEach(({ key }) => {
        const c = ch[key];
        adnetworkChannels[key] = {
          login_url: (c && c.loginUrl) ? String(c.loginUrl).trim() : "",
          accounts: Array.isArray(c && c.accounts) ? c.accounts.map((a) => ({ id: (a && a.id) || newAccountId(), name: (a && a.name) != null ? String(a.name) : "", username: (a && a.username) != null ? String(a.username) : "", password: (a && a.password) != null ? String(a.password) : "" })) : [],
        };
      });
    }
    const payload = {
      topon_key: keyInput.value || "",
      topon_secret: secretInput ? secretInput.value || "" : "",
      topon_base_url: baseUrlInput.value || "https://openapi.toponad.com",
      topon_v3_base_url: v3BaseUrlInput ? (v3BaseUrlInput.value || "").trim() : "",
      adnetwork_channels: adnetworkChannels,
    };
    try {
      const saved = await apiPost("/api/settings", payload);
      appState.settings = settingsFromApi(saved);
      saveStateToStorage();
      showToast("配置已保存到后端，刷新后仍会保留。");
    } catch (err) {
      appState.settings.toponKey = payload.topon_key;
      appState.settings.toponBaseUrl = payload.topon_base_url;
      appState.settings.toponV3BaseUrl = payload.topon_v3_base_url || "";
      appState.settings.adnetworkChannels = Object.keys(adnetworkChannels).reduce((o, k) => {
        o[k] = { loginUrl: adnetworkChannels[k].login_url || "", accounts: (adnetworkChannels[k].accounts || []).map((a) => ({ ...a, password: a.password || "" })) };
        return o;
      }, {});
      saveStateToStorage();
      showToast("保存失败：" + (err.message || "请确认后端已启动并刷新页面后重试。"));
    }
  };

  btnTest.onclick = async () => {
    if (!keyInput.value) {
      testResult.textContent = "请先填写 Publisher Key 再测试。";
      testResult.className = "test-result test-fail";
      return;
    }
    if (API_BASE) {
      try {
        const data = await apiPost("/api/settings/test");
        testResult.textContent = data.message || "测试完成。";
        testResult.className = "test-result test-ok";
      } catch (err) {
        testResult.textContent = "测试失败：" + (err.message || "网络错误");
        testResult.className = "test-result test-fail";
      }
      return;
    }
    testResult.textContent = "（演示）假设已成功连接 TopOn Open API。实际测试将由后端完成。";
    testResult.className = "test-result test-ok";
  };
}

// ============================================================
// 初始化
// ============================================================

function init() {
  const doRest = () => {
    setupNavigation();

    const appModalClose = document.getElementById("app-modal-close");
    const appModalForm = document.getElementById("app-modal-form");
    if (appModalClose) appModalClose.onclick = () => closeAppFormModal();
    const appChannelGroup = document.getElementById("app-channel-group");
    if (appChannelGroup) {
      appChannelGroup.addEventListener("change", function () {
        const checked = document.querySelector('input[name="app-channel"]:checked');
        toggleAppChannelParams(checked ? checked.value : "xiaomi");
      });
    }
    if (appModalForm) {
      appModalForm.onsubmit = async (e) => {
        e.preventDefault();
        const nameInput = document.getElementById("app-name-input");
        const toponInput = document.getElementById("app-topon-id-input");
        const channelRadio = document.querySelector('input[name="app-channel"]:checked');
        if (!nameInput) return;
        const name = nameInput.value.trim();
        if (!name) {
          alert("游戏名称不能为空。");
          return;
        }
        const toponId = toponInput ? toponInput.value.trim() : "";
        const channel = channelRadio ? channelRadio.value : "xiaomi";
        const packageNameEl = document.getElementById("app-package-name-input");
        const packageName = (packageNameEl && packageNameEl.value) ? packageNameEl.value.trim() : "";
        if (channel === "vivo" && !packageName) {
          alert("vivo 渠道需填写「包名 / Bundle ID」，才能在 vivo 联盟创建媒体与广告位。");
          return;
        }
        const publisherEntityEl = document.getElementById("app-publisher-entity-input");
        const publisherEntity = (publisherEntityEl && publisherEntityEl.value) ? publisherEntityEl.value.trim() : "";
        const xiaomiNetworkIdInput = document.getElementById("app-xiaomi-network-id");
        const xiaomiAppIdInput = document.getElementById("app-xiaomi-app-id");
        const xiaomiAppNameInput = document.getElementById("app-xiaomi-app-name");
        const xiaomiNetworkId = xiaomiNetworkIdInput ? (parseInt(xiaomiNetworkIdInput.value, 10) || 0) : 0;
        const xiaomiAppId = (xiaomiAppIdInput && xiaomiAppIdInput.value) ? xiaomiAppIdInput.value.trim() : "";
        const xiaomiAppName = (xiaomiAppNameInput && xiaomiAppNameInput.value) ? xiaomiAppNameInput.value.trim() : "";
        const platformRadio = document.querySelector('input[name="app-platform"]:checked');
        const platform = platformRadio ? parseInt(platformRadio.value, 10) : 1;
        const storeOnSaleRadio = document.querySelector('input[name="app-store-on-sale"]:checked');
        const storeOnSale = storeOnSaleRadio ? parseInt(storeOnSaleRadio.value, 10) : 1;
        const storeUrlEl = document.getElementById("app-store-url-input");
        const storeUrl = (storeUrlEl && storeUrlEl.value) ? storeUrlEl.value.trim() : "";
        const categoryEl = document.getElementById("app-category-input");
        const category = (categoryEl && categoryEl.value) ? categoryEl.value.trim() : "Game";
        const subCategoryEl = document.getElementById("app-sub-category-input");
        const subCategory = (subCategoryEl && subCategoryEl.value) ? subCategoryEl.value.trim() : "Casual";
        const screenOrientationRadio = document.querySelector('input[name="app-screen-orientation"]:checked');
        const screenOrientation = screenOrientationRadio ? parseInt(screenOrientationRadio.value, 10) : 3;
        const appBody = {
          name,
          topon_app_id: toponId,
          channel,
          publisher_entity: publisherEntity,
          xiaomi_topon_network_id: xiaomiNetworkId,
          xiaomi_app_id: xiaomiAppId,
          xiaomi_app_name: xiaomiAppName,
          package_name: packageName,
          platform,
          store_on_sale: storeOnSale,
          store_url: storeUrl,
          category,
          sub_category: subCategory,
          screen_orientation: screenOrientation,
          coppa: 1,
          ccpa: 1,
        };
        try {
          if (editingApp) {
            await apiPut("/api/apps/" + encodeURIComponent(editingApp.id), appBody);
          } else {
            const created = await apiPost("/api/apps", appBody);
            if (!currentAppId) currentAppId = created.id;
          }
          await loadStateFromApi();
          renderAppsAndPlacements();
          renderDashboard();
          renderTaskFormAndTable();
          closeAppFormModal();
          showToast(editingApp ? "应用已更新。" : "应用已创建，已同步到后端。");
        } catch (err) {
          if (editingApp) {
            editingApp.name = name;
            editingApp.toponAppId = toponId || "";
            editingApp.channel = channel;
            editingApp.publisherEntity = publisherEntity || "";
            editingApp.xiaomiToponNetworkId = xiaomiNetworkId;
            editingApp.xiaomiAppId = xiaomiAppId || "";
            editingApp.xiaomiAppName = xiaomiAppName || "";
          } else {
            appState.apps.push({
              id: "local-" + Date.now(),
              name,
              toponAppId: toponId || "",
              channel,
              publisherEntity: publisherEntity || "",
              xiaomiToponNetworkId: xiaomiNetworkId,
              xiaomiAppId: xiaomiAppId || "",
              xiaomiAppName: xiaomiAppName || "",
            });
            if (!currentAppId) currentAppId = appState.apps[appState.apps.length - 1].id;
          }
          saveStateToStorage();
          renderAppsAndPlacements();
          renderDashboard();
          renderTaskFormAndTable();
          closeAppFormModal();
          showToast("保存失败：" + (err.message || "请确认后端已启动并刷新页面后重试。"));
        }
      };
    }

    const placementModalClose = document.getElementById("placement-modal-close");
    const placementModalForm = document.getElementById("placement-modal-form");
    if (placementModalClose) placementModalClose.onclick = () => closePlacementFormModal();
    if (placementModalForm) {
      placementModalForm.onsubmit = async (e) => {
        e.preventDefault();
        const nameInput = document.getElementById("placement-name-input");
        const ruleInput = document.getElementById("placement-rule-input");
        const countInput = document.getElementById("placement-count-input");
        const enabledInput = document.getElementById("placement-enabled-input");
        const adformatRadio = document.querySelector('input[name="placement-adformat"]:checked');
        if (!nameInput || !countInput || !enabledInput || !adformatRadio) return;
        const name = nameInput.value.trim();
        if (!name) {
          alert("广告位名称不能为空。");
          return;
        }
        const adformat = adformatRadio.value;
        const validFormats = ["banner", "interstitial", "rewarded_video", "splash", "native"];
        if (!validFormats.includes(adformat)) {
          alert("广告样式不合法。");
          return;
        }
        const ruleRemark = ruleInput ? ruleInput.value.trim() : "";
        let adNetworkCount = parseInt(countInput.value, 10);
        if (Number.isNaN(adNetworkCount) || adNetworkCount <= 0) adNetworkCount = 1;
        const enabled = !!enabledInput.checked;
        const appId = editingPlacementAppId || currentAppId;
        const xiaomiSpecEl = document.getElementById("placement-xiaomi-specific-type");
        const xiaomiOrientChecked = document.querySelector('input[name="placement-xiaomi-orientation"]:checked');
        const xiaomiSpecificType = (xiaomiSpecEl && xiaomiSpecEl.value) ? xiaomiSpecEl.value.trim() : "";
        const xiaomiScreenOrientation = (xiaomiOrientChecked && xiaomiOrientChecked.value) ? xiaomiOrientChecked.value.trim() : "";
        const vivoOrientChecked = document.querySelector('input[name="placement-vivo-orientation"]:checked');
        const vivoMaterialChecked = document.querySelector('input[name="placement-vivo-interstitial-material"]:checked');
        const vivoNativeRenderChecked = document.querySelector('input[name="placement-vivo-native-render"]:checked');
        const vivoNativeStyleChecked = document.querySelectorAll('input[name="placement-vivo-native-style"]:checked');
        const vivoBannerStyleChecked = document.querySelectorAll('input[name="placement-vivo-banner-style"]:checked');
        const vivoDisplayOrientation = vivoOrientChecked ? parseInt(vivoOrientChecked.value, 10) : 1;
        const vivoInterstitialMaterial = (vivoMaterialChecked && vivoMaterialChecked.value) ? vivoMaterialChecked.value : "half";
        const vivoNativeRenderType = vivoNativeRenderChecked ? parseInt(vivoNativeRenderChecked.value, 10) : 1;
        const vivoNativeRenderStyles = Array.from(vivoNativeStyleChecked).map((c) => c.value).sort().join(",");
        const vivoBannerStyles = Array.from(vivoBannerStyleChecked).map((c) => c.value).sort().join(",");

        try {
          const body = {
            name,
            adformat,
            rule_remark: ruleRemark,
            ad_network_count: adNetworkCount,
            enabled,
            xiaomi_specific_type: xiaomiSpecificType,
            xiaomi_screen_orientation: xiaomiScreenOrientation,
            vivo_display_orientation: vivoDisplayOrientation,
            vivo_interstitial_material: vivoInterstitialMaterial,
            vivo_native_render_type: vivoNativeRenderType,
            vivo_native_render_styles: vivoNativeRenderStyles,
            vivo_banner_styles: vivoBannerStyles,
          };
          if (editingPlacement) {
            await apiPut("/api/placements/" + encodeURIComponent(editingPlacement.id), body);
          } else {
            await apiPost("/api/apps/" + encodeURIComponent(appId) + "/placements", body);
          }
          await loadStateFromApi();
          renderAppsAndPlacements();
          renderDashboard();
          renderTaskFormAndTable();
          closePlacementFormModal();
          showToast(editingPlacement ? "广告位已更新。" : "广告位已创建，已同步到后端。");
        } catch (err) {
          if (editingPlacement) {
            editingPlacement.name = name;
            editingPlacement.adformat = adformat;
            editingPlacement.ruleRemark = ruleRemark || "";
            editingPlacement.adNetworkCount = adNetworkCount;
            editingPlacement.enabled = enabled;
            editingPlacement.xiaomiSpecificType = xiaomiSpecificType;
            editingPlacement.xiaomiScreenOrientation = xiaomiScreenOrientation;
          } else {
            appState.placements.push({
              id: "local-p-" + Date.now(),
              appId,
              name,
              adformat,
              ruleRemark: ruleRemark || "",
              adNetworkCount,
              enabled,
              xiaomiSpecificType,
              xiaomiScreenOrientation,
            });
          }
          saveStateToStorage();
          renderAppsAndPlacements();
          renderDashboard();
          renderTaskFormAndTable();
          closePlacementFormModal();
          showToast("保存失败：" + (err.message || "请确认后端已启动并刷新页面后重试。"));
        }
      };
    }

    if (appState.apps.length > 0 && !currentAppId) currentAppId = appState.apps[0].id;
    renderDashboard();
    renderAppsAndPlacements();
    renderTaskFormAndTable();
    renderSettingsForm();
  };

  // 先立刻用本地/缓存数据渲染，避免白屏和一直转圈；再在后台拉取后端数据并刷新
  loadStateFromStorage();
  try {
    doRest();
  } catch (e) {
    console.error("初始渲染异常", e);
  }

  const LOAD_TIMEOUT_MS = 5000;
  loadStateFromApi(LOAD_TIMEOUT_MS)
    .then(() => {
      try {
        doRest();
        saveStateToStorage();
        startTaskQueuePollIfNeeded();
      } catch (e) {
        console.warn("刷新渲染异常", e);
      }
    })
    .catch((e) => {
      const msg = (e && e.name === "AbortError") ? "加载超时" : (e && e.message) || "请求失败";
      console.warn("后端加载失败或超时，已用本地数据展示。", e);
      showToast("未连接到后端或" + msg + "，当前为本地数据。可稍后刷新重试。");
    });
}

window.addEventListener("DOMContentLoaded", init);

