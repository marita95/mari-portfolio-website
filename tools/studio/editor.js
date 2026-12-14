"use strict";
(function () {
  function $(s) { return document.querySelector(s); }
  function copy(o) { return JSON.parse(JSON.stringify(o)); }
  function uid() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 7); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  var GROUPS = [["page", "Pages"], ["post", "Posts"], ["gallery", "Galleries"], ["site", "Site"]];
  var BLOCKS = [["paragraph", "Paragraph"], ["heading", "Heading"], ["label", "Bold label"], ["quote", "Quote"],
                ["list", "List"], ["image", "Image"], ["divider", "Divider"], ["html", "Raw HTML"]];
  var LISTS = { gallery: "images", site: "nav" };

  // LIVE is the site as last pushed, built into this page. edits is what the
  // database holds: whole documents for the items that were changed here.
  var LIVE = {}, edits = {};
  JSON.parse($("#site-data").textContent).forEach(function (i) { LIVE[i.id] = i; });
  var sel = null, local = null, db = null, answered = false;

  function get(id) { return edits[id] || LIVE[id]; }
  function state(it) { return !it.updatedAt ? "live" : it.status === "ready" ? "ready" : "edited"; }
  function isNew(it) { return !it.path; }

  /* ---------- saving: one write at a time, never dropping a newer edit ---------- */
  var pending = {}, inflight = null, timer = null, wait = 600;
  function say(t) { $("#saved").textContent = t; }

  function changed() {
    if (!local.updatedAt) local.status = "draft";
    local.updatedAt = new Date().toISOString();
    edits[local.id] = copy(local);
    queue(local.id);
    renderOutput(); renderBar(); renderIndex();
  }
  function queue(id) {
    pending[id] = true;
    if (!db) { if (answered) say("Not saved. Use Copy to keep this."); return; }
    say("Saving…");
    clearTimeout(timer); timer = setTimeout(flush, wait);
  }
  function flush() {
    clearTimeout(timer);
    if (inflight || !db) return;
    var id = Object.keys(pending)[0];
    if (!id) return;
    delete pending[id]; inflight = id;
    var ref = db.doc("items/" + id), doc = edits[id];
    (doc ? ref.set(doc) : ref.delete()).then(function () {
      inflight = null; wait = 600;
      if (Object.keys(pending).length) flush(); else say("All changes saved");
    }, function (e) {
      inflight = null; pending[id] = true;
      say("Not saved yet: " + ((e && e.message) || "storage did not answer") + ". Retrying.");
      wait = Math.min(wait * 2, 30000); timer = setTimeout(flush, wait);
    });
  }

  /* ---------- what gets written; tools/apply_studio.py is the authority ---------- */
  function yaml(s) {
    s = s == null ? "" : String(s);
    var plain = s && s === s.trim() && /^\p{L}/u.test(s) && !/[:#{}\[\]&*!|>%@`"'\\]/.test(s) &&
      !/^(true|false|yes|no|on|off|null)$/i.test(s);
    return plain ? s : "'" + s.replace(/'/g, "''") + "'";
  }
  function unquote(v) {
    v = v.trim();
    return v.length > 1 && /["']/.test(v[0]) && v[v.length - 1] === v[0] ? v.slice(1, -1).replace(/''/g, "'") : v;
  }
  function inline(t, link) {
    t = t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    t = t.replace(/\[([^\]]+)\]\(([^)]+)\)/g, link || '<a href="$2">$1</a>');
    t = t.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    return t.replace(/(^|[^*])\*([^*]+)\*(?!\*)/g, "$1<em>$2</em>");
  }
  function blockOut(b, html, link) {
    var txt = (b.text || "").trim(), n;
    if (b.type === "html") return (b.html || "").trim();
    if (b.type === "image") return '<figure><img src="' + (b.src || "") + '" alt="' + (b.alt || "").replace(/"/g, "&quot;") + '" /></figure>';
    if (b.type === "divider") return html ? "<hr/>" : "---";
    if (b.type === "list") {
      var its = (b.items || []).map(function (x) { return x.trim(); }).filter(Boolean), tag = b.ordered ? "ol" : "ul";
      if (!its.length) return "";
      return html ? "<" + tag + ">\n" + its.map(function (x) { return "<li>" + inline(x, link) + "</li>"; }).join("\n") + "\n</" + tag + ">"
                  : its.map(function (x, i) { return (b.ordered ? (i + 1) + ". " : "- ") + x; }).join("\n");
    }
    if (!txt) return "";
    if (b.type === "paragraph") return html ? txt.split(/\n\s*\n/).map(function (x) { return "<p>" + inline(x.trim(), link) + "</p>"; }).join("\n") : txt;
    if (b.type === "heading") { n = b.level === 3 ? 3 : 2; return html ? "<h" + n + ">" + inline(txt, link) + "</h" + n + ">" : "###".slice(0, n) + " " + txt; }
    if (b.type === "label") return html ? "<p><strong>" + inline(txt, link) + "</strong></p>" : "**" + txt + "**";
    if (b.type === "quote") return html ? "<blockquote><p>" + inline(txt, link) + "</p></blockquote>"
      : txt.split("\n").filter(function (l) { return l.trim(); }).map(function (l) { return "> " + l; }).join("\n");
    return "";
  }
  function targetPath(it) {
    if (it.kind === "site") return "_config.yml, navigation.yml and footer.html";
    if (it.path) return it.path;
    if (it.kind === "post") return "_posts/" + (it.date || "") + "-" + (it.slug || "untitled") + ".md";
    return ((it.permalink || "").replace(/^\/+|\/+$/g, "").replace(/\//g, "-") || "untitled") + ".html";
  }
  function output(it) {
    if (it.kind === "site")
      return "title: " + yaml(it.siteTitle) + "\ntagline: " + yaml(it.tagline) + "\n\n" +
        (it.nav || []).map(function (n) { return "- title: " + yaml(n.title) + "\n  url: " + n.url; }).join("\n") + "\n\n" + (it.footerLine || "");
    if (it.kind === "gallery") {
      var L = ["---", "layout: gallery", "title: " + yaml(it.title), "order: " + (it.order || 1), "cover: " + (it.cover || ""), "images:"];
      (it.images || []).forEach(function (im) {
        if (!im.src) return;
        L.push("  - src: " + im.src);
        if (im.alt) L.push('    alt: "' + im.alt.replace(/"/g, "'") + '"');
      });
      return L.concat("---").join("\n") + "\n";
    }
    var html = /\.html$/.test(targetPath(it)), title = it.title || "";
    var fm = ["---", "layout: " + (it.kind === "post" ? "post" : it.layout || "page"),
              "title: " + (it.titleRaw && unquote(it.titleRaw) === title ? it.titleRaw : yaml(title))];
    if (it.kind === "post") {
      var day = it.date || "", full = it.datetime || "";
      fm.push("date: " + (full && full.indexOf(day) === 0 ? full : day + " 12:00:00 +0000"));
      if (it.category) fm.push("categories: " + it.category);
    } else {
      if (it.permalink && it.permalink !== "/") fm.push("permalink: " + it.permalink);
      if (it.heading) fm.push("heading: " + yaml(it.heading));
    }
    var parts = (it.blocks || []).map(function (b) { return blockOut(b, html); }).filter(Boolean);
    if (!parts.length) return fm.concat("---").join("\n") + "\n";
    return fm.concat("---").join("\n") + "\n" + (html ? parts.join("\n") : "\n" + parts.join("\n\n")) + "\n";
  }

  /* ---------- preview ---------- */
  function placeholder(t) { return '<div class="ph">' + esc(t) + "</div>"; }
  function preview(it) {
    if (it.kind === "site")
      return "<h1>" + esc(it.siteTitle) + "</h1><p>" + esc(it.tagline) + "</p><p>" +
        (it.nav || []).map(function (n) { return "<a>" + esc(n.title) + "</a>"; }).join(" &nbsp; ") + "</p><p>" + esc(it.footerLine) + "</p>";
    if (it.kind === "gallery")
      return "<h1>" + esc(it.title) + "</h1>" + (it.images || []).filter(function (i) { return i.src; })
        .map(function (i) { return placeholder(i.src.split("/").pop() + (i.alt ? ": " + i.alt : "")); }).join("");
    var shown = it.kind === "page" && it.heading ? it.heading : it.title;
    var bare = it.layout === "home" && !it.heading;
    return (bare ? "" : "<h1>" + esc(shown || "Untitled") + "</h1>") + (it.blocks || []).map(function (b) {
      if (b.type === "image") return placeholder("Image: " + (b.src || "no path yet"));
      if (b.type === "html") return placeholder("HTML: " + (b.html || "").replace(/\s+/g, " ").slice(0, 110));
      return blockOut(b, true, "<a>$1</a>");
    }).join("") + (it.layout === "home" ? placeholder("The gallery tiles appear here") : "");
  }

  /* ---------- drawing ---------- */
  function renderIndex() {
    var all = Object.keys(Object.assign({}, LIVE, edits)).map(get);
    $("#index").innerHTML = GROUPS.map(function (g) {
      var list = all.filter(function (i) { return i.kind === g[0]; }).sort(function (a, b) {
        if (g[0] === "post") return String(b.date).localeCompare(String(a.date));
        if (g[0] === "gallery") return a.order - b.order;
        return (b.path === "index.html") - (a.path === "index.html") || String(a.title).localeCompare(String(b.title));
      });
      return '<div class="group"><h2>' + g[1] + "</h2>" + list.map(function (i) {
        var s = state(i);
        return '<button class="item" data-id="' + esc(i.id) + '" aria-current="' + (i.id === sel) + '"><span class="nm">' +
          esc(i.title || "Untitled") + "</span>" + (s === "live" ? "" : '<span class="dot ' + s + '" title="' + (s === "ready" ? "Ready to push" : "Edited") + '"></span>') + "</button>";
      }).join("") + "</div>";
    }).join("");
  }
  function renderBar() {
    var s = state(local);
    $("#state").textContent = { live: "Same as the site", edited: "Edited", ready: "Ready to push" }[s];
    $("#state").className = "pill " + s;
    $("#ready").hidden = s === "live";
    $("#ready").textContent = s === "ready" ? "Back to draft" : "Mark ready to push";
    $("#discard").hidden = s === "live";
    disarm();
  }
  function disarm() { var b = $("#discard"); b.classList.remove("armed"); b.textContent = isNew(local) ? "Delete draft" : "Undo my changes"; }

  function field(label, key, type, hint, opts) {
    var v = local[key] == null ? "" : local[key], id = "f-" + key, attr = ' id="' + id + '" data-k="' + key + '"';
    return '<div class="f"><label for="' + id + '">' + label + "</label>" + (opts
      ? "<select" + attr + ">" + opts.map(function (o) { return "<option" + (o === v ? " selected" : "") + ">" + o + "</option>"; }).join("") + "</select>"
      : "<input" + attr + ' type="' + type + '" value="' + esc(v) + '"' + (key === "category" ? ' list="cats"' : "") + ">") +
      (hint ? '<span class="hint">' + hint + "</span>" : "") + "</div>";
  }
  function fields() {
    if (local.kind === "post") return field("Title", "title", "text") + field("Date", "date", "date") +
      field("Category", "category", "text", "The small label under the title.") +
      field("Address", "slug", "text", isNew(local) ? "Last part of the link." : "Changing this breaks existing links.") +
      '<datalist id="cats"><option value="Drops"><option value="vignettes"></datalist>';
    if (local.kind === "page") return (local.layout === "home" || local.heading ? field("Big heading", "heading", "text", "The large line at the top. Leave empty for none.") : "") +
      field("Title", "title", "text", local.heading ? "Shown in the browser tab." : "") +
      (local.path === "index.html" ? "" : field("Address", "permalink", "text", "For example /now/")) +
      (isNew(local) ? field("Layout", "layout", "", "", ["page", "home", "default"]) : "");
    if (local.kind === "gallery") return field("Title", "title", "text") + field("Order", "order", "number", "Position on the homepage.") + field("Cover image", "cover", "text");
    return field("Site title", "siteTitle", "text") + field("Tagline", "tagline", "text") + field("Footer line", "footerLine", "text");
  }
  function moves() {
    return '<button class="btn icon" data-act="up" aria-label="Move up">↑</button><button class="btn icon" data-act="down" aria-label="Move down">↓</button>' +
      '<button class="btn icon" data-act="rm" aria-label="Remove">✕</button>';
  }
  function rows() {
    var key = LISTS[local.kind];
    if (key) return '<div class="blocks">' + (local[key] || []).map(function (r, i) {
      var f = key === "images" ? [["src", "/assets/images/galleries/…"], ["alt", "Description"]] : [["title", "About"], ["url", "/about/"]];
      return '<div class="block row" data-i="' + i + '">' + f.map(function (p) {
        return '<input data-b="' + p[0] + '" aria-label="' + p[0] + '" placeholder="' + p[1] + '" value="' + esc(r[p[0]]) + '">';
      }).join("") + moves() + "</div>";
    }).join("") + '</div><div class="addbar"><button class="btn" data-add="row">+ ' + (key === "images" ? "Image" : "Menu link") + "</button></div>";

    return '<div class="blocks">' + (local.blocks || []).map(function (b, i) {
      var name = BLOCKS.filter(function (x) { return x[0] === b.type; })[0][1], body, extra = "";
      if (b.type === "heading") extra = '<select class="btn icon" data-b="level" aria-label="Heading size"><option value="2">Large</option><option value="3"' + (b.level === 3 ? " selected" : "") + ">Small</option></select>";
      if (b.type === "list") extra = '<button class="btn icon" data-act="ordered">' + (b.ordered ? "1. Numbered" : "• Bulleted") + "</button>";
      if (b.type === "image") body = '<input data-b="src" aria-label="Image path" placeholder="/assets/images/blog/photo.jpg" value="' + esc(b.src) + '"><input data-b="alt" aria-label="Description" placeholder="Description" value="' + esc(b.alt) + '">';
      else if (b.type === "divider") body = "<hr>";
      else {
        var k = b.type === "list" ? "items" : b.type === "html" ? "html" : "text", v = k === "items" ? (b.items || []).join("\n") : b[k];
        body = '<textarea data-b="' + k + '" aria-label="' + name + '" placeholder="' + (k === "items" ? "One item per line" : k === "html" ? "HTML, kept exactly as typed" : "Write here. **bold**, *italic*, [link](https://…)") + '">' + esc(v) + "</textarea>";
      }
      return '<div class="block" data-i="' + i + '"><div class="bhead"><span class="bkind">' + name + "</span>" + extra + '<span class="spacer"></span>' + moves() + '</div><div class="bbody">' + body + "</div></div>";
    }).join("") + '</div><div class="addbar">' + BLOCKS.map(function (p) { return '<button class="btn" data-add="' + p[0] + '">+ ' + p[1] + "</button>"; }).join("") + "</div>";
  }
  function grow(t) { t.style.height = "auto"; t.style.height = t.scrollHeight + 2 + "px"; }
  function renderWork() {
    $("#fields").innerHTML = fields();
    $("#rows").innerHTML = rows();
    Array.prototype.forEach.call(document.querySelectorAll("#rows textarea"), grow);
    renderBar(); renderOutput();
  }
  function renderOutput() {
    $("#prev").innerHTML = preview(local);
    $("#out").textContent = output(local);
    $("#path").textContent = targetPath(local);
  }
  function select(id) {
    if (Object.keys(pending).length) flush();
    sel = id; local = copy(get(id));
    renderIndex(); renderWork();
    $("#scroll").scrollTop = 0;
  }
  function home() { select(LIVE["index.html"] ? "index.html" : Object.keys(LIVE)[0]); }

  /* ---------- input ---------- */
  function slugify(s) { return s.normalize("NFKD").toLowerCase().replace(/[\u0300-\u036f'’]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 80); }
  $("#work").addEventListener("input", function (e) {
    var el = e.target, k = el.dataset.k, b = el.dataset.b;
    if (k) {
      var auto = isNew(local) && k === "title" && (local.kind === "post" ? local.slug === slugify(local.title) : local.permalink === "/" + slugify(local.title) + "/");
      local[k] = k === "order" ? parseInt(el.value, 10) || 1 : el.value;
      if (auto) {
        var key = local.kind === "post" ? "slug" : "permalink", s = slugify(el.value);
        local[key] = $("#f-" + key).value = key === "slug" ? s : "/" + s + "/";
      }
    } else if (b) {
      var row = local[LISTS[local.kind] || "blocks"][+el.closest(".block").dataset.i];
      row[b] = b === "items" ? el.value.split("\n") : b === "level" ? +el.value : el.value;
      if (el.tagName === "TEXTAREA") grow(el);
    } else return;
    changed();
  });
  $("#work").addEventListener("click", function (e) {
    var btn = e.target.closest("button"); if (!btn) return;
    var key = LISTS[local.kind] || "blocks", arr = local[key] = local[key] || [], add = btn.dataset.add, act = btn.dataset.act;
    if (btn.id === "copy") {
      navigator.clipboard.writeText(output(local)).then(function () { btn.textContent = "Copied"; }, function () { btn.textContent = "Select and copy"; });
      setTimeout(function () { btn.textContent = "Copy"; }, 1600);
      return;
    }
    if (add) {
      arr.push(key === "images" ? { src: "", alt: "" } : key === "nav" ? { title: "", url: "" }
        : Object.assign({ id: uid(), type: add }, add === "heading" ? { level: 2 } : add === "list" ? { items: [""] } : {}));
    } else if (act) {
      var i = +btn.closest(".block").dataset.i;
      if (act === "rm") arr.splice(i, 1);
      else if (act === "up" && i > 0) arr.splice(i - 1, 0, arr.splice(i, 1)[0]);
      else if (act === "down" && i < arr.length - 1) arr.splice(i + 1, 0, arr.splice(i, 1)[0]);
      else if (act === "ordered") arr[i].ordered = !arr[i].ordered;
      else return;
    } else return;
    changed(); renderWork();
    if (add) { var f = document.querySelectorAll("#rows .block:last-child [data-b]")[0]; if (f) f.focus(); }
  });
  $("#index").addEventListener("click", function (e) { var b = e.target.closest(".item"); if (b) select(b.dataset.id); });
  $("#ready").addEventListener("click", function () { var r = local.status === "ready"; local.status = r ? "draft" : "ready"; changed(); });
  $("#discard").addEventListener("click", function () {
    var b = $("#discard");
    if (!b.classList.contains("armed")) {
      b.classList.add("armed"); b.textContent = isNew(local) ? "Really delete?" : "Really undo?";
      setTimeout(function () { if (local) disarm(); }, 4000);
      return;
    }
    var id = local.id; delete edits[id]; queue(id);
    if (LIVE[id]) select(id); else home();
  });
  function create(kind) {
    var it = { id: uid(), kind: kind, status: "draft", blocks: [{ id: uid(), type: "paragraph", text: "" }] };
    if (kind === "post") Object.assign(it, { title: "Untitled post", slug: "untitled-post", category: "Drops", date: new Date().toLocaleDateString("sv") });
    else Object.assign(it, { title: "Untitled page", permalink: "/untitled-page/", layout: "page" });
    it.updatedAt = new Date().toISOString();
    edits[it.id] = it; queue(it.id); select(it.id);
    $("#f-title").focus(); $("#f-title").select();
  }
  $("#newPost").addEventListener("click", function () { create("post"); });
  $("#newPage").addEventListener("click", function () { create("page"); });
  window.addEventListener("blur", flush);

  /* ---------- storage ---------- */
  function lock(on) { $("#work").inert = on; $("#newPost").disabled = $("#newPage").disabled = on; }
  function banner(t) { $("#banner").hidden = !t; $("#banner").textContent = t || ""; }
  function offline(why) {
    clearTimeout(slow); db = null; answered = true; lock(false); say("Not saving");
    banner("Your edits can't be saved right now (" + why + "). You can still read everything. If you write something, use Copy to keep it.");
  }
  function onSnap(snap) {
    var next = {};
    snap.docs.forEach(function (d) {
      var v = d.data();                       // frozen: copy, never assign to it
      if (v && v.kind && v.updatedAt) next[d.id] = Object.assign({}, v, { id: d.id });
    });
    Object.keys(pending).concat(inflight || []).forEach(function (id) {
      if (edits[id]) next[id] = edits[id]; else delete next[id];
    });
    edits = next;
    if (!answered && !(snap.metadata && snap.metadata.fromCache)) {
      clearTimeout(slow); answered = true; banner(""); lock(false); say("All changes saved");
    }
    var cur = get(sel);
    if (!cur) home();
    else if (cur.updatedAt !== local.updatedAt) select(sel);
    else renderIndex();
  }

  home(); lock(true); say("Loading your saved edits…");
  var slow = setTimeout(function () { banner("Still waiting for your saved edits. Editing unlocks as soon as they arrive."); }, 10000);
  if (!(window.claude && window.claude.use)) offline("storage isn't available here");
  else window.claude.use("db").then(function (x) {
    if (!x) return offline("you may be signed out of Claude");
    db = x;
    db.collection("items").onSnapshot(function (snap) {
      try { onSnap(snap); } catch (e) { offline("loading failed: " + e.message); }
    }, function (e) { offline((e && e.message) || "storage refused"); });
  }).catch(function (e) { offline((e && e.message) || "storage didn't load"); });
})();
