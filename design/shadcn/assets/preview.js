/* SnapStep × shadcn 预览：图标注入、示意截图生成、状态与主题切换。无外部依赖，file:// 可直接打开。 */
(function () {
  "use strict";

  var q = new URLSearchParams(location.search);
  if (q.get("theme") === "dark") document.documentElement.classList.add("dark");

  var WIN = {
    "win-min": '<path d="M0 5h10"/>',
    "win-max": '<rect x=".5" y=".5" width="9" height="9"/>',
    "win-close": '<path d="M0 0l10 10M10 0L0 10"/>'
  };
  function wrap(inner, size) {
    return '<svg viewBox="0 0 ' + size + " " + size + '" fill="none" stroke="currentColor" stroke-width="' + (size === 10 ? 1 : 2) +
      '" stroke-linecap="round" stroke-linejoin="round">' + inner + "</svg>";
  }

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

  document.querySelectorAll("i[data-icon]").forEach(function (el) {
    var k = el.getAttribute("data-icon");
    if (typeof LUCIDE !== "undefined" && LUCIDE[k]) el.innerHTML = wrap(LUCIDE[k], 24);
    else if (WIN[k]) el.innerHTML = wrap(WIN[k], 10);
  });
  document.querySelectorAll("[data-logo]").forEach(function (el) {
    el.innerHTML = logo(el.getAttribute("data-logo") === "rec");
  });
  document.querySelectorAll("[data-fs]").forEach(function (el) {
    var v = el.getAttribute("data-fs"), n = el.getAttribute("data-n");
    el.innerHTML = '<div class="fs-wrap"><div class="fs">' + fsHTML(v) + "</div></div>";
    var fs = el.querySelector(".fs");
    if (FS_TARGET[v] && n) place(fs, FS_TARGET[v], "mark", "<b>" + n + "</b>");
    if (el.getAttribute("data-blur")) box(fs, el.getAttribute("data-blur"), "redact-blur");
    if (el.getAttribute("data-sel")) box(fs, el.getAttribute("data-sel"), "redact-sel");
  });

  var buttons = document.querySelectorAll("[data-set]");
  function apply(v) {
    document.body.setAttribute("data-state", v);
    buttons.forEach(function (b) { b.classList.toggle("on", b.getAttribute("data-set") === v); });
  }
  buttons.forEach(function (b) {
    b.addEventListener("click", function () { apply(b.getAttribute("data-set")); });
  });
  var want = q.get("state") || q.get("tab");
  if (want) apply(want);
})();
