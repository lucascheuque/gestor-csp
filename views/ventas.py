import streamlit as st
import pandas as pd
import requests
from src.ui import heading, clp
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


def _post(table, data, key, url, token):
    try:
        r = requests.post(
            f'{url.rstrip("/")}/rest/v1/{table}',
            headers=_supabase_headers(token),
            json=data,
            timeout=20,
        )
        return r.status_code in (200, 201), r.text
    except Exception as e:
        return False, str(e)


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
    heading('Ventas', 'Registro de ventas y consulta de histórico.')

    token = get_access_token()
    user = get_current_user()
    url, key = _get_cfg()
    supabase_ok = url is not None and key is not None and token is not None

    tab1, tab2 = st.tabs(['Registrar venta', 'Histórico de ventas'])

    # ---------------- TAB 1: Registrar venta ----------------
    with tab1:
        st.subheader('Nueva venta')
        tipo_venta = st.radio('Tipo de venta', ['PLATO', 'PRODUCTO'], horizontal=True, key='venta_tipo')

        if tipo_venta == 'PLATO':
            recetas = _fetch('recetas', 'cod_receta,nombre_receta', key=key, url=url) if supabase_ok else \
                st.session_state.get('uploaded_data', {}).get('recetas', pd.DataFrame()).to_dict('records')

            if recetas:
                receta_opts = {r['nombre_receta']: r['cod_receta'] for r in recetas}
                selected = st.selectbox('Seleccionar plato', list(receta_opts.keys()), key='venta_plato')
                cod_receta = receta_opts[selected]
                cantidad = st.number_input('Cantidad (porciones)', min_value=1, value=1, key='venta_cant_plato')
                monto = st.number_input('Monto total (CLP)', min_value=0, value=0, step=1000, key='venta_monto_plato')

                if st.button('Registrar venta de plato', type='primary', key='btn_venta_plato'):
                    cod_venta = f'VEN-{st.session_state.get("contador_venta", 0) + 1:03d}'
                    st.session_state.contador_venta = st.session_state.get("contador_venta", 0) + 1

                    venta = {
                        'cod_venta': cod_venta,
                        'rut_usuario': user['rut'],
                        'fecha': str(pd.Timestamp.today().date()),
                        'tipo_venta': 'PLATO',
                        'cod_receta': cod_receta,
                        'cantidad': cantidad,
                        'monto_venta': monto,
                        'total': monto,
                        'estado': 'COMPLETADA',
                    }

                    # Descontar stock via detalle_receta
                    detalle = _fetch('detalle_receta', 'cod_ingrediente,cantidad', filters={'cod_receta': cod_receta}, key=key, url=url) if supabase_ok else \
                        st.session_state.get('uploaded_data', {}).get('recetas', pd.DataFrame()).to_dict('records')
                    detalle = [d for d in detalle if d.get('cod_receta') == cod_receta] if not supabase_ok else detalle

                    ok = True
                    for line in detalle:
                        code = line['cod_ingrediente']
                        qty = line['cantidad'] * cantidad
                        if supabase_ok:
                            r = requests.get(
                                f'{url.rstrip("/")}/rest/v1/ingredientes',
                                headers={'apikey': key, 'Authorization': f'Bearer {key}'},
                                params={'select': 'stock_actual', 'cod_ingrediente': f'eq.{code}'},
                                timeout=20,
                            )
                            rows = r.json() if r.ok else []
                            if rows:
                                nuevo_stock = max(0, rows[0]['stock_actual'] - qty)
                                ok2, _ = _patch('ingredientes', {'cod_ingrediente': code}, {'stock_actual': nuevo_stock}, key, url, token)
                                if not ok2:
                                    ok = False
                        else:
                            ing_df = st.session_state.get('uploaded_data', {}).get('ingredientes', pd.DataFrame())
                            mask = ing_df['cod_ingrediente'] == code
                            if mask.any():
                                idx = ing_df.index[mask][0]
                                nuevo = max(0, ing_df.loc[idx, 'stock_actual'] - qty)
                                ing_df.loc[idx, 'stock_actual'] = nuevo
                                st.session_state.uploaded_data['ingredientes'] = ing_df

                    if supabase_ok:
                        ok2, _ = _post('ventas', venta, key, url, token)
                        if ok2:
                            st.success(f'Venta {cod_venta} registrada y stock descontado.')
                        else:
                            st.error(f'Error guardando venta: {_}')
                    else:
                        st.session_state.setdefault('ventas_demo', []).append(venta)
                        st.success(f'Venta {cod_venta} registrada (modo demo) y stock descontado.')
            else:
                st.info('No hay recetas registradas. Importe datos primero.')

        else:  # PRODUCTO
            productos = _fetch('ingredientes', 'cod_ingrediente,nombre_ingrediente,stock_actual', filters={'preparable': 'false'}, key=key, url=url) if supabase_ok else \
                [r for r in st.session_state.get('uploaded_data', {}).get('ingredientes', pd.DataFrame()).to_dict('records')
                 if str(r.get('preparable', '')).upper() in ('N', 'NO', 'FALSE', '0')]

            if productos:
                prod_opts = {p['nombre_ingrediente']: p for p in productos}
                selected = st.selectbox('Seleccionar producto', list(prod_opts.keys()), key='venta_prod')
                producto = prod_opts[selected]
                cantidad = st.number_input('Cantidad', min_value=1, value=1, key='venta_cant_prod')
                monto = st.number_input('Monto total (CLP)', min_value=0, value=0, step=1000, key='venta_monto_prod')

                if st.button('Registrar venta de producto', type='primary', key='btn_venta_prod'):
                    cod_venta = f'VEN-{st.session_state.get("contador_venta", 0) + 1:03d}'
                    st.session_state.contador_venta = st.session_state.get("contador_venta", 0) + 1

                    venta = {
                        'cod_venta': cod_venta,
                        'rut_usuario': user['rut'],
                        'fecha': str(pd.Timestamp.today().date()),
                        'tipo_venta': 'PRODUCTO',
                        'cod_ingrediente': producto['cod_ingrediente'],
                        'cantidad': cantidad,
                        'monto_venta': monto,
                        'total': monto,
                        'estado': 'COMPLETADA',
                    }

                    # Descontar stock directamente
                    if supabase_ok:
                        r = requests.get(
                            f'{url.rstrip("/")}/rest/v1/ingredientes',
                            headers={'apikey': key, 'Authorization': f'Bearer {key}'},
                            params={'select': 'stock_actual', 'cod_ingrediente': f'eq.{producto["cod_ingrediente"]}'},
                            timeout=20,
                        )
                        rows = r.json() if r.ok else []
                        if rows:
                            nuevo_stock = max(0, rows[0]['stock_actual'] - cantidad)
                            ok2, _ = _patch('ingredientes', {'cod_ingrediente': producto['cod_ingrediente']}, {'stock_actual': nuevo_stock}, key, url, token)
                            if not ok2:
                                st.error('Error actualizando stock.')
                            else:
                                ok2, err = _post('ventas', venta, key, url, token)
                                if ok2:
                                    st.success(f'Venta {cod_venta} registrada y stock descontado.')
                                else:
                                    st.error(f'Error guardando venta: {err}')
                        else:
                            st.error('No se encontró el ingrediente.')
                    else:
                        ing_df = st.session_state.get('uploaded_data', {}).get('ingredientes', pd.DataFrame())
                        mask = ing_df['cod_ingrediente'] == producto['cod_ingrediente']
                        if mask.any():
                            idx = ing_df.index[mask][0]
                            nuevo = max(0, ing_df.loc[idx, 'stock_actual'] - cantidad)
                            ing_df.loc[idx, 'stock_actual'] = nuevo
                            st.session_state.uploaded_data['ingredientes'] = ing_df
                        st.session_state.setdefault('ventas_demo', []).append(venta)
                        st.success(f'Venta {cod_venta} registrada (modo demo) y stock descontado.')
            else:
                st.info('No hay productos no preparables registrados.')

    # ---------------- TAB 2: Histórico ----------------
    with tab2:
        st.subheader('Histórico de ventas')
        if supabase_ok:
            ventas = _fetch('ventas', '*', order='fecha.desc', limit='50', key=key, url=url)
            if ventas:
                st.dataframe(pd.DataFrame(ventas), use_container_width=True, hide_index=True)
            else:
                st.info('Sin ventas registradas.')
        else:
            ventas_demo = st.session_state.get('ventas_demo', [])
            if ventas_demo:
                st.dataframe(pd.DataFrame(ventas_demo), use_container_width=True, hide_index=True)
            else:
                st.info('Sin ventas en modo demo.')
