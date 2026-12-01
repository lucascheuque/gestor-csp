from html import escape
import pandas as pd
import streamlit as st
from src.auth import (
    get_current_user,
    is_authenticated,
    logout_user,
    require_auth,
    require_role,
)
from src.data import COLS, ROOT, demo, empty, supabase_data
from src.kpis import bills, cost_analysis, period
from src.ui import heading, source_banner

st.set_page_config(
    page_title='Gestor CSP',
    page_icon=':material/restaurant:',
    layout='wide',
    initial_sidebar_state='auto',
)

st.markdown(
    '<style>' + (ROOT / 'assets' / 'style.css').read_text(encoding='utf-8') + '</style>',
    unsafe_allow_html=True,
)


def _nav_button(label: str, is_active: bool, key: str, icon: str | None = None) -> bool:
    return st.button(
        label,
        key=key,
        icon=icon,
        type='primary' if is_active else 'secondary',
        use_container_width=True,
    )


# Acceso centralizado: las vistas comparten el mismo diseño del mockup.
if not is_authenticated():
    from views.login import render as login_view
    from views.registro import render as register_view
    from src.auth import is_supabase_configured
    st.markdown('<span class="csp-auth-mode" aria-hidden="true"></span>', unsafe_allow_html=True)
    with st.container(key='csp_auth_shell'):
        st.image(str(ROOT / 'assets' / 'logo.png'), width=160)
        st.markdown('<div class="csp-auth-kicker">GESTOR CSP · CON SABOR PERUANO</div>', unsafe_allow_html=True)
        if not is_supabase_configured():
            st.caption('Modo demostración · Usa solo datos ficticios.')
        auth_page = st.radio('Acceso', ['Iniciar sesión', 'Registrarse'], horizontal=True, key='csp_auth_page', label_visibility='collapsed')
        if auth_page == 'Iniciar sesión':
            login_view()
        else:
            register_view()
        st.markdown('<div class="csp-auth-footer">Gestión de restaurante · Grupo 12</div>', unsafe_allow_html=True)
    st.stop()

if get_current_user().get('tema') == 'oscuro':
    st.markdown('<span class="csp-dark" hidden></span>', unsafe_allow_html=True)
with st.sidebar:
    st.image(str(ROOT / 'assets' / 'logo.png'), width=190)
    st.markdown('<div class="csp-brand">GESTOR CSP · GRUPO 12</div>', unsafe_allow_html=True)
    user = get_current_user()
    st.markdown(f'<div class="csp-profile"><span class="csp-avatar" aria-hidden="true">{escape(str(user.get("nombre") or "U")[:1].upper())}</span><div><strong>{escape(str(user.get("nombre", "Usuario")))}</strong><small>{escape(str(user.get("rol", "-")))}</small></div></div>', unsafe_allow_html=True)
    st.divider()

    st.markdown('<div class="csp-menu-label">MENÚ PRINCIPAL</div>', unsafe_allow_html=True)

    orden_base = [
        'Dashboard',
        'Ventas',
        'Compras & Gastos',
        'Detalle de Boleta',
        'Recetas',
        'Inventario',
        'Proveedores',
        'Reportes',
        'Importación de datos',
        'Usuarios',
        'Configuración',
    ]
    orden_usuario = user.get('orden_paginas')
    paginas = [p for p in (orden_usuario or orden_base) if p in orden_base]
    paginas += [p for p in orden_base if p not in paginas]
    if user.get('rol') != 'Gerente':
        paginas = [p for p in paginas if p != 'Usuarios']

    iconos_material = {
        'Dashboard': ':material/dashboard:',
        'Reportes': ':material/bar_chart:',
        'Ventas': ':material/receipt_long:',
        'Compras & Gastos': ':material/shopping_cart:',
        'Detalle de Boleta': ':material/description:',
        'Recetas': ':material/menu_book:',
        'Inventario': ':material/inventory_2:',
        'Proveedores': ':material/local_shipping:',
        'Importación de datos': ':material/upload_file:',
        'Usuarios': ':material/group:',
        'Configuración': ':material/settings:',
    }

    if 'nav_page' not in st.session_state or st.session_state.nav_page not in paginas:
        st.session_state.nav_page = 'Dashboard' if 'Dashboard' in paginas else paginas[0]
    page = st.session_state.nav_page

    for p_name in paginas:
        if _nav_button(p_name, page == p_name, key=f'nav_btn_{p_name}', icon=iconos_material.get(p_name)):
            st.session_state.nav_page = p_name
            st.rerun()

    st.divider()
    if st.button('Cerrar sesión', type='secondary', icon=':material/logout:', use_container_width=True):
        for key in list(st.session_state):
            if key not in ('auth_user', 'access_token', 'auth_provider'):
                st.session_state.pop(key, None)
        logout_user()

st.sidebar.markdown('<div class="csp-menu-label">DATOS Y FILTROS</div>', unsafe_allow_html=True)
source = st.sidebar.radio(
    'Fuente de información',
    ['Demostración', 'Archivos importados', 'Supabase'],
    key='source',
    label_visibility='visible',
)

