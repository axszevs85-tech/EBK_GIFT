const tg = window.Telegram.WebApp;
tg.ready();
tg.expand();

const $ = (id) => document.getElementById(id);
let tab = "gifts";
let S = null;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function toast(text) {
  const t = $("toast");
  t.textContent = text;
  t.classList.remove("hidden");
  setTimeout(() => t.classList.add("hidden"), 2500);
}

async function api(path, body) {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ init_data: tg.initData, ...body })
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Xatolik");
  return data;
}

function ago(t) {
  const m = Math.max(1, Math.floor((Date.now() / 1000 - t) / 60));
  if (m < 60) return m + " daq oldin";
  return Math.floor(m / 60) + " soat oldin";
}

function snow() {
  const box = $("snow");
  for (let i = 0; i < 36; i++) {
    const f = document.createElement("i");
    f.textContent = "❄";
    f.style.left = Math.random() * 100 + "%";
    f.style.fontSize = 8 + Math.random() * 14 + "px";
    f.style.animationDuration = 7 + Math.random() * 10 + "s";
    f.style.animationDelay = -Math.random() * 14 + "s";
    f.style.opacity = 0.3 + Math.random() * 0.6;
    box.appendChild(f);
  }
}

function renderTop() {
  $("uname").textContent = S.username;
  $("ava").textContent = (S.username[0] || "?").toUpperCase();
  $("coins").textContent = S.coins;
  $("crys").textContent = S.crystals;
  $("lvl").textContent = S.level + " daraja  (" +
    S.xp_in_level + "/" + S.xp_need + " XP)";
  $("xpf").style.width = (S.xp_in_level * 100 / S.xp_need) + "%";
  $("note").textContent = "Sotishda " + S.sell_fee +
    "% komissiya olinadi.";
}

function renderCases() {
  const box = $("cases");
  box.innerHTML = "";
  S.cases.filter((c) => c.tab === tab).forEach((c) => {
    const d = el("div", "case");
    d.appendChild(el("div", "ic", c.emoji));
    d.appendChild(el("div", "t", c.title));
    d.appendChild(el("div", "c",
      c.cost === 0 ? "BEPUL (24 soatda 1)" : "🪙 " + c.cost));
    d.appendChild(el("div", "prev",
      c.items.map((i) => i.e).join(" ")));
    d.appendChild(el("div", "chance",
      c.items.map((i) => i.name + " " + i.chance + "%").join("\n")));

    const b = el("button", "", "Ochish");
    if (c.cost === 0 && S.daily_left > 0) {
      const h = Math.ceil(S.daily_left / 3600);
      b.textContent = "~" + h + " soatdan keyin";
      b.disabled = true;
    }
    b.onclick = () => openCase(c.id, b);
    d.appendChild(b);
    box.appendChild(d);
  });
}

function renderInv() {
  const box = $("inv");
  box.innerHTML = "";
  if (!S.inventory.length) {
    box.appendChild(el("div", "empty", "Hozircha bo'sh"));
    return;
  }
  S.inventory.forEach((i) => {
    const d = el("div", "item r-" + i.rarity);
    d.appendChild(el("div", "e", i.emoji));
    d.appendChild(el("div", "", i.item_name));
    d.appendChild(el("div", "v", "🪙 " + i.payout));
    const b = el("button", "", "Sotish");
    b.onclick = () => sell(i.id, b);
    d.appendChild(b);
    box.appendChild(d);
  });
}

async function loadFeed() {
  try {
    const r = await fetch("/api/feed");
    const list = await r.json();
    const box = $("feed");
    box.innerHTML = "";
    if (!list.length) {
      box.appendChild(el("div", "empty", "Hali yutuq yo'q"));
      return;
    }
    list.forEach((f) => {
      const d = el("div", "fi");
      d.appendChild(el("div", "e", f.emoji));
      const w = el("div");
      w.appendChild(el("div", "n", f.username + ": " + f.item_name));
      w.appendChild(el("div", "a", ago(f.created_at)));
      d.appendChild(w);
      box.appendChild(d);
    });
  } catch (e) {}
}


async function load() {
  try {
    S = await api("/api/me", {});
    renderTop();
    renderCases();
    renderInv();
    loadFeed();
  } catch (e) {
    toast(e.message);
  }
}

async function openCase(id, btn) {
  btn.disabled = true;
  try {
    const r = await api("/api/open", { case_id: id });
    $("me").textContent = r.reward.e;
    $("mt").textContent = r.reward.name;
    $("mr").textContent = r.reward.rarity;
    $("modal").classList.remove("hidden");
    if (tg.HapticFeedback) {
      tg.HapticFeedback.notificationOccurred("success");
    }
    await load();
  } catch (e) {
    toast(e.message);
    btn.disabled = false;
  }
}

async function sell(id, btn) {
  btn.disabled = true;
  try {
    const r = await api("/api/sell", { item_id: id });
    toast("+" + r.sold + " tanga");
    await load();
  } catch (e) {
    toast(e.message);
    btn.disabled = false;
  }
}

function openDeposit() {
  if (!S) return;
  const box = $("packs");
  box.innerHTML = "";
  $("deprate").textContent =
    "To'lov Telegram Stars orqali. Tanga avtomatik qo'shiladi.";
  S.packs.forEach((p) => {
    const b = el("button", "pack");
    b.appendChild(document.createTextNode("⭐ " + p.stars));
    b.appendChild(el("small", "", "= " + p.coins + " 🪙"));
    b.onclick = () => buy(p.stars);
    box.appendChild(b);
  });
  $("dep").classList.remove("hidden");
}

async function buy(stars) {
  try {
    const r = await api("/api/invoice", { stars: stars });
    tg.openInvoice(r.link, (status) => {
      if (status === "paid") {
        $("dep").classList.add("hidden");
        toast("To'lov qabul qilindi ✅");
        setTimeout(load, 1500);
        setTimeout(load, 5000);
      } else if (status === "failed") {
        toast("To'lov amalga oshmadi");
      }
    });
  } catch (e) {
    toast(e.message);
  }
}

document.querySelectorAll(".tab").forEach((b) => {
  b.onclick = () => {
    document.querySelectorAll(".tab")
      .forEach((x) => x.classList.remove("on"));
    b.classList.add("on");
    tab = b.dataset.t;
    if (S) renderCases();
  };
});

$("mc").onclick = () => $("modal").classList.add("hidden");
$("depc").onclick = () => $("dep").classList.add("hidden");
$("plus").onclick = openDeposit;

snow();
load();
