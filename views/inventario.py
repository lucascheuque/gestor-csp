import streamlit as st
import pandas as pd
import requests
from src.ui import heading, cards, section
from src.auth import require_auth, get_access_token, get_current_user


def _supabase_headers(token):
    return {
        'apikey': st.secrets['supabase']['anon_key'],
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json',
    }


def _get_cfg():
    try:
        return st.secrets['supabase']['url'], st.secrets['supabase']['anon_key']
    except Exception:
        return None, None


def _fetch(table, fields, filters=None, order=None, limit=None, key=None, url=None):
    params = {'select': fields}
    if filters:
        for k, v in filters.items():
            params[k] = f'eq.{v}'
    if order:
        params['order'] = order
    if limit:
        params['limit'] = str(limit)
    try:
        r = requests.get(
            f'{url.rstrip("/")}/rest/v1/{table}',
            headers={'apikey': key, 'Authorization': f'Bearer {key}'},
            params=params,
            timeout=20,
        )
        return r.json() if r.ok else []
    except Exception:
        return []


def _patch(table, filters, data, key, url, token):
    params = '&'.join([f'{k}=eq.{v}' for k, v in filters.items()])
    try:
        r = requests.patch(
            f'{url.rstrip("/")}/rest/v1/{table}?{params}',
            headers=_supabase_headers(token),
            json=data,
            timeout=20,
        )
        return r.status_code in (200, 204), r.text
    except Exception as e:
        return False, str(e)


def render():
    require_auth()
    heading('Inventario', 'Control de stock de ingredientes y bodega.')

    token = get_access_token()
    url, key = _get_cfg()
    supabase_ok = url is not None and key is not None and token is not None

    # Obtener ingredientes
    ingredientes = _fetch('ingredientes', '*', order='nombre_ingrediente.asc', key=key, url=url) if supabase_ok else \
        st.session_state.get('uploaded_data', {}).get('ingredientes', pd.DataFrame()).to_dict('records')

    if not ingredientes:
        st.info('No hay ingredientes registrados. Importe datos primero.')
        return

    df = pd.DataFrame(ingredientes)

    # Métricas rápidas
    total = len(df)
    bajo_stock = len(df[df.stock_actual < df.stock_minimo])
    agotados = len(df[df.stock_actual == 0])
    no_disponibles = len(df[~df.disponible.astype(str).str.upper().isin(['S', 'SI', 'SÍ', 'TRUE', '1'])])

    cards([
        ('Ingredientes', total, 'Catálogo disponible', '', 'stock'),
        ('Stock bajo', bajo_stock, 'Requiere revisión', 'warn' if bajo_stock else 'good', 'alert'),
        ('Agotados', agotados, 'Sin existencias', 'bad' if agotados else '', 'stock'),
        ('No disponibles', no_disponibles, 'Ingredientes inactivos', '', 'doc'),
    ])

    st.divider()

    # Tabla editable
    section('Catálogo de ingredientes', 'Consulta y ajusta las existencias por producto.')
    q = st.text_input('Buscar ingrediente', placeholder='Nombre o código', key='csp_inv_search')
    if q:
        df_visible = df[df.nombre_ingrediente.astype(str).str.contains(q, case=False, regex=False) | df.cod_ingrediente.astype(str).str.contains(q, case=False, regex=False)]
    else:
        df_visible = df

    for i, row in df_visible.iterrows():
        cod = row['cod_ingrediente']
        bajo = row['stock_actual'] < row['stock_minimo']
        disponible = str(row.get('disponible', 'S')).upper() in ('S', 'SI', 'SÍ', 'TRUE', '1')

        with st.container(border=True):
            col1, col2, col3, col4, col5 = st.columns([3, 2, 2, 2, 3])
            with col1:
                st.write(f'**{row["nombre_ingrediente"]}**')
                st.caption(f'Código: {cod}  |  Unidad: {row.get("unidad", "-")}  |  Preparable: {"Sí" if str(row.get("preparable", "")).upper() in ("S","SI","SÍ","TRUE","1") else "No"}')
            with col2:
                st.metric('Stock actual', f'{row["stock_actual"]:,.2f}')
            with col3:
                st.metric('Mínimo', f'{row["stock_minimo"]:,.2f}')
            with col4:
                if row['stock_actual'] == 0:
                    st.error('Agotado')
                elif bajo:
                    st.warning('Stock bajo')
                else:
                    st.success('OK')
            with col5:
                nuevo_stock = st.number_input(
                    'Ajustar stock',
                    min_value=0.0,
                    value=float(row['stock_actual']),
                    step=0.1,
                    key=f'inv_stock_{i}',
                )
                nuevo_disp = st.selectbox(
                    'Disponible',
                    ['Sí', 'No'],
                    index=0 if disponible else 1,
                    key=f'inv_disp_{i}',
                )
                if st.button('Guardar', key=f'inv_save_{i}'):
                    if supabase_ok:
                        ok, err = _patch('ingredientes', {'cod_ingrediente': cod}, {
                            'stock_actual': nuevo_stock,
                            'disponible': nuevo_disp == 'Sí',
                        }, key, url, token)
                        if ok:
                            st.success('Actualizado.')
                            st.rerun()
                        else:
                            st.error(f'Error: {err}')
                    else:
                        ing_df = st.session_state.get('uploaded_data', {}).get('ingredientes', pd.DataFrame())
                        mask = ing_df['cod_ingrediente'] == cod
                        if mask.any():
                            idx = ing_df.index[mask][0]
                            ing_df.loc[idx, 'stock_actual'] = nuevo_stock
                            ing_df.loc[idx, 'disponible'] = nuevo_disp == 'Sí'
                            st.session_state.uploaded_data['ingredientes'] = ing_df
                        st.success('Actualizado (modo demo).')

    st.divider()

    # Alerta de stock bajo
    st.subheader('Alertas de reposición')
    df_bajo = df[df.stock_actual < df.stock_minimo]
    if df_bajo.empty:
        st.success('No hay ingredientes con stock bajo.')
    else:
        st.warning(f'{len(df_bajo)} ingrediente(s) necesitan reposición:')
        st.dataframe(
            df_bajo[['cod_ingrediente', 'nombre_ingrediente', 'stock_actual', 'stock_minimo', 'unidad']].rename(columns={
                'cod_ingrediente': 'Código',
                'nombre_ingrediente': 'Ingrediente',
                'stock_actual': 'Actual',
                'stock_minimo': 'Mínimo',
                'unidad': 'Unidad',
            }),
            use_container_width=True,
            hide_index=True,
        )