# -------------------- Carga de datos según fuente --------------------
if source == 'Demostración':
    data = demo()
    source_banner('DEMOSTRACIÓN', 'Datos de ejemplo académicos del grupo 12')
elif source == 'Archivos importados':
    data = {k: empty(k) for k in COLS}
    data.update(st.session_state.get('uploaded_data', {}))
    source_banner('ARCHIVOS', 'Datos importados de esta sesión')
else:
    try:
        cfg = st.secrets['supabase']
        url = cfg['url']
        key = cfg['anon_key']
    except Exception:
        st.error('Configura [supabase] en los Secrets de Streamlit. Consulta el README.')
        st.stop()
    if not st.session_state.get('access_token'):
        st.warning('Debes autenticarte con Supabase para usar datos en vivo.')
        st.stop()
    if 'live_data' not in st.session_state or st.sidebar.button('Actualizar desde Supabase'):
        try:
            with st.spinner('Consultando Supabase…'):
                st.session_state.live_data = supabase_data(url, key, st.session_state.access_token)
        except Exception as e:
            st.error(str(e))
            st.stop()
    data = st.session_state.live_data
    source_banner('SUPABASE', 'Datos del restaurante; acceso según permisos')

# Extraer tablas
v, c, ing, rec, prov = [data[k] for k in ['ventas', 'compras', 'ingredientes', 'recetas', 'proveedores']]

# Período de análisis
all_dates = pd.concat([v.fecha, c.fecha_emision]).dropna()
today = pd.Timestamp.today().normalize()
lo = all_dates.min() if len(all_dates) else today
hi = all_dates.max() if len(all_dates) else today

with st.sidebar:
    dates = st.date_input(
        'Período de análisis',
        value=(lo.date(), hi.date()),
        min_value=min(lo, today).date(),
        max_value=max(hi, today).date(),
        key='period_' + source,
    )

if not isinstance(dates, (tuple, list)) or len(dates) != 2:
    st.info('Selecciona la fecha inicial y final.')
    st.stop()

start, end = dates
v = period(v, 'fecha', start, end)
cp = period(c, 'fecha_emision', start, end)
b = bills(cp)
costs = period(c, 'fecha_emision', c.fecha_emision.min() if len(c) else start, end)

confirmed = st.sidebar.checkbox(
    'Confirmo unidades de compra y recetas por porción',
    help='Si no hay columna unidad_compra, se supone compra en kg, L o unidades según el catálogo. Confirma también que las recetas representan una porción completa y que los montos usan la misma base tributaria.',
    key='confirmed_global',
)

target = st.sidebar.number_input(
    'Meta Food Cost (%)',
    min_value=1,
    max_value=100,
    value=35,
    key='target_global',
)

p, consumption = cost_analysis(v, rec, ing, costs, confirmed, target)

# Datos detallados para gráficos
c_detail = period(c, 'fecha_emision', start, end)

# -------------------- Ruteo de páginas --------------------
if page == 'Dashboard':
    require_auth()
    from views.dashboard import render as _render
    _render(v, b, ing, p, consumption, start, end, target, c_detail, prov)
elif page == 'Importación de datos':
    require_auth()
    from views.importar import render as _render
    _render()
elif page == 'Ventas':
    require_auth()
    from views.reportes import sales_view as _render
    _render(v)
elif page == 'Compras & Gastos':
    require_auth()
    modo_compras = st.radio('Vista de compras', ['Resumen y boletas importadas', 'Gestión de boletas'], horizontal=True, key='csp_compras_mode')
    if modo_compras == 'Resumen y boletas importadas':
        from views.reportes import purchases_view
        purchases_view(b, c_detail)
    else:
        st.caption('Gestión operativa: utiliza registros de Supabase o de la sesión, no el filtro analítico.')
        from views.compras import render as _render
        _render()
elif page == 'Detalle de Boleta':
    require_auth()
    from views.detalle_boleta import render as _render
    _render()
elif page == 'Inventario':
    require_auth()
    modo_inv = st.radio('Vista de inventario', ['Resumen y alertas', 'Ajustes de stock'], horizontal=True, key='csp_inventario_mode')
    if modo_inv == 'Resumen y alertas':
        from views.reportes import inventory_view
        inventory_view(ing, consumption, max(1, (end-start).days+1))
    else:
        st.caption('Ajustes operativos: utiliza registros de Supabase o de la sesión.')
        from views.inventario import render as _render
        _render()
elif page == 'Recetas':
    require_auth()
    from views.reportes import recipes_view
    recipes_view(p, rec, target, confirmed)
elif page == 'Proveedores':
    require_auth()
    from views.reportes import suppliers_view
    suppliers_view(prov, b)
elif page == 'Reportes':
    require_auth()
    from views.reportes import render as _render
    _render(v, b, ing, p, rec, prov, c_detail, None, start, end, target, consumption, confirmed)
elif page == 'Usuarios':
    require_role(['Gerente'])
    from views.usuarios import render as _render
    _render()
elif page == 'Configuración':
    require_auth()
    from views.configuracion import render as _render
    _render()

st.divider()
st.markdown('<div class="csp-footer">Con Sabor Peruano · Gestor CSP <span>Inteligencia de negocios · Complemento de FUDO</span></div>', unsafe_allow_html=True)