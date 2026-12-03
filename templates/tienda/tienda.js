/* =============================================================================
   tienda.js - Lógica del frontend (/tienda/)
   -----------------------------------------------------------------------------
   SPA en JavaScript puro (sin frameworks). Nunca toca la base de datos:
   todo pasa por la API REST con fetch() + token JWT en el header
   "Authorization: Bearer <access>".
   BLOQUES:
     1. Utilidades (formato CLP, fechas, escape de HTML)
     2. Sesión JWT (localStorage + decodificar claims)
     3. Cliente HTTP: api() con renovación automática del token (refresh)
     4. Monitor de la API y avisos (toasts)
     5. Cabecera, login, registro, logout y modal del token
     6. Vista Catálogo (filtros django-filter, búsqueda, orden, paginación)
     7. Vista Carro (persistente en PostgreSQL) + checkout
     8. Vista Mis órdenes (pagar = transacción que descuenta stock)
     9. Vista Administración (solo rol ADMIN)
    10. Vista Estado del sistema (salud + pruebas de seguridad en vivo)
    11. Enrutador por hash (#/catalogo, #/carro, ...)
   ============================================================================= */
(() => {
  "use strict";

  /* ===================== 1. UTILIDADES ===================== */
  const $ = (sel, el = document) => el.querySelector(sel);
  const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
  const CLP = new Intl.NumberFormat("es-CL", { style: "currency", currency: "CLP", maximumFractionDigits: 0 });
  const plata = (v) => CLP.format(Number(v || 0));
  const fecha = (v) => (v ? new Date(v).toLocaleString("es-CL", { dateStyle: "short", timeStyle: "short" }) : "—");
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const cargando = (txt = "Cargando…") => `<div class="cargando"><div class="spinner"></div>${esc(txt)}</div>`;
  const ESTADOS = { PENDIENTE: "Pendiente", PAGADO: "Pagado", ENTREGADO: "Entregado", CANCELADO: "Cancelado" };
  // Copia de Orden.TRANSICIONES (ordenes/models.py). Solo decide qué botones mostrar:
  // quien valida de verdad la transición es el backend (responde 409 si no corresponde).
  const TRANSICIONES = { PENDIENTE: ["PAGADO", "CANCELADO"], PAGADO: ["ENTREGADO", "CANCELADO"], ENTREGADO: [], CANCELADO: [] };

  const ICONOS = {
    cpu: '<rect x="5" y="5" width="14" height="14" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/>',
    gpu: '<rect x="2" y="6" width="20" height="11" rx="2"/><circle cx="9" cy="11.5" r="3"/><circle cx="16.5" cy="11.5" r="2"/><path d="M5 17v3M9 17v3M2 9H1"/>',
    ram: '<rect x="2" y="7" width="20" height="9" rx="1"/><path d="M6 10v3M10 10v3M14 10v3M18 10v3M4 16v3M20 16v3"/>',
    ssd: '<rect x="2" y="7" width="20" height="10" rx="2"/><path d="M6 12h7M17 11v2M20 11v2"/>',
    caja: '<path d="M21 8 12 3 3 8v8l9 5 9-5z"/><path d="M3 8l9 5 9-5M12 13v8"/>',
  };
  const icono = (categoria) => {
    const c = String(categoria || "").toLowerCase();
    const k = c.includes("proces") ? "cpu" : c.includes("video") || c.includes("gráf") ? "gpu"
      : c.includes("ram") || c.includes("memoria") ? "ram" : c.includes("almacen") || c.includes("ssd") || c.includes("disco") ? "ssd" : "caja";
    return `<svg viewBox="0 0 24 24">${ICONOS[k]}</svg>`;
  };

  /* ===================== 2. SESIÓN JWT ===================== */
  const Sesion = {
    get access() { return localStorage.getItem("tienda.access"); },
    get refresh() { return localStorage.getItem("tienda.refresh"); },
    guardar(access, refresh) {
      if (access) localStorage.setItem("tienda.access", access);
      if (refresh) localStorage.setItem("tienda.refresh", refresh);
    },
    limpiar() { localStorage.removeItem("tienda.access"); localStorage.removeItem("tienda.refresh"); },
    // El payload del JWT es JSON en base64url: se puede LEER en el cliente,
    // pero no modificar (la firma HS256 la verifica el servidor).
    decodificar(token, parte = 1) {
      try {
        const b64 = token.split(".")[parte].replace(/-/g, "+").replace(/_/g, "/");
        return JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))));
      } catch { return null; }
    },
    get claims() { return this.access ? this.decodificar(this.access) : null; },
    get conectado() { return !!this.claims; },
    get esAdmin() { return this.claims?.rol === "ADMIN"; },
  };

  /* ===================== 3. CLIENTE HTTP ===================== */
  // pedir(): hace la petición y la registra en el monitor. No lanza errores.
  async function pedir(metodo, ruta, cuerpo, { token = Sesion.access } = {}) {
    const headers = { Accept: "application/json" };
    if (cuerpo !== undefined) headers["Content-Type"] = "application/json";
    if (token) headers.Authorization = `Bearer ${token}`;
    const t0 = performance.now();
    let status = 0, datos = null;
    try {
      // credentials:"omit" -> solo cuenta el JWT (no la cookie de sesión del /admin/).
      const resp = await fetch(ruta, { method: metodo, headers, credentials: "omit", body: cuerpo !== undefined ? JSON.stringify(cuerpo) : undefined });
      status = resp.status;
      const texto = await resp.text();
      try { datos = texto ? JSON.parse(texto) : null; } catch { datos = { detail: texto.slice(0, 300) }; }
    } catch {
      datos = { detail: "No se pudo conectar con el servidor." };
    }
    const ms = performance.now() - t0;
    registrar({ metodo, ruta, status, ms, datos, conToken: !!token });
    return { ok: status >= 200 && status < 300, status, datos, ms };
  }

  // api(): igual que pedir(), pero si el access venció (401) usa el refresh
  // para pedir uno nuevo (POST /api/auth/refresh/) y reintenta una vez.
  async function api(metodo, ruta, cuerpo) {
    let r = await pedir(metodo, ruta, cuerpo);
    if (r.status === 401 && Sesion.refresh && !ruta.startsWith("/api/auth/login")) {
      if (await renovarToken()) r = await pedir(metodo, ruta, cuerpo);
    }
    if (!r.ok) throw r;
    return r.datos;
  }

  async function renovarToken() {
    const r = await pedir("POST", "/api/auth/refresh/", { refresh: Sesion.refresh }, { token: null });
    if (r.ok) { Sesion.guardar(r.datos.access, r.datos.refresh); return true; }
    Sesion.limpiar();
    pintarSesion();
    toast("Tu sesión expiró. Ingresa nuevamente.", "aviso");
    return false;
  }

  // Recorre todas las páginas de un listado paginado (PageNumberPagination).
  async function todas(ruta) {
    let url = ruta, resultados = [];
    while (url) {
      const d = await api("GET", url);
      if (!d.results) return d;
      resultados = resultados.concat(d.results);
      url = d.next ? new URL(d.next).pathname + new URL(d.next).search : null;
    }
    return resultados;
  }

  // Convierte cualquier error de la API en texto legible.
  function mensajesError(e) {
    const d = e?.datos;
    if (!d) return [`Error HTTP ${e?.status ?? "?"}`];
    if (typeof d === "string") return [d];
    const lista = [];
    if (d.detail) lista.push(String(d.detail));
    (d.faltantes || []).forEach((f) => lista.push(`${f.producto} (${f.sku}): pediste ${f.solicitado}, hay ${f.disponible} disponibles`));
    Object.entries(d).forEach(([k, v]) => {
      if (["detail", "faltantes", "code", "messages"].includes(k)) return;
      lista.push(`${k}: ${Array.isArray(v) ? v.join(" ") : typeof v === "object" ? JSON.stringify(v) : v}`);
    });
    return lista.length ? lista : [`Error HTTP ${e.status}`];
  }
  const errorTexto = (e) => `${e?.status ? `HTTP ${e.status} · ` : ""}${mensajesError(e).join(" · ")}`;
  const errorHtml = (e) => {
    const m = mensajesError(e);
    return `<div class="alerta"><strong>HTTP ${esc(e?.status)}</strong> — ${esc(m[0])}${m.length > 1 ? `<ul>${m.slice(1).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}</div>`;
  };

  /* ===================== 4. MONITOR Y AVISOS ===================== */
  const historial = [];
  function registrar(p) {
    historial.unshift({ ...p, hora: new Date() });
    if (historial.length > 60) historial.pop();
    $("#monitor-n").textContent = historial.length;
    if (!$("#monitor").hidden) pintarMonitor();
  }
  function pintarMonitor() {
    $("#monitor-lista").innerHTML = historial.map((p) => {
      let cuerpo = JSON.stringify(p.datos, null, 2) ?? "(sin contenido)";
      if (cuerpo.length > 4000) cuerpo = cuerpo.slice(0, 4000) + "\n… (recortado)";
      return `<li><details><summary>
        <span class="metodo m-${p.metodo}">${p.metodo}</span>
        <span class="ruta" title="${esc(p.ruta)}">${p.conToken ? "🔒 " : ""}${esc(p.ruta)}</span>
        <span class="st st-${String(p.status)[0]}">${p.status || "ERR"}</span>
        <span class="ms">${p.ms.toFixed(0)} ms</span><span>▸</span>
      </summary><pre>${esc(p.hora.toLocaleTimeString("es-CL"))} · respuesta:\n${esc(cuerpo)}</pre></details></li>`;
    }).join("") || '<li class="muted" style="padding:10px">Aún no hay peticiones.</li>';
  }
  $("#monitor-boton").addEventListener("click", () => { $("#monitor").hidden = !$("#monitor").hidden; pintarMonitor(); });
  $("#monitor-cerrar").addEventListener("click", () => { $("#monitor").hidden = true; });
  $("#monitor-limpiar").addEventListener("click", () => { historial.length = 0; $("#monitor-n").textContent = 0; pintarMonitor(); });

  function toast(texto, tipo = "ok") {
    const el = document.createElement("div");
    el.className = `toast ${tipo}`;
    el.textContent = texto;
    $("#toasts").append(el);
    setTimeout(() => el.remove(), tipo === "error" ? 7000 : 4000);
  }

  /* ===================== 5. CABECERA Y SESIÓN ===================== */
  function pintarSesion() {
    const c = Sesion.claims;
    $("#nav-admin").hidden = !Sesion.esAdmin;
    if (!c) {
      $("#sesion").innerHTML = '<button class="btn btn-primario" id="btn-ingresar">Ingresar</button>';
      $("#btn-ingresar").onclick = () => abrirLogin();
      $("#badge-carro").hidden = true;
      return;
    }
    $("#sesion").innerHTML = `
      <div class="usuario-chip" title="Datos leídos del token JWT">
        <span class="avatar">${esc((c.username || "?")[0])}</span>
        <span>${esc(c.username)}</span><span class="rol rol-${esc(c.rol)}">${esc(c.rol)}</span>
      </div>
      <button class="btn btn-fantasma btn-mini" id="btn-jwt" title="Ver los claims del token">JWT</button>
      <button class="btn btn-fantasma btn-mini" id="btn-salir">Salir</button>`;
    $("#btn-jwt").onclick = abrirJwt;
    $("#btn-salir").onclick = cerrarSesion;
  }

  async function actualizarBadge(carro) {
    if (!Sesion.conectado || Sesion.esAdmin) { $("#badge-carro").hidden = true; return; }
    try {
      carro = carro || (await api("GET", "/api/carro/"));
      $("#badge-carro").textContent = carro.total_items;
      $("#badge-carro").hidden = !carro.total_items;
    } catch { /* sin carro visible */ }
  }

  // ---- Modales
  const abrirModal = (id) => { $(id).hidden = false; };
  $$(".modal").forEach((m) => {
    m.addEventListener("click", (ev) => { if (ev.target === m || ev.target.closest("[data-cerrar]")) m.hidden = true; });
  });
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") $$(".modal").forEach((m) => (m.hidden = true)); });

  function abrirLogin(motivo) {
    cambiarPestana("ingresar");
    $("#login-motivo").innerHTML = motivo
      ? `<strong>${esc(motivo)}</strong>`
      : 'POST <code>/api/auth/login/</code> → tokens <b>access</b> y <b>refresh</b> con el claim <b>rol</b>.';
    $$("#modal-login .alerta").forEach((a) => (a.hidden = true));
    abrirModal("#modal-login");
    setTimeout(() => $("#form-login [name=username]").focus(), 50);
  }
  function cambiarPestana(nombre) {
    $$("[data-pestana]").forEach((b) => b.classList.toggle("activa", b.dataset.pestana === nombre));
    $("#form-login").hidden = nombre !== "ingresar";
    $("#form-registro").hidden = nombre !== "registro";
  }
  $$("[data-pestana]").forEach((b) => b.addEventListener("click", () => cambiarPestana(b.dataset.pestana)));
  $$("[data-demo]").forEach((b) => b.addEventListener("click", () => {
    $("#form-login [name=username]").value = b.dataset.demo;
    $("#form-login [name=password]").focus();
  }));

  async function ingresar(username, password) {
    const d = await api("POST", "/api/auth/login/", { username, password });
    Sesion.guardar(d.access, d.refresh);
    pintarSesion();
    $("#modal-login").hidden = true;
    toast(`Bienvenido/a ${d.usuario.username} · rol ${d.usuario.rol} (claim del JWT)`);
    if (d.usuario.rol === "ADMIN") location.hash = "#/admin"; else navegar();
    actualizarBadge();
  }

  $("#form-login").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = ev.target, alerta = $(".alerta", f), btn = $("button[type=submit]", f);
    btn.disabled = true; alerta.hidden = true;
    try { await ingresar(f.username.value.trim(), f.password.value); f.reset(); }
    catch (e) { alerta.innerHTML = esc(e.status === 401 ? "Usuario o contraseña incorrectos (HTTP 401)." : errorTexto(e)); alerta.hidden = false; }
    finally { btn.disabled = false; }
  });

  $("#form-registro").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = ev.target, alerta = $(".alerta", f), btn = $("button[type=submit]", f);
    const datos = Object.fromEntries(new FormData(f));
    btn.disabled = true; alerta.hidden = true;
    try {
      const u = await api("POST", "/api/auth/registro/", datos);
      toast(`Cuenta creada: ${u.username} (rol ${u.rol})`);
      await ingresar(datos.username, datos.password);
      f.reset();
    } catch (e) { alerta.innerHTML = mensajesError(e).map(esc).join("<br>"); alerta.hidden = false; }
    finally { btn.disabled = false; }
  });

  async function cerrarSesion() {
    // El logout manda el refresh a la lista negra del servidor. El carro NO se borra.
    if (Sesion.refresh) await pedir("POST", "/api/auth/logout/", { refresh: Sesion.refresh });
    Sesion.limpiar();
    pintarSesion();
    toast("Sesión cerrada: refresh token en lista negra. Tu carro sigue guardado en PostgreSQL.");
    location.hash = "#/catalogo";
    navegar();
  }

  function abrirJwt() {
    const t = Sesion.access, c = Sesion.claims, h = Sesion.decodificar(t, 0);
    if (!c) return;
    const restante = Math.round((c.exp * 1000 - Date.now()) / 60000);
    const [p1, p2, p3] = t.split(".");
    $("#jwt-contenido").innerHTML = `
      <p class="muted">El access token viaja en cada petición como <code>Authorization: Bearer …</code>.
      Sus claims se pueden leer, pero si se modifican la firma deja de coincidir y la API responde 401.</p>
      <div class="tabla-env"><table>
        <tr><th>Claim</th><th>Valor</th><th>Significado</th></tr>
        <tr><td><code>username</code></td><td><b>${esc(c.username)}</b></td><td>Claim personalizado</td></tr>
        <tr><td><code>rol</code></td><td><span class="rol rol-${esc(c.rol)}">${esc(c.rol)}</span></td><td>Claim personalizado: decide los permisos</td></tr>
        <tr><td><code>es_admin</code></td><td>${esc(c.es_admin)}</td><td>Claim personalizado</td></tr>
        <tr><td><code>user_id</code></td><td>${esc(c.user_id)}</td><td>Id del usuario en PostgreSQL</td></tr>
        <tr><td><code>token_type</code></td><td>${esc(c.token_type)}</td><td>access (vida corta) / refresh</td></tr>
        <tr><td><code>exp</code></td><td>${fecha(c.exp * 1000)}</td><td>${restante > 0 ? `Vence en ${restante} min (luego se usa el refresh)` : "Vencido: se renovará solo"}</td></tr>
        <tr><td><code>alg</code></td><td>${esc(h?.alg)}</td><td>Firma HMAC-SHA256 con la SECRET_KEY</td></tr>
      </table></div>
      <p style="margin:14px 0 6px"><b>Token</b> <span class="muted">(<span style="color:#dc2626">header</span>.<span style="color:#9333ea">payload</span>.<span style="color:#0284c7">firma</span>)</span></p>
      <div class="jwt-raw"><span class="h">${esc(p1)}</span>.<span class="p">${esc(p2)}</span>.<span class="s">${esc(p3)}</span></div>
      <p style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">
        <button class="btn btn-oscuro btn-mini" id="copiar-jwt">Copiar access token (para Swagger → Authorize)</button>
        <a class="btn btn-mini" href="/api/docs/" target="_blank" rel="noopener">Abrir Swagger</a>
      </p>`;
    $("#copiar-jwt").onclick = async () => {
      try { await navigator.clipboard.writeText(t); toast("Token copiado. En Swagger: Authorize → pegar."); }
      catch { toast("No se pudo copiar automáticamente.", "aviso"); }
    };
    abrirModal("#modal-jwt");
  }

  /* ===================== 6. CATÁLOGO ===================== */
  const filtros = { search: "", categoria: "", marca: "", precio_min: "", precio_max: "", disponible: false, ordering: "nombre", page: 1 };
  let categoriasCache = null;
  async function categorias(forzar = false) {
    if (!categoriasCache || forzar) categoriasCache = await todas("/api/categorias/");
    return categoriasCache;
  }
  function queryProductos() {
    const q = new URLSearchParams();
    Object.entries(filtros).forEach(([k, v]) => {
      if (k === "disponible") { if (v) q.set(k, "true"); }
      else if (k === "page") { if (v > 1) q.set(k, v); }
      else if (v !== "" && v !== null) q.set(k, v);
    });
    const s = q.toString();
    return `/api/productos/${s ? "?" + s : ""}`;
  }

  async function vistaCatalogo(cont) {
    const cats = await categorias();
    cont.innerHTML = `
      <div class="encabezado">
        <div><h1>Catálogo de componentes</h1>
        <p class="muted">Lectura pública (sin token). Los filtros se resuelven en el servidor con <b>django-filter</b>, búsqueda y ordenamiento de DRF.</p></div>
      </div>
      <div class="catalogo">
        <aside class="panel filtros">
          <h3>Filtros <button class="btn btn-mini" id="f-limpiar" type="button">Limpiar</button></h3>
          <form class="form" id="form-filtros">
            <label>Buscar <input name="search" placeholder="ryzen, rtx, nvme…" value="${esc(filtros.search)}"></label>
            <label>Categoría <select name="categoria"><option value="">Todas</option>
              ${cats.map((c) => `<option value="${c.id}" ${String(filtros.categoria) === String(c.id) ? "selected" : ""}>${esc(c.nombre)} (${c.total_productos})</option>`).join("")}
            </select></label>
            <label>Marca <input name="marca" placeholder="AMD, Intel, Kingston…" value="${esc(filtros.marca)}"></label>
            <div class="fila2">
              <label>Precio mín. <input name="precio_min" type="number" min="0" step="1000" value="${esc(filtros.precio_min)}"></label>
              <label>Precio máx. <input name="precio_max" type="number" min="0" step="1000" value="${esc(filtros.precio_max)}"></label>
            </div>
            <label class="check"><input type="checkbox" name="disponible" ${filtros.disponible ? "checked" : ""}> Solo con stock</label>
            <label>Ordenar por <select name="ordering">
              ${[["nombre", "Nombre A-Z"], ["precio", "Precio: menor a mayor"], ["-precio", "Precio: mayor a menor"], ["-stock", "Más stock"], ["-creado", "Más nuevos"]]
                .map(([v, t]) => `<option value="${v}" ${filtros.ordering === v ? "selected" : ""}>${t}</option>`).join("")}
            </select></label>
            <button class="btn btn-primario btn-bloque">Aplicar filtros</button>
          </form>
        </aside>
        <section>
          <div class="barra-resultados"><span id="total-productos" class="muted"></span><code class="query" id="query"></code></div>
          <div id="grilla"></div>
          <div class="paginacion" id="paginacion"></div>
        </section>
      </div>`;

    const form = $("#form-filtros");
    const leer = () => {
      Object.assign(filtros, {
        search: form.search.value.trim(), categoria: form.categoria.value, marca: form.marca.value.trim(),
        precio_min: form.precio_min.value, precio_max: form.precio_max.value,
        disponible: form.disponible.checked, ordering: form.ordering.value, page: 1,
      });
      cargarProductos();
    };
    form.addEventListener("submit", (ev) => { ev.preventDefault(); leer(); });
    form.addEventListener("change", (ev) => { if (ev.target.type !== "text" && ev.target.type !== "number") leer(); });
    $("#f-limpiar").onclick = () => {
      Object.assign(filtros, { search: "", categoria: "", marca: "", precio_min: "", precio_max: "", disponible: false, ordering: "nombre", page: 1 });
      vistaCatalogo(cont);
    };
    await cargarProductos();
  }

  async function cargarProductos() {
    const ruta = queryProductos();
    $("#query").textContent = `GET ${ruta}`;
    $("#grilla").innerHTML = cargando("Consultando la API…");
    let d;
    try { d = await api("GET", ruta); }
    catch (e) { $("#grilla").innerHTML = errorHtml(e); return; }
    $("#total-productos").innerHTML = `<b>${d.count}</b> producto(s) encontrados`;
    if (!d.results.length) {
      $("#grilla").innerHTML = `<div class="panel vacio">${icono("")}<p>No hay productos con esos filtros.</p></div>`;
      $("#paginacion").innerHTML = "";
      return;
    }
    $("#grilla").innerHTML = `<div class="grilla">${d.results.map(tarjetaProducto).join("")}</div>`;
    const paginas = Math.ceil(d.count / 10);
    $("#paginacion").innerHTML = paginas > 1 ? `
      <button class="btn btn-mini" data-pag="-1" ${d.previous ? "" : "disabled"}>‹ Anterior</button>
      <span class="muted">Página ${filtros.page} de ${paginas}</span>
      <button class="btn btn-mini" data-pag="1" ${d.next ? "" : "disabled"}>Siguiente ›</button>` : "";
    $$("[data-pag]").forEach((b) => (b.onclick = () => { filtros.page += Number(b.dataset.pag); cargarProductos(); window.scrollTo({ top: 0, behavior: "smooth" }); }));
    $$("[data-agregar]").forEach((b) => (b.onclick = () => agregarAlCarro(b)));
  }

  function tarjetaProducto(p) {
    const s = p.stock, clase = s === 0 ? "stock-cero" : s <= 5 ? "stock-bajo" : "stock-ok";
    const txt = s === 0 ? "Agotado" : s <= 5 ? `¡Últimas ${s} unidades!` : `${s} en stock`;
    const admin = Sesion.esAdmin;
    return `<article class="producto ${p.activo ? "" : "inactivo"}">
      <div class="producto-img">${icono(p.categoria_nombre)}<span class="chip">${esc(p.categoria_nombre)}</span></div>
      <h3>${esc(p.nombre)}</h3>
      <div class="muted" style="font-size:13px">${esc(p.marca)} · SKU ${esc(p.sku)}${p.activo ? "" : ' · <b style="color:#dc2626">INACTIVO</b>'}</div>
      <div class="precio">${plata(p.precio)}</div>
      <div class="stock ${clase}">● ${txt}</div>
      <div class="acciones">
        ${admin ? `<a class="btn btn-mini" href="#/admin">Gestionar en Administración</a>` : `
        <input type="number" min="1" max="${s}" value="1" aria-label="Cantidad" ${s ? "" : "disabled"}>
        <button class="btn btn-primario" data-agregar="${p.id}" ${s ? "" : "disabled"}>Agregar</button>`}
      </div>
    </article>`;
  }

  async function agregarAlCarro(btn) {
    if (!Sesion.conectado) { abrirLogin("Para agregar al carro inicia sesión (el carro se guarda en PostgreSQL ligado a tu usuario)."); return; }
    const cantidad = Number(btn.previousElementSibling.value || 1);
    btn.disabled = true;
    try {
      const carro = await api("POST", "/api/carro/", { producto: Number(btn.dataset.agregar), cantidad });
      toast(`Agregado al carro (${carro.total_items} productos · ${plata(carro.total)})`);
      actualizarBadge(carro);
    } catch (e) { toast(errorTexto(e), "error"); }
    finally { btn.disabled = false; }
  }

  /* ===================== 7. CARRO ===================== */
  function pedirLogin(cont, titulo, texto) {
    cont.innerHTML = `<div class="panel vacio">
      <svg viewBox="0 0 24 24"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>
      <h2>${esc(titulo)}</h2><p>${texto}</p>
      <button class="btn btn-primario" id="btn-login-vista">Iniciar sesión</button></div>`;
    $("#btn-login-vista").onclick = () => abrirLogin();
  }

  async function vistaCarro(cont) {
    if (!Sesion.conectado) return pedirLogin(cont, "Tu carro está protegido", "Requiere token JWT (<code>IsAuthenticated</code>). Sin token la API responde <b>401</b>.");
    const carro = await api("GET", "/api/carro/");
    pintarCarro(cont, carro);
  }

  function pintarCarro(cont, carro) {
    actualizarBadge(carro);
    const items = carro.items;
    cont.innerHTML = `
      <div class="encabezado"><div><h1>Mi carro</h1>
        <p class="muted">Usuario <b>${esc(carro.usuario)}</b> · última modificación ${fecha(carro.actualizado)}</p></div></div>
      <div class="info">💾 <span>Este carro está guardado en <b>PostgreSQL</b> (tablas <code>carro_carro</code> e <code>carro_itemcarro</code>), no en el navegador.
        Prueba: <b>Salir</b> → volver a ingresar → los productos siguen aquí. Agregar al carro <b>no</b> descuenta stock; eso ocurre recién al <b>pagar</b>.</span></div>
      <div class="panel">
        ${items.length ? `<div class="tabla-env"><table>
          <tr><th>Producto</th><th>SKU</th><th class="num">Precio</th><th>Cantidad</th><th class="num">Subtotal</th><th class="num">Stock</th><th></th></tr>
          ${items.map((i) => `<tr>
            <td><b>${esc(i.producto_nombre)}</b></td><td><code>${esc(i.sku)}</code></td>
            <td class="num">${plata(i.precio_unitario)}</td>
            <td><div class="cantidad">
              <button data-cant="${i.id}" data-valor="${i.cantidad - 1}" aria-label="Restar">−</button>
              <span>${i.cantidad}</span>
              <button data-cant="${i.id}" data-valor="${i.cantidad + 1}" aria-label="Sumar">+</button></div></td>
            <td class="num"><b>${plata(i.subtotal)}</b></td>
            <td class="num ${i.cantidad > i.stock_disponible ? "stock-cero" : "muted"}">${i.stock_disponible}</td>
            <td class="num"><button class="btn btn-mini btn-peligro" data-quitar="${i.id}">Quitar</button></td></tr>`).join("")}
        </table></div>
        <div class="resumen">
          <button class="btn btn-peligro" id="vaciar">Vaciar carro</button>
          <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap">
            <span>${carro.total_items} unidades · Total <span class="total">${plata(carro.total)}</span></span>
            <button class="btn btn-oscuro" id="checkout">Generar orden</button>
            <button class="btn btn-primario" id="checkout-pagar">Generar orden y pagar</button>
          </div>
        </div>
        <p class="muted" style="font-size:13px;margin:10px 0 0">"Generar orden" crea la orden <b>PENDIENTE</b> con precios congelados y vacía el carro.
          "Generar y pagar" además ejecuta la transacción atómica que descuenta stock.</p>
        <div id="carro-error"></div>`
        : `<div class="vacio"><svg viewBox="0 0 24 24"><circle cx="9" cy="20" r="1.5"/><circle cx="18" cy="20" r="1.5"/><path d="M2 3h3l2.7 12.3a2 2 0 0 0 2 1.7h8.6a2 2 0 0 0 2-1.6L22 8H6"/></svg>
            <p>Tu carro está vacío.</p><a class="btn btn-primario" href="#/catalogo">Ir al catálogo</a></div>`}
      </div>`;

    const accion = async (promesa, okMsg) => {
      try { const c = await promesa; if (okMsg) toast(okMsg); pintarCarro(cont, c); }
      catch (e) { toast(errorTexto(e), "error"); }
    };
    $$("[data-cant]", cont).forEach((b) => (b.onclick = () => {
      const v = Number(b.dataset.valor);
      accion(v < 1 ? api("DELETE", `/api/carro/items/${b.dataset.cant}/`) : api("PATCH", `/api/carro/items/${b.dataset.cant}/`, { cantidad: v }));
    }));
    $$("[data-quitar]", cont).forEach((b) => (b.onclick = () => accion(api("DELETE", `/api/carro/items/${b.dataset.quitar}/`), "Producto quitado.")));
    if (!items.length) return;
    $("#vaciar").onclick = () => { if (confirm("¿Vaciar todo el carro?")) accion(api("DELETE", "/api/carro/"), "Carro vaciado."); };
    const checkout = async (pagar) => {
      $$("#checkout, #checkout-pagar").forEach((b) => (b.disabled = true));
      try {
        const o = await api("POST", "/api/ordenes/checkout/", { pagar });
        toast(`Orden #${o.id} creada · estado ${o.estado} · ${plata(o.total)}`);
        actualizarBadge();
        location.hash = "#/ordenes";
      } catch (e) {
        $("#carro-error").innerHTML = errorHtml(e);
        toast(errorTexto(e), "error");
        api("GET", "/api/carro/").then((c) => { actualizarBadge(c); }).catch(() => {});
        $$("#checkout, #checkout-pagar").forEach((b) => (b.disabled = false));
      }
    };
    $("#checkout").onclick = () => checkout(false);
    $("#checkout-pagar").onclick = () => checkout(true);
  }

  /* ===================== 8. MIS ÓRDENES ===================== */
  let filtroEstadoCliente = "";
  function pasos(estado) {
    if (estado === "CANCELADO") {
      return `<div class="pasos"><span class="paso hecho"><i>✓</i>Creada</span><span class="linea hecha"></span><span class="paso cancelado"><i>✕</i>Cancelada (stock repuesto si estaba pagada)</span></div>`;
    }
    const orden = ["PENDIENTE", "PAGADO", "ENTREGADO"], n = orden.indexOf(estado);
    return `<div class="pasos">${orden.map((e, i) => `${i ? `<span class="linea ${i <= n ? "hecha" : ""}"></span>` : ""}<span class="paso ${i <= n ? "hecho" : ""}"><i>${i <= n ? "✓" : i + 1}</i>${ESTADOS[e]}</span>`).join("")}</div>`;
  }
  function tarjetaOrden(o, { admin = false } = {}) {
    return `<article class="panel" id="orden-${o.id}">
      <div class="orden-cab">
        <div><h3 style="margin:0">Orden #${o.id} ${admin ? `<span class="chip">${esc(o.usuario)}</span>` : ""}</h3>
          <span class="muted" style="font-size:12.5px">Código <code>${esc(o.codigo)}</code> · creada ${fecha(o.creada)}${o.pagada_en ? ` · pagada ${fecha(o.pagada_en)}` : ""}</span></div>
        <span class="estado estado-${o.estado}">${esc(o.estado_display)}</span>
      </div>
      ${pasos(o.estado)}
      <div class="tabla-env"><table>
        <tr><th>Producto</th><th>SKU</th><th class="num">Precio congelado</th><th class="num">Cant.</th><th class="num">Subtotal</th></tr>
        ${o.detalles.map((d) => `<tr><td>${esc(d.nombre_producto)}</td><td><code>${esc(d.sku)}</code></td><td class="num">${plata(d.precio_unitario)}</td><td class="num">${d.cantidad}</td><td class="num">${plata(d.subtotal)}</td></tr>`).join("")}
      </table></div>
      <div class="resumen">
        <span class="muted" style="font-size:13px">Stock descontado: <b>${o.stock_descontado ? "sí" : "no"}</b></span>
        <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
          <span>Total <span class="total">${plata(o.total)}</span></span>
          ${!admin && o.estado === "PENDIENTE" ? `<button class="btn btn-primario" data-pagar="${o.id}">Pagar ahora</button>` : ""}
          ${admin ? TRANSICIONES[o.estado].map((e) => `<button class="btn ${e === "CANCELADO" ? "btn-peligro" : "btn-azul"} btn-mini" data-estado="${e}" data-orden="${o.id}">→ ${ESTADOS[e]}</button>`).join("") : ""}
        </div>
      </div>
      <div class="orden-error"></div>
    </article>`;
  }

  async function vistaOrdenes(cont) {
    if (!Sesion.conectado) return pedirLogin(cont, "Historial de compras", "Las órdenes son privadas: cada cliente ve solo las suyas (<code>GET /api/mis-ordenes/</code>).");
    cont.innerHTML = `
      <div class="encabezado"><div><h1>Mis órdenes</h1>
        <p class="muted"><code>GET /api/mis-ordenes/</code> · solo las órdenes del usuario del token.</p></div>
        <label>Filtrar por estado <select id="f-estado"><option value="">Todos</option>
          ${Object.entries(ESTADOS).map(([k, v]) => `<option value="${k}" ${filtroEstadoCliente === k ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      </div>
      <div class="info">🔐 <span><b>Pagar</b> ejecuta una transacción atómica (<code>transaction.atomic</code> + <code>select_for_update</code>):
        si un producto no tiene stock suficiente, se rechaza <b>todo</b> el pago (HTTP 409) y no se descuenta nada.</span></div>
      <div class="ordenes" id="lista-ordenes">${cargando()}</div>`;
    $("#f-estado").onchange = (ev) => { filtroEstadoCliente = ev.target.value; cargarOrdenesCliente(); };
    await cargarOrdenesCliente();
  }

  async function cargarOrdenesCliente() {
    const lista = $("#lista-ordenes");
    const ordenes = await todas(`/api/mis-ordenes/${filtroEstadoCliente ? `?estado=${filtroEstadoCliente}` : ""}`);
    lista.innerHTML = ordenes.length ? ordenes.map((o) => tarjetaOrden(o)).join("")
      : `<div class="panel vacio"><p>No tienes órdenes${filtroEstadoCliente ? " en ese estado" : ""}.</p><a class="btn btn-primario" href="#/catalogo">Ir al catálogo</a></div>`;
    $$("[data-pagar]", lista).forEach((b) => (b.onclick = async () => {
      const tarjeta = $(`#orden-${b.dataset.pagar}`);
      b.disabled = true;
      try {
        const o = await api("POST", `/api/ordenes/${b.dataset.pagar}/pagar/`);
        toast(`Orden #${o.id} PAGADA. Stock descontado en PostgreSQL.`);
        tarjeta.outerHTML = tarjetaOrden(o);
      } catch (e) {
        $(".orden-error", tarjeta).innerHTML = `<div style="margin-top:12px">${errorHtml(e)}</div>`;
        toast(errorTexto(e), "error");
        b.disabled = false;
      }
    }));
  }

  /* ===================== 9. ADMINISTRACIÓN ===================== */
  let pestanaAdmin = "ordenes";
  const filtrosAdmin = { estado: "", usuario: "", search: "" };

  async function vistaAdmin(cont) {
    if (!Sesion.conectado) return pedirLogin(cont, "Panel del Administrador de TI", "Requiere un token cuyo claim <code>rol</code> sea <b>ADMIN</b>.");
    if (!Sesion.esAdmin) {
      cont.innerHTML = `<div class="panel vacio"><h2>Acceso restringido (403)</h2>
        <p>Tu token tiene <code>rol = ${esc(Sesion.claims.rol)}</code>. La API solo permite gestionar inventario y estados al rol <b>ADMIN</b>.</p>
        <button class="btn btn-oscuro" id="probar-403">Probar igual: GET /api/ordenes/</button><div id="res-403" style="margin-top:14px"></div></div>`;
      $("#probar-403").onclick = async () => {
        const r = await pedir("GET", "/api/ordenes/");
        $("#res-403").innerHTML = r.ok ? "HTTP 200" : errorHtml(r);
      };
      return;
    }
    const ordenes = await todas("/api/ordenes/");
    const vendido = ordenes.filter((o) => ["PAGADO", "ENTREGADO"].includes(o.estado)).reduce((s, o) => s + Number(o.total), 0);
    const cuenta = (e) => ordenes.filter((o) => o.estado === e).length;
    cont.innerHTML = `
      <div class="encabezado"><div><h1>Administración</h1>
        <p class="muted">Rol <b>ADMIN</b> · permisos personalizados <code>EsAdministrador</code> / <code>EsAdminOSoloLectura</code>.</p></div>
        <a class="btn" href="/admin/" target="_blank" rel="noopener">Abrir Django Admin ↗</a></div>
      <div class="grid-kpi">
        <div class="kpi"><span>Ventas (pagadas + entregadas)</span><strong>${plata(vendido)}</strong></div>
        <div class="kpi"><span>Pendientes</span><strong style="color:#b45309">${cuenta("PENDIENTE")}</strong></div>
        <div class="kpi"><span>Pagadas</span><strong style="color:#1d4ed8">${cuenta("PAGADO")}</strong></div>
        <div class="kpi"><span>Entregadas</span><strong style="color:#15803d">${cuenta("ENTREGADO")}</strong></div>
        <div class="kpi"><span>Canceladas</span><strong style="color:#b91c1c">${cuenta("CANCELADO")}</strong></div>
      </div>
      <div class="subtabs">
        ${[["ordenes", "Órdenes"], ["productos", "Inventario"], ["nuevo", "Nuevo producto / categoría"]]
          .map(([k, t]) => `<button data-sub="${k}" class="${pestanaAdmin === k ? "activa" : ""}">${t}</button>`).join("")}
      </div>
      <div id="admin-cuerpo">${cargando()}</div>`;
    $$("[data-sub]").forEach((b) => (b.onclick = () => { pestanaAdmin = b.dataset.sub; vistaAdmin(cont); }));
    const cuerpo = $("#admin-cuerpo");
    if (pestanaAdmin === "ordenes") await adminOrdenes(cuerpo, cont);
    else if (pestanaAdmin === "productos") await adminProductos(cuerpo);
    else await adminNuevo(cuerpo);
  }

  async function adminOrdenes(cuerpo, cont) {
    cuerpo.innerHTML = `
      <form class="barra-filtros panel" id="f-admin">
        <label>Estado <select name="estado"><option value="">Todos</option>${Object.entries(ESTADOS).map(([k, v]) => `<option value="${k}" ${filtrosAdmin.estado === k ? "selected" : ""}>${v}</option>`).join("")}</select></label>
        <label>Usuario <input name="usuario" value="${esc(filtrosAdmin.usuario)}" placeholder="cliente1"></label>
        <label>Buscar (usuario o código) <input name="search" value="${esc(filtrosAdmin.search)}"></label>
        <button class="btn btn-oscuro">Filtrar</button>
        <code class="query" id="query-admin"></code>
      </form>
      <div class="ordenes" id="ordenes-admin" style="margin-top:14px">${cargando()}</div>`;
    const f = $("#f-admin");
    f.onsubmit = (ev) => {
      ev.preventDefault();
      Object.assign(filtrosAdmin, { estado: f.estado.value, usuario: f.usuario.value.trim(), search: f.search.value.trim() });
      adminOrdenes(cuerpo, cont);
    };
    f.estado.onchange = () => f.requestSubmit();
    const q = new URLSearchParams(Object.entries(filtrosAdmin).filter(([, v]) => v)).toString();
    const ruta = `/api/ordenes/${q ? "?" + q : ""}`;
    $("#query-admin").textContent = `GET ${ruta}`;
    const ordenes = await todas(ruta);
    const lista = $("#ordenes-admin");
    lista.innerHTML = ordenes.length ? ordenes.map((o) => tarjetaOrden(o, { admin: true })).join("") : '<div class="panel vacio">No hay órdenes con esos filtros.</div>';
    $$("[data-estado]", lista).forEach((b) => (b.onclick = async () => {
      const tarjeta = $(`#orden-${b.dataset.orden}`);
      if (b.dataset.estado === "CANCELADO" && !confirm("¿Cancelar la orden? Si estaba pagada se repone el stock.")) return;
      try {
        const o = await api("PATCH", `/api/ordenes/${b.dataset.orden}/estado/`, { estado: b.dataset.estado });
        toast(`Orden #${o.id} → ${o.estado}${o.estado === "CANCELADO" ? " (stock repuesto si correspondía)" : ""}`);
        vistaAdmin(cont);
      } catch (e) {
        $(".orden-error", tarjeta).innerHTML = `<div style="margin-top:12px">${errorHtml(e)}</div>`;
        toast(errorTexto(e), "error");
      }
    }));
  }

  async function adminProductos(cuerpo) {
    const productos = await todas("/api/productos/?ordering=nombre");
    cuerpo.innerHTML = `<div class="panel">
      <p class="muted" style="margin-top:0">El administrador ve también los productos inactivos. Guardar = <code>PATCH /api/productos/{id}/</code> · Eliminar = <code>DELETE</code> (si el producto está en órdenes, la API responde 409 por <code>on_delete=PROTECT</code>).</p>
      <div class="tabla-env"><table class="tabla-admin">
        <tr><th>Producto</th><th>Categoría</th><th>SKU</th><th>Precio</th><th>Stock</th><th>Activo</th><th></th></tr>
        ${productos.map((p) => `<tr data-fila="${p.id}">
          <td><b>${esc(p.nombre)}</b><div class="muted" style="font-size:12px">${esc(p.marca)}</div></td>
          <td>${esc(p.categoria_nombre)}</td><td><code>${esc(p.sku)}</code></td>
          <td><input type="number" name="precio" min="0" step="1000" value="${Number(p.precio)}"></td>
          <td><input type="number" name="stock" min="0" value="${p.stock}" style="width:80px"></td>
          <td><input type="checkbox" name="activo" ${p.activo ? "checked" : ""} style="width:auto"></td>
          <td class="num" style="white-space:nowrap"><button class="btn btn-mini btn-primario" data-guardar="${p.id}">Guardar</button>
            <button class="btn btn-mini btn-peligro" data-borrar="${p.id}">Eliminar</button></td></tr>`).join("")}
      </table></div></div>`;
    $$("[data-guardar]", cuerpo).forEach((b) => (b.onclick = async () => {
      const fila = b.closest("tr");
      const datos = { precio: fila.querySelector("[name=precio]").value, stock: Number(fila.querySelector("[name=stock]").value), activo: fila.querySelector("[name=activo]").checked };
      try { const p = await api("PATCH", `/api/productos/${b.dataset.guardar}/`, datos); toast(`${p.nombre}: precio ${plata(p.precio)} · stock ${p.stock}`); }
      catch (e) { toast(errorTexto(e), "error"); }
    }));
    $$("[data-borrar]", cuerpo).forEach((b) => (b.onclick = async () => {
      if (!confirm("¿Eliminar el producto?")) return;
      try { await api("DELETE", `/api/productos/${b.dataset.borrar}/`); toast("Producto eliminado."); categorias(true); adminProductos(cuerpo); }
      catch (e) { toast(errorTexto(e), "error"); }
    }));
  }

  async function adminNuevo(cuerpo) {
    const cats = await categorias(true);
    cuerpo.innerHTML = `<div class="dos-columnas">
      <form class="panel form" id="f-producto">
        <h3>Nuevo producto <span class="muted" style="font-size:13px;font-weight:400">POST /api/productos/</span></h3>
        <div class="fila2">
          <label>Categoría <select name="categoria" required>${cats.map((c) => `<option value="${c.id}">${esc(c.nombre)}</option>`).join("")}</select></label>
          <label>Marca <input name="marca" required></label>
        </div>
        <label>Nombre <input name="nombre" required></label>
        <div class="fila2">
          <label>SKU (único) <input name="sku" required></label>
          <label>Precio CLP <input name="precio" type="number" min="0" step="1" required></label>
        </div>
        <div class="fila2">
          <label>Stock inicial <input name="stock" type="number" min="0" value="10" required></label>
          <label class="check" style="align-self:end"><input type="checkbox" name="activo" checked> Activo (visible al público)</label>
        </div>
        <label>Descripción <textarea name="descripcion" rows="2"></textarea></label>
        <div class="resultado"></div>
        <button class="btn btn-primario">Crear producto</button>
      </form>
      <form class="panel form" id="f-categoria">
        <h3>Nueva categoría <span class="muted" style="font-size:13px;font-weight:400">POST /api/categorias/</span></h3>
        <label>Nombre (único) <input name="nombre" required></label>
        <label>Descripción <textarea name="descripcion" rows="2"></textarea></label>
        <div class="resultado"></div>
        <button class="btn btn-primario">Crear categoría</button>
        <p class="muted" style="font-size:13px;margin:0">Si un cliente intenta estos POST, la API responde <b>403</b>.</p>
      </form></div>`;
    const enviar = (id, ruta, armar, ok) => {
      const f = $(id);
      f.onsubmit = async (ev) => {
        ev.preventDefault();
        const res = $(".resultado", f);
        try {
          const d = await api("POST", ruta, armar(f));
          res.innerHTML = "";
          toast(ok(d));
          f.reset();
          categorias(true);
          if (id === "#f-categoria") adminNuevo(cuerpo);
        } catch (e) { res.innerHTML = errorHtml(e); }
      };
    };
    enviar("#f-producto", "/api/productos/", (f) => ({
      categoria: Number(f.categoria.value), nombre: f.nombre.value, marca: f.marca.value, sku: f.sku.value,
      precio: f.precio.value, stock: Number(f.stock.value), activo: f.activo.checked, descripcion: f.descripcion.value,
    }), (p) => `Producto creado: ${p.nombre} (id ${p.id})`);
    enviar("#f-categoria", "/api/categorias/", (f) => ({ nombre: f.nombre.value, descripcion: f.descripcion.value }), (c) => `Categoría creada: ${c.nombre}`);
  }

  /* ===================== 10. ESTADO DEL SISTEMA ===================== */
  function tokenAdulterado() {
    // Toma el token real y cambia el claim "rol" a ADMIN SIN volver a firmarlo.
    const t = Sesion.access;
    if (!t) return "eyJhbGciOiJIUzI1NiJ9.eyJyb2wiOiJBRE1JTiJ9.firma-falsa";
    const [h, , s] = t.split(".");
    const payload = { ...Sesion.claims, rol: "ADMIN", es_admin: true };
    const b64 = btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(payload)))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    return `${h}.${b64}.${s}`;
  }

  function listaPruebas() {
    const p = [
      { n: "Índice de la API", m: "GET", r: "/api/", e: 200, token: null },
      { n: "Salud: conexión a PostgreSQL", m: "GET", r: "/api/salud/", e: 200, token: null },
      { n: "Catálogo público sin token", m: "GET", r: "/api/productos/", e: 200, token: null },
      { n: "Filtros django-filter + orden", m: "GET", r: "/api/productos/?disponible=true&precio_max=300000&ordering=-precio", e: 200, token: null },
      { n: "Categorías públicas", m: "GET", r: "/api/categorias/", e: 200, token: null },
      { n: "Esquema OpenAPI (Swagger)", m: "GET", r: "/api/schema/?format=json", e: 200, token: null },
      { n: "Carro sin token → bloqueado", m: "GET", r: "/api/carro/", e: 401, token: null },
      { n: "Crear producto sin token → bloqueado", m: "POST", r: "/api/productos/", c: {}, e: 401, token: null },
      { n: "Token adulterado (rol cambiado a ADMIN) → rechazado", m: "GET", r: "/api/auth/perfil/", e: 401, token: tokenAdulterado() },
    ];
    if (Sesion.conectado) {
      p.push({ n: `Perfil con mi token (${Sesion.claims.username})`, m: "GET", r: "/api/auth/perfil/", e: 200 });
      if (Sesion.esAdmin) p.push({ n: "ADMIN lista todas las órdenes", m: "GET", r: "/api/ordenes/", e: 200 });
      else {
        p.push({ n: "CLIENTE intenta crear producto → prohibido", m: "POST", r: "/api/productos/", c: {}, e: 403 });
        p.push({ n: "CLIENTE intenta ver órdenes de todos → prohibido", m: "GET", r: "/api/ordenes/", e: 403 });
      }
    }
    return p;
  }

  async function vistaEstado(cont) {
    cont.innerHTML = `
      <div class="encabezado"><div><h1>Estado del sistema</h1>
        <p class="muted">Verificación en vivo contra la API real. Todo lo de esta página se puede ver también en el <b>Monitor API</b>.</p></div>
        <button class="btn btn-primario" id="re-ejecutar">Ejecutar verificación de nuevo</button></div>
      <div class="grid-kpi" id="salud">${cargando("Consultando /api/salud/…")}</div>
      <div class="dos-columnas">
        <div class="panel">
          <h3>Pruebas de funcionamiento y seguridad</h3>
          <p class="muted" style="margin-top:0;font-size:13.5px">${Sesion.conectado ? `Ejecutadas como <b>${esc(Sesion.claims.username)}</b> (${esc(Sesion.claims.rol)}).` : "Ingresa como cliente o admin para sumar las pruebas de rol (403)."}</p>
          <div class="barra-progreso"><div id="barra" style="width:0"></div></div>
          <div id="resumen-pruebas" class="muted" style="font-size:13px"></div>
          <div class="tabla-env"><table id="tabla-pruebas"></table></div>
        </div>
        <div style="display:grid;gap:18px">
          <div class="panel"><h3>Recursos de la evaluación</h3><div class="enlaces">
            <a class="enlace" href="/api/docs/" target="_blank" rel="noopener"><strong>📘 Swagger UI</strong><code>/api/docs/</code></a>
            <a class="enlace" href="/api/redoc/" target="_blank" rel="noopener"><strong>📗 ReDoc</strong><code>/api/redoc/</code></a>
            <a class="enlace" href="/api/" target="_blank" rel="noopener"><strong>🔌 Índice API</strong><code>/api/</code></a>
            <a class="enlace" href="/api/salud/" target="_blank" rel="noopener"><strong>💚 Salud</strong><code>/api/salud/</code></a>
            <a class="enlace" href="/admin/" target="_blank" rel="noopener"><strong>⚙️ Django Admin</strong><code>/admin/</code></a>
            <a class="enlace" href="https://github.com/Joaquin896/tienda-hardware-eva2" target="_blank" rel="noopener"><strong>🐙 Código en GitHub</strong><code>tienda-hardware-eva2</code></a>
          </div></div>
          <div class="panel"><h3>Recorrido sugerido (2 minutos)</h3><ol class="recorrido">
            <li><b>Catálogo</b>: filtra por categoría y precio (sin token).</li>
            <li><b>Ingresar</b> como <code>cliente1</code> → botón <b>JWT</b> muestra el claim <code>rol</code>.</li>
            <li>Agrega 2 productos → <b>Salir</b> → ingresa de nuevo: el carro sigue ahí.</li>
            <li><b>Generar orden</b> (PENDIENTE) → <b>Pagar</b>: el stock baja.</li>
            <li>Ingresa como <code>admin_ti</code> → <b>Administración</b>: cambia la orden a ENTREGADO o CANCELADO (repone stock).</li>
            <li>Deja stock en 0 y paga otra orden → <b>409</b>, no se descuenta nada.</li>
          </ol></div>
        </div>
      </div>`;
    $("#re-ejecutar").onclick = () => vistaEstado(cont);

    // --- Salud
    const s = await pedir("GET", "/api/salud/", undefined, { token: null });
    $("#salud").innerHTML = s.ok ? `
      <div class="kpi"><span>API</span><strong style="color:#15803d">● En línea</strong><div class="muted" style="font-size:12px">${s.ms.toFixed(0)} ms de respuesta</div></div>
      <div class="kpi"><span>Base de datos</span><strong>${esc(s.datos.base_datos.version)}</strong><div class="muted" style="font-size:12px">motor ${esc(s.datos.base_datos.motor)} · BD ${esc(s.datos.base_datos.nombre)} · ${s.datos.base_datos.latencia_ms} ms</div></div>
      <div class="kpi"><span>Productos</span><strong>${s.datos.registros.productos}</strong><div class="muted" style="font-size:12px">${s.datos.registros.productos_activos} activos · ${s.datos.registros.categorias} categorías</div></div>
      <div class="kpi"><span>Órdenes</span><strong>${s.datos.registros.ordenes}</strong><div class="muted" style="font-size:12px">${s.datos.registros.usuarios} usuarios registrados</div></div>
      <div class="kpi"><span>Hora del servidor</span><strong style="font-size:18px">${fecha(s.datos.hora_servidor)}</strong><div class="muted" style="font-size:12px">${esc(s.datos.alumno.seccion)} · ${esc(s.datos.alumno.anio)}</div></div>`
      : `<div style="grid-column:1/-1">${errorHtml(s)}</div>`;

    // --- Pruebas una por una
    const pruebas = listaPruebas(), tabla = $("#tabla-pruebas");
    tabla.innerHTML = '<tr><th></th><th>Prueba</th><th>Petición</th><th class="num">Esperado</th><th class="num">Obtenido</th><th class="num">ms</th></tr>';
    let bien = 0;
    for (const [i, p] of pruebas.entries()) {
      const opciones = "token" in p ? { token: p.token } : {};
      const r = await pedir(p.m, p.r, p.c, opciones);
      const ok = r.status === p.e;
      if (ok) bien++;
      tabla.insertAdjacentHTML("beforeend", `<tr>
        <td class="${ok ? "prueba-ok" : "prueba-mal"}">${ok ? "✔" : "✖"}</td><td>${esc(p.n)}</td>
        <td><span class="metodo m-${p.m}">${p.m}</span> <code>${esc(p.r.length > 42 ? p.r.slice(0, 42) + "…" : p.r)}</code></td>
        <td class="num">${p.e}</td><td class="num ${ok ? "prueba-ok" : "prueba-mal"}">${r.status}</td><td class="num muted">${r.ms.toFixed(0)}</td></tr>`);
      $("#barra").style.width = `${((i + 1) / pruebas.length) * 100}%`;
    }
    $("#resumen-pruebas").innerHTML = `<b style="color:${bien === pruebas.length ? "#15803d" : "#b91c1c"}">${bien}/${pruebas.length} verificaciones correctas</b> · los 401/403 esperados demuestran que los permisos funcionan.`;
  }

  /* ===================== 11. ENRUTADOR ===================== */
  const VISTAS = { catalogo: vistaCatalogo, carro: vistaCarro, ordenes: vistaOrdenes, admin: vistaAdmin, estado: vistaEstado };
  async function navegar() {
    const nombre = location.hash.replace(/^#\/?/, "") || "catalogo";
    const vista = VISTAS[nombre] || vistaCatalogo;
    $$("#nav a").forEach((a) => a.classList.toggle("activa", a.dataset.ruta === nombre));
    const cont = $("#vista");
    cont.innerHTML = cargando();
    try { await vista(cont); }
    catch (e) { cont.innerHTML = errorHtml(e); }
  }
  window.addEventListener("hashchange", navegar);

  pintarSesion();
  actualizarBadge();
  navegar();
})();
