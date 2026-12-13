/* SnapStep 界面预览：图标注入、示意截图生成、状态切换。
   无外部依赖，file:// 直接打开即可。 */
(function () {
  "use strict";

  var S = 'fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"';
  function ic(inner) { return '<svg viewBox="0 0 24 24" ' + S + '>' + inner + '</svg>'; }
  function solid(inner) { return '<svg viewBox="0 0 24 24" fill="currentColor">' + inner + '</svg>'; }
  function wg(inner) { return '<svg viewBox="0 0 10 10" fill="none" stroke="currentColor" stroke-width="1">' + inner + '</svg>'; }

  var ICONS = {
    home: ic('<path d="M3.5 10.5 12 3.5l8.5 7V19a1.5 1.5 0 0 1-1.5 1.5h-4.5v-6h-5v6H5A1.5 1.5 0 0 1 3.5 19z"/>'),
    book: ic('<path d="M5 4.5h10.5A3.5 3.5 0 0 1 19 8v11.5H8.5A3.5 3.5 0 0 1 5 16z"/><path d="M5 16a3.5 3.5 0 0 1 3.5-3.5H19"/>'),
    sliders: ic('<path d="M4 6.5h7M16.5 6.5H20M4 12h2.5M12 12h8M4 17.5h9.5M19 17.5h1"/><circle cx="13.7" cy="6.5" r="2.3"/><circle cx="9.2" cy="12" r="2.3"/><circle cx="16.2" cy="17.5" r="2.3"/>'),
    camera: ic('<path d="M4 8h3.2l1.6-2.4h6.4L16.8 8H20v11H4z"/><circle cx="12" cy="13.2" r="3.3"/>'),
    sparkles: ic('<path d="M11 3.5l1.9 5.1 5.1 1.9-5.1 1.9L11 17.5l-1.9-5.1L4 10.5l5.1-1.9z"/><path d="M18.5 15.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/>'),
    export: ic('<path d="M12 15V4.5M8 8.5l4-4 4 4"/><path d="M5 13v4.5A2.5 2.5 0 0 0 7.5 20h9a2.5 2.5 0 0 0 2.5-2.5V13"/>'),
    pause: solid('<rect x="6.5" y="5" width="4" height="14" rx="1.2"/><rect x="13.5" y="5" width="4" height="14" rx="1.2"/>'),
    stop: solid('<rect x="6" y="6" width="12" height="12" rx="2.2"/>'),
    play: solid('<path d="M8 5.2v13.6a.6.6 0 0 0 .9.5l11-6.8a.6.6 0 0 0 0-1L8.9 4.7a.6.6 0 0 0-.9.5z"/>'),
    note: ic('<path d="M4.5 19.5l.9-4 11-11a2 2 0 0 1 2.9 0l.2.2a2 2 0 0 1 0 2.9l-11 11z"/><path d="M14.5 6.5l3 3"/>'),
    image: ic('<rect x="3.5" y="5" width="17" height="14" rx="2"/><path d="M3.5 16l4.5-4.5 4 4 2.5-2.5 6 6"/><circle cx="9" cy="9.5" r="1.4"/>'),
    undo: ic('<path d="M4.5 9.5h10a5 5 0 0 1 0 10H9"/><path d="M8 5.5l-3.5 4 3.5 4"/>'),
    trash: ic('<path d="M4.5 7h15"/><path d="M9.5 7V4.5h5V7"/><path d="M6.5 7l.8 12.5h9.4L17.5 7"/><path d="M10 11v5M14 11v5"/>'),
    up: ic('<path d="M6 14.5l6-6 6 6"/>'),
    down: ic('<path d="M6 9.5l6 6 6-6"/>'),
    left: ic('<path d="M14.5 6l-6 6 6 6"/>'),
    right: ic('<path d="M9.5 6l6 6-6 6"/>'),
    grip: solid('<circle cx="9" cy="6" r="1.5"/><circle cx="15" cy="6" r="1.5"/><circle cx="9" cy="12" r="1.5"/><circle cx="15" cy="12" r="1.5"/><circle cx="9" cy="18" r="1.5"/><circle cx="15" cy="18" r="1.5"/>'),
    check: ic('<path d="M5 12.5l4.5 4.5L19 7.5"/>'),
    folder: ic('<path d="M3.5 7A2 2 0 0 1 5.5 5h3.6l2 2.2h7.4a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>'),
    copy: ic('<rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 8.5v-2a2 2 0 0 0-2-2h-7a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h2"/>'),
    eye: ic('<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>'),
    lock: ic('<rect x="5.5" y="10.5" width="13" height="9.5" rx="2"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5"/>'),
    shield: ic('<path d="M12 3.5l7.5 2.8v5.4c0 4.4-3 7.7-7.5 8.8-4.5-1.1-7.5-4.4-7.5-8.8V6.3z"/><path d="M9 12l2.2 2.2L15.2 10"/>'),
    file: ic('<path d="M6.5 3.5h7l4.5 4.5v12.5h-11.5z"/><path d="M13.5 3.5v4.5H18"/><path d="M9 12.5h6M9 16h6"/>'),
    refresh: ic('<path d="M19.5 12a7.5 7.5 0 1 1-2.4-5.5"/><path d="M19.5 4.5v4.5H15"/>'),
    external: ic('<path d="M14 4.5h5.5V10"/><path d="M19.5 4.5L11 13"/><path d="M18 13.5v4.5a1.5 1.5 0 0 1-1.5 1.5H6a1.5 1.5 0 0 1-1.5-1.5V7A1.5 1.5 0 0 1 6 5.5h4.5"/>'),
    x: ic('<path d="M6 6l12 12M18 6L6 18"/>'),
    clock: ic('<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>'),
    warning: ic('<path d="M12 4.5l8.5 15h-17z"/><path d="M12 10v4M12 16.8v.2"/>'),
    info: ic('<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.7v.2"/>'),
    more: solid('<circle cx="6" cy="12" r="1.7"/><circle cx="12" cy="12" r="1.7"/><circle cx="18" cy="12" r="1.7"/>'),
    keyboard: ic('<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 10h1M10.5 10h1M14 10h1M17 10h1M7 13.5h1M16.5 13.5h1M10.5 14h3"/>'),
    filter: ic('<path d="M4 5.5h16l-6.2 7.2v5.3l-3.6 1.8v-7.1z"/>'),
    plus: ic('<path d="M12 5v14M5 12h14"/>'),
    blur: ic('<path d="M12 4s6 6.2 6 10.2A6 6 0 0 1 6 14.2C6 10.2 12 4 12 4z"/>'),
    target: ic('<circle cx="12" cy="12" r="7.5"/><circle cx="12" cy="12" r="2.5"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3"/>'),
    text: ic('<path d="M5 6.5V5h14v1.5M12 5v14M9 19h6"/>'),
    arrow: ic('<path d="M5 12h14M13 6l6 6-6 6"/>'),
    link: ic('<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>'),
    search: ic('<circle cx="11" cy="11" r="6.2"/><path d="M15.8 15.8l4.4 4.4"/>'),
    "win-min": wg('<path d="M0 5h10"/>'),
    "win-max": wg('<rect x=".5" y=".5" width="9" height="9"/>'),
    "win-restore": wg('<path d="M2.5 2.5v-2h7v7h-2"/><rect x=".5" y="2.5" width="7" height="7"/>'),
    "win-close": wg('<path d="M0 0l10 10M10 0L0 10"/>'),
    power: ic('<path d="M12 4v8"/><path d="M7.6 6.8a7.5 7.5 0 1 0 8.8 0"/>'),
    cursor: '<svg viewBox="0 0 24 24"><path d="M5 3l14 8.6-6.2 1.3 3.7 6.7-2.5 1.3-3.6-6.7L5 18z" fill="#fff" stroke="#111" stroke-width="1.3" stroke-linejoin="round"/></svg>'
  };

  /* 与 scripts/make_icon.py 同一套几何：三级台阶 + 右上角圆点 */
  function logo(rec) {
    var bg = rec ? "#F53F3F" : "#2F6FED";
    var dot = rec
      ? '<circle cx="192" cy="74" r="21" fill="none" stroke="#fff" stroke-width="7"/>'
      : '<circle cx="192" cy="74" r="17" fill="#fff"/>';
    return '<svg viewBox="0 0 256 256"><rect width="256" height="256" rx="56" fill="' + bg + '"/>' +
      '<g fill="#fff"><rect x="64" y="158" width="44" height="18" rx="8"/>' +
      '<rect x="72" y="130" width="52" height="18" rx="8"/>' +
      '<rect x="80" y="102" width="60" height="18" rx="8"/></g>' + dot + "</svg>";
  }

  /* 示意截图：模拟「发布新文章 - 后台管理」被录下来的画面 */
  var FS_TARGET = { title: ".fs-r1 .fs-in", category: ".fs-r2 .fs-in", form: ".fs-r2 .fs-in", confirm: ".fs-dialog b", publish: ".fs-actions b", table: ".fs-table span:nth-child(2) i:nth-child(2)" };

  function fsHTML(v) {
    var main;
    if (v === "table") {
      main = '<div class="fs-h">内容管理</div><div class="fs-table">' +
        "<span><i></i><i></i><i></i><b>编辑</b></span><span><i></i><i></i><i></i><b>编辑</b></span>" +
        "<span><i></i><i></i><i></i><b>编辑</b></span><span><i></i><i></i><i></i><b>编辑</b></span>" +
        "<span><i></i><i></i><i></i><b>编辑</b></span></div>";
    } else {
      main = '<div class="fs-h">发布新文章</div>' +
        '<div class="fs-row fs-r1"><label>标题</label><span class="fs-in' + (v === "title" ? " focus" : "") + '">' + (v === "title" ? "操作手册" : "") + "</span></div>" +
        '<div class="fs-row fs-r2"><label>分类</label><span class="fs-in fs-sel">' + (v === "category" || v === "form" ? "帮助中心" : "选择分类") + "<i></i>" +
        (v === "category" ? '<div class="fs-menu"><span>帮助中心</span><span>产品动态</span><span>内部公告</span></div>' : "") + "</span></div>" +
        '<div class="fs-row fs-r3"><label>标签</label><span class="fs-in"></span></div>' +
        '<div class="fs-area"><i></i><i></i><i></i></div>' +
        '<div class="fs-actions"><i>存草稿</i><b data-ax="0.3">发布</b></div>';
    }
    var overlay = v === "confirm"
      ? '<div class="fs-dim"></div><div class="fs-dialog"><em>确认发布</em><p>文章已就绪，点击确认</p><div><i>取消</i><b>确认发布</b></div></div>'
      : "";
    return '<div class="fs-bar"><i></i><i></i><i></i><b></b></div>' +
      '<div class="fs-body"><div class="fs-side"><i class="on"></i><i></i><i></i><i></i><i></i></div>' +
      '<div class="fs-main">' + main + "</div></div>" +
      (v === "table" ? "" : '<div class="fs-foot">已自动保存 · 10:24</div>') + overlay;
  }

  function place(fs, selector, cls, html) {
    var t = fs.querySelector(selector);
    if (!t) return;
    var fr = fs.getBoundingClientRect(), tr = t.getBoundingClientRect();
    var ax = parseFloat(t.getAttribute("data-ax") || "0.5");
    var m = document.createElement("div");
    m.className = cls;
    m.style.left = ((tr.left + tr.width * ax - fr.left) / fr.width) * 100 + "%";
    m.style.top = ((tr.top + tr.height * 0.5 - fr.top) / fr.height) * 100 + "%";
    m.innerHTML = html || "";
    fs.appendChild(m);
  }

  function box(fs, spec, cls) {
    var p = spec.split(",").map(Number), m = document.createElement("div");
    m.className = cls;
    m.style.left = p[0] + "%"; m.style.top = p[1] + "%";
    m.style.width = p[2] + "%"; m.style.height = p[3] + "%";
    fs.appendChild(m);
  }

  function buildShots() {
    document.querySelectorAll("[data-fs]").forEach(function (el) {
      var v = el.getAttribute("data-fs"), n = el.getAttribute("data-n");
      el.innerHTML = '<div class="fs-wrap"><div class="fs">' + fsHTML(v) + "</div></div>";
      var fs = el.querySelector(".fs");
      if (FS_TARGET[v] && n) place(fs, FS_TARGET[v], "mark", "<b>" + n + "</b>");
      if (el.getAttribute("data-blur")) box(fs, el.getAttribute("data-blur"), "redact-blur");
      if (el.getAttribute("data-sel")) box(fs, el.getAttribute("data-sel"), "redact-sel");
    });
  }

  function buildStates() {
    var buttons = document.querySelectorAll("[data-set]");
    function apply(v) {
      document.body.setAttribute("data-state", v);
      buttons.forEach(function (b) { b.classList.toggle("on", b.getAttribute("data-set") === v); });
    }
    buttons.forEach(function (b) {
      b.addEventListener("click", function () { apply(b.getAttribute("data-set")); });
    });
    var q = new URLSearchParams(location.search);
    var want = q.get("state") || q.get("tab");
    if (want) apply(want);
  }

  document.querySelectorAll("i[data-icon]").forEach(function (el) {
    var k = el.getAttribute("data-icon");
    if (ICONS[k]) el.innerHTML = ICONS[k];
  });
  document.querySelectorAll("[data-logo]").forEach(function (el) {
    el.innerHTML = logo(el.getAttribute("data-logo") === "rec");
  });
  buildShots();
  buildStates();
})();
