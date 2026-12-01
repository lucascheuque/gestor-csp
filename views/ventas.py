import streamlit as st
import pandas as pd
import requests
from src.ui import heading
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


def _uploaded_df(key_name):
    data = st.session_state.get('uploaded_data', {})
    if isinstance(data, dict):
        df = data.get(key_name)
        if isinstance(df, pd.DataFrame) and not df.empty:
            return df.copy()
    return pd.DataFrame()


def render():
    require_auth()
    heading('Ventas', 'Registro de ventas y consulta de histórico.')

    token = get_access_token()
    user = get_current_user() or {}
    user_rut = user.get('rut', 'SIN-RUT')
    url, key = _get_cfg()
    supabase_ok = url is not None and key is not None and token is not None

    tab1, tab2 = st.tabs(['Registrar venta', 'Histórico de ventas'])

    # ---------------- TAB 1: Registrar venta ----------------
    with tab1:
        st.subheader('Nueva venta')
        tipo_venta = st.radio('Tipo de venta', ['PLATO', 'PRODUCTO'], horizontal=True, key='venta_tipo')

        if tipo_venta == 'PLATO':
            rec_df = _uploaded_df('recetas')
            recetas = (
                _fetch('recetas', 'cod_receta,nombre_receta', key=key, url=url)
                if supabase_ok
                else rec_df.to_dict('records')
            )

            if recetas:
                receta_opts = {
                    r['nombre_receta']: r['cod_receta']
                    for r in recetas
                    if r.get('nombre_receta') and r.get('cod_receta')
                }
                selected = st.selectbox('Seleccionar plato', list(receta_opts.keys()), key='venta_plato')
                cod_receta = receta_opts[selected]
                cantidad = st.number_input('Cantidad (porciones)', min_value=1, value=1, key='venta_cant_plato')
                monto = st.number_input('Monto total (CLP)', min_value=0, value=0, step=1000, key='venta_monto_plato')

                if st.button('Registrar venta de plato', type='primary', key='btn_venta_plato'):
                    cod_venta = f'VEN-{st.session_state.get("contador_venta", 0) + 1:03d}'
                    st.session_state.contador_venta = st.session_state.get("contador_venta", 0) + 1

                    venta = {
                        'cod_venta': cod_venta,
                        'rut_usuario': user_rut,
                        'fecha': str(pd.Timestamp.today().date()),
                        'tipo_venta': 'PLATO',
                        'cod_receta': cod_receta,
                        'cantidad': cantidad,
                        'monto_venta': monto,
                        'total': monto,
                        'estado': 'COMPLETADA',
                    }

                    detalle = (
                        _fetch('detalle_receta', 'cod_ingrediente,cantidad', filters={'cod_receta': cod_receta}, key=key, url=url)
                        if supabase_ok
                        else [d for d in rec_df.to_dict('records') if d.get('cod_receta') == cod_receta]
                    )

                    for line in detalle:
                        code = line.get('cod_ingrediente')
                        if not code:
                            continue
                        qty = float(line.get('cantidad') or 0) * cantidad
                        if supabase_ok:
                            r = requests.get(
                                f'{url.rstrip("/")}/rest/v1/ingredientes',
                                headers={'apikey': key, 'Authorization': f'Bearer {key}'},
                                params={'select': 'stock_actual', 'cod_ingrediente': f'eq.{code}'},
                                timeout=20,
                            )
                            rows = r.json() if r.ok else []
                            if rows:
                                nuevo_stock = max(0, float(rows[0].get('stock_actual') or 0) - qty)
                                _patch('ingredientes', {'cod_ingrediente': code}, {'stock_actual': nuevo_stock}, key, url, token)
                        else:
                            ing_df = _uploaded_df('ingredientes')
                            if not ing_df.empty and 'cod_ingrediente' in ing_df.columns and 'stock_actual' in ing_df.columns:
                                mask = ing_df['cod_ingrediente'] == code
                                if mask.any():
                                    idx = ing_df.index[mask][0]
                                    actual = float(pd.to_numeric(ing_df.loc[idx, 'stock_actual'], errors='coerce') or 0)
                                    ing_df.loc[idx, 'stock_actual'] = max(0, actual - qty)
                                    st.session_state.uploaded_data['ingredientes'] = ing_df

                    if supabase_ok:
                        ok2, err = _post('ventas', venta, key, url, token)
                        if ok2:
                            st.success(f'Venta {cod_venta} registrada y stock descontado.')
                        else:
                            st.error(f'Error guardando venta: {err}')
                    else:
                        st.session_state.setdefault('ventas_demo', []).append(venta)
                        st.success(f'Venta {cod_venta} registrada (modo sesión/demo) y stock descontado.')
            else:
                st.info('No hay recetas registradas. Importe datos primero.')

        else:  # PRODUCTO
            ing_df = _uploaded_df('ingredientes')
            productos = (
                _fetch('ingredientes', 'cod_ingrediente,nombre_ingrediente,stock_actual', filters={'preparable': 'false'}, key=key, url=url)
                if supabase_ok
                else [
                    r for r in ing_df.to_dict('records')
                    if str(r.get('preparable', '')).strip().upper() in ('N', 'NO', 'FALSE', '0')
                ]
            )

            if productos:
                prod_opts = {
                    p['nombre_ingrediente']: p
                    for p in productos
                    if p.get('nombre_ingrediente') and p.get('cod_ingrediente')
                }
                selected = st.selectbox('Seleccionar producto', list(prod_opts.keys()), key='venta_prod')
                producto = prod_opts[selected]
                cantidad = st.number_input('Cantidad', min_value=1, value=1, key='venta_cant_prod')
                monto = st.number_input('Monto total (CLP)', min_value=0, value=0, step=1000, key='venta_monto_prod')

                if st.button('Registrar venta de producto', type='primary', key='btn_venta_prod'):
                    cod_venta = f'VEN-{st.session_state.get("contador_venta", 0) + 1:03d}'
                    st.session_state.contador_venta = st.session_state.get("contador_venta", 0) + 1

                    venta = {
                        'cod_venta': cod_venta,
                        'rut_usuario': user_rut,
                        'fecha': str(pd.Timestamp.today().date()),
                        'tipo_venta': 'PRODUCTO',
                        'cod_ingrediente': producto['cod_ingrediente'],
                        'cantidad': cantidad,
                        'monto_venta': monto,
                        'total': monto,
                        'estado': 'COMPLETADA',
                    }

                    if supabase_ok:
                        r = requests.get(
                            f'{url.rstrip("/")}/rest/v1/ingredientes',
                            headers={'apikey': key, 'Authorization': f'Bearer {key}'},
                            params={'select': 'stock_actual', 'cod_ingrediente': f'eq.{producto["cod_ingrediente"]}'},
                            timeout=20,
                        )
                        rows = r.json() if r.ok else []
                        if rows:
                            nuevo_stock = max(0, float(rows[0].get('stock_actual') or 0) - cantidad)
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
                        if not ing_df.empty and 'cod_ingrediente' in ing_df.columns and 'stock_actual' in ing_df.columns:
                            mask = ing_df['cod_ingrediente'] == producto['cod_ingrediente']
                            if mask.any():
                                idx = ing_df.index[mask][0]
                                actual = float(pd.to_numeric(ing_df.loc[idx, 'stock_actual'], errors='coerce') or 0)
                                ing_df.loc[idx, 'stock_actual'] = max(0, actual - cantidad)
                                st.session_state.uploaded_data['ingredientes'] = ing_df
                        st.session_state.setdefault('ventas_demo', []).append(venta)
                        st.success(f'Venta {cod_venta} registrada (modo sesión/demo) y stock descontado.')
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
            uploaded_ventas = _uploaded_df('ventas')
            ventas_demo = st.session_state.get('ventas_demo', [])

            frames = []
            if not uploaded_ventas.empty:
                frames.append(uploaded_ventas)
            if ventas_demo:
                frames.append(pd.DataFrame(ventas_demo))

            if frames:
                df_hist = pd.concat(frames, ignore_index=True)
                st.dataframe(df_hist, use_container_width=True, hide_index=True)
            else:
                st.info('Sin ventas en sesión ni en modo demo.')