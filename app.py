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


def _render_login_view():
    if is_authenticated():
        st.info('Ya tienes una sesión activa.')
        return

    heading('Iniciar sesión', 'Ingresa tu RUT y contraseña para acceder al sistema.')

    from src.auth import login_user

    with st.form('login_form', clear_on_submit=False):
        rut = st.text_input('RUT', placeholder='Ej: 12345678-9')
        password = st.text_input('Contraseña', type='password')
        submit = st.form_submit_button('Ingresar', type='primary', use_container_width=True)

    if submit:
        if not rut or not password:
            st.error('Completa ambos campos.')
        else:
            login_user(rut.strip(), password)

    st.divider()
    st.caption('¿No tienes cuenta? Regístrate desde la opción "Registrarse" en el menú.')


def _render_register_view():
    if is_authenticated():
        st.info('Ya tienes una sesión activa.')
        return

    heading('Registrarse', 'Crea tu cuenta de demostración.')
    from src.auth import is_supabase_configured
    if is_supabase_configured():
        st.info('Para registrar una cuenta real, contacta al administrador. El registro público está deshabilitado hasta revisar los permisos de Supabase.')
        return

    from src.auth import register_user

    with st.form('registro_form', clear_on_submit=False):
        rut = st.text_input('RUT', placeholder='Ej: 12345678-9')
        nombre = st.text_input('Nombre completo')
        correo = st.text_input('Correo electrónico')
        password = st.text_input('Contraseña', type='password')
        rol = st.selectbox('Rol', ['Gerente', 'Administrador', 'Funcionario'])
        submit = st.form_submit_button('Registrar', type='primary', use_container_width=True)

    if submit:
        if not rut or not nombre or not correo or not password:
            st.error('Todos los campos son obligatorios.')
        elif '@' not in correo:
            st.error('Ingresa un correo electrónico válido.')
        else:
            register_user(rut.strip(), nombre.strip(), correo.strip(), password, rol)

    st.divider()
    st.caption('¿Ya tienes cuenta? Inicia sesión desde la opción "Iniciar sesión" en el menú.')


if not is_authenticated():
    with st.sidebar:
        st.image(str(ROOT / 'assets' / 'logo.png'), width=190)
        st.caption('GESTIÓN DE RESTAURANTE · GRUPO 12')
        auth_page = st.radio('Acceso', ['Iniciar sesión', 'Registrarse'], key='csp_auth_page')
    from src.auth import is_supabase_configured
    if not is_supabase_configured():
        st.info('Modo demostración: usa únicamente datos y credenciales ficticios.')
    if auth_page == 'Iniciar sesión':
        _render_login_view()
    else:
        _render_register_view()
    st.stop()

if get_current_user().get('tema') == 'oscuro':
    st.markdown('<span class="csp-dark" hidden></span>', unsafe_allow_html=True)
with st.sidebar:
    st.image(str(ROOT / 'assets' / 'logo.png'), width=190)
    st.markdown('<div class="csp-brand">GESTOR CSP · GRUPO 12</div>', unsafe_allow_html=True)
    user = get_current_user()
    st.write(f'**Usuario:** {escape(str(user.get("rut", "-")))}')
    st.write(f'**Rol:** {escape(str(user.get("rol", "-")))}')
    st.divider()

    st.markdown('<div class="csp-menu-label">MENÚ PRINCIPAL</div>', unsafe_allow_html=True)

    orden_base = [
        'Dashboard',
        'Importación de datos',
        'Ventas',
        'Compras & Gastos',
        'Detalle de Boleta',
        'Inventario',
        'Reportes',
        'Usuarios',
        'Configuración',
    ]
    orden_usuario = user.get('orden_paginas')
    paginas = [p for p in (orden_usuario or orden_base) if p in orden_base]
    paginas += [p for p in orden_base if p not in paginas]
    if user.get('rol') not in ('Gerente','Administrador'):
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

source = st.sidebar.radio(
    'Fuente de información',
    ['Demostración', 'Archivos importados', 'Supabase'],
    key='source',
    label_visibility='collapsed',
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
    from views.compras import render as _render
    _render()
elif page == 'Detalle de Boleta':
    require_auth()
    from views.detalle_boleta import render as _render
    _render()
elif page == 'Inventario':
    require_auth()
    from views.inventario import render as _render
    _render()
elif page == 'Reportes':
    require_auth()
    from views.reportes import render as _render
    _render(v, b, ing, p, rec, prov, c_detail, None, start, end, target, consumption, confirmed)
elif page == 'Usuarios':
    require_role(['Gerente', 'Administrador'])
    from views.usuarios import render as _render
    _render()
elif page == 'Configuración':
    require_auth()
    from views.configuracion import render as _render
    _render()

st.divider()
st.caption('Con Sabor Peruano · Gestor CSP · Control gerencial (no es POS, no reemplaza a FUDO)')