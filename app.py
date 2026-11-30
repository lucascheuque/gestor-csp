import streamlit as st
from pathlib import Path
import pandas as pd
from src.data import ROOT, COLS, demo, empty, supabase_data
from src.kpis import period, bills, cost_analysis
from src.auth import is_authenticated, logout_user, require_auth, require_role, get_current_user, is_supabase_configured
from src.export import generar_reporte_excel, preparar_datos_reporte

st.set_page_config(
    page_title='Gestor CSP',
    page_icon='🍽️',
    layout='wide',
    initial_sidebar_state='auto'
)

st.markdown('<style>' + (ROOT / 'assets' / 'style.css').read_text() + '</style>', unsafe_allow_html=True)

with st.sidebar:
    st.image(str(ROOT / 'assets' / 'logo.png'), width=190)
    st.caption('GESTIÓN DE RESTAURANTE · GRUPO 12')

    if not is_authenticated():
        st.divider()
        st.subheader('Acceso')
        auth_page = st.radio(
            'Opción',
            ['Iniciar sesión', 'Registrarse'],
            key='auth_page',
            label_visibility='collapsed'
        )
        if auth_page == 'Iniciar sesión':
            from views.login import render as login_render
            login_render()
        else:
            from views.registro import render as registro_render
            registro_render()
        st.stop()

    user = get_current_user()
    st.write(f'**Usuario:** {user.get("rut", "-")}')
    st.write(f'**Rol:** {user.get("rol", "-")}')
    st.divider()

    # Aplicar tema del usuario
    tema = user.get('tema', 'claro')
    if tema == 'oscuro':
        st.markdown(
            '''
            <style>
            [data-testid="stApp"] {background: #121212; color: #EAEAEA;}
            [data-testid="stSidebar"] {background: #1E1E1E; color: #EAEAEA;}
            </style>
            ''',
            unsafe_allow_html=True
        )

    # Usar orden personalizado del usuario
    orden_base = ['Dashboard', 'Importación de datos', 'Ventas', 'Compras & Gastos', 'Detalle de Boleta', 'Inventario', 'Reportes', 'Usuarios', 'Configuración']
    orden_usuario = user.get('orden_paginas')
    paginas = orden_usuario if orden_usuario else orden_base

    page = st.radio(
        'Navegación',
        paginas,
        key='nav_page',
        label_visibility='collapsed'
    )
    st.divider()
    if st.button('Cerrar sesión', type='secondary'):
        logout_user()

source = st.sidebar.radio(
    'Fuente de información',
    ['Demostración', 'Archivos importados', 'Supabase'],
    key='source',
    label_visibility='collapsed'
)

# -------------------- Carga de datos según fuente --------------------
if source == 'Demostración':
    data = demo()
    st.caption('DEMO ACADÉMICA · Datos de ejemplo de la planilla del grupo 12')
elif source == 'Archivos importados':
    data = st.session_state.get('uploaded_data', {k: empty(k) for k in COLS})
    st.caption('ARCHIVOS · Datos de esta sesión, no guardados en Supabase')
else:
    try:
        cfg = st.secrets['supabase']
        url = cfg['url']
        key = cfg['anon_key']
    except Exception:
        st.error('Configura [supabase] en los Secrets de Streamlit. Consulta el README.')
        st.stop()
    if 'access_token' not in st.session_state:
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
    st.caption('SUPABASE · Consulta de solo lectura')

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
        key='period_' + source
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
    key='confirmed_global'
)

target = st.sidebar.number_input(
    'Meta Food Cost (%)',
    min_value=1,
    max_value=100,
    value=35,
    key='target_global'
)

p, consumption = cost_analysis(v, rec, ing, costs, confirmed, target)

# Datos detallados para gráficos
c_detail = period(c, 'fecha_emision', start, end)

# -------------------- Ruteo de páginas --------------------
if page == 'Dashboard':
    require_auth()
    from views.dashboard import render as _render
    _render(v, b, ing, p, consumption, start, end, target, c_detail)
elif page == 'Importación de datos':
    require_auth()
    from views.importar import render as _render
    _render()
elif page == 'Ventas':
    require_auth()
    from views.ventas import render as _render
    _render()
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
    _render(v, b, ing, p, rec, prov, None, None, start, end, target)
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